# Ubuntu 输入法架构与 Rime 维护指南

> 本机形态：Ubuntu 24.04 + Hyprland（Wayland）+ fcitx5（框架）+ librime（引擎）+ rime-ice 雾凇拼音（方案包）+ octagram 八股文语言模型。
> 语音输入（fcitx5-vinput）是并列的框架插件，见 `../../voice-input/docs/Agent语音输入与输出端解决方案.md`。
> 快照日期：2026-12-01。

## 1. 概念分层：框架 vs 引擎

Linux 输入法是两层东西，混谈是多数排障错误的根源：

| 层 | 职责 | 本机组件 |
|---|---|---|
| **框架（framework）** | 候选窗 UI、快捷键、进程间通信、多引擎切换 | fcitx5（GNOME 默认是 ibus，本机两者并存，Hyprland 下 ibus 不参与） |
| **引擎（engine）** | 拼音串 → 汉字候选的真实算法 | librime（中州韵，配置即编程） |
| **方案包** | 拼音规则 + 词典 + 配置的第三方发行版 | rime-ice（雾凇拼音） |
| **框架插件** | 把引擎/其他输入源挂进框架 | `fcitx5-rime`、`fcitx5-vinput` |

fcitx5 自带引擎是 libime（`fcitx5-pinyin`，即 fcitx5-chinese-addons），本机未用作主力。

## 2. 应用到输入法的通信协议

按键怎么从应用走到输入法，经历三代：

1. **XIM**（X11 时代）：最老，功能弱，现为 XWayland 应用的兜底。
2. **GTK/Qt IM module**：进程内插件（`GTK_IM_MODULE=fcitx` / `QT_IM_MODULE=fcitx`），经 IPC 连到框架。
3. **Wayland 协议**：应用用 `text-input-v3` 把输入上下文交给**合成器**，合成器用 `input-method-v2` 转发给输入法进程。Hyprland 只实现 input-method-v2，所以 fcitx5 在会话内跑起来后，原生应用无需任何环境变量。

### 环境变量的作用域与常见误区

- **Wayland 原生应用不设 `GTK_IM_MODULE`/`QT_IM_MODULE`**：IM module 与 text-input 双通道并存会造成双上屏/预编辑异常，fcitx5 官方建议 Wayland 下不设。
- **XWayland 应用需要 `XMODIFIERS=@im=fcitx`**（走 XIM）；个别应用（微信、滴答）在 `~/.config/hypr/UserConfigs/Startup_Apps.conf` 里按应用传入完整变量以获得更好的集成。
- **环境变量挂载点**：由 `fcitx5-rime-ice` role 写入 `~/.config/hypr/UserConfigs/ENVariables.conf`（`env = XMODIFIERS,@im=fcitx`）。**不要写 `~/.profile`**——zsh 登录 shell 不读它。
- **自启动**：`Startup_Apps.conf` 的 `exec-once = fcitx5 -d`（`~/.config/hypr/autostart` 不被 hyprland.conf source，是无效路径）。
- `im-config`（Debian/Ubuntu 默认输入法选择器）只对 X11 会话有效，Wayland 下基本退场。

### 本机数据流

```mermaid
flowchart LR
    APP["应用<br>GTK / Qt / Electron"]
    subgraph W ["Wayland 原生路径"]
        TI["text-input-v3"]
        HYP["Hyprland<br>input-method-v2"]
    end
    subgraph X ["XWayland 路径"]
        IM["XMODIFIERS=@im=fcitx<br>（XIM）"]
    end
    FCITX["fcitx5 框架<br>候选窗·快捷键·插件"]
    RIME["librime 引擎"]
    DATA["rime-ice 词典<br>+ 八股文 .gram 模型<br>+ userdb 用户词频"]

    APP --> TI --> HYP --> FCITX
    APP -.-> IM --> FCITX
    FCITX --> RIME --> DATA
```

## 3. Rime 引擎与候选词流水线

候选词排序五步，"备选词不准" = 某一环信息不足：

1. **音节切分**：`speller/algebra` 把按键串切音节；纠错、模糊音都是这里的 derive 规则。
2. **词典查询**：`script_translator` 查 `rime_ice.dict.yaml` + `cn_dicts/`（词组优先、单字兜底），按词频与质量分排序。
3. **用户词频**：`*.userdb`（LevelDB）记录上屏选择，越用越准。定期在候选菜单里「同步用户数据」备份（`sync/` 目录）。
4. **语言模型重排**：octagram 插件用 N-gram 统计上下文接续，决定整句接龙排序。没装模型时整句输入只能靠词频硬猜。
5. **过滤器**：简繁（opencc）、`custom_phrase.txt`（权重 99 霸榜，可放邮箱/短语/置顶词）、纠错规则。

### 八股文语言模型（已启用）

