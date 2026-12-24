# ssh-tunnel

通用的用户级 SSH 隧道 role：把任意一台 SSH 可达主机变成**本地端口转发（`-L`）**或 **SOCKS5 内网出口（`-D`）**，并可选在 SSH 启动前完成 **SakuraFrp 访问认证预检**。

- **零 root、零对端改动**：只写本机 `~/.config/ssh-tunnel/`、`~/.config/systemd/user/ssh-tunnel-<id>.service` 与可选的浏览器 profile。
- **与应用解耦**：Orca 只是 `-L` 的一个消费者；任何需要本地端口转发或内网 SOCKS5 的工具都可以复用本 role。
- **SakuraFrp 场景自愈**：SakuraFrp TCP 隧道重启 frpc 后会清空 IP 授权缓存；配置了 `auth_url` 的连接会在每次 SSH 启动前检测认证页并自动 POST 重新认证。

```mermaid
flowchart LR
  subgraph LOCAL["本机（普通用户，零 root）"]
    APP["应用 / Orca 客户端 / curl"]
    FF["Firefox 独立 profile<br/>SOCKS5 或 PAC"]
    L["127.0.0.1:local_port<br/>-L 或 -D"]
    W["~/.config/ssh-tunnel/&lt;id&gt;.sh<br/>认证预检 → exec ssh"]
    U["systemd --user<br/>ssh-tunnel-&lt;id&gt;.service"]
    U --> W --> L
  end

  subgraph RELAY["公网中继（可选）"]
    R["SakuraFrp TCP 隧道<br/>访问认证（源 IP 预检）"]
  end

  subgraph REMOTE["SSH 端点"]
    SSHD["sshd<br/>AllowTcpForwarding=yes"]
  end

  APP -->|"固定 TCP 端口（-L）"| L
  FF -->|"域名（-D，对端解析）"| L
  L -->|"加密 SSH"| R --> SSHD
```

## 与相关模块的边界

| 模块 | 职责 |
|---|---|
| `roles/ssh-tunnel`（本 role） | 客户端 SSH 隧道、systemd 常驻、SakuraFrp 访问认证预检、本地端口冲突校验 |
| `roles/orca` | Orca 桌面端 / 服务端（`orca-serve` + 图形会话 watcher）；不部署 SSH 隧道 |
| SakuraFrp 服务端（Oxygen 的 frpc / 面板） | 创建 TCP 隧道、配置本地 `127.0.0.1:22` 与访问密码；不属于本 role 的安装范围 |
| `roles/wireguard-client` | L3 整机/网段路由（ICMP/UDP/TCP），需对端 peer 与内核支持 |

## 前置条件

| 项 | 要求 |
|---|---|
| 本机 | `ssh`（OpenSSH 客户端）；配置了 `auth_url` 时需 `curl`；可选 `systemd --user` |
| SSH 配置 | `~/.ssh/config` 已有目标 `Host`（本 role **不改** ssh config），且公钥可免交互登录 |
| 端点 sshd | `AllowTcpForwarding=yes`（默认） |
| SakuraFrp | 若端点经 SakuraFrp TCP 隧道且启用了访问认证，需提供 `auth_url` 与密码文件/`auth_password` |
| linger | 只要存在 `systemd: true` 的连接，role 会执行 `loginctl enable-linger <user>`，确保未登录图形会话时隧道也能拉起 |

## 变量

