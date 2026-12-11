# fcitx5-rime-ice Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Create Ansible role to install fcitx5 + rime-ice 雾凇拼音 using plum (东风破)

**Architecture:** Role installs fcitx5 packages, downloads and runs plum installer, then uses plum to deploy rime-ice. Configures environment variables and autostart for Hyprland session.

**Tech Stack:** Ansible, apt, curl, bash, fcitx5, rime-ice, plum

---

## File Structure

```
roles/fcitx5-rime-ice/
├── defaults/main.yml        # install flag + package list
├── tasks/main.yml           # install tasks
├── handlers/main.yml        # restart handler
└── meta/main.yml             # role dependencies

inventory/group_vars/all.yml  # add fcitx5_rime_ice_install variable

playbook.yml                 # add role to plays
```

---

## Task 1: Create Role Skeleton

**Files:**
- Create: `roles/fcitx5-rime-ice/defaults/main.yml`
- Create: `roles/fcitx5-rime-ice/tasks/main.yml`
- Create: `roles/fcitx5-rime-ice/handlers/main.yml`
- Create: `roles/fcitx5-rime-ice/meta/main.yml`

- [ ] **Step 1: Create defaults/main.yml**

```yaml
---
# fcitx5-rime-ice defaults
fcitx5_rime_ice_install: true
fcitx5_packages:
  - fcitx5
  - fcitx5-rime
  - fcitx5-configtool
plum_install_url: "https://raw.githubusercontent.com/rime/plum/master/rime-install"
rime_ice_recipe: "iDvel/rime-ice:others/recipes/full"
```

- [ ] **Step 2: Create tasks/main.yml**

```yaml
---
# fcitx5-rime-ice tasks
# 安装 fcitx5 + rime-ice 雾凇拼音

- name: Install fcitx5 packages
  apt:
    name: "{{ fcitx5_packages }}"
    state: present
  tags: [fcitx, rime]

- name: Create Rime config directory
  file:
    path: "{{ target_user_home }}/.config/fcitx5/rime"
    state: directory
    mode: '0755'
    owner: "{{ target_user }}"
  tags: [fcitx, rime]

- name: Install plum (东风破)
  shell: |
    curl -fsSL {{ plum_install_url }} | bash
  args:
    creates: "{{ target_user_home }}/.local/share/fcitx5/rime/plum"
  environment: "{{ proxy_env }}"
  become: false
  tags: [fcitx, rime]

- name: Deploy rime-ice via plum
  shell: |
    cd {{ target_user_home }}/.local/share/fcitx5/rime/plum
    bash rime-install {{ rime_ice_recipe }}
  args:
    creates: "{{ target_user_home }}/.config/fcitx5/rime/default.custom.yaml"
  environment: "{{ proxy_env }}"
  become: false
  tags: [fcitx, rime]

- name: Configure environment variables in .profile
  lineinfile:
    path: "{{ target_user_home }}/.profile"
    line: "{{ item }}"
    state: present
  loop:
    - "export XMODIFIERS=@im=fcitx"
    - "export GTK_IM_MODULE=fcitx"
    - "export QT_IM_MODULE=fcitx"
  become: false
  tags: [fcitx, rime]

- name: Add fcitx5 to Hyprland autostart
  lineinfile:
    path: "{{ target_user_home }}/.config/hypr/autostart"
    line: "exec-once = fcitx5 -d"
    state: present
  become: false
  when: ansible_env.HOME + '/.config/hypr/autostart' is exists
  tags: [fcitx, rime]
```

- [ ] **Step 3: Create handlers/main.yml**

```yaml
---
# fcitx5-rime-ice handlers
handlers:
  - name: Restart fcitx5
    systemd:
      name: fcitx5
      state: restarted
```

- [ ] **Step 4: Create meta/main.yml**

```yaml
---
# fcitx5-rime-ice role metadata
dependencies:
  - role: proxy
    when: configure_proxy | default(false)
```

---

## Task 2: Update Inventory Configuration

**Files:**
- Modify: `inventory/group_vars/all.yml`

- [ ] **Step 1: Add fcitx5_rime_ice_install variable**

Add after `install_jq: true`:
```yaml
install_fcitx5_rime_ice: true      # fcitx5 + rime-ice 雾凇拼音
```

---

## Task 3: Update Playbook

**Files:**
- Modify: `playbook.yml`

- [ ] **Step 1: Add fcitx5-rime-ice role to plays**

Check current playbook structure and add role in appropriate position (after proxy, before 00-prerequisites or after it depending on dependency needs).

---

## Task 4: Verification

**Files:**
- Test: Run ansible-playbook with --tags "fcitx" to verify installation

- [ ] **Step 1: Syntax check**

```bash
ansible-playbook playbook.yml --syntax-check
```

- [ ] **Step 2: Dry run**

```bash
ansible-playbook playbook.yml -K --check --tags "fcitx"
```

- [ ] **Step 3: Full run**

```bash
ansible-playbook playbook.yml -K --tags "fcitx"
```

- [ ] **Step 4: Verify installation**

```bash
# Check fcitx5 installed
dpkg -l | grep fcitx5

# Check rime config exists
ls -la ~/.config/fcitx5/rime/

# Check environment variables
grep -E "(XMODIFIERS|GTK_IM_MODULE|QT_IM_MODULE)" ~/.profile

# Check autostart
grep fcitx5 ~/.config/hypr/autostart
```

---

**Plan complete and saved to `roles/fcitx5-rime-ice/docs/2026-04-24-fcitx5-rime-ice-plan.md`.**

Two execution options:

**1. Subagent-Driven (recommended)** - I dispatch a fresh subagent per task, review between tasks, fast iteration

**2. Inline Execution** - Execute tasks in this session using executing-plans, batch execution with checkpoints

Which approach?