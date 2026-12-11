# firefox Role Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Commit policy:** Per user workflow rule (no git operations before feature acceptance), do NOT run `git add` / `git commit` during execution. All git operations are deferred to Task 9, which runs only after the user has accepted the molecule test result. Each task below includes a "Skip commit" step that is intentional, not a forgotten action.

**Goal:** Create `roles/firefox/` that removes Ubuntu's snap firefox and installs Mozilla's upstream deb from `packages.mozilla.org`, with apt pinning so future `apt upgrade` cannot revert to the snap transitional package.

**Architecture:** Single Ansible role with 8 tasks (snap removal → GPG key → APT source → pinning → purge transitional → install → debug), 4 default variables, and 5 molecule assertions. Idempotent throughout, modeled on `roles/yq/`. Linux-only.

**Tech Stack:** Ansible, Molecule, Docker (`geerlingguy/docker-ubuntu2404-ansible:latest`), `snap` / `apt_repository` / `apt` / `get_url` / `copy` / `file` / `debug` modules.

**Spec:** `2026-06-08-firefox-role-design.md`

---

## File Structure

Files to be created (all new, no modifications to existing files):

| Path | Purpose |
|------|---------|
| `roles/firefox/defaults/main.yml` | 4 default variables (`firefox_remove_snap`, `firefox_version`, `configure_proxy`, `proxy_env`) |
| `roles/firefox/tasks/main.yml` | 8 tasks: snap removal, keyring dir, GPG key, APT source, pinning, purge transitional, install, debug |
| `roles/firefox/molecule/default/molecule.yml` | Molecule driver config (mirrors `roles/yq/molecule/default/molecule.yml`) |
| `roles/firefox/molecule/default/prepare.yml` | Empty stub (no extra system deps) |
| `roles/firefox/molecule/default/converge.yml` | `include_role: firefox` |
| `roles/firefox/molecule/default/verify.yml` | 5 assertions: binary, version, snap removed, source list, pinning |

No files outside `roles/firefox/` are touched.

---

### Task 1: Create directory structure

**Files:**
- Create: `roles/firefox/defaults/`
- Create: `roles/firefox/tasks/`
- Create: `roles/firefox/molecule/default/`

- [ ] **Step 1: Create the role directory tree**

Run from `~/Workspace/PCOps`:
```bash
mkdir -p roles/firefox/defaults roles/firefox/tasks roles/firefox/molecule/default
```

- [ ] **Step 2: Verify the structure**

Run:
```bash
find roles/firefox -type d | sort
```

Expected output:
```
roles/firefox
roles/firefox/defaults
roles/firefox/molecule
roles/firefox/molecule/default
roles/firefox/tasks
```

- [ ] **Step 3: Skip commit (deferred per workflow rule)**

---

### Task 2: Write defaults/main.yml

**Files:**
- Create: `roles/firefox/defaults/main.yml`

- [ ] **Step 1: Write the file**

Create `roles/firefox/defaults/main.yml` with this exact content:

```yaml
---
# firefox role defaults
# Whether to remove the system's snap firefox (no-op if already absent)
firefox_remove_snap: true

# Target version. Default "latest" follows the highest available in the Mozilla repo;
# alternatively pin a specific build string, e.g. "151.0.2~build1"
firefox_version: "latest"

# Proxy configuration (mirrors roles/yq defaults; useful for restricted networks)
configure_proxy: false
proxy_env:
  http_proxy: "http://127.0.0.1:7890"
  https_proxy: "http://127.0.0.1:7890"
```

- [ ] **Step 2: Validate YAML syntax**

Run:
```bash
python3 -c "import yaml; yaml.safe_load(open('roles/firefox/defaults/main.yml'))"
```

Expected: no output, exit 0.

- [ ] **Step 3: Skip commit (deferred per workflow rule)**

---

### Task 3: Write tasks/main.yml

**Files:**
- Create: `roles/firefox/tasks/main.yml`

- [ ] **Step 1: Write the file**

Create `roles/firefox/tasks/main.yml` with this exact content:

