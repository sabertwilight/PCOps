# 版本钉死系统（Version Pinning）— 设计文档

- 日期：2026-06-04
- 状态：待实施
- 目标：让 playbook 之外执行的 `apt update && apt upgrade` 不会自动升级由 playbook 管理的包；所有版本变更必须经过 playbook。

## 一、问题陈述

`playbooks/hyprland.yml` 安装了大量包（PPA 包、apt 仓库包、本地 .deb 包）。安装完成后，用户日常执行 `apt update && apt upgrade` 会把其中部分包升到上游最新版本，与 playbook 当时安装的版本脱节。期望：

1. 日常 `apt upgrade` 跳过 playbook 管理的包。
2. 升级必须通过 playbook，且按声明的目标版本精确升级，不允许"升到当前源里最新"。

## 二、范围

### 覆盖（pin 范围内）

- 来自 01-hyprland-ppa 的 PPA 包（hyprland、hypridle、hyprlock、hyprsunset、hyprpicker、waybar、hyprwayland-scanner、xdg-desktop-portal-hyprland）
- 来自 02-core-packages 的 `core_packages`、`optional_packages`（brightnessctl、btop、cava、kitty、slurp、wlogout、yad 等）
- 来自各可选 role 的 apt 包（sddm、bluetooth、thunar、zsh、ags 依赖、fcitx5、fonts、gtk-themes、nvidia 部分、fcitx5-rime-ice）
- 来自 .deb 本地安装的包（fastfetch）

### 不覆盖（pin 范围外）

- 04-build-tools 源码构建的包（wallust、swww、rofi-wayland、swappy、nwg-look、nwg-displays）—— 它们通过 `cargo install` 装到 `~/.cargo/bin`，由 `inventory/group_vars/all.yml` 中的 `*_version` 变量（如 `wallust_version`）控制
- ags 自身 —— 同样由 `ags_version` 控制
- Ubuntu 系统包（kernel、systemd、apt、apt-transport-https 等）—— 不在 playbook 管理范围内

## 三、单一事实源：`target_versions`

在 `inventory/group_vars/all.yml` 新增 `target_versions` 字典（精确版本字符串）：

```yaml
# ===========================================
# 版本钉死 (apt 包的精确版本控制)
# ===========================================
# 单一事实源。修改这里的版本号 + 跑 --tags "upgrade" 才会真正升级
# 空 hash 或缺失条目时：自动用 dpkg 查到的已安装版本补全
target_versions:
  # Hyprland PPA
  hyprland: "0.45.0-1ppa1~noble"
  hypridle: "0.45.0-1ppa1~noble"
  hyprlock: "0.45.0-1ppa1~noble"
  hyprsunset: "0.45.0-1ppa1~noble"
  hyprpicker: "0.45.0-1ppa1~noble"
  waybar: "0.10.5-0ppa1~noble"
  hyprwayland-scanner: "0.45.0-1ppa1~noble"
  xdg-desktop-portal-hyprland: "1.3.0-0ppa1~noble"
  # 核心包
  cliphist: "0.0.0~git20230120-1build1"
  grim: "1.4.1-1"
  kitty: "0.34.0-1ubuntu1"
  # ... 其他
  # fastfetch
  fastfetch: "2.20.0"
```

实际值由用户首次跑 playbook 后填入（见 §五 首次运行流程）。

## 四、角色设计：`version-pinning`

### 目录结构

```
roles/version-pinning/
├── defaults/
│   └── main.yml          # pinned_packages 列表（按角色分组）
├── tasks/
│   ├── main.yml          # 默认入口：生成 pin 文件
│   ├── resolve.yml       # 把 target_versions 缺失项用 dpkg 补全
│   └── upgrade.yml       # --tags "upgrade" 时执行
└── templates/
    └── 99-hyprland-playbook.pref.j2
```

### `defaults/main.yml`

