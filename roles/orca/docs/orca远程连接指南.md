# Orca 部署与远程连接指南（desktop / server / both）

> 形态：办公室工作机（Ubuntu 24.04，Orca server）← 家↔办公室唯一公网通道是 Sakurafrp 转发的 SSH → 家里 PC / MacBook（Orca client）。
> 快照日期：2026-12-21。安装、会话门控与常驻服务以 `roles/orca` 当前实现为准；SSH 隧道由 `roles/ssh-tunnel` 独立部署。

## 1. 拓扑与角色分工

```text
家（client）                         办公室（server）
┌──────────────────┐                ┌──────────────────────────────┐
│ Orca 客户端 UI    │  ssh -L 隧道   │  orca-serve.service           │
│ 127.0.0.1:7168 ───┼──(Sakurafrp)──▶│  127.0.0.1:6768（仅会话内）   │
└──────────────────┘                │  worktree / 终端 / agent      │
  ↑ roles/ssh-tunnel                │  ↑ session-watch 按会话起停   │
  ssh-tunnel-oxygen-orca.service    └──────────────────────────────┘
```

`roles/orca` 只负责 Orca 本体部署，用两个能力开关表达三类安装场景：

| 场景 | `install_orca` | `install_orca_serve` | role 实施内容 |
|---|---|---|---|
| `desktop`（纯桌面端） | `true` | `false` | 安装 deb + AppArmor；停止并清理 `orca-serve` / watcher unit 与脚本 |
| `server`（服务端） | `false` | `true` | 安装同一 deb（`orca-ide serve` 复用其二进制）+ AppArmor；部署 serve 与图形会话 watcher |
| `both`（桌面 + 服务端共存） | `true` | `true` | 同时部署桌面端与 `orca-serve`；serve 端口不得与本机 SSH 隧道本地端口冲突 |

当前机器档案分工：

- **Oxygen（`both`）**：本地桌面 UI + `orca-serve`（`127.0.0.1:6768`），供远程客户端接入。
- **Europa（`desktop`）**：远程桌面客户端，通过 `roles/ssh-tunnel` 的 `oxygen-orca`（`127.0.0.1:7168 → 127.0.0.1:6768`）连 Oxygen；本机不运行 `orca-serve`。

补充原则：

- **同一份 Orca deb，不存在额外的 "Orca server 产品"**；server-only 场景仍需安装 deb 才能运行 `orca-ide serve`。
- 会话状态（项目、worktree、终端、agent 进程、登录态）全部在 **server** 端；client 只是 UI。
- 家里合盖/断网/关客户端 → 办公室 agent 照跑；重连回到同一工作区。
- `orca-serve` 不开机自启：无图形会话时 watcher 保持它停止；当前 serve 依赖图形会话，不是无头 headless 服务。

## 2. 部署配置方案（当前默认值）

部署命令（首次安装或版本变更需 `-K` 提权；root 任务已打 `privileged` tag，可在已就绪机器上用 `--skip-tags privileged` 跳过）：

```bash
ansible-playbook playbooks/app.yml -K --tags orca
```

| 项 | 当前值 | 说明 |
|---|---|---|
| 安装开关 | `install_orca`、`install_orca_serve` | `group_vars/all.yml` 默认 `true` / `false`（安全回落为纯桌面端）；`machine_vars/<hostname>.yml` 按角色覆盖 |
| 跨 role 端口校验 | `orca_serve_port` vs `ssh_tunnel_connections` | 本机启用 `install_orca_serve` 时，serve 端口不得与任何 SSH 隧道 `local_port` 相同 |
| Orca 版本 | `orca_version: "1.4.312"` | 位于 `roles/orca/defaults/main.yml`；已装版本不一致会重装，升级时需同步更新架构对应的 sha256 |
| 下载 | GitHub 直连 → `ghfast.top` → `gh-proxy.com` | 按 `amd64`/`arm64` 选择 deb 并校验 sha256；curl 挂全局 `proxy_env`，缓存于 `{{ cache_dir }}/orca` |
| 监听 | `127.0.0.1:6768` | `orca_serve_bind` / `orca_serve_port`；只接受本机或 SSH 隧道连接 |
| 终端内存上限 | `ORCA_TERMINAL_MEMORY_MAX=16G` | 每个终端使用独立 systemd user scope；terminal host 启动时读取 |
| 显示等待预算 | `orca_serve_display_wait_max: 180` | 显示就绪后再等待 2s；超时失败并交给 systemd 重试，不回退 Xvfb |
| 用户常驻 | `loginctl enable-linger <user>` | 让 user manager 开机运行 watcher；不代表 `orca-serve` 开机自启 |

