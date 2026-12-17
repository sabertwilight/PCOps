#!/usr/bin/env python3
"""Idempotently wire ai-balance into Waybar.

- Adds/updates the "custom/ai-balance" module definition in UserModules.
- Adds "custom/ai-balance" to modules-right in the active Waybar config.
- Adds/updates the module CSS in the active style file.
"""
import os
import re
import sys
from pathlib import Path

MODULE_NAME = "custom/ai-balance"
BEGIN_MARK = "// >>> ai-balance (managed by ansible) >>>"
END_MARK = "// <<< ai-balance <<<"

CSS_BEGIN_MARK = "/* >>> ai-balance (managed by ansible) >>> */"
CSS_END_MARK = "/* <<< ai-balance <<< */"

MODULE_BLOCK = f'''{BEGIN_MARK}
"{MODULE_NAME}": {{
    "format": "{{text}}",
    "return-type": "json",
    "exec": "$HOME/.local/bin/ai-balance --waybar",
    "interval": 10,
    "signal": 8,
    "exec-on-event": false,
    "on-click": "rm -f ${{XDG_CACHE_HOME:-$HOME/.cache}}/ai-balance/waybar-data.json && kill -s RTMIN+8 $(pgrep -x waybar)",
    "on-click-right": "kitty --title 'AI Balance' --hold $HOME/.local/bin/ai-balance",
    "tooltip": true,
    "escape": false
}},
{END_MARK}'''

def css_block():
    icons = Path(os.path.expanduser("~/.local/share/ai-balance/icons"))
    mappings = (
        ("kimi", "kimi.png"),
        ("minimax", "minimax.png"),
        ("minimax-mcp", "minimax-mcp.png"),
        ("opencode", "opencode.png"),
        ("zhipu", "zhipu.png"),
        ("zhipu-mcp", "zhipu-mcp.png"),
    )
    icon_rules = "\n".join(
        f'#custom-ai-balance.{cls} {{ background-image: url("{(icons / fname).as_uri()}"); }}'
        for cls, fname in mappings
    )
    return f'''{CSS_BEGIN_MARK}
#custom-ai-balance {{
    color: #E6B673;
    background-color: #0F1419;
    background-repeat: no-repeat;
    background-position: 10px center;
    background-size: 20px 20px;
    border-radius: 50px 50px;
    margin: 5px;
    padding: 2px 15px 2px 38px;
}}
{icon_rules}
#custom-ai-balance.unknown {{
    background-image: none;
    padding-left: 15px;
}}
{CSS_END_MARK}'''


def update_user_modules(path):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            text = f.read()
    else:
        text = "{\n\n}\n"
    original = text

    text = re.sub(
        r"\n?// >>> ai-balance \(managed by ansible\) >>>.*?// <<< ai-balance <<<\n?",
        "\n",
        text,
        flags=re.S,
    )

    brace = text.find("{")
    if brace == -1:
        raise SystemExit(f"error: no top-level object in {path}")
    rest = text[brace + 1:].lstrip("\n")
    text = text[:brace + 1] + "\n" + MODULE_BLOCK + "\n" + rest
    if not text.endswith("\n"):
        text += "\n"

    if text != original:
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"changed: {path}")
    else:
        print(f"ok: {path}")


def update_config(path):
    real = os.path.realpath(path)
    with open(real, encoding="utf-8") as f:
        text = f.read()

    if f'"{MODULE_NAME}"' in text:
        print(f"ok: {real}")
        return

    match = re.search(r'"modules-right"\s*:\s*\[', text)
    if not match:
        raise SystemExit(f"error: modules-right not found in {real}")
    pos = match.end()
    text = text[:pos] + f'\n\t"{MODULE_NAME}",' + text[pos:]

    with open(real, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"changed: {real}")


def update_style(path):
    if not os.path.exists(path):
        print(f"skip: {path} not found")
        return
    real = os.path.realpath(path)
    with open(real, encoding="utf-8") as f:
        text = f.read()
    original = text

    text = re.sub(
        r"\n?/\* >>> ai-balance \(managed by ansible\) >>> \*/.*?/\* <<< ai-balance <<< \*/\n?",
        "\n",
        text,
        flags=re.S,
    ).rstrip("\n")
    text = text + "\n\n" + css_block() + "\n"

    if text != original:
        with open(real, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"changed: {real}")
    else:
        print(f"ok: {real}")


def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: waybar_setup.py <waybar-config-dir>")
    waybar_dir = os.path.expanduser(sys.argv[1])
    config = os.path.join(waybar_dir, "config")
    if not os.path.exists(config):
        raise SystemExit(f"error: {config} not found")
    update_user_modules(os.path.join(waybar_dir, "UserModules"))
    update_config(config)
    update_style(os.path.join(waybar_dir, "style.css"))


if __name__ == "__main__":
    main()
