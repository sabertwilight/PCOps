# AGENTS.md

This file provides guidance to coding agents (Claude Code, Kimi Code, etc.) working in this repository.

## Project Overview

PCOps — 个人桌面与工具链的 Ansible 自动化项目，目标系统 **Ubuntu 24.04 LTS (Noble Numbat)**，在 localhost 上运行。两条主线：

- **Hyprland 桌面**（fork 自 [JaKooLit/Ubuntu-Hyprland](https://github.com/JaKooLit/Ubuntu-Hyprland)）：Wayland 合成器及主题、dotfiles 的自动化安装
- **应用与工具**：输入法、浏览器、开发工具、语音输入、AI 工具、AI agent 编排（Orca）等桌面应用

## Key Commands

### 运行 Playbook（不要以 root 运行，一律用 `-K` 提权）

```bash
ansible-playbook playbooks/hyprland.yml -K                       # Hyprland 桌面完整安装
ansible-playbook playbooks/hyprland.yml -K --tags "core"         # 只装核心组件
ansible-playbook playbooks/hyprland.yml -K --tags "nvidia"       # 只装 NVIDIA 配置
ansible-playbook playbooks/app.yml -K                            # 安装全部应用
ansible-playbook playbooks/app.yml -K --tags "dev"               # 只装开发工具
ansible-playbook playbooks/app.yml -K -e "@my-config.yml" --tags voice
                                                                 # 语音输入（需 my-config.yml 提供 API Key）
```

### 自定义配置与密钥约定

- 通用覆盖：`-e "@my-config.yml"`（放仓库根目录）
- **密钥只走 `my-config.yml`**：它与 `*-config.yml` 已被 `.gitignore` 忽略；不要把 API Key 写进 `inventory/` 或 role，也不要引入 ansible-vault
- `inventory/group_vars/all.yml` 只放非敏感开关与版本号与安全空回落
- 机器档案：`inventory/machine_vars/<hostname>.yml`（hostname 原样与小写都尝试，`default.yml` 回落）——机器差异的唯一事实源：`proxy_mode`（`local` 本机代理端点 / `transparent` 旁路由透明代理 / `none`）、代理端点、apt 代理、主机级开关；playbook `pre_tasks` 按 `ansible_hostname` 自动加载，先于一切 role

### 其他命令

```bash
./scripts/uninstall.sh                              # 引导式卸载
ansible-playbook playbooks/app.yml --syntax-check   # 语法检查
ansible-playbook playbooks/app.yml --list-tags      # 列出可用 tags
ansible-playbook playbooks/app.yml -K --check       # 干跑
```

全新机器的 bootstrap 顺序、chezmoi 分工矩阵见 README「全新机器 Bootstrap」与「与 chezmoi dotfiles 的分工」两节。

### Molecule Testing

```bash
cd roles/<role_name> && molecule test
```

部分 role 带 Molecule 测试（如 `fcitx5-rime-ice`），镜像用 `geerlingguy/docker-ubuntu2404-ansible:latest`，`network_mode: host`；网络访问通过 role defaults 里的 `proxy_env` 变量配代理。

## Architecture

### Playbooks（入口在 `playbooks/`，根目录没有 playbook.yml）

- `playbooks/hyprland.yml` — 桌面环境：`proxy` → `00-prerequisites` → `01-hyprland-ppa` → `02-core-packages` → `03-fonts` → `04-build-tools` → 可选组件（`sddm`/`nvidia`/`gtk-themes`/`bluetooth`/`thunar`/`zsh`/`ags`/`dotfiles`/`fcitx5-rime-ice`/`volume-control`）→ `final-check`；pre_tasks 做 Ubuntu 24.04 / NVIDIA / 登录管理器检测
- `playbooks/app.yml` — 桌面应用：`fcitx5-rime-ice`、`google-chrome`、`microsoft-edge`、`vscode`、`dbeaver`、`scc`、`jq`、`yq`、`fastfetch`、`docker`、`ai-balance`、`cherrystudio`、`obsidian`、`drawio`、`openscad`、`dida`、`wechat`、`feeluown`、`orca`、`voice-input` 等

### 配置（`inventory/group_vars/all.yml`）

完整开关 / 版本 / 缓存 / 代理参数的导览表见 README「配置参数与功能」；权威源是 `inventory/group_vars/all.yml` 与 `inventory/machine_vars/<hostname>.yml`。

- 可选组件开关：`install_nvidia`、`install_sddm`、`install_ags`、`install_dotfiles`、`install_fcitx5_rime_ice`、`install_voice_input`（需 API Key，缺失时 role 会 fail-fast 并提示控制台开通步骤）、`install_volume_control`、`install_orca` / `install_orca_serve`（桌面/服务端两开关对应 desktop/server/both，group_vars 默认 `true`/`false`，机器档案覆盖；见 `roles/orca/docs/orca远程连接指南.md`）、`install_ssh_tunnel`（`-L`/`-D` SSH 隧道 + SakuraFrp 认证预检，见 `roles/ssh-tunnel/README.md`）等
- 版本标签：`ags_version`、`swww_version`、`wallust_version` 等（可用 `-e` 覆盖）
- 构建与缓存：`build_dir`、`cache_dir`、`offline_mode`、`use_cache`
- 代理（中国大陆用户）：代理值只在 `inventory/machine_vars/<hostname>.yml` 配置；group_vars 只放安全空回落。`proxy` role 最先运行并构建全局 `proxy_env`，**role 里所有外网任务都应挂 `environment: "{{ proxy_env }}"`**；`local` 模式先做端点 TCP 预检（不通即 fail-fast），`transparent`/`none` 刻意无视 shell 的 `*_PROXY` 环境变量

### Role 编写约定

- 标准布局 `tasks/` + `defaults/`（按需 `handlers/`、`vars/`、`meta/`）；playbook 级 `become: false`，需要 root 的任务（apt 等）在任务级写 `become: true`
- role 自带的脚本/配置放 `assets/` 子目录（参考 `ai-balance`）
- 操作用户目录用 `ansible_user_dir` / `ansible_user_id`（playbook 另有 `target_user` / `target_user_home` facts）
- 外网任务（curl/apt/gem/brew 等）统一挂 `environment: "{{ proxy_env }}"` —— proxy role 第一个运行并构建的全局事实，**不要自建 `*_proxy_env` set_fact**（2026-12 已清理 14 处）
- 任务统一打 tag；只支持 Ubuntu 的 role 在开头断言发行版（参考 `ai-balance`、`voice-input`）
- 用户级 systemd 服务用 `systemd:` 模块的 `scope: user`（参考 `voice-input` 的 vinput-daemon）
- 幂等优先：命令类任务用 `creates:` / 预检 guard / `replace` 精确匹配，避免每次跑都报 changed

### Assets（`files/assets/`）

部署到用户 home 的静态资源：zsh 主题、`fastfetch/`、`gtk-3.0/`、`hyprland.desktop`、SDDM 背景、Thunar/xfce4 配置。

### Docs

role 长文档放 `roles/<name>/docs/`，与 role 一起维护；`docs/`（仓库根）只放跨 role 的通用设计笔记。

- `roles/voice-input/docs/Agent语音输入与输出端解决方案.md` — **语音输入已部署定型**（fcitx5-vinput + 豆包语音官方 ASR），含 Resource ID、鉴权改造、费用与排障；改语音相关 role 前必读
- `roles/fcitx5-rime-ice/docs/ubuntu输入法架构与rime维护.md` — 输入法框架/协议/Rime 引擎架构 + 备选词精确性手段与词库升级（`playbooks/ime-update.yml`）维护手册；改 fcitx5 相关 role 前可读
- `roles/orca/docs/orca远程连接指南.md` — Orca server/client 远程接入拓扑（Sakurafrp SSH 隧道 + pairing）、常驻与内存上限、实测排障表；改 `orca` role 或远程连接前必读
- `roles/bambu-print/README.md` — A1 mini 远程打印桥：BambuStudio CLI 无头切片（`--slice/--export-3mf`）+ FTPS/MQTT 上传开打，`bambu-send` (Oxygen) → `bambu-print` (Europa) 工作流与排障
- 各 role 下 `2026-*-design.md` / `2026-*-plan.md` 是该 role 当时的设计/实施记录（原 `docs/superpowers/`）
- `docs/design.md` / `docs/data-disk.md` / `docs/linux-desktop-essentials.md` / `docs/2026-06-04-version-pinning-design.md` — 通用设计笔记

## Important Notes

- NVIDIA role 会 blacklist nouveau 驱动
- waybar 自定义模块内容（定义 `UserModules`、布局 `configs/[TOP] Alan`、样式 `style/[Dark] Half-Moon+Alan.css`）归 chezmoi dotfiles 仓库，PCOps role 只部署 runtime 资产（如 ai-balance 的 `~/.local/bin/ai-balance` 与 icons）——不要在 role 里改 `~/.config/waybar`
- dotfiles 来自独立仓库 [JaKooLit/Hyprland-Dots](https://github.com/JaKooLit/Hyprland-Dots)
- 缓存目录：`~/.cache/hyprland-ansible/`
- `vinput provider` 等从 GitHub raw 拉资源的命令会自动回落 `gh-proxy.com` / `ghfast.top` 镜像，首次可能需要几分钟，不是卡死

## Commit Convention

Use conventional commits:

- `feat:` for new features
- `fix:` for bug fixes
- `docs:` for documentation
- `chore:` for maintenance tasks