- 依赖：`librime-plugin-octagram`（Ubuntu 24.04 仓库自带，本机已装）+ `.gram` 模型文件 + grammar 配置。
- 模型：`zh-hans-t-essay-bgw-compact.gram`（40MB）来自 [lotem/rime-octagram-data releases](https://github.com/lotem/rime-octagram-data/releases)；全量 `zh-hans-t-essay-bgw` 为 206MB，内存充裕可用 `-e rime_grammar_model=zh-hans-t-essay-bgw` 覆盖。
- 配置在 `~/.local/share/fcitx5/rime/rime_ice.custom.yaml` 的 PCOps 管理块（`grammar.language` / `translator/contextual_suggestions` 等），由 role 用 blockinfile 维护，勿手改。

### plum 东风破（方案包管理器）

- role 固定在 **1.x 最后一个 commit `b1be1969f9`**（纯 git 流程）。plum 2.0（2026-11 起）安装时要从 github releases 拉 `rime-cli` 二进制，URL 写死且无镜像配置——release-assets 直连被墙、代理不稳，故升级 plum 前先确认网络。
- 配方：`iDvel/rime-ice:others/recipes/full`。更新即重跑（`--tags ime-update`），用户侧 `*.custom.yaml`、`*.userdb`、`custom_phrase.txt` 不在配方内，不会被覆盖（`custom_phrase.txt` 本身属于 rime-ice 仓库，手改内容会被更新覆盖，个人置顶词建议另建文件并在方案里挂载）。

## 4. 备选词精确性手段（按 ROI 排序）

| 手段 | 机制 | 成本 | 预期 |
|---|---|---|---|
| 八股文语言模型 | N-gram 上下文重排整句候选 | 已部署 | ★★★ 整句/长句 |
| 更新 rime-ice 词库 | 新词、新词频（`--tags ime-update`） | 低 | ★★ |
| `custom_phrase.txt` 置顶 | 高权重表，任意编码 | 极低 | ★★ 个人高频 |
| userdb 同步备份 | 上屏选择持续训练排序 | 极低 | ★ 长期复利 |
| 按需调纠错/模糊音 | 模板注释有案例：`Amazon` 被纠错成「阿妈粽」 | 低 | 视痛点 |

## 5. 维护手册

### 词库升级

```bash
ansible-playbook playbooks/ime-update.yml -K          # 专属入口（不依赖标签过滤，推荐）
ansible-playbook playbooks/app.yml -K --tags ime-update   # 等价路径
```

流程：确认包齐 → 克隆固定版 plum → 重跑配方拉最新词库 → 重载 fcitx5（`fcitx5-remote -r`）。建议每季度跑一次。

### fcitx5 重载与无头部署

- **会话内重载**：`fcitx5-remote -r`（不要用 `fcitx5 -r` 起第二个实例；headless 环境（无 DBus 会话地址）它会变成前台进程卡住）。
- **headless 环境要点**：需要 `XDG_RUNTIME_DIR=/run/user/$(id -u)`、`DBUS_SESSION_BUS_ADDRESS=unix:path=$XDG_RUNTIME_DIR/bus`、`WAYLAND_DISPLAY=wayland-1`。
- **无头验证配置**：`rime_deployer --build ~/.local/share/fcitx5/rime`（librime-bin 提供）；schema 编译或 custom patch 合并出错会在这里暴露，exit=0 即配置有效。
- **排障**：进程在不在 `pgrep -ax fcitx5`；DBus 是否活着 `fcitx5-remote -n`（应输出 `rime`）；Wayland 前端是否加载 `lsof -p <pid> | grep waylandim`。

### 网络路由事实（2026-12 实测，会过期）

| 资源 | 直连 | 经代理 127.0.0.1:7890 | ghfast.top 镜像 |
|---|---|---|---|
| github.com 网页/API/git clone | ✅ | ✅ | ✅ |
| `*.githubusercontent.com` release-assets（.gram/.tar.gz） | ❌ 被墙 | ⚠️ 时通时断（SSL_ERROR_SYSCALL） | ✅ 稳定 |
| raw.githubusercontent.com | ❌ | ✅ | ✅ |

结论：git clone 走代理没问题；release 大文件一律 ghfast 镜像优先（role 已按此实现）。

## 6. 参考

- [rime-ice 雾凇拼音](https://github.com/iDvel/rime-ice)
- [plum 东风破](https://github.com/rime/plum)
- [rime-octagram-data（八股文模型）](https://github.com/lotem/rime-octagram-data)
- [fcitx5 Wiki](https://fcitx-im.org/wiki/)、[Using Fcitx 5 on Wayland](https://fcitx-im.org/wiki/Using_Fcitx_5_on_Wayland)
- [Hyprland 环境变量](https://wiki.hyprland.org/Configuring/Environment-variables/)
