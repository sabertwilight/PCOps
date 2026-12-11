# ai-balance 重构实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 重构 ai-balance，实现平台脚本解耦 + 表格式 UI 渲染。

**Architecture:** 平台脚本独立输出 JSON，主入口汇总后调用 ui.py 渲染表格。每平台一个脚本，ui.py 负责所有渲染逻辑。

**Tech Stack:** Python 3, bash, ANSI colors, Unicode box-drawing

---

## 文件结构

```
~/.local/share/ai-balance/
├── ai-balance              # 主入口 (bash)
├── ui.py                   # 渲染层 (Python)
└── platforms/
    ├── __init__.py
    ├── kimi.py             # Kimi 平台 (Python)
    ├── minimax.py          # MiniMax 平台 (Python)
    └── zhipu.py            # 智谱平台 (Python)
```

---

## Task 1: 创建 platforms 目录结构

**Files:**
- Create: `roles/ai-balance/files/assets/ai-balance/platforms/__init__.py`

- [ ] **Step 1: 创建目录**

```bash
mkdir -p roles/ai-balance/files/assets/ai-balance/platforms
```

- [ ] **Step 2: 创建 `platforms/__init__.py`**

```python
"""AI Balance platforms."""
```

---

## Task 2: 实现 ui.py 渲染层

**Files:**
- Create: `roles/ai-balance/files/assets/ai-balance/ui.py`

- [ ] **Step 1: 实现 `ui.py`**

```python
#!/usr/bin/env python3
"""AI Balance UI - 表格渲染层"""
import json
import sys

# ANSI 颜色
C_RESET = "\033[0m"
C_RED = "\033[91m"
C_GREEN = "\033[92m"
C_YELLOW = "\033[93m"
C_BLUE = "\033[96m"
C_MAGENTA = "\033[95m"

PLATFORM_COLORS = {
    "Kimi": C_BLUE,
    "MiniMax": C_MAGENTA,
    "智谱": C_GREEN,
}

BAR_FULL = "█"
BAR_EMPTY = "░"
BAR_LEN = 5


def progress_bar(pct, width=5):
    """画进度条，返回 (bar_str, pct_str)"""
    if pct is None:
        return BAR_EMPTY * width, "-"
    pct = max(0, min(100, pct))
    filled = round(pct / 100 * width)
    bar = BAR_FULL * filled + BAR_EMPTY * (width - filled)
    return bar, f"{pct}%"


def render_row(platform, usage_5h, usage_weekly, reset_5h, reset_weekly):
    """渲染一行数据。"""
    color = PLATFORM_COLORS.get(platform, C_RESET)
    bar_5h, pct_5h = progress_bar(usage_5h)
    bar_w, pct_w = progress_bar(usage_weekly)

    # 格式化重置时间
    r5h = reset_5h if reset_5h else "-"
    rw = reset_weekly if reset_weekly else "-"

    # 对齐列
    name = f"{color}{platform:<6}{C_RESET}"
    u5h = f"{bar_5h} {pct_5h}"
    uw = f"{bar_w} {pct_w}" if usage_weekly is not None else "-"

    return f"│ {name} │ {u5h:<9} │ {uw:<9} │ {r5h:<11} │ {rw:<11} │"


def render_error(platform, msg):
    """渲染错误行。"""
    return f"│ {C_RED}[{platform}] {msg}{C_RESET:<1}│{' ' * 44}│"


def render_table(rows):
    """渲染完整表格。"""
    header = (
        "┌──────────┬──────────┬──────────┬─────────────┬─────────────┐\n"
        "│ 平台     │ 5H用量   │ 周用量   │ 5H重置      │ 周重置      │\n"
        "├──────────┼──────────┼──────────┼─────────────┼─────────────┤"
    )
    sep = "└──────────┴──────────┴──────────┴─────────────┴─────────────┘"

    lines = [f"{C_YELLOW}┌─────────────────────────────────────────────────────────┐{C_RESET}",
             f"{C_YELLOW}│{C_RESET}              {C_YELLOW}AI Token Plan{C_RESET}                          {C_YELLOW}│{C_RESET}",
             f"{C_YELLOW}│{C_RESET}                                                         {C_YELLOW}│{C_RESET}",
             header]
    lines.extend(rows)
    lines.append(sep)
    return "\n".join(lines)


def main():
    """从 stdin 读取 JSON 数组，渲染表格。"""
    try:
        data = json.load(sys.stdin)
    except json.JSONDecodeError:
        print(f"{C_RED}输入不是有效 JSON{C_RESET}", file=sys.stderr)
        sys.exit(1)

    if not isinstance(data, list):
        data = [data]

    rows = []
    for item in data:
        if "error" in item:
            rows.append(render_error(item["platform"], item["error"]))
        else:
            rows.append(render_row(
                item["platform"],
                item.get("usage_5h"),
                item.get("usage_weekly"),
                item.get("reset_5h"),
                item.get("reset_weekly"),
            ))

    print(render_table(rows))


if __name__ == "__main__":
    main()
```

