# ai-balance role 设计文档

**日期:** 2026-05-19
**状态:** 已批准

---

## 概述

将 AI Token Plan 查询工具 (`ai-balance`) 封装为 Ansible role，支持在多台 Ubuntu 机器上自动化部署。

## 组件

| 文件 | 用途 |
|------|------|
| `ai-balance` | Bash 入口脚本，依次查询 Kimi / MiniMax / 智谱 |
| `refresh_kimi.py` | Kimi Token 获取 + 请求 + 刷新 + 格式化 |
| `format_minimax.py` | MiniMax API 响应格式化为网页端风格 |

## 目录结构

```
~/.local/bin/
└── ai-balance                    ← 唯一命令入口

~/.local/share/ai-balance/
├── venv/                         ← Python 隔离环境
├── refresh_kimi.py               ← Kimi 相关逻辑
├── format_minimax.py             ← MiniMax 格式化
└── kimi-auth.token               ← 运行时缓存（自动生成）
```

## 支持平台

- **Ubuntu only** — 非 Ubuntu 系统会直接 fail 并提示
- Linux (主要目标); macOS 在 role 范围内暂不处理

## 系统依赖

- `curl`
- `jq`
- `python3`
- `python3-venv`

## Token 来源

| Provider | 获取方式 |
|----------|----------|
| Kimi | 浏览器 Cookie via `browser_cookie3`; fallback: `KIMI_AUTH_TOKEN` 环境变量 |
| MiniMax | `MINIMAX_API_KEY` 或 `~/.config/llm-providers/minimax/.envrc` |
| 智谱 | `ZHIPU_AUTH_TOKEN` 或 `~/.config/llm-providers/zhipu/.envrc` |

## Tasks 流程

1. **OS 检查** — 验证 `ansible_distribution == "Ubuntu"`，否则 fail
2. **安装系统依赖** — `curl`, `jq`, `python3`, `python3-venv`
3. **创建目录** — `~/.local/share/ai-balance/`
4. **复制 Python 脚本** — `refresh_kimi.py`, `format_minimax.py`
5. **创建 venv + 安装依赖** — `python3 -m venv` + `pip install browser_cookie3`
6. **复制入口脚本** — `ai-balance` → `~/.local/bin/` 并设置 `0755`

## Role 结构

```
roles/ai-balance/
├── defaults/main.yml        # install_ai_balance: true
├── files/assets/ai-balance/ # ai-balance, refresh_kimi.py, format_minimax.py
│   ├── ai-balance
│   ├── refresh_kimi.py
│   └── format_minimax.py
└── tasks/main.yml
```

## 变量

| 变量 | 默认值 | 描述 |
|------|--------|------|
| `install_ai_balance` | `true` | 是否安装 ai-balance |

## 注意事项

- `kimi-auth.token` 由运行时自动生成/刷新，role 不预设
- Token 相关的环境文件需用户自行配置，不在 role 范围内