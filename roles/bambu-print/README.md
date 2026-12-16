# bambu-print

把「BambuStudio 点切片 → 点打印」两步替换为命令行，走 A1 mini 的 LAN 协议（FTPS 990 + MQTT 8883）。

```
Oxygen（办公室）                               Europa（家里，同网段 A1 mini）
bambu-send model.stl  ──rsync+ssh(frp)──▶  bambu-print send ~/bambu-print/inbox/model.stl
                                             ├─ flatpak BambuStudio CLI 切片（A1 mini 预设）
                                             ├─ FTPS 上传 *.gcode.3mf 到 10.0.0.231
                                             └─ MQTT project_file 启动打印
```

## 组成

| 位置 | 文件 | 作用 |
|---|---|---|
| `~/.local/bin/bambu-send` | 本仓库 `assets/bambu-send` | 办公机发起：rsync 文件到 Europa 并远程执行 `bambu-print send` |
| `~/.local/bin/bambu-print` | 模板（venv 启动器） | Europa 侧 CLI：`slice` / `upload` / `send` / `status` / `pause` / `resume` / `stop` |
| `~/.local/share/bambu-print/bambu_print.py` | `assets/bambu_print.py` | 主体实现（依赖 `bambulabs-api`，venv 内） |
| `~/.config/bambu-print/config.json` | `bambu-print init-config` 生成（0600） | 打印机 IP/序列号/Access Code 与预设名；Access Code 取自 Europa 的 BambuStudio.conf，不进仓库 |

## 常用命令

```bash
# 办公室（Oxygen）
bambu-send model.stl                     # 切片 + 上传 + 开打
bambu-send model.stl --upload-only       # 只切片上传，不开打
bambu-send model.gcode.3mf               # 已切片，直接上传+开打
bambu-send model.stl --plate 2           # 3mf 多盘选第 2 盘
bambu-send model.stl --process "0.12mm Fine @BBL A1M"

# 家里（Europa）或 ssh Europa 直接执行（非交互 ssh 的 PATH 不含 ~/.local/bin，写全路径）
# ssh Europa '~/.local/bin/bambu-print status'
bambu-print status                       # 空闲/打印中/进度/温度/文件名
bambu-print status --json
bambu-print slice model.stl              # 只切片，输出 model.gcode.3mf
bambu-print upload model.gcode.3mf       # 只上传
bambu-print send model.stl               # 切片+上传+开打
bambu-print pause | resume | stop
bambu-print discover                     # 扫局域网找 990+8883 都开的主机（打印机 DHCP 换 IP 时）
```

## 前置条件

1. A1 mini：屏幕 **设置 → WLAN** 记下 IP / Access Code / Serial，开启 **LAN Only Mode**；最近固件还需要开启 **Developer Mode**（否则 MQTT 打印命令被拒，错误 `84033543`）。
2. Europa 安装 BambuStudio（flatpak `com.bambulab.BambuStudio`，版本 2.9.2 实测），且 GUI 里已选好 A1 mini 预设。`init-config` 从 `BambuStudio.conf` 读取机器/工艺/耗材预设名与 Access Code。
3. `ssh Europa` 免密可用（走 Sakurafrp/frp 隧道）。

## 实现要点

- **切片**：`flatpak run com.bambulab.BambuStudio --slice 0 --export-3mf out.3mf --load-settings "machine;process" --load-filaments "filament"`。`system/BBL/` 下的预设是 `inherits` 链引用，脚本会递归展平成完整 JSON 再传给 CLI（不展平会导致耗材密度/成本为 0）。
- **无 GUI**：`QT_QPA_PLATFORM=offscreen`，headless SSH 会话下实测可用（BambuStudio 会打一行 glfw DISPLAY 警告，不影响切片）。
- **上传**：`bambulabs_api` 隐式 FTPS（990，用户 `bblp`）上传根目录下的 `.gcode.3mf`。
- **开打**：MQTT 发送 `{"print":{"command":"project_file",...}}`；A1 mini 无 AMS 时 `use_ams=false`（配置项 `use_ams`，默认 false）。A1 mini 同时只允许少量 MQTT 连接；若 `status` 超时，关闭正在连打印机的 BambuStudio GUI 后重试。
- **安全**：Access Code 只存在 Europa 本机 `~/.config/bambu-print/config.json`（0600）与 BambuStudio 自己的配置里；仓库、日志均不出现。

## 排障

| 现象 | 排查 |
|---|---|
| `status` 超时 | 打印机是否开机、IP 是否变化（`bambu-print discover`）；是否被 BambuStudio 占满 MQTT 连接 |
| MQTT 返回 `84033543` / 开打后状态不变 | 打印机未开 Developer Mode 或未在 LAN Only Mode |
| 切片失败 | `bambu-print slice ... --debug` 看 BambuStudio 输出；确认预设名在 `system/BBL/{machine,process,filament}/` 存在 |
| 文件传不过去 | `rsync`/`ssh Europa` 免密；frp 隧道是否在线 |