### 2.1 桌面端与系统依赖

- 安装官方 deb 到 `/opt/Orca`，命令入口为 `/usr/bin/orca-ide`。
- 从 `/opt/Orca/resources/apparmor-profile` 部署 `/etc/apparmor.d/orca-ide` 并 reload AppArmor；这是 Ubuntu 24.04 userns 限制下启动 Electron 的必需项。
- `orca-serve` unit 仅在不存在时通过 `/usr/bin/orca-ide serve service install --port 6768 --bind 127.0.0.1 --command /usr/bin/orca-ide` 创建；之后由 role 固定关键配置，避免重装 unit 清掉 serve 的 give-up 状态。

### 2.2 部署文件与 serve 单元

| 文件 | 用途 |
|---|---|
| `~/.config/systemd/user/orca-serve.service` | Orca serve 本体；role 将其设为 `disabled`，不挂 `default.target` |
| `~/.config/orca/bin/serve-display-wait.sh` | `ExecStartPre` 显示等待脚本，mode `0755` |
| `~/.config/orca/bin/serve-session-watch.sh` | 会话门控循环，mode `0755` |
| `~/.config/systemd/user/orca-serve-session-watch.service` | 由 role 模板生成，mode `0644`；`enabled` 且 `started`，`WantedBy=default.target`，`Restart=on-failure`、`RestartSec=5` |

role 固定的 serve 关键配置（`<home>` 部署时展开为 `ansible_user_dir`）：

```ini
ExecStartPre=/bin/sh <home>/.config/orca/bin/serve-display-wait.sh 180
ExecStart=/usr/bin/orca-ide serve --supervise --no-pairing --bind 127.0.0.1 --port 6768
Environment=ORCA_TERMINAL_MEMORY_MAX=16G
Environment=ORCA_SERVE_GPU=1
Environment=ELECTRON_OZONE_PLATFORM_HINT=wayland
Environment=GTK_IM_MODULE=fcitx QT_IM_MODULE=fcitx XMODIFIERS=@im=fcitx
```

最后一行是 systemd 拉起的 XWayland Electron 使用 fcitx5 的输入法通道，缺少时切到雾凇拼音可能不出候选框。修改端口或监听地址只需调整 role 变量，不必重装 unit。

### 2.3 会话门控与预期状态

`serve-display-wait.sh` 在拉 UI 前等待可用 wayland socket；若 socket 已出现但 manager env 尚未 import，会现场发现并执行 `systemctl --user set-environment` 补齐 `WAYLAND_DISPLAY`，同时按实际 XWayland socket 补齐 `DISPLAY`，兼容 RDP GNOME 会话。该步骤处理 logout→login 与开机早于登录两条抢跑路径，避免 Electron 落成无窗实例并握死单例锁。

常驻 `orca-serve-session-watch.service` 每 3s 检查 `/run/user/<uid>/wayland-*`：

- 有会话且 serve 未运行 → `start`。
- serve 活跃但早于当前最新 socket → `restart`，避免旧实例挂死显示。
- 无会话且 serve 活跃 → `stop`；干净停止不触发 `Restart=`，也不给监护进程内部重启出无窗实例的机会。
- 其余情况不动作。首次部署或 playbook 运行时已有会话，role 也会在 serve 未运行时补一次 `start`。

不用 `.path` unit：Ubuntu 24.04 的 systemd 255 没有 `PathChangedGlob`，而 `PathExistsGlob` 盯繁忙的 runtime dir 会频繁误触发；常驻 watcher 是当前的可靠实现。

| 场景 | session watcher | `orca-serve.service` | `6768` |
|---|---|---|---|
| 开机且无图形会话（linger 已开启） | `active` | `inactive` | 不监听 |
| 本地或 RDP 图形会话已建立 | `active` | 显示等待通过后 `active` | 必须为 `127.0.0.1:6768`，不能是 `0.0.0.0` |
| logout / 图形会话结束 | `active` | 被 watcher 停止 | 关闭 |
| 显示换代 | `active` | 被 watcher 重启并挂到新显示 | 恢复 loopback 监听 |

