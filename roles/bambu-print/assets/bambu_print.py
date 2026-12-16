#!/usr/bin/env python3
"""Bambu Lab A1 mini LAN print bridge.

Turns BambuStudio's two GUI clicks (Slice → Print) into one command:

    bambu-print slice  model.stl          # flatpak BambuStudio CLI (headless)
    bambu-print upload model.gcode.3mf    # implicit FTPS :990
    bambu-print send   model.stl          # slice + upload + start print (MQTT :8883)
    bambu-print status [--json]
    bambu-print pause|resume|stop

Printer config (IP / serial / access code) lives in ~/.config/bambu-print/config.json
(mode 0600), initialised from BambuStudio's own config on the LAN machine.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import ipaddress
import json
import logging
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from typing import Any

DEFAULT_CONFIG_PATH = "~/.config/bambu-print/config.json"
DEFAULT_STUDIO_CONFIG_DIR = "~/.var/app/com.bambulab.BambuStudio/config/BambuStudio"
DEFAULT_FLATPAK_APP = "com.bambulab.BambuStudio"
DEFAULT_BUILDS_DIR = "~/.local/share/bambu-print/builds"
DEFAULT_CACHE_DIR = "~/.cache/bambu-print"
DEFAULT_PROCESS = "0.20mm Standard @BBL A1M"
DEFAULT_FILAMENT = "Bambu PLA Lite @BBL A1M"
BUSY_STATES = {"RUNNING", "PREPARE", "PAUSE"}
PLATE_GCODE_RE = re.compile(r"^Metadata/plate_\d+\.gcode$")


class BambuPrintError(RuntimeError):
    """User-facing error."""


def _ep(path: str | Path) -> Path:
    return Path(os.path.expanduser(str(path)))


def config_path() -> Path:
    return _ep(os.environ.get("BAMBU_PRINT_CONFIG", DEFAULT_CONFIG_PATH))


def load_config() -> dict[str, Any]:
    path = config_path()
    if not path.exists():
        raise BambuPrintError(
            f"配置文件不存在: {path}\n先运行: bambu-print init-config --ip <打印机IP>"
        )
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise BambuPrintError(f"无法读取配置 {path}: {exc}") from exc


# ---------------------------------------------------------------------------
# BambuStudio profile / slicing
# ---------------------------------------------------------------------------
def _resolve_profile(base: Path, kind: str, name: str, _seen: set[str] | None = None) -> dict[str, Any]:
    """Flatten a BambuStudio system preset along its `inherits` chain."""
    seen = _seen or set()
    if name in seen:
        raise BambuPrintError(f"预设继承链存在循环: {kind}/{name}")
    seen.add(name)
    path = base / kind / f"{name}.json"
    if not path.exists():
        raise BambuPrintError(
            f"找不到 BambuStudio 预设 {kind}/{name}.json（目录: {base / kind}）\n"
            "检查 config.json 里的预设名，或在 BambuStudio GUI 里重新选择 A1 mini 的机器/工艺/耗材预设。"
        )
    data = json.loads(path.read_text(encoding="utf-8"))
    parent = data.get("inherits")
    if parent:
        merged = _resolve_profile(base, kind, parent, seen)
        merged.update({k: v for k, v in data.items() if k != "inherits"})
        data = merged
    return data


def is_sliced_3mf(path: Path) -> bool:
    try:
        with zipfile.ZipFile(path) as zf:
            return any(PLATE_GCODE_RE.match(n) for n in zf.namelist())
    except (OSError, zipfile.BadZipFile):
        return False


def _sliced_plates(path: Path) -> list[str]:
    with zipfile.ZipFile(path) as zf:
        return sorted(n for n in zf.namelist() if PLATE_GCODE_RE.match(n))


def slice_model(
    cfg: dict[str, Any],
    input_path: Path,
    out_path: Path,
    *,
    machine: str | None = None,
    process: str | None = None,
    filament: str | None = None,
    debug: bool = False,
) -> dict[str, Any]:
    """Run BambuStudio CLI headless on input_path, write sliced 3MF to out_path."""
    studio = cfg.get("studio", {})
    studio_dir = _ep(studio.get("config_dir", DEFAULT_STUDIO_CONFIG_DIR))
    base = studio_dir / "system" / "BBL"
    if not (base / "machine").is_dir():
        raise BambuPrintError(
            f"BambuStudio 预设目录不存在: {base}\n"
            "确认 Europa 上的 BambuStudio flatpak 至少启动过一次（生成 system/BBL 预设）。"
        )

    machine_name = machine or studio.get("machine")
    process_name = process or studio.get("process")
    filament_name = filament or studio.get("filament")
    if not (machine_name and process_name and filament_name):
        raise BambuPrintError("config.json 缺少 BambuStudio 预设名，运行 init-config 或手动补齐 studio.*")

    if not input_path.is_file():
        raise BambuPrintError(f"输入文件不存在: {input_path}")

    cache_dir = _ep(cfg.get("cache_dir", DEFAULT_CACHE_DIR))
    cache_dir.mkdir(parents=True, exist_ok=True)
    workdir = Path(tempfile.mkdtemp(prefix="slice-", dir=cache_dir))

    try:
        machine_json = workdir / "machine.json"
        process_json = workdir / "process.json"
        filament_json = workdir / "filament.json"
        machine_json.write_text(
            json.dumps(_resolve_profile(base, "machine", machine_name), ensure_ascii=False),
            encoding="utf-8",
        )
        process_json.write_text(
            json.dumps(_resolve_profile(base, "process", process_name), ensure_ascii=False),
            encoding="utf-8",
        )
        filament_json.write_text(
            json.dumps(_resolve_profile(base, "filament", filament_name), ensure_ascii=False),
            encoding="utf-8",
        )

        # flatpak 只能看到 home；不在 home 下的输入先拷进 workdir
        run_input = input_path
        home = Path.home().resolve()
        try:
            input_path.resolve().relative_to(home)
        except ValueError:
            run_input = workdir / input_path.name
            shutil.copy2(input_path, run_input)

        out_rel = "sliced.3mf"
        cmd = [
            "flatpak",
            "run",
            studio.get("flatpak_app", DEFAULT_FLATPAK_APP),
            "--slice",
            "0",
            "--outputdir",
            str(workdir),
            "--export-3mf",
            out_rel,
            "--load-settings",
            f"{machine_json};{process_json}",
            "--load-filaments",
            str(filament_json),
        ]
        if debug:
            cmd += ["--debug", "3"]
        cmd.append(str(run_input))

        env = dict(os.environ)
        env["QT_QPA_PLATFORM"] = "offscreen"
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300, env=env)
        except subprocess.TimeoutExpired as exc:
            raise BambuPrintError("BambuStudio 切片超时（300s）") from exc

        if proc.returncode != 0:
            tail = "\n".join((proc.stderr or proc.stdout or "").splitlines()[-10:])
            raise BambuPrintError(f"BambuStudio 切片失败（rc={proc.returncode}）:\n{tail}")

        result_path = workdir / "result.json"
        result: dict[str, Any] = {}
        if result_path.exists():
            result = json.loads(result_path.read_text(encoding="utf-8"))
            if result.get("return_code") not in (None, 0):
                raise BambuPrintError(
                    f"BambuStudio 切片返回错误 {result.get('return_code')}: "
                    f"{result.get('error_string')}"
                )

        sliced = workdir / out_rel
        if not sliced.exists():
            tail = "\n".join((proc.stderr or proc.stdout or "").splitlines()[-10:])
            raise BambuPrintError(f"切片未生成 3MF 输出:\n{tail}")
        plates = _sliced_plates(sliced)
        if not plates:
            raise BambuPrintError("切片输出里没有 Metadata/plate_*.gcode")

        out_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(sliced), str(out_path))
        return {
            "output": str(out_path),
            "plates": len(plates),
            "machine": machine_name,
            "process": process_name,
            "filament": filament_name,
            "result": result,
        }
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


# ---------------------------------------------------------------------------
# Printer communication (bambulabs_api: FTPS 990 + MQTT 8883)
# ---------------------------------------------------------------------------
def _import_bl():
    logging.disable(logging.CRITICAL)
    try:
        import bambulabs_api as bl  # type: ignore
    except ImportError as exc:
        raise BambuPrintError(
            "缺少 bambulabs_api。运行 ansible-playbook playbooks/app.yml --tags bambu-print 安装 venv 依赖。"
        ) from exc
    return bl


def _new_printer(cfg: dict[str, Any]):
    bl = _import_bl()
    printer = cfg.get("printer") or {}
    missing = [k for k in ("ip", "serial", "access_code") if not printer.get(k)]
    if missing:
        raise BambuPrintError(f"config.json 的 printer 缺少字段: {', '.join(missing)}")
    return bl.Printer(printer["ip"], printer["access_code"], printer["serial"])


def _close_printer(pr) -> None:
    try:
        pr.mqtt_client._client.disconnect()
    except Exception:
        pass
    try:
        pr.mqtt_stop()
    except Exception:
        pass


def _open_mqtt(cfg: dict[str, Any], timeout: float = 12.0, want_status: bool = True):
    """Connect MQTT, return (printer, raw_print_dict). Caller must _close_printer."""
    pr = _new_printer(cfg)
    deadline = time.monotonic() + timeout
    pr.mqtt_start()
    while time.monotonic() < deadline:
        if pr.mqtt_client_connected():
            break
        time.sleep(0.2)
    else:
        _close_printer(pr)
        printer = cfg["printer"]
        raise BambuPrintError(
            f"无法连接打印机 MQTT {printer['ip']}:8883（超时）\n"
            "检查打印机是否开机、IP 是否变化（bambu-print discover），"
            "或关闭占用 MQTT 连接的 BambuStudio GUI。"
        )

    if not want_status:
        return pr, {}

    last_push = 0.0
    raw: dict[str, Any] = {}
    while time.monotonic() < deadline:
        raw = pr.mqtt_dump().get("print", {})
        if raw.get("gcode_state") is not None:
            return pr, raw
        now = time.monotonic()
        if now - last_push >= 1.0:
            try:
                pr.mqtt_client.pushall()
            except Exception:
                pass
            last_push = now
        time.sleep(0.25)

    _close_printer(pr)
    raise BambuPrintError(
        f"已连上打印机 {cfg['printer']['ip']} 但 {timeout:.0f}s 内未收到状态推送；稍后重试或重启打印机。"
    )


def _summarize_status(raw: dict[str, Any]) -> dict[str, Any]:
    ams = raw.get("ams") if isinstance(raw.get("ams"), dict) else {}
    return {
        "state": raw.get("gcode_state") or "UNKNOWN",
        "percent": raw.get("mc_percent"),
        "remaining_min": raw.get("mc_remaining_time"),
        "layer": raw.get("layer_num"),
        "total_layers": raw.get("total_layer_num"),
        "nozzle_temp": raw.get("nozzle_temper"),
        "nozzle_target": raw.get("nozzle_target_temper"),
        "bed_temp": raw.get("bed_temper"),
        "bed_target": raw.get("bed_target_temper"),
        "job": raw.get("subtask_name") or raw.get("gcode_file") or "",
        "wifi": raw.get("wifi_signal"),
        "print_error": raw.get("print_error", 0),
        "ams_status": raw.get("ams_status"),
        "ams_exists": bool(ams.get("ams")),
    }


def query_status(cfg: dict[str, Any], timeout: float = 12.0) -> dict[str, Any]:
    pr, raw = _open_mqtt(cfg, timeout=timeout, want_status=True)
    try:
        return _summarize_status(raw)
    finally:
        _close_printer(pr)


def _fmt_temp(temp: Any, target: Any) -> str:
    t = "-" if temp is None else f"{float(temp):.1f}"
    g = "-" if target is None else f"{float(target):.1f}"
    return f"{t}/{g}°C"


def print_status(status: dict[str, Any]) -> None:
    remaining = status.get("remaining_min")
    parts = [f"state={status['state']}"]
    if status.get("job"):
        parts.append(f"job={status['job']}")
    if status.get("percent") is not None:
        parts.append(f"{status['percent']}%")
    if remaining not in (None, 0):
        parts.append(f"剩余 {remaining} 分钟")
    if status.get("layer") is not None:
        parts.append(f"层 {status.get('layer')}/{status.get('total_layers', '?')}")
    parts.append(f"喷嘴 {_fmt_temp(status.get('nozzle_temp'), status.get('nozzle_target'))}")
    parts.append(f"热床 {_fmt_temp(status.get('bed_temp'), status.get('bed_target'))}")
    if status.get("wifi"):
        parts.append(f"WiFi {status['wifi']}")
    print(" | ".join(parts))


def upload_sliced(cfg: dict[str, Any], path: Path) -> str:
    if not path.is_file():
        raise BambuPrintError(f"文件不存在: {path}")
    if not is_sliced_3mf(path):
        raise BambuPrintError(
            f"{path.name} 不是已切片的 3mf（需包含 Metadata/plate_*.gcode）；先运行 bambu-print slice"
        )
    pr = _new_printer(cfg)
    filename = path.name
    try:
        with open(path, "rb") as fh:
            res = pr.upload_file(fh, filename)
    except Exception as exc:
        raise BambuPrintError(f"上传失败: {exc}") from exc
    if not res or "226" not in str(res):
        raise BambuPrintError(f"上传失败，打印机返回: {res!r}")
    return filename


def start_print(
    cfg: dict[str, Any],
    filename: str,
    *,
    plate: int = 1,
    use_ams: bool | None = None,
    force: bool = False,
) -> dict[str, Any]:
    if use_ams is None:
        use_ams = bool(cfg.get("use_ams", False))

    pr, raw = _open_mqtt(cfg, timeout=15.0, want_status=True)
    try:
        before = _summarize_status(raw)
        state = before["state"]
        if state in BUSY_STATES and not force:
            raise BambuPrintError(
                f"打印机忙（state={state}，job={before.get('job') or '-'}）；等它结束或使用 --force"
            )

        ok = pr.start_print(filename, plate, use_ams=use_ams, ams_mapping=[0])
        if not ok:
            raise BambuPrintError("MQTT 发布打印命令失败（连接已断开？）")

        # 等状态从 FINISH/IDLE 切到 PREPARE/RUNNING，确认命令真的被接受
        deadline = time.monotonic() + 15.0
        last_push = time.monotonic()
        after = before
        while time.monotonic() < deadline:
            time.sleep(0.5)
            now = time.monotonic()
            if now - last_push >= 1.5:
                try:
                    pr.mqtt_client.pushall()
                except Exception:
                    pass
                last_push = now
            raw_now = pr.mqtt_dump().get("print", {})
            after = _summarize_status(raw_now)
            if after["state"] in {"PREPARE", "RUNNING", "PAUSE"}:
                return after
            if after["state"] == "FAILED":
                raise BambuPrintError(
                    f"打印机报告 FAILED（print_error={after.get('print_error')}）"
                )

        raise BambuPrintError(
            "打印命令已发布，但 15s 内打印机状态未变化"
            f"（仍为 {after['state']}，print_error={after.get('print_error', 0)}）。\n"
            "常见原因：打印机未开 LAN Only Mode 或 Developer Mode（最近固件会拒绝第三方 MQTT，错误 84033543）；"
            "或文件未上传成功。可用 bambu-print status 复查。"
        )
    finally:
        _close_printer(pr)


def send_job(
    cfg: dict[str, Any],
    input_path: Path,
    *,
    plate: int = 1,
    upload_only: bool = False,
    use_ams: bool | None = None,
    force: bool = False,
    machine: str | None = None,
    process: str | None = None,
    filament: str | None = None,
    debug: bool = False,
) -> dict[str, Any]:
    if not input_path.is_file():
        raise BambuPrintError(f"输入文件不存在: {input_path}")

    sliced_path = input_path
    slice_info: dict[str, Any] | None = None
    if not is_sliced_3mf(input_path):
        builds_dir = _ep(cfg.get("builds_dir", DEFAULT_BUILDS_DIR))
        builds_dir.mkdir(parents=True, exist_ok=True)
        sliced_path = builds_dir / f"{input_path.stem}.gcode.3mf"
        print(f"切片: {input_path.name} -> {sliced_path}", flush=True)
        slice_info = slice_model(
            cfg,
            input_path,
            sliced_path,
            machine=machine,
            process=process,
            filament=filament,
            debug=debug,
        )
        print(
            f"切片完成: {slice_info['plates']} 盘, 工艺={slice_info['process']}, "
            f"耗材={slice_info['filament']}",
            flush=True,
        )

    filename = upload_sliced(cfg, sliced_path)
    print(f"已上传: {filename}", flush=True)
    if upload_only:
        return {"sliced": str(sliced_path), "uploaded": filename, "started": False}

    status = start_print(cfg, filename, plate=plate, use_ams=use_ams, force=force)
    print(f"打印已启动: {filename} 第 {plate} 盘", flush=True)
    print_status(status)
    return {"sliced": str(sliced_path), "uploaded": filename, "started": True, "status": status}


# ---------------------------------------------------------------------------
# Discovery / config
# ---------------------------------------------------------------------------
def _local_networks() -> list[ipaddress.IPv4Network]:
    try:
        out = subprocess.check_output(
            ["ip", "-4", "-o", "addr", "show", "scope", "global"], text=True
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        raise BambuPrintError(f"无法列出本机网卡: {exc}") from exc
    nets: list[ipaddress.IPv4Network] = []
    for line in out.splitlines():
        parts = line.split()
        if len(parts) < 4:
            continue
        try:
            iface = ipaddress.ip_interface(parts[3])
        except ValueError:
            continue
        net = iface.network
        if net.num_addresses <= 1024 and net not in nets:  # 只扫 /22 及更小网段
            nets.append(net)
    return nets


def _port_open(ip: str, port: int, timeout: float = 0.25) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(timeout)
        try:
            s.connect((ip, port))
            return True
        except OSError:
            return False


def discover_printers() -> list[str]:
    hosts = [str(ip) for net in _local_networks() for ip in net.hosts()]
    if not hosts:
        return []
    hits: set[str] = set()

    def probe(ip: str) -> str | None:
        if _port_open(ip, 8883) and _port_open(ip, 990):
            return ip
        return None

    with concurrent.futures.ThreadPoolExecutor(max_workers=128) as pool:
        for res in pool.map(probe, hosts):
            if res:
                hits.add(res)
    return sorted(hits, key=lambda x: tuple(int(p) for p in x.split(".")))


def init_config(args: argparse.Namespace) -> None:
    cfg_path = config_path()
    if cfg_path.exists() and not args.force:
        raise BambuPrintError(f"{cfg_path} 已存在；用 --force 覆盖")
    studio_dir = _ep(args.studio_config or DEFAULT_STUDIO_CONFIG_DIR)
    studio_conf_path = studio_dir / "BambuStudio.conf"
    if not studio_conf_path.exists():
        raise BambuPrintError(
            f"找不到 {studio_conf_path}；先在本机启动一次 BambuStudio 并选好 A1 mini 预设"
        )
    conf = json.loads(studio_conf_path.read_text(encoding="utf-8"))
    presets = conf.get("presets") or {}

    machine = args.machine or presets.get("machine")
    process = args.process or presets.get("process")
    filaments = presets.get("filaments") or []
    filament = args.filament or (filaments[0] if filaments else None)
    if not (machine and process and filament):
        raise BambuPrintError(
            "BambuStudio.conf 未找到已选的机器/工艺/耗材预设；在 GUI 里选好 A1 mini 后再试"
        )

    access = conf.get("access_code") or {}
    if args.serial:
        serial = args.serial
        code = access.get(serial)
    elif len(access) == 1:
        serial, code = next(iter(access.items()))
    else:
        raise BambuPrintError(
            f"BambuStudio.conf 里有 {len(access)} 个打印机凭据，请用 --serial 指定；可选: {', '.join(access)}"
        )
    if not code:
        raise BambuPrintError(f"BambuStudio.conf 中没有 {serial} 的 Access Code")

    ip = args.ip
    if not ip:
        found = discover_printers()
        if len(found) != 1:
            raise BambuPrintError(f"自动发现打印机失败（候选: {found or '无'}），请用 --ip 指定")
        ip = found[0]

    cfg = {
        "printer": {"ip": ip, "serial": serial, "access_code": code},
        "studio": {
            "flatpak_app": DEFAULT_FLATPAK_APP,
            "config_dir": str(studio_dir),
            "machine": machine,
            "process": process,
            "filament": filament,
        },
        "use_ams": False,
        "builds_dir": DEFAULT_BUILDS_DIR,
        "cache_dir": DEFAULT_CACHE_DIR,
    }
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.chmod(cfg_path, 0o600)
    print(f"已写入 {cfg_path} (0600)")
    print(f"  printer: {ip} serial={serial} access_code=********")
    print(f"  machine: {machine}")
    print(f"  process: {process}")
    print(f"  filament: {filament}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="bambu-print", description="Bambu Lab A1 mini LAN print bridge")
    sub = p.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init-config", help="从 BambuStudio.conf 生成 config.json")
    p_init.add_argument("--ip", help="打印机 IP（省略则扫描局域网自动发现）")
    p_init.add_argument("--serial", help="打印机序列号（多台时指定）")
    p_init.add_argument("--studio-config", help="BambuStudio flatpak 配置目录")
    p_init.add_argument("--machine")
    p_init.add_argument("--process")
    p_init.add_argument("--filament")
    p_init.add_argument("--force", action="store_true")
    p_init.set_defaults(func=cmd_init_config)

    p_disc = sub.add_parser("discover", help="扫描局域网寻找 990+8883 开放的打印机")
    p_disc.set_defaults(func=cmd_discover)

    p_status = sub.add_parser("status", help="查询打印机状态")
    p_status.add_argument("--json", action="store_true")
    p_status.add_argument("--timeout", type=float, default=12.0)
    p_status.set_defaults(func=cmd_status)

    p_slice = sub.add_parser("slice", help="用 BambuStudio CLI 切片，输出 sliced .3mf")
    p_slice.add_argument("input")
    p_slice.add_argument("-o", "--output", help="输出路径（默认 <输入名>.gcode.3mf）")
    p_slice.add_argument("--machine")
    p_slice.add_argument("--process")
    p_slice.add_argument("--filament")
    p_slice.add_argument("--debug", action="store_true")
    p_slice.set_defaults(func=cmd_slice)

    p_upload = sub.add_parser("upload", help="上传已切片的 .3mf 到打印机（不启动打印）")
    p_upload.add_argument("file")
    p_upload.set_defaults(func=cmd_upload)

    p_send = sub.add_parser("send", help="切片（如需要）+上传+启动打印")
    p_send.add_argument("input")
    p_send.add_argument("--plate", type=int, default=1, help="多盘项目的盘号（默认 1）")
    p_send.add_argument("--upload-only", action="store_true", help="只切片上传，不启动打印")
    ams = p_send.add_mutually_exclusive_group()
    ams.add_argument("--use-ams", dest="use_ams", action="store_true", default=None)
    ams.add_argument("--no-ams", dest="use_ams", action="store_false")
    p_send.add_argument("--force", action="store_true", help="打印机忙时仍发送")
    p_send.add_argument("--machine")
    p_send.add_argument("--process")
    p_send.add_argument("--filament")
    p_send.add_argument("--debug", action="store_true")
    p_send.set_defaults(func=cmd_send)

    for name, attr, helptext in (
        ("pause", "pause_print", "暂停当前打印"),
        ("resume", "resume_print", "继续当前打印"),
        ("stop", "stop_print", "停止当前打印"),
    ):
        sp = sub.add_parser(name, help=helptext)
        sp.set_defaults(func=cmd_control, control_method=attr)
    return p


def cmd_init_config(args: argparse.Namespace) -> int:
    init_config(args)
    return 0


def cmd_discover(args: argparse.Namespace) -> int:
    found = discover_printers()
    if not found:
        print("未发现打印机（确认打印机开机且在同一个局域网）")
        return 1
    for ip in found:
        print(ip)
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    cfg = load_config()
    status = query_status(cfg, timeout=args.timeout)
    if args.json:
        print(json.dumps(status, ensure_ascii=False, indent=2))
    else:
        print_status(status)
    return 0


def cmd_slice(args: argparse.Namespace) -> int:
    cfg = load_config()
    input_path = _ep(args.input).resolve()
    if args.output:
        out_path = _ep(args.output).resolve()
    elif input_path.name.endswith(".gcode.3mf"):
        out_path = input_path
    else:
        out_path = input_path.with_name(input_path.stem + ".gcode.3mf")
    info = slice_model(
        cfg,
        input_path,
        out_path,
        machine=args.machine,
        process=args.process,
        filament=args.filament,
        debug=args.debug,
    )
    print(f"切片完成: {info['output']}（{info['plates']} 盘, 工艺={info['process']}, 耗材={info['filament']}）")
    return 0


def cmd_upload(args: argparse.Namespace) -> int:
    cfg = load_config()
    filename = upload_sliced(cfg, _ep(args.file).resolve())
    print(f"已上传: {filename}")
    return 0


def cmd_send(args: argparse.Namespace) -> int:
    cfg = load_config()
    send_job(
        cfg,
        _ep(args.input).resolve(),
        plate=args.plate,
        upload_only=args.upload_only,
        use_ams=args.use_ams,
        force=args.force,
        machine=args.machine,
        process=args.process,
        filament=args.filament,
        debug=args.debug,
    )
    return 0


def cmd_control(args: argparse.Namespace) -> int:
    cfg = load_config()
    pr, _ = _open_mqtt(cfg, timeout=12.0, want_status=False)
    try:
        ok = getattr(pr, args.control_method)()
        if not ok:
            raise BambuPrintError(f"{args.command} 命令发布失败")
        time.sleep(1.0)
        raw = pr.mqtt_dump().get("print", {})
        if raw.get("gcode_state"):
            print_status(_summarize_status(raw))
        print(f"{args.command}: ok")
        return 0
    finally:
        _close_printer(pr)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except BambuPrintError as exc:
        print(f"bambu-print: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("bambu-print: 已中断", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