```yaml
---
# firefox role tasks
# Removes snap firefox, adds the Mozilla APT repository, pins it above
# Ubuntu's archive, purges the transitional snap deb, and installs the
# upstream Mozilla firefox package.

- name: Remove firefox snap if installed
  snap:
    name: firefox
    state: absent
  become: true
  when: firefox_remove_snap

- name: Ensure apt keyring directory exists
  file:
    path: /etc/apt/keyrings
    state: directory
    mode: '0755'
  become: true

- name: Download Mozilla APT repository signing key
  get_url:
    url: https://packages.mozilla.org/apt/repo-signing-key.gpg
    dest: /etc/apt/keyrings/packages.mozilla.org.asc
    mode: '0644'
  become: true
  environment: "{{ proxy_env if configure_proxy else omit }}"

- name: Add Mozilla APT repository
  apt_repository:
    repo: "deb [signed-by=/etc/apt/keyrings/packages.mozilla.org.asc] https://packages.mozilla.org/apt mozilla main"
    filename: mozilla
    state: present
    update_cache: true
  become: true

- name: Pin Mozilla APT repository with high priority
  copy:
    dest: /etc/apt/preferences.d/mozilla
    content: |
      Package: *
      Pin: origin packages.mozilla.org
      Pin-Priority: 1000
    mode: '0644'
  become: true

- name: Purge Ubuntu's transitional firefox deb
  apt:
    name: firefox
    state: absent
    purge: true
  become: true

- name: Install firefox
  apt:
    name: "{{ 'firefox' if firefox_version == 'latest' else 'firefox=' + firefox_version }}"
    state: present
    update_cache: true
  become: true

- name: Display installed firefox info
  debug:
    msg: "firefox installed: {{ ansible_facts.packages['firefox'][0].version }} from Mozilla repo"
```

- [ ] **Step 2: Lint the tasks file**

Run from `~/Workspace/PCOps`:
```bash
ansible-lint roles/firefox/tasks/main.yml
```

Expected: no errors. Warnings about missing inventory or other environmental concerns are acceptable; syntax errors are not.

If `ansible-lint` is not installed, fall back to:
```bash
python3 -c "import yaml; list(yaml.safe_load_all(open('roles/firefox/tasks/main.yml')))"
```

- [ ] **Step 3: Skip commit (deferred per workflow rule)**

---

### Task 4: Write molecule/default/molecule.yml

**Files:**
- Create: `roles/firefox/molecule/default/molecule.yml`

- [ ] **Step 1: Write the file**

Create `roles/firefox/molecule/default/molecule.yml` with this exact content (same as `roles/yq/molecule/default/molecule.yml`):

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

- [ ] **Step 2: Validate YAML**

```bash
python3 -c "import yaml; yaml.safe_load(open('roles/firefox/molecule/default/molecule.yml'))"
```

Expected: no output, exit 0.

- [ ] **Step 3: Skip commit (deferred per workflow rule)**

---

### Task 5: Write molecule/default/prepare.yml (empty stub)

**Files:**
- Create: `roles/firefox/molecule/default/prepare.yml`

- [ ] **Step 1: Write the file**

Create `roles/firefox/molecule/default/prepare.yml` with a header comment explaining the stub, and an empty `tasks:` list:

```yaml
---
# Empty prepare playbook. The role uses get_url (Python urllib) for the
# HTTPS key download and apt accepts the ASCII-armored .asc keyring file
# directly via [signed-by=...], so no extra system packages are needed
# before convergence. This file exists for structural parity with
# roles/yq/molecule/default/prepare.yml.
- name: Prepare
  hosts: all
  gather_facts: true
  tasks: []
```

- [ ] **Step 2: Validate YAML**

```bash
python3 -c "import yaml; list(yaml.safe_load_all(open('roles/firefox/molecule/default/prepare.yml')))"
```

Expected: no output, exit 0.

- [ ] **Step 3: Skip commit (deferred per workflow rule)**

---

### Task 6: Write molecule/default/converge.yml

**Files:**
- Create: `roles/firefox/molecule/default/converge.yml`

- [ ] **Step 1: Write the file**

Create `roles/firefox/molecule/default/converge.yml` with this exact content:

```yaml
---
- name: Converge
  hosts: all
  tasks:
    - name: "Include firefox"
      include_role:
        name: "firefox"
```

- [ ] **Step 2: Validate YAML**

```bash
python3 -c "import yaml; list(yaml.safe_load_all(open('roles/firefox/molecule/default/converge.yml')))"
```

Expected: no output, exit 0.

- [ ] **Step 3: Skip commit (deferred per workflow rule)**

---

### Task 7: Write molecule/default/verify.yml

**Files:**
- Create: `roles/firefox/molecule/default/verify.yml`

- [ ] **Step 1: Write the file**

Create `roles/firefox/molecule/default/verify.yml` with the 5 spec assertions:

