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
ansible-playbook playbooks/app.yml -K --tags orca         # Orca 桌面端 / 服务端（按机器档案的开关安装）
ansible-playbook playbooks/app.yml --list-tags            # 列出全部 tags
```

### 自定义配置

`inventory/group_vars/all.yml` 存放非敏感开关与版本号，可用 `-e` 覆盖：

```bash
ansible-playbook playbooks/app.yml -K -e "install_orca_serve=true" --tags orca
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

### 全新机器 Bootstrap

1. 装 Ansible（见前置条件）、配好 GitHub SSH key
2. `git clone` 本仓；核对 `hostname` 输出 —— 机器档案按它匹配（原样或小写）
3. `cp inventory/machine_vars/default.yml inventory/machine_vars/<hostname>.yml`，按三态填代理端点
4. 需要 API Key 的功能：写 `my-config.yml`（仓库根，已 gitignore）
5. `ansible-playbook playbooks/hyprland.yml -K` → `ansible-playbook playbooks/app.yml -K`
6. chezmoi 个性化：`chezmoi init sabertwilight/dotfiles && chezmoi apply`（**age 私钥须先手动带到 `~/.config/chezmoi/key.txt`**，否则密文解不开）
7. M1BP（macOS）：跳过 hyprland.yml，直接 `app.yml`（role 内置 Darwin 分支走 brew）+ chezmoi（`.chezmoiignore` 自动丢掉 Linux 桌面树，只装 zsh/agent 层）

顺序必须是先 PCOps 后 chezmoi：KooL `copy.sh` 会整体覆写 `~/.config`，chezmoi 最后落地个人层并接管 waybar 符号链接（`run_once_after_30-waybar-alan-symlink.sh`）。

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

## 配置参数与功能

功能开关（`inventory/group_vars/all.yml`；机器差异覆盖放 `machine_vars/<hostname>.yml`）：

| 开关 | 默认 | 说明 |
|---|---|---|
| `install_nvidia` | `false` | NVIDIA 驱动配置（会 blacklist nouveau） |
| `install_gtk_themes` | `true` | GTK 主题与图标 |
| `install_sddm` / `install_sddm_theme` | `true` | SDDM 登录管理器与主题 |
| `install_bluetooth` | `true` | 蓝牙配置 |
| `install_thunar` / `install_thunar_default` | `true` | Thunar 文件管理器（+ 设为默认） |
| `install_ags` | `true` | AGS 桌面概览 |
| `install_dotfiles` | `true` | KooL Hyprland dotfiles（copy.sh） |
| `install_zsh` | `true` | Zsh + Oh-My-Zsh |
| `install_pokemon_scripts` | `true` | Pokemon 彩色脚本 |
| `install_nwg_look` | `true` | nwg-look GTK 主题工具 |
| `install_rog` | `false` | ASUS ROG 笔记本工具 |
| `install_fcitx5_rime_ice` | `true` | fcitx5 + rime-ice 雾凇拼音 |
| `install_voice_input` | `true` | fcitx5-vinput + 豆包语音 ASR（需 API Key，缺失时 fail-fast 提示开通步骤） |
| `install_volume_control` | `true` | WirePlumber 每应用音量控制 |
| `install_feeluown` | `true` | feeluown 音乐播放器 |
| `install_orca` / `install_orca_serve` | `true` / `false` | Orca 桌面端 / 服务端开关（desktop / server / both 三类场景；SSH 隧道归 `ssh-tunnel`） |
| `install_bambu_print` | `true` | Bambu A1 mini 远程打印桥（bambu-send → bambu-print） |
| `install_yq` / `install_jq` | `true` | yq / jq 处理器 |
| `install_ssh_tunnel` | `false` | 通用 SSH 隧道（`-L` 本地转发 / `-D` SOCKS5，可选 SakuraFrp 认证预检；连接在机器档案中声明） |
| `install_wireguard_client` | `false` | WireGuard 客户端（wg0） |
| `configure_proxy` | `false` | 仅 gate apt/git 代理落盘；代理端点与模式在机器档案中定义 |
| `offline_mode` / `use_cache` | `false` / `true` | 离线安装与缓存策略（`cache_dir` 默认 `~/.cache/hyprland-ansible/`） |

版本覆盖（`-e` 可改）：`ags_version`、`swww_version`、`rofi_wayland_version`、`nwg_look_version`、`nwg_displays_version`、`swappy_version`、`wallust_version`、`yq_version`、`jq_version`、`feeluown_version`、`waybar_version`（PPA apt 包，钉精确版本，置空回落为不钉）。

功能入口按 tag 选择：`app.yml`（`ai ai-balance app bambu-print chat database dev diagram dida docker fastfetch fcitx filezilla firefox ime-update kind kubectl music notes openscad orca proxy rime scc ssh-tunnel util voice`）、`hyprland.yml`（`core nvidia sddm dotfiles zsh gtk themes bluetooth thunar ags fcitx volume proxy` 等）。完整清单用 `--list-tags` 查看。

> 权威参数源是 `inventory/group_vars/all.yml` 与 `inventory/machine_vars/`；本表为导览。

## 与 chezmoi dotfiles 的分工

| 域 | 归属 |
|---|---|
| 系统级安装：包 / 驱动 / 服务 / 应用二进制、systemd 单元 | PCOps |
| waybar 自定义模块（`UserModules` 定义、`configs/[TOP] Alan` 布局、`style/*+Alan.css` 样式） | chezmoi |
| `.desktop` 启动器代理参数、hostname/GPU/温度模板、zsh、Claude/omp agent 配置 | chezmoi |
| ai-balance 等 role 的 runtime 资产（`~/.local/bin/ai-balance`、icons） | PCOps（waybar 呈现层仍归 chezmoi） |

- 代理 endpoint 真源仅两处：本仓机器档案（playbook 侧）与 chezmoi `.proxy` 数据（桌面侧），其余任何出现都是注入结果
- KooL 上游更新（`copy.sh`）或 Chrome 自更新覆写 live 之后，跑 `chezmoi apply` 恢复个人层

---

## 文档

- [`roles/orca/docs/orca远程连接指南.md`](roles/orca/docs/orca远程连接指南.md) — Orca desktop/server/both 三类安装场景、会话门控与远程接入指南
- [`roles/ssh-tunnel/README.md`](roles/ssh-tunnel/README.md) — 通用 SSH 隧道（`-L` / `-D`）与 SakuraFrp 访问认证自动预检、端口冲突约束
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
