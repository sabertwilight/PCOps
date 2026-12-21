# ai-balance Waybar 模块

把 AI Token Plan 用量放进 Waybar，无需再开终端挂 `watch`。

## 显示与交互

- **状态栏**：每次只显示一个平台，左侧为官方平台图标，右侧为 `{5H用量}/{周用量}/{月用量}`，每 10 秒轮播到下一个平台；缺失值显示 `-`。用量 ≥75% 黄色，≥90% 红色；查询失败的平台显示 `错误`。
- **平台图标**（`~/.local/share/ai-balance/icons/`，64×64 PNG，由官方品牌素材导出）：
  - Kimi：`kimi.png`，来自 Kimi 官方品牌包 `Logomark_Light`
  - MiniMax：`minimax.png`，来自 MiniMax 官方 Logo Asset 包的 BrandColor 标志（裁去文字）
  - OpenCode-Go：`opencode.png`，来自 OpenCode 官方品牌包的深色透明 Logo
  - 智谱：`zhipu.png`，来自 Z.ai 官方站点图标 `https://z-cdn.chatglm.cn/z-ai/static/logo.svg`（深灰圆角方形 + 白色边框和 Z 字标）
  - MCP 变体：`minimax-mcp.png` / `zhipu-mcp.png`，在父平台官方图标右下角叠加 `+` 徽标
- **悬停 tooltip**：全平台汇总表（`<tt>` 等宽对齐），每平台一行：5H / 周 / 月用量 + 各窗口重置时间；今天的重置时间只显示 `HH:MM`，其余显示 `MM-DD HH:MM`；用量 ≥75% 黄色、≥90% 红色；查询失败的平台在该行显示错误原因（超长截断）。表格用 Pango markup 固定字体 `Noto Sans Mono CJK SC`（ASCII 恰为汉字一半宽，保证列对齐），需 `fonts-noto-cjk-extra` 包。
- **左键**：清除数据缓存并立即刷新。
- **右键**：用 kitty 打开终端表格（`ai-balance`）。
- **样式**：黑底胶囊（`#0F1419`，圆角/边距/内边距与 `network#speed` 一致），文字色沿用之前的 `#E6B673`。
- 平台数据每 300 秒重新拉取；10 秒轮播只读取本地缓存。

## 安装与变更

Waybar 模块内容（定义/布局项/样式）归 chezmoi dotfiles 仓库管理，本 role 只部署 runtime 资产：

- role 部署：`~/.local/bin/ai-balance`、`~/.local/share/ai-balance/`（ui.py、waybar.py、platforms/、icons/）；
- 模块定义：dotfiles `dot_config/waybar/UserModules`（`>>> ai-balance <<<` 分段）→ `~/.config/waybar/UserModules`；
- 布局项：dotfiles `dot_config/waybar/configs/[TOP] Alan`（`user-placement: ai-balance` 标记）；
- 样式：dotfiles `dot_config/waybar/style/[Dark] Half-Moon+Alan.css`（`>>> ai-balance <<<` 分段）。

改模块显示/行为：脚本与图标改本 role；定义/布局/样式改 dotfiles 仓库后 `chezmoi apply`。切换 Waybar 布局到非 Alan 系时自定义模块不出现，属预期（placement 只在 Alan 布局）。

## 实现说明

- 入口脚本 `ai-balance --waybar` 汇总各平台脚本输出并缓存原始数据，交给 `waybar.py` 按当前 10 秒时间片选择平台并渲染 Waybar JSON。
- 多显示器时 Waybar 会为每个输出各执行一次模块；`--waybar` 使用文件锁 + 300 秒原始数据缓存（`~/.cache/ai-balance/waybar-data.json`）避免重复请求及 Kimi refresh token 并发轮换竞态。
- 普通 `ai-balance` 表格模式不受缓存影响。

## 运维注意

### 重载方式：勿用 `kill -HUP`

waybar 0.14.0 实测对 SIGHUP 重载直接崩溃——整栏消失、无自动恢复（2026-12-17 排查中复现两次）；0.16.0 未验证 HUP 行为。改配置/样式后的重载一律整栏重启：

```bash
pkill waybar; sleep 1; nohup waybar >/dev/null 2>&1 &
```

开机启动归 chezmoi dotfiles（`Startup_Apps.conf.tmpl`：等 `org.freedesktop.portal.Desktop` 总线名出现再 `exec waybar`，日志落 `~/.cache/waybar-boot.log`）。另注意 cava/playerctl/swaync 是各 waybar 实例的子进程，杀旧栏后留下读管道的孤儿进程会无视 TERM，需按进程树区分孤儿与存活实例后清理。

### 版本钉死

waybar 由 `01-hyprland-ppa` role 按 `inventory/group_vars/all.yml` 的 `waybar_version` 精确安装（当前 `0.16.0-1ppa1`；置空则跟随 PPA 最新）。

背景：0.14.0 存在全栏 tooltip 失效缺陷——`hyprland/window` 模块与抽屉组共存时，高频模块更新堵死 GTK 主循环（上游 [#4917](https://github.com/Alexays/Waybar/issues/4917)），叠加每次刷新 `set_tooltip_markup()` 重置 GTK 悬停状态（[#4900](https://github.com/Alexays/Waybar/pull/4900)，修复首发于 0.16.0）。表现为 ai-balance、时钟日历、dida 任务列表等所有 tooltip 不弹出，重启后几分钟内复发；2026-12-17 经二分定位后升级 0.16.0 根治。改 `waybar_version` 升级前，先装新版整栏重启，实测 tooltip（ai-balance 汇总表、时钟年历）与 cava 渲染、并模拟负载复测无退化，再落版本号。
