---
name: fcitx5-rime-ice-design
description: Design spec for fcitx5-rime-ice Ansible role
type: project
---

# fcitx5-rime-ice Role Design

## Context

Ubuntu 24.04 + Hyprland 环境下安装 fcitx5 + rime-ice 雾凇拼音输入法。使用 东风破(plum) 包管理器部署 rime-ice。

## Scope

创建 `roles/fcitx5-rime-ice/` role，包含:
- fcitx5 + fcitx5-rime + fcitx5-configtool 安装
- plum (东风破) 安装
- rime-ice 雾凇拼音部署
- 环境变量配置
- 自动启动配置

## Architecture

```
roles/fcitx5-rime-ice/
├── defaults/main.yml        # 配置变量
├── tasks/main.yml           # 安装任务
├── handlers/main.yml        # 重启服务
└── meta/main.yml            # 依赖关系
```

## Task Flow

1. 安装 fcitx5 相关包
2. 安装 plum (东风破)
3. 使用 plum 安装 rime-ice
4. 配置环境变量 (XMODIFIERS, GTK_IM_MODULE, QT_IM_MODULE)
5. 添加自启动配置

## Configuration

```yaml
fcitx5_rime_ice_install: true
fcitx5_packages:
  - fcitx5
  - fcitx5-rime
  - fcitx5-configtool
plum_dir: "{{ target_user_home }}/.local/share/fcitx5/rime/plum"
rime_ice_recipe: "iDvel/rime-ice:others/recipes/full"
```

## Tags

- `fcitx` - fcitx5 相关
- `rime` - rime-ice 相关
- `optional` - 可选组件

## Dependencies

- apt: fcitx5, fcitx5-rime, fcitx5-configtool
- curl: 下载 plum 安装脚本

## Verification

- 检查 fcitx5 包已安装
- 检查 rime 配置存在于 ~/.config/fcitx5/rime/
- 检查环境变量已配置