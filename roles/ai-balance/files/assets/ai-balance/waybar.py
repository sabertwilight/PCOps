#!/usr/bin/env python3
"""AI Balance UI - Waybar custom module 渲染层。

从 stdin 读取平台 JSON 数组，按 10 秒轮播展示单个平台：
状态栏 text 为 `平台: 5H/周/月`；tooltip 为全平台汇总表
（每平台一行：5H/周/月用量 + 各窗口重置时间，今天的重置时间只显示 HH:MM）。
"""
import html
import json
import sys
import time
import unicodedata

ROTATE_SECONDS = 10
WARN_PCT = 75
CRIT_PCT = 90
COLOR_WARN = "#FFD580"
COLOR_CRIT = "#FF6B6B"
COLOR_DIM = "#888888"

WINDOWS = (
    ("5H", "usage_5h", "reset_5h"),
    ("周", "usage_weekly", "reset_weekly"),
    ("月", "usage_monthly", "reset_monthly"),
)

TABLE_HEAD = ("平台", "5H", "周", "月", "重置5H", "重置周", "重置月")
ERROR_MAX_WIDTH = 40
# 等宽表格必须用 ASCII=汉字/2 的 CJK 等宽字体，否则汉字 fallback 字体导致列漂移
TOOLTIP_FONT = "Noto Sans Mono CJK SC 12"

# CSS class → 官方平台图标（图标规则写在 waybar 定制样式 [Dark] Half-Moon+Alan.css，chezmoi dotfiles 管理）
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


def _disp_width(text):
    """显示宽度：CJK 全角字符按 2 列计。"""
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text)


def _ljust(text, width):
    return text + " " * max(0, width - _disp_width(text))


def _cell(text):
    """纯文本单元格：按显示宽度左对齐。"""
    return (text, lambda w, t=text: _ljust(html.escape(t), w))


def _pct_cell(val):
    """用量单元格：右对齐，≥75% 黄 / ≥90% 红。"""
    if val is None:
        return ("-", lambda w: "-".rjust(w))
    text = f"{val}%"
    if val >= CRIT_PCT:
        color = COLOR_CRIT
    elif val >= WARN_PCT:
        color = COLOR_WARN
    else:
        return (text, lambda w, t=text: t.rjust(w))
    return (text, lambda w, t=text, c=color:
            " " * (w - len(t)) + f"<span foreground='{c}'>{t}</span>")


def _fmt_reset(value):
    """采集脚本统一输出 `MM-DD HH:MM`；今天的重置时间只保留 HH:MM。"""
    value = str(value).strip() if value else ""
    if not value:
        return "-"
    if len(value) >= 11 and value[:5] == time.strftime("%m-%d"):
        return value[6:]
    return value


def _truncate(text, max_width):
    return text if _disp_width(text) <= max_width else text[:20] + "…"


def _head_cell(text, align_right=False):
    def render(w, t=text):
        padded = t.rjust(w) if align_right else _ljust(t, w)
        return f"<span foreground='{COLOR_DIM}'>{html.escape(padded)}</span>"
    return (text, render)


def _tooltip_table(rows):
    """全平台汇总表：表头 + 每平台一行，<tt> 等宽对齐；错误平台写脚注。"""
    head = [_head_cell(TABLE_HEAD[0])]
    head += [_head_cell(h, align_right=True) for h in TABLE_HEAD[1:4]]
    head += [_head_cell(h) for h in TABLE_HEAD[4:]]
    body = []
    errors = []
    for item in rows:
        name = str(item.get("platform") or "Unknown")
        if "error" in item:
            errors.append((name, _truncate(str(item["error"]), ERROR_MAX_WIDTH)))
            row = ([_cell(name)] + [_pct_cell(None) for _ in WINDOWS]
                   + [_cell("-") for _ in WINDOWS])
        else:
            row = [_cell(name)]
            row += [_pct_cell(_pct(item.get(key))) for _, key, _ in WINDOWS]
            row += [_cell(_fmt_reset(item.get(reset_key))) for _, _, reset_key in WINDOWS]
        body.append(row)

    table = [head] + body
    widths = [max(_disp_width(cell[0]) for cell in col) for col in zip(*table)]
    lines = ["  ".join(render(w) for (_, render), w in zip(row, widths)).rstrip()
             for row in table]
    for name, err in errors:
        lines.append(f"<span foreground='{COLOR_WARN}'>{html.escape(name)}: 错误: {html.escape(err)}</span>")
    return f"<tt><span font='{TOOLTIP_FONT}'>" + "\n".join(lines) + "</span></tt>"


def _emit(text, tooltip, classes):
    print(json.dumps({
        "text": text,
        "tooltip": tooltip,
        "class": list(dict.fromkeys(classes)),
    }, ensure_ascii=False))


def main():
    try:
        raw = json.load(sys.stdin)
    except json.JSONDecodeError as exc:
        _emit(f"<span foreground='{COLOR_CRIT}'>AI ?</span>",
              f"ai-balance 数据解析失败: {html.escape(str(exc))}", ["error"])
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
        classes = [platform_cls, "error"]
        color = COLOR_CRIT
    else:
        values = []
        max_pct = None
        for label, key, reset_key in WINDOWS:
            val = _pct(item.get(key))
            values.append(_fmt_pct(val))
            if val is not None and (max_pct is None or val > max_pct):
                max_pct = val
        text = "/".join(values)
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
    _emit(display, _tooltip_table(rows) if rows else "暂无数据", classes)


if __name__ == "__main__":
    main()