```yaml
---
- name: Verify
  hosts: all
  gather_facts: true
  tasks:
    - name: Check firefox binary
      stat:
        path: /usr/bin/firefox
      register: firefox_binary

    - name: Assert firefox binary exists
      assert:
        that:
          - firefox_binary.stat.exists
          - firefox_binary.stat.isreg
        fail_msg: "firefox binary not found at /usr/bin/firefox"
        success_msg: "firefox binary present"

    - name: Verify firefox version
      command: firefox --version
      register: firefox_version_output
      changed_when: false

    - name: Assert firefox version
      assert:
        that:
          - "'Mozilla Firefox' in firefox_version_output.stdout"
        fail_msg: "firefox version check failed"
        success_msg: "firefox reports version correctly"

    - name: Check snap firefox is absent
      command: snap list firefox
      register: firefox_snap
      changed_when: false
      failed_when: false

    - name: Assert snap firefox is removed
      assert:
        that:
          - firefox_snap.rc != 0
        fail_msg: "snap firefox is still installed"
        success_msg: "snap firefox is gone"

    - name: Read apt source list
      slurp:
        src: /etc/apt/sources.list.d/mozilla.list
      register: mozilla_source

    - name: Assert Mozilla source is configured
      assert:
        that:
          - "'packages.mozilla.org' in (mozilla_source.content | b64decode)"
        fail_msg: "Mozilla APT source not configured"
        success_msg: "Mozilla APT source present"

    - name: Read apt preferences
      slurp:
        src: /etc/apt/preferences.d/mozilla
      register: mozilla_pin

    - name: Assert Mozilla pin is set
      assert:
        that:
          - "'packages.mozilla.org' in (mozilla_pin.content | b64decode)"
          - "'Pin-Priority: 1000' in (mozilla_pin.content | b64decode)"
        fail_msg: "Mozilla apt pinning not configured"
        success_msg: "Mozilla apt pinning present"
```

- [ ] **Step 2: Validate YAML**

```bash
python3 -c "import yaml; list(yaml.safe_load_all(open('roles/firefox/molecule/default/verify.yml')))"
```

Expected: no output, exit 0.

- [ ] **Step 3: Skip commit (deferred per workflow rule)**

---

### Task 8: Run molecule test

**Files:**
- Read: `roles/firefox/molecule/default/molecule.yml`

- [ ] **Step 1: Run a syntax check first**

Run from `~/Workspace/PCOps/roles/firefox`:
```bash
molecule syntax
```

Expected: clean output, no errors. If molecule is not on PATH, install it first: `pip install --user molecule molecule-plugins[docker]`.

- [ ] **Step 2: Run the full molecule test**

Run from `~/Workspace/PCOps/roles/firefox`:
```bash
molecule test
```

Expected: all stages (dependency → syntax → create → prepare → converge → idempotence → verify → destroy) complete green. The `verify` stage exercises the 5 assertions from Task 7. The `idempotence` stage runs converge a second time and expects no changes.

- [ ] **Step 3: If anything fails, iterate**

For each failure, in order:
1. Read the molecule error output carefully — note which stage failed (syntax, create, prepare, converge, idempotence, verify, destroy)
2. Classify the failure: task file (`tasks/main.yml`) issue, verify file (`verify.yml`) issue, or environment issue (Docker not running, network unreachable, etc.)
3. Fix the relevant file using the exact content from Tasks 3 / 7
4. Re-run `molecule converge && molecule verify` to confirm the fix
5. Re-run full `molecule test` to confirm both `converge` and `idempotence` are clean

Common failure modes and remedies:
- `apt_repository` rejects the key → confirm `/etc/apt/keyrings/packages.mozilla.org.asc` exists and is non-empty after step 3 of converge
- `apt install` cannot find `firefox` → confirm `/etc/apt/sources.list.d/mozilla.list` contains `packages.mozilla.org` and that `apt update` ran (apt_repository's `update_cache: true` should handle this)
- `idempotence` reports changes → the `Display installed firefox info` task always reports `ok` (it's a `debug`), so changes must be in earlier tasks. Look for `changed: true` tasks in the second run
- `firefox --version` fails in verify → firefox may not be on `$PATH` for the SSH user. Use `/usr/bin/firefox --version` instead

- [ ] **Step 4: Skip commit (deferred per workflow rule)**

---

### Task 9: Defer all git operations until user acceptance

**Files:** none

- [ ] **Step 1: Do not run any git commands yet**

Per the user workflow rule (no git operations before feature acceptance), no `git add`, `git commit`, `git push`, `git checkout`, `git branch`, `git reset`, `git stash` may run until the user has:
1. Reviewed the role's file structure against the spec
2. Confirmed `molecule test` exits 0 in Task 8
3. Given explicit go-ahead for the commit (typically a message like "可以提交" / "ship it" / "commit it")

- [ ] **Step 2: Surface the final state to the user**

When Task 8 is green, present the user with:
- The full path of the new role: `roles/firefox/`
- The list of 6 files created
- The final molecule test output (pass/fail per stage)
- The proposed commit message (see Step 3)

Wait for the user to say they accept before proceeding to Step 3.

- [ ] **Step 3: When the user accepts, commit**

After user acceptance, run from `~/Workspace/PCOps`:

```bash
git add roles/firefox/
git status   # should show only roles/firefox/ additions
git commit -m "feat: add firefox role (Mozilla deb with snap removal and apt pinning)"
```

This produces a single conventional commit covering the entire role, per the PCOps commit convention documented in `CLAUDE.md`. Do not include any other changed files in this commit — `git status` should be clean for everything outside `roles/firefox/`. If the working tree has unrelated modifications (e.g. `.envrc` from before this session), surface them to the user and ask how to handle them; do not commit them silently.

---