---

## Task 3: 实现 platforms/kimi.py

**Files:**
- Create: `roles/ai-balance/files/assets/ai-balance/platforms/kimi.py`

- [ ] **Step 1: 实现 `platforms/kimi.py`**

```python
#!/usr/bin/env python3
"""Kimi 平台数据获取"""
import os, sys, json, urllib.request, urllib.error
from datetime import datetime, timezone, timedelta

TOKEN_DIR = os.path.expanduser("~/.local/share/ai-balance")
CACHE = os.path.join(TOKEN_DIR, "kimi-auth.token")


def _get_token():
    token = os.environ.get("KIMI_AUTH_TOKEN", "").strip()
    if token:
        return token
    if os.path.exists(CACHE):
        with open(CACHE) as f:
            token = f.read().strip()
        if token:
            return token
    try:
        import browser_cookie3
        for loader in (browser_cookie3.chrome, browser_cookie3.chromium, browser_cookie3.firefox):
            try:
                for c in loader(domain_name="kimi.com"):
                    if c.name == "kimi-auth":
                        os.makedirs(TOKEN_DIR, exist_ok=True)
                        with open(CACHE, "w") as f:
                            f.write(c.value)
                        return c.value
            except Exception:
                continue
    except ImportError:
        pass
    return None


def _fetch(token):
    url = "https://www.kimi.com/apiv2/kimi.gateway.billing.v1.BillingService/GetUsages"
    payload = b'{"scope":["FEATURE_CODING"]}'
    req = urllib.request.Request(url, data=payload, method='POST')
    req.add_header('Authorization', f'Bearer {token}')
    req.add_header('Content-Type', 'application/json')
    req.add_header('Accept', 'application/json, text/plain, */*')
    req.add_header('Referer', 'https://www.kimi.com/code/console?from=kfc_overview_topbar')
    req.add_header('Origin', 'https://www.kimi.com')
    req.add_header('User-Agent', 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36')
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        return {"_error": True, "_status": e.code, "_body": e.read().decode('utf-8')}
    except Exception as e:
        return {"_error": True, "_msg": str(e)}


def _fmt_reset(iso_str):
    if not iso_str or iso_str == '?':
        return None
    s = iso_str.rstrip('Z')
    if '.' in s:
        s = s.split('.')[0]
    dt_utc = datetime.strptime(s, '%Y-%m-%dT%H:%M:%S').replace(tzinfo=timezone.utc)
    dt_cn = dt_utc + timedelta(hours=8)
    return dt_cn.strftime('%m-%d %H:%M')


def main():
    token = _get_token()
    if not token:
        print(json.dumps({"platform": "Kimi", "error": "无法获取 Token，请登录 Kimi 或设置 KIMI_AUTH_TOKEN"}))
        return

    data = _fetch(token)
    if data.get("_error"):
        msg = data.get('_body', data.get('_msg', '未知错误'))
        print(json.dumps({"platform": "Kimi", "error": msg}))
        return

    usages = data.get("usages", [])
    coding = [u for u in usages if u.get("scope") == "FEATURE_CODING"]
    if not coding:
        print(json.dumps({"platform": "Kimi", "error": "无 FEATURE_CODING 额度"}))
        return

    u = coding[0]
    d = u["detail"]
    l = u.get("limits", [{}])[0].get("detail", {})

    used = d.get('used', 0)
    limit = d.get('limit', 0)
    usage_5h = round(used / limit * 100) if limit else None

    print(json.dumps({
        "platform": "Kimi",
        "usage_5h": usage_5h,
        "usage_weekly": None,
        "reset_5h": _fmt_reset(l.get("resetTime")),
        "reset_weekly": None,
    }))


if __name__ == "__main__":
    main()
```

---

## Task 4: 实现 platforms/minimax.py

**Files:**
- Create: `roles/ai-balance/files/assets/ai-balance/platforms/minimax.py`