```yaml
---
# version-pinning role defaults
# 所有要 pin 的包，按"提供方 role"分组
pinned_packages:
  ppa:                       # 01-hyprland-ppa
    - hyprland
    - hypridle
    - hyprlock
    - hyprsunset
    - hyprpicker
    - waybar
    - hyprwayland-scanner
    - xdg-desktop-portal-hyprland
  core:                      # 02-core-packages
    - cliphist
    - grim
    - gvfs
    - gvfs-backends
    - inxi
    - imagemagick
    - kitty
    - nano
    - pavucontrol
    - playerctl
    - polkit-kde-agent-1
    - python3-requests
    - python3-pip
    - qt5ct
    - qt5-style-kvantum
    - qt5-style-kvantum-themes
    - qt6ct
    - slurp
    - sway-notification-center
    - unzip
    - wget
    - wl-clipboard
    - wlogout
    - xdg-user-dirs
    - xdg-utils
    - yad
  optional:                  # 02-core-packages
    - brightnessctl
    - btop
    - cava
    - loupe
    - gnome-system-monitor
    - mousepad
    - mpv
    - mpv-mpris
    - nvtop
    - pamixer
    - qalculate-gtk
  sddm:                      # sddm role
    - sddm
    - qml-module-qtgraphicaleffects
    - qml-module-qtquick-controls
    - qml-module-qtquick-controls2
    - qml-module-qtquick-extras
    - qml-module-qtquick-layouts
  bluetooth:                 # bluetooth role
    - bluez
    - blueman
  thunar:                    # thunar role
    - ffmpegthumbnailer
    - thunar
    - thunar-volman
    - tumbler
    - thunar-archive-plugin
    - xarchiver
  zsh:                       # zsh role
    - zsh
    - lsd
    - mercurial
    - zplug
  ags:                       # ags role（仅依赖包；ags 本身不在此）
    - node-typescript
    - npm
    - meson
    - libgjs-dev
    - gjs
    - gobject-introspection
    - libgirepository1.0-dev
    - gir1.2-gtk-4.0
    - gir1.2-gtklayershell-0.1
    - libgtk-layer-shell-dev
    - libgtk-3-dev
    - libadwaita-1-dev
    - libpam0g-dev
    - libpulse-dev
    - libdbusmenu-gtk3-dev
    - libsoup-3.0-dev
    - ninja-build
    - build-essential
    - pkg-config
  gtk:                       # gtk-themes role
    - unzip
    - gtk2-engines-murrine
  fonts:                     # 03-fonts role
    - fonts-firacode
    - fonts-font-awesome
  nvidia:                    # nvidia role
    - libva-wayland2
    - libnvidia-egl-wayland1
    - nvidia-vaapi-driver
  fcitx5:                    # fcitx5-rime-ice role
    - fcitx5
    - fcitx5-rime
    - fcitx5-configtool
  debs:                      # 本地 .deb 安装
    - fastfetch

# 要管理的 apt preferences 文件
preferences_file: /etc/apt/preferences.d/99-hyprland-playbook.pref
```

### `tasks/main.yml`（默认入口）

```yaml
---
- name: Include resolve task
  include_tasks: resolve.yml

- name: Render apt preferences file
  template:
    src: 99-hyprland-playbook.pref.j2
    dest: "{{ preferences_file }}"
    owner: root
    group: root
    mode: '0644'
  become: true

- name: Warn on pinned but uninstalled packages
  debug:
    msg: "Package {{ item }} is pinned but not installed yet. Run the corresponding role to install it first."
  loop: "{{ uninstalled_pinned }}"
  when: uninstalled_pinned | length > 0
  changed_when: false

- name: Warn on stale target_versions entries
  debug:
    msg: "Package {{ item }} is in target_versions but not in pinned_packages; entry will be ignored."
  loop: "{{ stale_target_entries }}"
  when: stale_target_entries | length > 0
  changed_when: false
```

### `tasks/resolve.yml`

把 `target_versions` 里缺失的条目用 dpkg 已安装版本补全：

```yaml
---
- name: Gather package facts
  ansible.builtin.package_facts:
    manager: apt

- name: Build flat list of pinned packages
  set_fact:
    pinned_flat: "{{ pinned_packages.values() | flatten | unique }}"

- name: Identify stale target_versions entries (not in pinned list)
  set_fact:
    stale_target_entries: "{{ target_versions.keys() | difference(pinned_flat) }}"

- name: Identify uninstalled pinned packages
  set_fact:
    uninstalled_pinned: >-
      {{
        pinned_flat
        | difference(target_versions.keys() | list)
        | difference(ansible_facts.packages.keys() | list)
      }}

- name: Initialize resolved_versions with declared values
  set_fact:
    resolved_versions: "{{ target_versions }}"

- name: Fill missing entries from installed package versions
  set_fact:
    resolved_versions: >-
      {{
        resolved_versions | combine({
          item: ansible_facts.packages[item][0].version
        })
      }}
  loop: "{{ pinned_flat | difference(target_versions.keys() | list) | difference(uninstalled_pinned) }}"

- name: Show resolved versions
  debug:
    msg: "{{ resolved_versions | to_nice_yaml }}"
```