部署后检查：

```bash
systemctl --user is-enabled orca-serve.service                  # 期望 disabled
systemctl --user is-active orca-serve-session-watch.service     # 期望 active
systemctl --user is-active orca-serve.service                   # 会话内 active；无会话 inactive
loginctl show-user "$USER" -p Linger                             # 期望 Linger=yes
ss -tln | grep 6768                                              # 会话内期望 127.0.0.1:6768
```

## 3. 配对（发访问链接）

每个 client 一个独立 token，revocable。在 **server 端**执行：

```bash
# 客户端要拨的地址必须写进链接：走 SSH 隧道就写 127.0.0.1:<本地端口>
orca-ide pair --address 127.0.0.1:7168
```

把打印的 `orca://pair?code=...` 粘到 client 的 **Settings → Remote Orca Servers → Add server**。

- 换端口/换地址必须**重新 pair**——endpoint 绑定在 token 里，改隧道端口不能复用旧链接。
- 撤销：桌面 App 的 Share 面板 → Active links → Revoke，或对同一 runtime 重新 pair 顶掉未使用的旧链接。
- 链接等于密码，不落公共渠道。

## 4. 客户端（家 → 办公室）

### 4.1 隧道

Linux 客户端由 **`roles/ssh-tunnel`** 统一部署，不在 `roles/orca` 内配置：

```yaml
# inventory/machine_vars/europa.yml
install_ssh_tunnel: true
ssh_tunnel_connections:
  - id: oxygen-orca
    ssh_host: Oxygen                 # ~/.ssh/config 指向 SakuraFrp Oxygen_SSH（frp-fan.com:18428）
    mode: local
    local_port: 7168                 # 客户端本地入口；不能与本机 orca_serve_port 相同
    remote_host: 127.0.0.1
    remote_port: 6768
    auth_url: "https://frp-fan.com:18428/"
    auth_pass_file: "~/.config/sakurafrp/oxygen-ssh-auth-pass"
```

```bash
ansible-playbook playbooks/app.yml --tags ssh-tunnel
```

该 unit 在每次 SSH 启动前检查 SakuraFrp 访问认证页，frpc 重启清空授权缓存后会自动重新认证再建连；只保留 `-L` 正向转发，不做 `-R` 反向隧道。

macOS 客户端不在 Ansible 管理范围内，可用 LaunchAgent + autossh（`-M 0` 靠 ssh keepalive 探活）：

```bash
brew install autossh
cat > ~/Library/LaunchAgents/com.orca.tunnel.plist <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.orca.tunnel</string>
  <key>ProgramArguments</key><array>
    <string>/opt/homebrew/bin/autossh</string>
    <string>-M</string><string>0</string>
    <string>-N</string>
    <string>-L</string><string>127.0.0.1:7168:127.0.0.1:6768</string>
    <string>-p</string><string>SAKURA_PORT</string>
    <string>-o</string><string>ServerAliveInterval=30</string>
    <string>-o</string><string>ServerAliveCountMax=3</string>
    <string>-o</string><string>ExitOnForwardFailure=yes</string>
    <string>-o</string><string>ConnectTimeout=15</string>
    <string>USER@SAKURA_HOST</string>
  </array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>EnvironmentVariables</key><dict>
    <key>AUTOSSH_GATETIME</key><string>0</string>
  </dict>
</dict></plist>
EOF
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.orca.tunnel.plist
# 前提：ssh 免密（ssh-copy-id），LaunchAgent 无法交互输密码
```

Linux client 用 systemd user unit 包一层 `autossh -M 0 -N -L ...` 即可。

### 4.2 客户端安装与配对

- 与 server 同一 deb（版本一致最省心）：`/opt/Orca` + `/etc/apparmor.d/orca-ide`（Ubuntu 24.04 必需）。
- Add server 后 status 变 Connected 即通；终端/agent 都在 server 端跑。

## 5. 排障（本机实测踩过的坑）

