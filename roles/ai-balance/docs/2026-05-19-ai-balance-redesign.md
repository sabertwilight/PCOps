# ai-balance 重构设计

**日期:** 2026-05-19
**状态:** 已批准

---

## 目标

重构 `ai-balance` 工具，实现平台逻辑解耦 + 表格式 UI 渲染，提升可维护性和可读性。

---

## 架构

### 目录结构

```
ai-balance/
├── ui.py                    # 渲染层：表格绘制、进度条、颜色
├── platforms/
│   ├── __init__.py
│   ├── kimi.py              # Kimi 数据获取 + 统一输出
│   ├── minimax.py           # MiniMax 数据获取 + 统一输出
│   └── zhipu.py             # 智谱数据获取 + 统一输出
└── ai-balance               # 主入口：调用各平台脚本，汇总渲染表格
```

### 统一输出格式

每平台脚本输出 **一行 JSON** 到 stdout，格式：

```json
{"platform": "Kimi", "usage_5h": 50, "usage_weekly": null, "reset_5h": "05-25 20:00", "reset_weekly": null}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| `platform` | string | 平台名称 |
| `usage_5h` | int\|null | 5H 用量百分比 (0-100) |
| `usage_weekly` | int\|null | 周用量百分比 (0-100) |
| `reset_5h` | string\|null | 5H 重置时间 (`MM-DD HH:MM`) |
| `reset_weekly` | string\|null | 周重置时间 (`MM-DD HH:MM`) |

**错误输出格式：**
```json
{"platform": "Kimi", "error": "无法获取 Token"}
```

### 表格列定义

| 列 | 来源 |
|----|------|
| 平台 | `platform` |
| 5H用量% | `usage_5h` → 进度条 |
| 周用量% | `usage_weekly` → 进度条 |
| 5H重置 | `reset_5h` |
| 周重置 | `reset_weekly` |

---

## UI 渲染

### 表格样式

```
┌─────────────────────────────────────────────────────────┐
│                   AI Token Plan                        │
├──────────┬─────────┬─────────┬───────────┬─────────────┤
│ 平台     │ 5H用量  │ 周用量  │ 5H重置    │ 周重置      │
├──────────┼─────────┼─────────┼───────────┼─────────────┤
│ Kimi     │ ██░░ 50%│ -       │ 05-25 20:00│ -          │
│ MiniMax  │ █░░ 10% │ ██░ 15% │ 05-20 00:00│ 05-25 00:00│
│ 智谱     │ ░░░  2% │ ███░ 35%│ -          │ 05-25 00:00│
└──────────┴─────────┴─────────┴───────────┴─────────────┘
```

### 渲染规则

- **表头 + 分隔行:** Unicode box-drawing (`┌─┬─┐│├─┼─┤└─┴─┘`)
- **进度条:** `█░` 字符，5H 用 5 个字符，周用 5 个字符，百分比显示在进度条后
- **平台名称:** 颜色高亮（Kimi 蓝，MiniMax 紫，智谱绿）
- **缺失数据:** 显示 `-`
- **错误行:** 红色显示 `[平台] 错误信息`

### 颜色方案

| 平台 | 颜色 |
|------|------|
| Kimi | 蓝色 (cyan) |
| MiniMax | 紫色 (magenta) |
| 智谱 | 绿色 (green) |
| 错误 | 红色 (red) |

---

## 主入口流程

```
1. 打印表头
2. 并发或顺序调用 platforms/*.py
3. 每行输出 → JSON decode
4. 渲染行数据（进度条 + 文字）
5. 打印表格
```

---

## 平台脚本实现

### Kimi (`platforms/kimi.py`)

- Token 获取逻辑保持不变（browser_cookie3 / 环境变量 / 缓存）
- API: `POST https://www.kimi.com/apiv2/kimi.gateway.billing.v1.BillingService/GetUsages`
- 输出: `usage_5h`, `usage_weekly=null`, `reset_5h`, `reset_weekly=null`
- 注意: Kimi 没有周用量概念，`usage_weekly` 设为 `null`

### MiniMax (`platforms/minimax.py`)

- Token 从 `MINIMAX_API_KEY` 或 `~/.config/llm-providers/minimax/.envrc` 获取
- API: `GET https://www.minimaxi.com/v1/token_plan/remains`
- 只取 `MiniMax-M*` (文本生成) 的 `current_interval` 和 `current_weekly`
- 输出: `usage_5h`, `usage_weekly`, `reset_5h`, `reset_weekly`

### 智谱 (`platforms/zhipu.py`)

- Token 从 `ZHIPU_AUTH_TOKEN` 或 `~/.config/llm-providers/zhipu/.envrc` 获取
- API: `GET {base_url}/api/monitor/usage/quota/limit`
- `usage_5h` = `TOKENS_LIMIT[0].percentage`
- `usage_weekly` = `TOKENS_LIMIT[1].percentage`
- 输出: `usage_5h`, `usage_weekly`, `reset_5h=null`, `reset_weekly=null`

---

## 错误处理

- 平台脚本内部错误 → 输出 `{"platform": "X", "error": "..."}`
- 主入口检测 `error` 字段 → 红色显示错误行，不终止
- Token 缺失 → `"error": "请设置 X_TOKEN 或检查配置文件"`
- 网络错误 → `"error": "网络请求失败"`

---

## 文件清单

| 文件 | 操作 |
|------|------|
| `platforms/__init__.py` | 新建 |
| `platforms/kimi.py` | 新建 |
| `platforms/minimax.py` | 新建 |
| `platforms/zhipu.py` | 新建 |
| `ui.py` | 新建 |
| `ai-balance` (入口) | 重写 |
| `refresh_kimi.py` | 删除 (逻辑合并到 kimi.py) |
| `format_minimax.py` | 删除 (逻辑合并到 minimax.py) |