### `tasks/upgrade.yml`（--tags "upgrade" 入口）

```yaml
---
- name: Include resolve task
  include_tasks: resolve.yml

- name: Render apt preferences file
  template:
    src: 99-hyprland-playbook.pref.j2
    dest: "{{ preferences_file }}"
    owner: root
    group: root
    mode: '0644'
  become: true

- name: Upgrade each pinned package to its target version
  ansible.builtin.apt:
    name: "{{ item.key }}={{ item.value }}"
    state: present
    allow_downgrade: true
  loop: "{{ resolved_versions | dict2items }}"
  loop_control:
    label: "{{ item.key }} = {{ item.value }}"
  become: true

- name: Re-gather package facts after upgrade
  ansible.builtin.package_facts:
    manager: apt

- name: Verify installed versions match target
  ansible.builtin.assert:
    that:
      - ansible_facts.packages[item.key][0].version == item.value
    fail_msg: "Package {{ item.key }} installed version {{ ansible_facts.packages[item.key][0].version | default('MISSING') }} does not match target {{ item.value }}"
  loop: "{{ resolved_versions | dict2items }}"
  loop_control:
    label: "{{ item.key }}"
```

注：上面 upgrade.yml 的 `apt: name=pkg=version` 仅在 target_versions 显式声明了版本时升级。当某个包的 value 为 `None`（标记 uninstalled），跳过该包。

### 模板 `templates/99-hyprland-playbook.pref.j2`

```jinja
# Managed by Ansible - DO NOT EDIT
# Generated by role: version-pinning
# Source: roles/version-pinning/templates/99-hyprland-playbook.pref.j2
# To change a version: edit inventory/group_vars/all.yml target_versions
# then run: ansible-playbook playbooks/hyprland.yml -K --tags "upgrade"

{% for pkg, version in resolved_versions.items() %}
{%   if version is string %}
Package: {{ pkg }}
Pin: version {{ version }}
Pin-Priority: 1001
{%   endif %}
{% endfor %}
```

`Pin-Priority: 1001` 的语义：候选版本与该 Pin 匹配时优先级被抬到 1001，apt 计算候选时不会选中更高版本。`apt upgrade` 和 `apt full-upgrade` 都会跳过。

## 五、Playbook 集成

修改 `playbooks/hyprland.yml`：

```yaml
# 在 00-prerequisites 之后、其他 role 之前
- role: version-pinning
  tags: [version-pinning, always]
```

放在 `00-prerequisites` 之后是因为它要读 apt 的 package facts，并且需要 apt_repository 已就位；放在其他安装 role 之前是因为：

1. 它是"声明式"角色——其他 role 安装完后，包的版本自然落到 `resolved_versions`
2. 如果先 pin 再 install，install 时会被 `Pin-Priority: 1001` 限制住，反而装不到最新

实际更精确的顺序：放在 `02-core-packages` 之后、`03-fonts` 之前（或更晚）。本设计先定在 `00-prerequisites` 之后位置，理由：

- 首次跑时 `target_versions` 为空，role 用 dpkg 查版本补全——即使其他 role 还没跑，也能补上已装的
- 后续跑时 pin 文件已存在，重生成幂等

最终位置经实施时验证后再调整。

## 六、用户工作流

### 首次安装

```bash
ansible-playbook playbooks/hyprland.yml -K
```

跑完后：

1. `target_versions` 在 `all.yml` 里仍为空或部分填充
2. 用户检查：把所有缺失/占位的版本号手动填上（或保持自动补全的结果）
3. `git add inventory/group_vars/all.yml && git commit -m "chore: record installed package versions"`

### 日常使用

- `apt update && apt upgrade` 不会动到 pinned 的包（priority 1001 + 版本约束）
- 想装新东西手动装，pinned 包不会被错误升级

### 升级某个包

```bash
# 1. 编辑 inventory/group_vars/all.yml
#    hyprland: "0.45.0-1ppa1~noble"  ->  hyprland: "0.45.1-1ppa1~noble"
# 2. git commit
# 3. 跑升级
ansible-playbook playbooks/hyprland.yml -K --tags "upgrade"
```