| 变量 | 默认 | 说明 |
|---|---|---|
| `install_ssh_tunnel` | `false`（playbook） | 是否运行本 role |
| `ssh_tunnel_connections` | `[]` | 连接列表，见下方字段 |
| `ssh_tunnel_install_cli` | `true` | 安装 `intra-tun` 到 `~/.local/bin`（ad-hoc SOCKS5 工具） |
| `ssh_tunnel_config_dir` | `~/.config/ssh-tunnel` | wrapper 脚本与可选密码文件目录（`0700`） |
| `ssh_tunnel_ssh` / `ssh_tunnel_curl` | `/usr/bin/ssh` / `/usr/bin/curl` | 客户端二进制路径 |
| `ssh_tunnel_server_alive` / `..._count_max` | `30` / `3` | SSH 保活参数 |
| `ssh_tunnel_restart_sec` | `10` | systemd 重启间隔；同时设置 `StartLimitIntervalSec=0` 避免长期离线后触顶 |
| `ssh_tunnel_wait_timeout` | `20` | 部署后等待本地监听口就绪的秒数 |
| `ssh_tunnel_firefox_bin` | `/usr/bin/firefox` | 独立 Firefox profile 可执行文件路径 |

连接字段：

| 字段 | 必填 | 说明 |
|---|---|---|
| `id` | 是 | `[a-zA-Z0-9][a-zA-Z0-9_-]*`；单元名 `ssh-tunnel-<id>.service` |
| `ssh_host` | 是 | `~/.ssh/config` 中的 Host |
| `mode` | 否（默认 `dynamic`） | `dynamic`（`-D` SOCKS5）或 `local`（`-L` 固定端口转发） |
| `local_port` | 是 | 本机监听端口，仅绑 `127.0.0.1`；同一主机内必须唯一 |
| `remote_host` / `remote_port` | `mode=local` 必填 | 从 **SSH 端点视角**访问的目标地址与端口 |
| `systemd` / `autostart` | 否（默认 `true`） | 生成并启用 systemd user 单元 |
| `auth_url` | 否 | SakuraFrp 隧道公网入口，如 `https://frp-fan.com:18428/` |
| `auth_pass_file` | 否 | 已有密码文件路径（支持 `~/`，需可读）；与 `auth_password` 二选一 |
| `auth_password` | 否 | 通过 `-e @my-config.yml` 提供；role 写入 `~/.config/ssh-tunnel/<id>.auth-pass`（`0600`、`no_log`） |
| `firefox_profile` | 否（默认 `false`） | 仅 `dynamic`：生成独立 Firefox profile |
| `desktop_entry` | 否（默认 `true`） | 仅 `firefox_profile`：生成桌面启动项 `ssh-tunnel-firefox-<id>.desktop`；一键化逻辑在 `~/.config/ssh-tunnel/<id>-firefox.sh`（desktop Exec 引号规则不容纳 shell 语法，不能内联）——先 `systemctl --user start` 隧道单元（幂等），等监听口就绪（最长 10s）再启动 Firefox |
| `domains` | 否（`[]`） | 空=全量 SOCKS5；非空=PAC 白名单（支持 `*.suffix`） |
| `identity_file` | 否 | 专用私钥（自动附加 `-o IdentitiesOnly=yes`） |
| `ssh_options` | 否（`[]`） | 额外 `-o` 选项 |
| `verify_targets` | 否（`[]`） | 仅 `dynamic`：部署后用 `curl --socks5-hostname` 验证 |

### 端口冲突约束

role 在渲染前会 `assert`：

1. `id` 与 `local_port` 在同一主机的 `ssh_tunnel_connections` 中唯一；
2. 当 `install_orca_serve=true` 时，任何隧道的 `local_port` 不能等于 `orca_serve_port`（默认 `6768`）；
3. 运行时端口被其他进程占用时，`ssh -o ExitOnForwardFailure=yes` 会立即退出并交由 systemd 重试，不会静默换端口。

## 用法