- [ ] **Step 1: 实现 `platforms/minimax.py`**

```python
#!/usr/bin/env python3
"""MiniMax 平台数据获取"""
import os, sys, json, subprocess

TOKEN_DIR = os.path.expanduser("~/.local/share/ai-balance")


def _get_token():
    token = os.environ.get("MINIMAX_API_KEY", "").strip()
    if token:
        return token
    envrc = os.path.expanduser("~/.config/llm-providers/minimax/.envrc")
    if os.path.exists(envrc):
        with open(envrc) as f:
            for line in f:
                if line.startswith("export ANTHROPIC_AUTH_TOKEN="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
    return None


def main():
    token = _get_token()
    if not token:
        print(json.dumps({"platform": "MiniMax", "error": "请设置 MINIMAX_API_KEY"}))
        return

    try:
        result = subprocess.run(
            ["curl", "-s", "https://www.minimaxi.com/v1/token_plan/remains",
             "-H", f"Authorization: Bearer {token}",
             "-H", "Content-Type: application/json"],
            capture_output=True, text=True, timeout=10
        )
        data = json.loads(result.stdout)
    except Exception as e:
        print(json.dumps({"platform": "MiniMax", "error": f"网络请求失败: {e}"}))
        return

    if data.get("base_resp", {}).get("status_code") != 0:
        msg = data.get("base_resp", {}).get("status_msg", "未知错误")
        print(json.dumps({"platform": "MiniMax", "error": msg}))
        return

    for item in data.get("model_remains", []):
        if item.get("model_name") == "MiniMax-M*":
            used_i = item["current_interval_usage_count"]
            total_i = item["current_interval_total_count"]
            used_w = item["current_weekly_usage_count"]
            total_w = item["current_weekly_total_count"]
            usage_5h = round(used_i / total_i * 100) if total_i else None
            usage_weekly = round(used_w / total_w * 100) if total_w else None
            print(json.dumps({
                "platform": "MiniMax",
                "usage_5h": usage_5h,
                "usage_weekly": usage_weekly,
                "reset_5h": _fmt_remains(item.get("remains_time")),
                "reset_weekly": _fmt_remains(item.get("weekly_remains_time")),
            }))
            return

    print(json.dumps({"platform": "MiniMax", "error": "无可用额度配额"}))


def _fmt_remains(ms):
    """毫秒转 MM-DD HH:MM"""
    if ms is None or ms <= 0:
        return None
    import datetime
    tz = datetime.timezone(datetime.timedelta(hours=8))
    dt = datetime.datetime.fromtimestamp(ms/1000, tz=datetime.timezone.utc).astimezone(tz)
    return dt.strftime("%m-%d %H:%M")


if __name__ == "__main__":
    main()
```

---

## Task 5: 实现 platforms/zhipu.py

**Files:**
- Create: `roles/ai-balance/files/assets/ai-balance/platforms/zhipu.py`

- [ ] **Step 1: 实现 `platforms/zhipu.py`**

```python
#!/usr/bin/env python3
"""智谱 GLM 平台数据获取"""
import os, sys, json, subprocess

TOKEN_DIR = os.path.expanduser("~/.local/share/ai-balance")


def _get_token():
    token = os.environ.get("ZHIPU_AUTH_TOKEN", "").strip()
    if token:
        return token
    envrc = os.path.expanduser("~/.config/llm-providers/zhipu/.envrc")
    if os.path.exists(envrc):
        with open(envrc) as f:
            for line in f:
                if line.startswith("export ANTHROPIC_AUTH_TOKEN="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
    return None


def _get_base_url():
    url = os.environ.get("ZHIPU_BASE_URL", "").strip()
    if url:
        return url
    cfg_file = os.path.expanduser("~/.claude/settings.json")
    if os.path.exists(cfg_file):
        try:
            import json as j
            with open(cfg_file) as f:
                cfg = j.load(f)
            base = cfg.get("env", {}).get("ANTHROPIC_BASE_URL", "")
            if "z.ai" in base:
                return "https://api.z.ai"
        except Exception:
            pass
    return "https://open.bigmodel.cn"


def main():
    token = _get_token()
    if not token:
        print(json.dumps({"platform": "智谱", "error": "请设置 ZHIPU_AUTH_TOKEN 或检查配置文件"}))
        return

    base_url = _get_base_url()
    try:
        result = subprocess.run(
            ["curl", "-s", f"{base_url}/api/monitor/usage/quota/limit",
             "-H", f"Authorization: {token}",
             "-H", "Content-Type: application/json"],
            capture_output=True, text=True, timeout=10
        )
        data = json.loads(result.stdout)
    except Exception as e:
        print(json.dumps({"platform": "智谱", "error": f"网络请求失败: {e}"}))
        return

    if data.get("success") != True:
        msg = data.get("msg", data.get("error", {}).get("message", "Token 无效"))
        print(json.dumps({"platform": "智谱", "error": msg}))
        return

    limits = data.get("data", {}).get("limits", [])
    tokens_limits = [l for l in limits if l.get("type") == "TOKENS_LIMIT"]

    usage_5h = round(tokens_limits[0]["percentage"]) if len(tokens_limits) > 0 else None
    usage_weekly = round(tokens_limits[1]["percentage"]) if len(tokens_limits) > 1 else None

    print(json.dumps({
        "platform": "智谱",
        "usage_5h": usage_5h,
        "usage_weekly": usage_weekly,
        "reset_5h": None,
        "reset_weekly": None,
    }))


if __name__ == "__main__":
    main()
```

