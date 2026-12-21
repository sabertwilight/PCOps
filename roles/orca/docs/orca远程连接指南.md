# Orca 远程连接指南（服务端 + 客户端）

> 形态：办公室工作机（Ubuntu 24.04，Orca server）← 家↔办公室唯一网络通道是 Sakurafrp 转发的 SSH → 家里 PC / MacBook（Orca client）。
> 快照日期：2026-12-11。安装与常驻服务由 `roles/orca` 固化，本文只讲**连接拓扑与排障**。

## 1. 拓扑与角色分工

```
家（client）                         办公室（server）
┌──────────────────┐                ┌────────────────────────────┐
│ Orca 客户端 UI    │  ssh -L 隧道   │  orca-serve.service         │
│ 127.0.0.1:7168 ───┼──(Sakurafrp)──▶│  127.0.0.1:6768 (仅 loopback)│
└──────────────────┘                │  worktree / 终端 / agent    │
                                    └────────────────────────────┘
```

- **同一份 Orca 包，两台机器各装一次**，不存在额外的 "Orca server 产品"。
- 会话状态（项目、worktree、终端、agent 进程、登录态）全部在 **server** 端；client 只是 UI。
- 家里合盖/断网/关客户端 → 办公室 agent 照跑；重连回到同一工作区。

## 2. 服务端（办公室工作机）

一键（role 自动完成以下全部）：

```bash
ansible-playbook playbooks/app.yml -K --tags orca
```

role 做的事（对应 `roles/orca/tasks/main.yml` 的 serve block）：

| 项 | 值/命令 |
|---|---|
| systemd user 服务 | `/usr/bin/orca-ide serve service install --port 6768 --bind 127.0.0.1 --command /usr/bin/orca-ide`（仅 unit 不存在时；跑 `orca serve --supervise --no-pairing`） |
| ExecStart | role 整行钉住：`/usr/bin/orca-ide serve --supervise --no-pairing --bind 127.0.0.1 --port 6768`（改端口/地址只重写这一行，不重装 unit） |
| ExecStartPre | 等 wayland socket 就绪再拉 UI：脚本 `~/.config/orca/bin/serve-display-wait.sh`（预算 180s，就绪后停留 2s 让 import-environment/模拟器落定）。缺 `WAYLAND_DISPLAY` 时从 `$XDG_RUNTIME_DIR` 现场发现 socket 并 `systemctl --user set-environment` 补齐（含发现 XWayland 的 DISPLAY，兼容 RDP GNOME 会话）；超时 fail 交给 systemd 重试，**绝不 fallback Xvfb**。防两类抢跑竞态——logout→login（2026-12-17）与开机早于登录（2026-12-18），UI 赶在可用显示之前会落 Xvfb 成无窗实例且握死单例锁，表现为点桌面图标打不开 |
| 监听范围 | `--bind 127.0.0.1`（`orca_serve_bind`） |
| 终端内存上限 | `ORCA_TERMINAL_MEMORY_MAX=16G`（每终端独立 systemd user scope） |
| 其他 Environment | `ORCA_SERVE_GPU=1`、`ELECTRON_OZONE_PLATFORM_HINT=wayland`、`GTK_IM_MODULE/QT_IM_MODULE/XMODIFIERS=fcitx`（`orca_serve_env`） |
| 会话联动（2026-12-18 设计决策） | **放弃开机自启**：serve 摘出 default.target，由常驻 watcher `orca-serve-session-watch.service` 每 3s 向"存在 wayland socket"收敛——有会话未运行→start；显示换代（serve 早于当前 socket）→restart；无会话→stop（不给监护进程内部重启出无窗僵尸的机会）。agent/终端在独立 daemon/terminal-host scope，serve 停了照跑。不用 .path unit 的原因（systemd 255 无 PathChangedGlob，运行时目录太吵）见 assets 脚本头注释 |
| 保活 | `loginctl enable-linger <user>`（user manager 开机即活：watcher 与 orca-mesh 反向隧道依赖它；serve 本身只随会话起停） |

手工等价命令（不跑 ansible 时）：

```bash
/usr/bin/orca-ide serve service install --port 6768 --bind 127.0.0.1 --command /usr/bin/orca-ide
# 然后编辑 ~/.config/systemd/user/orca-serve.service：
#   ExecStartPre=/bin/sh ~/.config/orca/bin/serve-display-wait.sh 180
#     ↑ 脚本随 role 部署（roles/orca/files/assets/），等 wayland socket 就绪再拉 UI，
#       缺 WAYLAND_DISPLAY 时 set-environment 现场补齐；超时 fail 交给 systemd 重试
# 会话联动（2026-12-18）：serve 不再开机自启，由 watcher 随图形会话起停
systemctl --user disable orca-serve   # 摘出 default.target
cp <role>/assets/orca-serve-session-watch.sh ~/.config/orca/bin/
#   另部署 orca-serve-session-watch.service（Type=simple 跑上面的脚本，常驻收敛），
#   systemctl --user enable --now orca-serve-session-watch
#   ExecStart=/usr/bin/orca-ide serve --supervise --no-pairing --bind 127.0.0.1 --port 6768
#   Environment=ORCA_TERMINAL_MEMORY_MAX=16G
#   Environment=ORCA_SERVE_GPU=1
#   Environment=ELECTRON_OZONE_PLATFORM_HINT=wayland
#   Environment=GTK_IM_MODULE=fcitx QT_IM_MODULE=fcitx XMODIFIERS=@im=fcitx
#     ↑ Orca serve 界面是 systemd 拉起的 XWayland Electron（--ozone-platform=x11），
#       不带这三个变量没有输入法通道，切到雾凇拼音不出候选框（2026-12-11 实测）
systemctl --user daemon-reload && systemctl --user restart orca-serve
loginctl enable-linger $USER
```

