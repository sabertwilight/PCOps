#!/usr/bin/env python3
"""AI Balance UI - Waybar custom module 渲染层。

从 stdin 读取平台 JSON 数组，按 10 秒轮播展示单个平台：
状态栏 text 为 `平台: 5H/周/月`，tooltip 为该平台的 5H/周/月用量与重置时间。
"""
import html
import json
import sys
import time

ROTATE_SECONDS = 10
WARN_PCT = 75
CRIT_PCT = 90
COLOR_WARN = "#FFD580"
COLOR_CRIT = "#FF6B6B"

WINDOWS = (
    ("5H", "usage_5h", "reset_5h"),
    ("周", "usage_weekly", "reset_weekly"),
    ("月", "usage_monthly", "reset_monthly"),
)

# CSS class → 官方平台图标（由 waybar_setup.py 写入当前主题样式）
PLATFORM_CLASSES = {
    "Kimi": "kimi",
    "MiniMax": "minimax",
    "MiniMax-MCP": "minimax-mcp",
    "OpenCode-Go": "opencode",
    "智谱": "zhipu",
    "智谱-MCP": "zhipu-mcp",
}


def _pct(value):
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return None


def _fmt_pct(val):
    return f"{val}%" if val is not None else "-"


def _emit(text, tooltip, classes):
    print(json.dumps({
        "text": text,
        "tooltip": html.escape(tooltip),
        "class": list(dict.fromkeys(classes)),
    }, ensure_ascii=False))


def main():
    try:
        raw = json.load(sys.stdin)
    except json.JSONDecodeError as exc:
        _emit(f"<span foreground='{COLOR_CRIT}'>AI ?</span>",
              f"ai-balance 数据解析失败: {exc}", ["error"])
        return

    rows = raw if isinstance(raw, list) else [raw]
    rows = [r for r in rows if isinstance(r, dict)]

    if rows:
        idx = int(time.time() // ROTATE_SECONDS) % len(rows)
        item = rows[idx]
    else:
        item = None

    if item is None:
        _emit(f"<span foreground='{COLOR_CRIT}'>AI ?</span>", "暂无数据", ["unknown", "error"])
        return

    name = item.get("platform") or "Unknown"
    platform_cls = PLATFORM_CLASSES.get(name, "unknown")
    if "error" in item:
        text = "错误"
        tooltip = "\n".join([
            "5H: -    重置 -",
            "周: -    重置 -",
            "月: -    重置 -",
            f"错误: {item['error']}",
        ])
        classes = [platform_cls, "error"]
        color = COLOR_CRIT
    else:
        values = []
        max_pct = None
        tooltip_lines = []
        for label, key, reset_key in WINDOWS:
            val = _pct(item.get(key))
            values.append(_fmt_pct(val))
            if val is not None and (max_pct is None or val > max_pct):
                max_pct = val
            reset = item.get(reset_key) or "-"
            tooltip_lines.append(f"{label}: {_fmt_pct(val)}    重置 {reset}")
        text = "/".join(values)
        tooltip = "\n".join(tooltip_lines)
        classes = [platform_cls]
        color = None
        if max_pct is not None and max_pct >= CRIT_PCT:
            classes.append("critical")
            color = COLOR_CRIT
        elif max_pct is not None and max_pct >= WARN_PCT:
            classes.append("warning")
            color = COLOR_WARN
        else:
            classes.append("ok")

    display = html.escape(text)
    if color:
        display = f"<span foreground='{color}'>{display}</span>"
    _emit(display, tooltip, classes)


if __name__ == "__main__":
    main()
