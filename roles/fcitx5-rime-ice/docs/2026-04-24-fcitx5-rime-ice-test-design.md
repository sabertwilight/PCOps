---
name: fcitx5-rime-ice-test-design
description: Test spec for fcitx5-rime-ice Ansible role using Molecule
type: project
---

# fcitx5-rime-ice Molecule Testing Spec

## Context

为 fcitx5-rime-ice role 添加 Molecule 测试，测试模式与项目其他 role (kitty, yq, jq) 保持一致。

## Test Structure

```
roles/fcitx5-rime-ice/
└── molecule/
    └── default/
        ├── molecule.yml        # 测试配置
        ├── converge.yml        # 安装任务
        └── verify.yml          # 验证任务
```

## Challenge Solutions

| Challenge | Solution |
|-----------|----------|
| fcitx5 需要桌面环境 | 只验证包安装 + 二进制存在，不测试运行时 |
| plum 需要网络 | Docker 使用 `network_mode: host`，通过 `proxy_env` 支持代理 |
| rime-ice 需要用户目录 | 验证配置文件存在即可 |
| 环境变量需要重启 | 验证 .profile 文件内容 |

## Test Cases

### verify.yml

1. **包验证**
   - `dpkg -l | grep fcitx5` 包含 fcitx5-rime
   - `fcitx5 --help` 执行成功

2. **目录验证**
   - `/root/.config/fcitx5/rime` 目录存在

3. **plum 验证**
   - `/root/.local/share/fcitx5/rime/plum` 目录存在（如网络可达）

4. **rime-ice 配置验证**
   - `~/.config/fcitx5/rime/default.custom.yaml` 存在

5. **环境变量验证**
   - `/root/.profile` 包含 `XMODIFIERS=@im=fcitx`
   - `/root/.profile` 包含 `GTK_IM_MODULE=fcitx`
   - `/root/.profile` 包含 `QT_IM_MODULE=fcitx`

### molecule.yml

```yaml
driver:
  name: docker
platforms:
  - name: instance
    image: geerlingguy/docker-ubuntu2404-ansible:latest
    privileged: true
    network_mode: host
provisioner:
  name: ansible
verifier:
  name: ansible
```

### converge.yml

安装 fcitx5 包 + 运行 role 任务。

## Verification Command

```bash
cd roles/fcitx5-rime-ice && molecule test
```