# ai-balance Role Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 创建 `ai-balance` Ansible role，在 Ubuntu 上自动化部署 AI Token Plan 查询工具。

**Architecture:** 将用户现有的 `~/.local/bin/ai-balance` 入口脚本 + Python 辅助脚本 + venv 环境封装为标准 Ansible role。Role 复制脚本文件、创建 Python 虚拟环境、安装依赖，入口脚本由用户按需手动运行。

**Tech Stack:** Ansible, Python 3 venv, browser_cookie3

---

## Role 结构

```
roles/ai-balance/
├── defaults/main.yml            # install_ai_balance: true
├── files/assets/ai-balance/
│   ├── ai-balance              # Bash 入口脚本
│   ├── refresh_kimi.py         # Kimi token 获取 + API
│   └── format_minimax.py       # MiniMax 响应格式化
└── tasks/main.yml              # 安装任务
```

---

## Task 1: 创建 Role 目录结构

**Files:**
- Create: `roles/ai-balance/defaults/main.yml`
- Create: `roles/ai-balance/tasks/main.yml`
- Create: `roles/ai-balance/files/assets/ai-balance/ai-balance`
- Create: `roles/ai-balance/files/assets/ai-balance/refresh_kimi.py`
- Create: `roles/ai-balance/files/assets/ai-balance/format_minimax.py`

- [ ] **Step 1: 创建目录**

```bash
mkdir -p roles/ai-balance/defaults
mkdir -p roles/ai-balance/tasks
mkdir -p roles/ai-balance/files/assets/ai-balance
```

- [ ] **Step 2: 创建 defaults/main.yml**

```yaml
---
# ai-balance role defaults

install_ai_balance: true
```

- [ ] **Step 3: 复制源文件到 files/assets/ai-balance/**

从当前系统复制三个文件:
- `~/.local/bin/ai-balance` → `roles/ai-balance/files/assets/ai-balance/ai-balance`
- `~/.local/share/ai-balance/refresh_kimi.py` → `roles/ai-balance/files/assets/ai-balance/refresh_kimi.py`
- `~/.local/share/ai-balance/format_minimax.py` → `roles/ai-balance/files/assets/ai-balance/format_minimax.py`

---

## Task 2: 编写 tasks/main.yml

**Files:**
- Modify: `roles/ai-balance/tasks/main.yml`

- [ ] **Step 1: 编写 OS 检查任务**

```yaml
---
# ai-balance tasks
# 部署 AI Token Plan 查询工具

- name: Fail if not Ubuntu
  fail:
    msg: "ai-balance role 仅支持 Ubuntu，当前系统: {{ ansible_distribution }}"
  when: ansible_distribution != "Ubuntu"
```

- [ ] **Step 2: 编写依赖安装任务**

```yaml
- name: Install system dependencies
  apt:
    name:
      - curl
      - jq
      - python3
      - python3-venv
    state: present
  become: true
```

- [ ] **Step 3: 编写目录创建任务**

```yaml
- name: Create ai-balance share directory
  file:
    path: "{{ ansible_user_dir }}/.local/share/ai-balance"
    state: directory
    mode: '0755'
    owner: "{{ ansible_user_id }}"
```

- [ ] **Step 4: 复制 Python 脚本**

```yaml
- name: Copy Python scripts
  copy:
    src: "assets/ai-balance/{{ item }}"
    dest: "{{ ansible_user_dir }}/.local/share/ai-balance/{{ item }}"
    mode: '0644'
    owner: "{{ ansible_user_id }}"
  loop:
    - refresh_kimi.py
    - format_minimax.py
```

- [ ] **Step 5: 编写 venv 创建和依赖安装任务**

```yaml
- name: Create Python venv
  python_version:
    version: "3.12"
  virtualenv: "{{ ansible_user_dir }}/.local/share/ai-balance/venv"
  virtualenv_command: python3 -m venv

- name: Install browser_cookie3
  pip:
    name: browser_cookie3
    virtualenv: "{{ ansible_user_dir }}/.local/share/ai-balance/venv"
  become: true
  become_user: "{{ ansible_user_id }}"
```

- [ ] **Step 6: 复制入口脚本并设置权限**

```yaml
- name: Copy ai-balance entry script
  copy:
    src: assets/ai-balance/ai-balance
    dest: "{{ ansible_user_dir }}/.local/bin/ai-balance"
    mode: '0755'
    owner: "{{ ansible_user_id }}"
```

- [ ] **Step 7: 验证安装结果**

```yaml
- name: Verify ai-balance is executable
  stat:
    path: "{{ ansible_user_dir }}/.local/bin/ai-balance"
  register: ai_balance_file

- name: Display installation info
  debug:
    msg: "ai-balance 已安装到 {{ ansible_user_dir }}/.local/bin/ai-balance"
  when: ai_balance_file.stat.exists
```

---

## Task 3: 验证 Role 语法

**Files:**
- Modify: (无)

- [ ] **Step 1: 检查 Ansible playbook 语法**

```bash
cd /home/xiao/Workspace/PCOps
ansible-playbook playbook.yml --syntax-check
```

预期: 无语法错误

- [ ] **Step 2: 验证 role 文件结构**

```bash
ls -la roles/ai-balance/
ls -la roles/ai-balance/tasks/
ls -la roles/ai-balance/defaults/
ls -la roles/ai-balance/files/assets/ai-balance/
```

预期: 目录和文件存在

---

## Self-Review

1. **Spec coverage:** OS 检查 ✓, 系统依赖 ✓, 目录创建 ✓, Python 脚本复制 ✓, venv + browser_cookie3 ✓, 入口脚本复制 ✓
2. **Placeholder scan:** 无 TBD/TODO，所有步骤均为具体内容
3. **Type consistency:** 所有路径、变量名、命令均与设计一致