验证：`ss -tln | grep 6768` 必须是 `127.0.0.1:6768`，**不能是 `0.0.0.0`**。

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

隧道入口端口**绝不能与 client 本机 Orca 的 6768 冲突**（任何跑着 Orca 的机器本地都有 server 监听 6768）：

```bash
# 本地 7168 → 远端 127.0.0.1:6768
ssh -N -L 127.0.0.1:7168:127.0.0.1:6768 <user>@<sakurafrp节点>:<SSH端口>
```

常驻化（Mac，LaunchAgent + autossh，`-M 0` 靠 ssh keepalive 探活）：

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
| 开机/登录后点桌面图标打不开（服务 active、6768 在听） | UI 抢在可用显示之前起来：落 Xvfb 成无窗实例还握死单例锁（2026-12-17/18 两条路径实测：logout→login 与开机早于登录） | 已结构性根治（§2 ExecStartPre 等待 + 会话联动 watcher）；若遇旧实例残留：`systemctl --user restart orca-serve` 或等 watcher 下一轮收敛 |
| `could not request local forwarding` | client 本机 Orca 已占 127.0.0.1:6768，ssh 绑定失败 | 隧道换本地端口（如 7168），并重新 pair |
| Add server 提示“此链接指向此设备” | 链接 endpoint 是 127.0.0.1:6768，client 探测到的应答者是它自己（隧道没起来/被占） | 同上：换端口 + 新链接 |
| `ss` 里 6768 变成 `0.0.0.0` | 桌面 App 参与 host 或首次网络 pair 撑开监听面 | 退出桌面 App 的 Share；serve unit 带 `--bind 127.0.0.1` 重启；别在桌面 App 点 Share this computer |
| 内存上限查不到（`MemoryMax=infinity`） | limit 只在 terminal host（PTY daemon）启动时读取，serve 重启不换它 | 重启 terminal host（或整机重启）后才生效；daemon 日志应有 `terminal-memory-limits applied` |
| agent 登录缺失 | 登录态不做跨机同步 | 在 server 端 `orca-ide account add --agent claude/codex` 逐个注册 |

## 6. 安全边界

- server 只绑 loopback；对外只有 SSH 通道，隧道入口在 client 本机。
- **不要**把 Orca 端口经 frp 直接转发到公网（官方文档明令禁止）；pairing token 是访问凭证，不是传输层防护。
- 每客户端独立 token，撤销即断连；limit 与 linger 的取舍见 §2。

## 7. 与 Herdr 的关系

Herdr（终端多路复用）解决同一需求的不同层面：client 直连 server 上的 TUI 会话。Orca 方案 = server 端常驻 runtime + client 图形化看板（多 worktree 并行、diff、手机接入）。两者可共存：Herdr 仍在 SSH 链路上工作，Orca 终端里也能跑 `herdr`。

## 8. 远程重启后的恢复链路（2026-12-18 定型）

serve 已改为会话门控（§2）：重启后**没有任何图形会话时 serve 不在**，远程恢复按以下链路走：

1. **SSH 回家之路**：`orca-mesh.service` 开机自启（linger），Oxygen 上 `ssh -p 19098 xiao@127.0.0.1` 即进 Europa——远程重启后第一步用它确认机器状态、看日志。
2. **图形登录**：Europa 用 GDM + gnome-remote-desktop（系统级 RDP "Remote Login"，设计上未登录即可连 3389）。**启用**（需 root，凭据自定）：
   ```bash
   sudo grdctl --system rdp enable          # 生成证书并打开 3389 监听
   sudo grdctl --system rdp set-credentials <user> <密码>
   ss -tln | grep 3389                      # 验证在听
   ```
   家里连法：Oxygen 上 `ssh -p 19098 -L 13389:127.0.0.1:3389 xiao@127.0.0.1`，然后 RDP 客户端连 `localhost:13389`。RDP 登录选 GNOME 会话即可（不必赌 Hyprland over RDP）。
3. **serve 自动起来**：RDP 登录创建会话 → wayland socket 出现 → watcher（§2）≤3s 内 start serve → ExecStartPre 挂上该会话的显示 → `ws://127.0.0.1:6768` 恢复监听。
4. **Orca client 重连**：Oxygen 走原有 7168 隧道连回，回到同一工作区。

应急补充：wayvnc（绑 127.0.0.1:5900，随会话启动）可用于"会话已在但要看屏幕"的场景，同样走 SSH 隧道转发。logout 后 serve 会被 watcher 停掉——agent/终端在独立 scope 里照跑，重连即回。