| 症状 | 根因 | 解法 |
|---|---|---|
| 开机/登录后点桌面图标打不开（服务 active、6768 在听） | UI 抢在可用显示之前起来：落 Xvfb 成无窗实例还握死单例锁（2026-12-17/18 两条路径实测：logout→login 与开机早于登录） | 已通过 §2 显示等待 + 会话门控处理；有图形会话时可 `systemctl --user restart orca-serve` 清理旧实例，无会话时先恢复会话，或等 watcher 下一轮收敛 |
| `could not request local forwarding` | client 本机 Orca 已占 127.0.0.1:6768，ssh 绑定失败 | 隧道换本地端口（如 7168），并重新 pair |
| Add server 提示“此链接指向此设备” | 链接 endpoint 是 127.0.0.1:6768，client 探测到的应答者是它自己（隧道没起来/被占） | 同上：换端口 + 新链接 |
| `ss` 里 6768 变成 `0.0.0.0` | 桌面 App 参与 host 或首次网络 pair 撑开监听面 | 退出桌面 App 的 Share；serve unit 带 `--bind 127.0.0.1` 重启；别在桌面 App 点 Share this computer |
| 内存上限查不到（`MemoryMax=infinity`） | limit 只在 terminal host（PTY daemon）启动时读取，serve 重启不换它 | 重启 terminal host（或整机重启）后才生效；daemon 日志应有 `terminal-memory-limits applied` |
| agent 登录缺失 | 登录态不做跨机同步 | 在 server 端 `orca-ide account add --agent claude/codex` 逐个注册 |
| 6768 不监听，日志反复刷 `Not starting: Orca serve failed 6 times in 15 minutes…` | 触发 Orca 内置 supervisor 熔断（give-up）：15 分钟内退出码 1 满 6 次后，同 build 不再自动拉起；watcher 每 3s 重试也只是空转 | 先修首次失败根因，再清 give-up 状态（升级到新 build 也会自动失效），步骤见 §5.1 |

### 5.1 serve give-up 熔断与恢复（2026-12-21 实测）

**识别**：`ss -tln | grep 6768` 无监听，`orca-serve.service` 显示 `active` 但几秒内退出或卡在 `activating (start-pre)`；`journalctl --user -u orca-serve.service` 反复出现：

```text
[serve] Not starting: Orca serve failed 6 times in 15 minutes; the supervisor stopped restarting it. Last failure: exited with code 1 Fix the cause, then run `orca serve service install` again (or, outside a service, `orca serve --supervise --force` once).
```

**根因**：Orca 内置监护进程在 15 分钟内累计 6 次 `exited with code 1` 后停止重启，把 `gaveUp` 写入 `~/.config/orca/serve-supervisor-brake.json`（按 `/opt/Orca/orca-ide` 的 build 记录）。此后即使图形会话已恢复，同一 build 下每次 `start` 仍直接退出；有会话时 watcher 每 3s `start` 一次，形成空转。2026-12-20 实测：旧 X server `:0` 断开（`XIO: fatal IO error 13`），日志报 `DISPLAY=:0 is not verifiably live` 连续失败 6 次触发熔断；重新登录后 `:0` 已恢复，serve 仍持续熔断，升级到 `1.4.312`（build 变化）后才自动恢复。

**恢复步骤**：

1. **先修根因**：往前翻日志，找到第一次 `restarting in 1s` 之前的真实报错。若是 `DISPLAY=:0 is not verifiably live`，先确认图形会话已登录，且 `systemctl --user show-environment` 的 `DISPLAY` / `WAYLAND_DISPLAY` 指向活 socket（`/tmp/.X11-unix/X*`、`/run/user/<uid>/wayland-*`），否则清完熔断还会再次触发。
2. **清除 give-up 状态**（按场景选一）：
   - **前台强制执行一次（不改 unit，推荐）**：必须先停 watcher——只要 wayland socket 存在且 serve 非 `active`，watcher 每 3s 就会 `start orca-serve.service`，与前台进程抢 6768 端口和单例锁：
     ```bash
     systemctl --user stop orca-serve-session-watch.service
     /usr/bin/orca-ide serve --supervise --force --no-pairing --bind 127.0.0.1 --port 6768
     # 看到 "Orca server ready" 后按 Ctrl+C 退出前台进程
     systemctl --user start orca-serve-session-watch.service
     ```
   - **用安装器重置 unit**：执行 `/usr/bin/orca-ide serve service install --port 6768 --bind 127.0.0.1 --command /usr/bin/orca-ide` 会重建 unit 并清掉 give-up，但会覆盖 role 钉住的 `ExecStart` / `ExecStartPre` / `Environment`，之后必须补跑 `ansible-playbook playbooks/app.yml -K --tags orca` 恢复配置。
   - **恰逢版本升级**：安装新 build 的 deb 后，旧 build 的 `gaveUp` 记录自动失效（2026-12-21 升 `1.4.312` 实测），无需手动清理。
