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

role 默认 `install_ai_balance_waybar: true`，会通过 `waybar_setup.py` 幂等修改：

- `~/.config/waybar/UserModules`：插入/更新 `"custom/ai-balance"` 模块定义（带 managed 标记）；
- 当前 `~/.config/waybar/config` 指向的主题文件：在 `modules-right` 首位插入 `"custom/ai-balance"`；
- 当前 `~/.config/waybar/style.css` 指向的主题文件：追加/更新 `#custom-ai-balance` 样式（含各平台 `background-image` 图标规则）。

切换 Waybar 主题/配置后，如果模块或样式丢失，重跑 role 即可：

```bash
ansible-playbook playbooks/app.yml -K --tags ai-balance
```

## 实现说明

- 入口脚本 `ai-balance --waybar` 汇总各平台脚本输出并缓存原始数据，交给 `waybar.py` 按当前 10 秒时间片选择平台并渲染 Waybar JSON。
- 多显示器时 Waybar 会为每个输出各执行一次模块；`--waybar` 使用文件锁 + 300 秒原始数据缓存（`~/.cache/ai-balance/waybar-data.json`）避免重复请求及 Kimi refresh token 并发轮换竞态。
- 普通 `ai-balance` 表格模式不受缓存影响。