行为：
- 对每个 `target_versions` 里声明的包跑 `apt install pkg=version`
- 任何版本号在源里找不到 → fail（立刻告诉用户 target_versions 写错了）
- 成功后再次 assert 已装版本与 target 一致

### 新增包到角色 defaults

```bash
# 例如在 02-core-packages/defaults/main.yml 的 core_packages 末尾加一个包
ansible-playbook playbooks/hyprland.yml -K --tags "core,version-pinning"
```

新包不在 `target_versions` 里，role 自动用 dpkg 查到的版本补全。用户在 `all.yml` 看到新条目后 git commit。

## 七、测试

### 单测（molecule）

1. **首次运行**：role 首次执行，`target_versions` 为空 → 验证生成的 pin 文件中所有已装包都被 pin
2. **idempotency**：第二次跑同一个 role，无 `changed`
3. **stale 警告**：人为在 `target_versions` 加一个不在 `pinned_packages` 的条目 → debug 输出警告
4. **uninstalled 警告**：人为在 `pinned_packages` 加一个未安装的包 → debug 输出警告
5. **upgrade 成功**：把 `target_versions.hyprland` 改成源里存在的更高版本，`--tags "upgrade"` → 实际安装新版本
6. **upgrade 失败**：`target_versions.hyprland` 改成不存在的版本 → 任务 fail

### 集成测试（手工或 molecule converge）

完整跑一次 `ansible-playbook playbooks/hyprland.yml -K`，然后：
- `apt-cache policy hyprland` → Candidate 应与 target_versions 一致，优先级 1001
- `apt-cache policy waybar` → 同上
- `apt list --upgradable` 不应包含这些被 pin 的包

## 八、不在范围

- 源码构建包（wallust 等）的版本控制 —— 由 `*_version` 变量承担
- 跨机器批量升级 —— `target_versions` 是本机变量
- `apt-mark hold` 机制 —— 不需要，preferences 已包含此语义
- 系统包（kernel、systemd 等） —— 不在 playbook 范围内

## 九、风险与权衡

### 风险

1. **PPA 版本号格式变化**：cppiber/hyprland PPA 升级时版本号格式可能变（如从 `0.45.0-1ppa1~noble` 变 `0.45.0-1`）。解决：用户编辑 `target_versions` 时直接按新格式填。
2. **fastfetch 版本格式**：fastfetch 是 .deb 安装，dpkg 报告的版本可能与 GitHub tag 不一致（如 `2.20.0` vs `2.20.0+git20240101`）。解决：测试时实际查一次，按 dpkg 报告的格式填。
3. **配置文件被 hand-edit**：用户可能直接编辑 `/etc/apt/preferences.d/99-hyprland-playbook.pref`。解决：模板每次跑都重新生成，会覆盖手改。下次 `apt` 操作前 `apt-get update` 会重新读。
4. **首次跑时 `target_versions` 缺失条目的处理**：role 自动补全不写回 `all.yml` 文件——避免在运行中修改 git 跟踪的文件。用户在 playbook 跑完后自己 commit 补全后的版本。

### 权衡

- **不写回 all.yml**：可避免 playbook 修改仓库内文件；但要求用户手动 commit。备选：playbook 跑完用 `lineinfile` 或 `replace` 模块更新 `all.yml`。本设计选择"不写回"——更保守、用户更清楚发生了什么。
- **每次跑都重生成 pin 文件**：用 `template` 模块 + `changed_when` 控制；如果文件内容一致则不报 changed。备选：用 `copy` 模块 + checksum。模板方案更直观。
- **升级时用 `apt install pkg=version` 而非 `apt upgrade`**：前者精确控制，后者"升到最新"。前者符合用户要求。

## 十、实施步骤（概要）

1. 创建 `roles/version-pinning/` 目录结构
2. 写 `defaults/main.yml`、`tasks/main.yml`、`tasks/resolve.yml`、`tasks/upgrade.yml`、`templates/99-hyprland-playbook.pref.j2`
3. 在 `playbooks/hyprland.yml` 添加 role 调用（`always` tag + `upgrade` tag）
4. 在 `inventory/group_vars/all.yml` 添加 `target_versions: {}` 初始空 hash
5. 跑一次完整 playbook 验证 pin 文件生成
6. 跑 `apt update && apt -s upgrade | grep hyprland` 验证无候选升级
7. 写 molecule 测试（可选）
8. 更新 `CLAUDE.md` 记录新工作流

详细实施计划由 writing-plans skill 生成。
