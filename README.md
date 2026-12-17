# PCOps

个人桌面与工具链的 **Ansible 自动化**项目，目标系统 **Ubuntu 24.04 LTS (Noble Numbat)**，在 localhost 上运行。

两条主线：

- **Hyprland 桌面**（fork 自 [JaKooLit/Ubuntu-Hyprland](https://github.com/JaKooLit/Ubuntu-Hyprland)）：Wayland 合成器、主题、dotfiles 的自动化安装
- **应用与工具**：输入法、浏览器、开发工具、语音输入、AI 工具、AI agent 编排（Orca）等

桌面个性化（waybar 自定义模块、桌面启动器代理参数、hostname 差异）由配套的 chezmoi dotfiles 仓库（`sabertwilight/dotfiles`）管理：本仓负责装机，`chezmoi apply` 负责个性化，两步完成。

所有 role 面向幂等编写：重复运行只做必要变更。

---

## 前置条件

- Ubuntu 24.04 LTS（Noble Numbat），x86_64 / arm64
- 有 sudo 权限的普通用户；**不要以 root 或 sudo 运行 playbook**
- Ansible ≥ 2.16

```bash
sudo apt update && sudo apt install -y ansible
```

---

## 快速开始

```bash
git clone git@github.com:sabertwilight/PCOps.git
cd PCOps

# 桌面环境（Wayland 合成器 + 主题 + dotfiles）
ansible-playbook playbooks/hyprland.yml -K

# 应用与工具
ansible-playbook playbooks/app.yml -K
```

`-K` 用于在任务级 `become: true` 的步骤（apt 等）输入 sudo 密码；playbook 本身以当前用户运行。

### 只装部分组件

```bash
ansible-playbook playbooks/app.yml -K --tags dev          # 开发工具
ansible-playbook playbooks/hyprland.yml -K --tags core    # 桌面核心组件
ansible-playbook playbooks/app.yml -K --tags voice        # 语音输入（需 API Key，见下文）
ansible-playbook playbooks/app.yml -K --tags orca         # Orca agent 舰队 IDE + 远程 serve
ansible-playbook playbooks/app.yml --list-tags            # 列出全部 tags
```

### 自定义配置

`inventory/group_vars/all.yml` 存放非敏感开关与版本号，可用 `-e` 覆盖：

```bash
ansible-playbook playbooks/app.yml -K -e "install_orca_serve=false"
```

**密钥只走 `my-config.yml`**（仓库根目录，已被 `.gitignore` 忽略）：

```bash
ansible-playbook playbooks/app.yml -K -e "@my-config.yml" --tags voice
```

不要引入 ansible-vault，也不要把 API Key 写进 `inventory/` 或 role。

### 机器档案与代理

机器差异是**数据**而非分支：`inventory/machine_vars/<hostname>.yml`（hostname 原样或小写均尝试，`default.yml` 回落），两个 playbook 的 `pre_tasks` 自动加载，先于一切 role。

```yaml
proxy_mode: local   # local: 本机代理端点 | transparent: 旁路由透明代理 | none
proxy_http: "http://127.0.0.1:7890"
```

- `proxy` role 最先运行：`local` 模式先做端点 TCP 预检（不通即 fail-fast 并指回档案文件）；`transparent`/`none` 刻意无视 shell 里已导出的 `*_PROXY`
- 所有外网任务统一消费全局 `proxy_env`（勿自建 per-role 代理变量）
- `group_vars/all.yml` 只放安全空回落——不带 `-e` 覆盖也不会把错误端点写进 apt/git
- 新机器接入：复制 `default.yml` 为 `<hostname>.yml` 填一次即可

### 干跑与检查

```bash
ansible-playbook playbooks/app.yml -K --check   # 干跑
ansible-playbook playbooks/app.yml --syntax-check
```

---

## 项目结构

```
playbooks/            # 入口 playbook
  hyprland.yml        #   桌面环境
  app.yml             #   应用与工具
  ime-update.yml      #   输入法词库/配置更新
roles/                # 每个组件一个 role（tasks/ + defaults/，按需 handlers/、vars/）
inventory/
  group_vars/all.yml  #   开关、版本号与安全空回落
  machine_vars/       #   机器档案（<hostname>.yml）：代理形态与端点、主机级开关
docs/                 # 通用设计笔记（role 文档在各 roles/<name>/docs/）
scripts/uninstall.sh  # 引导式卸载
```

`inventory/group_vars/all.yml` 只放**非敏感**内容；包下载类的 role 复用 `cache_dir`（默认 `~/.cache/hyprland-ansible/`）。

---

## 常用开关

| 开关 | 默认 | 说明 |
|---|---|---|
| `install_nvidia` | `false` | NVIDIA 驱动配置（会 blacklist nouveau） |
| `install_sddm` | `true` | SDDM 登录管理器 |
| `install_ags` | `true` | AGS 桌面概览 |
| `install_dotfiles` | `true` | KooL Hyprland dotfiles |
| `install_fcitx5_rime_ice` | `true` | fcitx5 + rime-ice 雾凇拼音 |
| `install_voice_input` | `true` | fcitx5-vinput + 豆包语音 ASR（需 API Key，缺失时 fail-fast 提示开通步骤） |
| `install_volume_control` | `true` | WirePlumber 每应用音量控制 |
| `install_feeluown` | `true` | feeluown 音乐播放器 |
| `install_orca` | `true` | Orca agent 舰队 IDE |
| `install_orca_serve` | `true` | Orca 远程 server 常驻服务（`orca-ide serve`） |
| `install_ssh_intranet_tunnel` | `false` | 任意 SSH 端点 → SOCKS5 内网访问 |
| `configure_proxy` | `false` | 仅 gate apt/git 代理落盘；代理端点与模式在机器档案中定义 |
| `offline_mode` / `use_cache` | `false` / `true` | 离线安装与缓存策略 |

---

## 文档

- [`roles/orca/docs/orca远程连接指南.md`](roles/orca/docs/orca远程连接指南.md) — Orca server/client 远程接入拓扑（SSH 隧道 + pairing）、常驻与内存上限、实测排障表
- [`roles/voice-input/docs/Agent语音输入与输出端解决方案.md`](roles/voice-input/docs/Agent语音输入与输出端解决方案.md) — 语音输入已部署定型（fcitx5-vinput + 豆包语音官方 ASR），含排障
- [`roles/fcitx5-rime-ice/docs/ubuntu输入法架构与rime维护.md`](roles/fcitx5-rime-ice/docs/ubuntu输入法架构与rime维护.md) — 输入法框架/协议/Rime 引擎架构与词库升级
- [`AGENTS.md`](AGENTS.md) — 面向 coding agent 的仓库指南（架构、约定、命令）

---

## 卸载

```bash
./scripts/uninstall.sh
```

> [!WARNING]
> 卸载可能使系统处于不稳定状态；桌面环境的回退建议优先用 timeshift / snapper 快照。

---

## 开发约定

- role 标准布局：`tasks/` + `defaults/`（按需 `handlers/`、`vars/`）；playbook 级 `become: false`，root 任务在任务级 `become: true`
- 用户级 systemd 服务用 `systemd:` 模块的 `scope: user`
- 涉及外网的任务挂 `environment: "{{ proxy_env }}"`（`proxy` role 最先运行；勿自建 `*_proxy_env`）
- waybar 自定义模块内容（定义/布局/样式）归 chezmoi dotfiles 仓库，本仓 role 只部署 runtime 资产（如 ai-balance 的脚本与图标）
- 幂等优先：`creates:` / 预检 guard / `replace` 精确匹配
- 提交信息遵循 [Conventional Commits](https://www.conventionalcommits.org/)（`feat:` / `fix:` / `docs:` / `chore:`）

---

## 致谢

桌面部分 fork 自 [JaKooLit/Ubuntu-Hyprland](https://github.com/JaKooLit/Ubuntu-Hyprland)，dotfiles 来自 [JaKooLit/Hyprland-Dots](https://github.com/JaKooLit/Hyprland-Dots)。