---

## Task 6: 重写主入口 ai-balance

**Files:**
- Create: `roles/ai-balance/files/assets/ai-balance/ai-balance`

- [ ] **Step 1: 重写 `ai-balance` 入口脚本**

```bash
#!/usr/bin/env bash
set -euo pipefail

SHARE="$HOME/.local/share/ai-balance"
VENV_PYTHON="$SHARE/venv/bin/python"
PLATFORMS_DIR="$SHARE/platforms"

if [[ ! -x "$VENV_PYTHON" ]]; then
    echo -e "\033[91m错误: Python venv 未初始化\033[0m" >&2
    echo -e "\033[91m请执行: python3 -m venv $SHARE/venv \&\& $SHARE/venv/bin/pip install browser_cookie3\033[0m" >&2
    exit 1
fi

# 收集所有平台输出
results=()

for script in "$PLATFORMS_DIR"/*.py; do
    [[ -x "$script" ]] || continue
    [[ "$(basename "$script")" == "__init__.py" ]] && continue
    output=$("$VENV_PYTHON" "$script" 2>/dev/null || echo '{"platform":"Unknown","error":"脚本执行失败"}')
    results+=("$output")
done

# 渲染表格
echo "${results[@]}" | jq -s '.' | "$VENV_PYTHON" "$SHARE/ui.py"
```

---

## Task 7: 更新 Ansible Role 文件

**Files:**
- Modify: `roles/ai-balance/files/assets/ai-balance/` (删除旧文件，新增新文件)
- Modify: `roles/ai-balance/tasks/main.yml`

- [ ] **Step 1: 删除旧文件**

```bash
rm -f roles/ai-balance/files/assets/ai-balance/refresh_kimi.py
rm -f roles/ai-balance/files/assets/ai-balance/format_minimax.py
```

- [ ] **Step 2: 确认新文件已存在**

```bash
ls -la roles/ai-balance/files/assets/ai-balance/
ls -la roles/ai-balance/files/assets/ai-balance/platforms/
```

预期:
```
ai-balance  platforms/  ui.py
platforms/: __init__.py  kimi.py  minimax.py  zhipu.py
```

---

## Task 8: 验证

**Files:** (无修改)

- [ ] **Step 1: 本地测试 (当前系统)**

在当前系统直接运行测试:
```bash
# 本地测试 ui.py
echo '[{"platform":"Kimi","usage_5h":50,"usage_weekly":null,"reset_5h":"05-25 20:00","reset_weekly":null}]' | python3 ~/.local/share/ai-balance/ui.py

# 本地测试 kimi.py
python3 ~/.local/share/ai-balance/platforms/kimi.py

# 本地测试完整流程
ai-balance
```

预期: 打印彩色表格

- [ ] **Step 2: Ansible 语法检查**

```bash
cd /home/xiao/Workspace/PCOps
ansible-playbook playbook.yml --syntax-check
```

预期: 无语法错误

---

## Self-Review

1. **Spec coverage:** 平台脚本解耦 ✓, 统一 JSON 格式 ✓, 表格 UI ✓, 进度条 ✓, 颜色高亮 ✓, 错误处理 ✓
2. **Placeholder scan:** 无 TBD/TODO, 所有步骤均为具体内容
3. **Type consistency:** 字段名 (usage_5h, usage_weekly, reset_5h, reset_weekly) 在所有文件中一致