```bash
# 1) inventory/machine_vars/<hostname>.yml
install_ssh_tunnel: true
ssh_tunnel_connections:
  # 远程桌面端：Europa 本地 7168 → Oxygen Orca 6768
  - id: oxygen-orca
    ssh_host: Oxygen
    mode: local
    local_port: 7168
    remote_host: 127.0.0.1
    remote_port: 6768
    auth_url: "https://frp-fan.com:18428/"
    auth_pass_file: "~/.config/sakurafrp/oxygen-ssh-auth-pass"

  # 内网出口：Firefox 通过 rpi5 的 SOCKS5（127.0.0.1:11080）
  - id: rpi5
    ssh_host: rpi5
    mode: dynamic
    local_port: 11080
    firefox_profile: true
    auth_url: "https://frp-mix.com:27143/"
    auth_pass_file: "~/.config/sakurafrp/rpi5-ssh-auth-pass"
    verify_targets:
      - "https://cube.ops-wxdc.vsat.cloud/"

# 2) 部署（无需 sudo；无需 root）
ansible-playbook playbooks/app.yml --tags ssh-tunnel

# 3) 验证
systemctl --user status ssh-tunnel-oxygen-orca.service ssh-tunnel-rpi5.service
ss -tln | grep -E ':(7168|11080)\b'
curl -sS http://127.0.0.1:7168/ | grep -o '<title>[^<]*</title>'
curl -sS -o /dev/null -w '%{http_code}\n' --socks5-hostname 127.0.0.1:11080 https://cube.ops-wxdc.vsat.cloud/
```

## 从 `ssh-intranet-tunnel` 迁移

本 role 由 `roles/ssh-intranet-tunnel` 泛化而来：

- `install_ssh_intranet_tunnel` → `install_ssh_tunnel`
- `ssh_intranet_tunnel_connections` → `ssh_tunnel_connections`（旧条目不带 `mode` 时默认 `dynamic`，行为不变）
- `ssh_intranet_tunnel_*` 默认变量 → `ssh_tunnel_*`
- 单元 `ssh-intranet-<id>.service` → `ssh-tunnel-<id>.service`
- 桌面启动项 `ssh-intranet-firefox-<id>.desktop` → `ssh-tunnel-firefox-<id>.desktop`
- playbook tag `--tags ssh-intranet` → `--tags ssh-tunnel`

部署新版本时，role 会自动停止、禁用并删除同 `id` 的旧 `ssh-intranet-<id>.service` 和旧桌面启动项，避免旧单元占用同一 `local_port`。

## ad-hoc CLI（`intra-tun`）

`intra-tun` 用于临时启动 SOCKS5 隧道或生成浏览器 profile，常驻隧道仍推荐由 systemd 管理：

```bash
intra-tun probe  HOST [host:port ...]
intra-tun start  HOST [PORT]
intra-tun stop   HOST|all
intra-tun status
intra-tun env    HOST
intra-tun firefox HOST
intra-tun pac    HOST DOMAIN... [*.suffix]
intra-tun allow  HOST host:port ...
```

## 局限性与安全边界

- **仅 TCP**：不支持 ICMP、UDP 或整机透明路由；此类需求使用 `wireguard-client`。
- **按连接生效**：SOCKS5 需要客户端显式配置；`-L` 只转发指定端口。
- **SOCKS 口无认证**：仅绑 `127.0.0.1`，本机进程可用；不要改绑 `0.0.0.0`。
- **SakuraFrp 认证是源 IP 预检**：不能替代 SSH 的主机校验与密钥认证；密码文件不得提交进 git。

## 排错与卸载

```bash
systemctl --user status ssh-tunnel-<id>.service
journalctl --user -u ssh-tunnel-<id>.service -n 50
sh -n ~/.config/ssh-tunnel/<id>.sh
```

- `Connection closed by <node> port <port>`：SakuraFrp 访问认证未通过或 frpc 刚重启；检查 `auth_url` 与密码文件权限。
- `could not request local forwarding`：本地 `local_port` 被占用；检查 `ss -tlnp` 或其他残留 unit。

卸载单条隧道：

```bash
systemctl --user disable --now ssh-tunnel-<id>.service
rm ~/.config/systemd/user/ssh-tunnel-<id>.service ~/.config/ssh-tunnel/<id>.sh
```