3. **复核**：按 §2.3 确认 `orca-serve.service` 稳定 `active`（`NRestarts=0`）、watcher `active`，且 `ss -tln | grep 6768` 仅监听 `127.0.0.1:6768`。

## 6. 安全边界

- server 只绑 loopback；对外只有 SSH 通道，隧道入口在 client 本机；frpc 仅搬运 SSH 密文，本地解密发生在 sshd。
- SakuraFrp 访问认证只是 frpc 入口的**源 IP 预检**（且 frpc 重启清空缓存），不能替代 SSH 的主机身份校验与端到端加密。
- 2026-12-21 曾试验“SakuraFrp HTTPS 隧道 + 访问认证 + Orca pairing”直连：功能可用，但依赖 SakuraFrp 认证缓存与节点证书管理，已回退为纯 SSH 隧道。
- 每客户端独立 token，撤销即断连；limit 与 linger 的取舍见 §2。

## 7. 与 Herdr 的关系

Herdr（终端多路复用）解决同一需求的不同层面：client 直连 server 上的 TUI 会话。Orca 方案 = server 端会话内 runtime + client 图形化看板（多 worktree 并行、diff、手机接入）；serve 停止不杀独立 scope 中的 agent/终端，但 client 重连前仍需恢复图形会话。两者可共存：Herdr 仍在 SSH 链路上工作，Orca 终端里也能跑 `herdr`。

## 8. 远程重启后的恢复链路

serve 已改为会话门控（§2）：重启后**没有任何图形会话时 serve 不在**。GNOME Remote Desktop 与 wayvnc 不属于 `roles/orca` 的安装范围；以下记录配套恢复链路：

1. **SSH 回家之路**：Oxygen 的 `Oxygen_SSH`（SakuraFrp `frp-fan.com:18428 → 127.0.0.1:22`）开机在线。从 Europa 执行 `ssh Oxygen` 进入 Oxygen，检查 watcher 与隧道日志。
2. **图形登录**：使用 GNOME Remote Desktop 的系统级 RDP "Remote Login"，设计上未登录即可连接 3389。以下命令由管理员按需执行，**不是 orca role 的自动任务**：
   ```bash
   sudo grdctl --system rdp enable          # 生成证书并打开 3389 监听
   sudo grdctl --system rdp set-credentials <user> <密码>
   ss -tln | grep 3389                      # 验证在听
   ```
   家里连法：在 Europa 上通过 `ssh-tunnel` 或临时 `ssh Oxygen -L 13389:127.0.0.1:3389`，再用 RDP 客户端连接 `localhost:13389`。RDP 登录选择 GNOME 会话即可，不必依赖 Hyprland over RDP。
3. **serve 自动起来**：RDP 登录创建会话 → wayland socket 出现 → watcher 通常在下一轮（约 3s）启动 serve → ExecStartPre 补齐并等待该会话的显示 → `ws://127.0.0.1:6768` 恢复监听。
4. **Orca client 重连**：Europa 的 `ssh-tunnel-oxygen-orca.service` 自动重连（若 Oxygen frpc 重启导致认证失效，会先自动重新认证），Orca 客户端回到 `127.0.0.1:7168` 对应工作区。

应急补充：可选的 wayvnc（绑 `127.0.0.1:5900`、随会话启动）适用于“会话已在但要看屏幕”的场景，同样走 SSH 隧道转发；它不是 Orca 部署或会话门控的必需组件。logout 后 serve 会被 watcher 停止，agent/终端在独立 scope 里照跑；重新登录恢复图形会话后，serve 自动恢复，client 再重连。
