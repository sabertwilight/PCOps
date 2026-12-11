# fcitx5-rime-ice Molecule Test Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Create Molecule test suite for fcitx5-rime-ice Ansible role

**Architecture:** Create 3 Molecule files (molecule.yml, converge.yml, verify.yml) following project patterns from kitty/yq/jq roles.

**Tech Stack:** Molecule, Docker, Ansible

---

## File Structure

```
roles/fcitx5-rime-ice/
└── molecule/
    └── default/
        ├── molecule.yml        # Test configuration
        ├── converge.yml        # Provisioning/installation
        └── verify.yml          # Verification tests
```

---

### Task 1: Create molecule/default directory

**Files:**
- Create: `roles/fcitx5-rime-ice/molecule/default/molecule.yml`

- [ ] **Step 1: Create molecule.yml**

```yaml
---
dependency:
  name: galaxy
driver:
  name: docker
platforms:
  - name: instance
    image: geerlingguy/docker-ubuntu2404-ansible:latest
    pre_build_image: true
    privileged: true
    network_mode: host
provisioner:
  name: ansible
verifier:
  name: ansible
```

---

### Task 2: Create converge.yml

**Files:**
- Create: `roles/fcitx5-rime-ice/molecule/default/converge.yml`

- [ ] **Step 1: Create converge.yml**

```yaml
---
- name: Converge
  hosts: all
  gather_facts: true
  vars:
    target_user: root
    target_user_home: "{{ ansible_env.HOME }}"
    proxy_env: {}

  tasks:
    - name: Install fcitx5 packages
      apt:
        name:
          - fcitx5
          - fcitx5-rime
          - fcitx5-configtool
        state: present

    - name: Create Rime config directory
      file:
        path: "{{ target_user_home }}/.config/fcitx5/rime"
        state: directory
        mode: '0755'

    - name: Include fcitx5-rime-ice role
      include_role:
        name: fcitx5-rime-ice
```

---

### Task 3: Create verify.yml

**Files:**
- Create: `roles/fcitx5-rime-ice/molecule/default/verify.yml`

- [ ] **Step 1: Create verify.yml**

```yaml
---
- name: Verify
  hosts: all
  gather_facts: true
  tasks:
    # 1. Package verification
    - name: Check fcitx5-rime package installed
      ansible.builtin.shell: dpkg -l | grep fcitx5-rime
      register: fcitx5_rime_pkg
      failed_when: false
      changed_when: false

    - name: Assert fcitx5-rime is installed
      ansible.builtin.assert:
        that:
          - fcitx5_rime_pkg.stdout | length > 0
        fail_msg: "fcitx5-rime package not found"
        success_msg: "fcitx5-rime package installed"

    # 2. Binary verification
    - name: Check fcitx5 binary exists
      ansible.builtin.command: which fcitx5
      register: fcitx5_which
      failed_when: false
      changed_when: false

    - name: Assert fcitx5 binary exists
      ansible.builtin.assert:
        that:
          - fcitx5_which.rc == 0
        fail_msg: "fcitx5 binary not found"
        success_msg: "fcitx5 binary exists"

    # 3. Directory verification
    - name: Check Rime config directory exists
      ansible.builtin.stat:
        path: "{{ ansible_env.HOME }}/.config/fcitx5/rime"
      register: rime_config_dir

    - name: Assert Rime config directory exists
      ansible.builtin.assert:
        that:
          - rime_config_dir.stat.exists
          - rime_config_dir.stat.isdir
        fail_msg: "Rime config directory not found"
        success_msg: "Rime config directory exists"

    # 4. Environment variables verification
    - name: Check XMODIFIERS in .profile
      ansible.builtin.shell: grep -q "XMODIFIERS=@im=fcitx" {{ ansible_env.HOME }}/.profile
      register: xmodifiers_check
      failed_when: false
      changed_when: false

    - name: Assert XMODIFIERS configured
      ansible.builtin.assert:
        that:
          - xmodifiers_check.rc == 0
        fail_msg: "XMODIFIERS not found in .profile"
        success_msg: "XMODIFIERS configured in .profile"

    - name: Check GTK_IM_MODULE in .profile
      ansible.builtin.shell: grep -q "GTK_IM_MODULE=fcitx" {{ ansible_env.HOME }}/.profile
      register: gtk_im_check
      failed_when: false
      changed_when: false

    - name: Assert GTK_IM_MODULE configured
      ansible.builtin.assert:
        that:
          - gtk_im_check.rc == 0
        fail_msg: "GTK_IM_MODULE not found in .profile"
        success_msg: "GTK_IM_MODULE configured in .profile"

    - name: Check QT_IM_MODULE in .profile
      ansible.builtin.shell: grep -q "QT_IM_MODULE=fcitx" {{ ansible_env.HOME }}/.profile
      register: qt_im_check
      failed_when: false
      changed_when: false

    - name: Assert QT_IM_MODULE configured
      ansible.builtin.assert:
        that:
          - qt_im_check.rc == 0
        fail_msg: "QT_IM_MODULE not found in .profile"
        success_msg: "QT_IM_MODULE configured in .profile"
```

---

### Task 4: Run tests

**Files:**
- Test: `roles/fcitx5-rime-ice/molecule/default/*.yml`

- [ ] **Step 1: Syntax check**

```bash
cd roles/fcitx5-rime-ice && molecule syntax
```

Expected: No syntax errors

- [ ] **Step 2: Run test**

```bash
cd roles/fcitx5-rime-ice && molecule test
```

Expected: All verify tests pass

---

**Plan complete and saved to `roles/fcitx5-rime-ice/docs/2026-04-24-fcitx5-rime-ice-test-plan.md`.**

Two execution options:

**1. Subagent-Driven (recommended)** - I dispatch a fresh subagent per task, review between tasks, fast iteration

**2. Inline Execution** - Execute tasks in this session using executing-plans, batch execution with checkpoints

Which approach?