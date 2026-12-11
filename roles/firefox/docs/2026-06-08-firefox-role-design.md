# firefox Role Design

## Overview

Create a new `roles/firefox/` role that removes Ubuntu's snap firefox and installs the upstream Mozilla deb from `packages.mozilla.org`, with apt pinning so future `apt upgrade` does not revert to the snap transitional package.

## Steps

1. **Remove snap firefox** — `snap: name=firefox state=absent` (idempotent: already absent is a no-op)
2. **Ensure `/etc/apt/keyrings/`** — directory `0755`
3. **Download Mozilla GPG key** — `get_url` to `/etc/apt/keyrings/packages.mozilla.org.asc`
4. **Add Mozilla APT source** — `apt_repository` filename `mozilla`, suite `mozilla`, component `main`, signed-by the key from step 3; also triggers `apt update`
5. **Pin Mozilla source** — `/etc/apt/preferences.d/mozilla` with `Pin: origin packages.mozilla.org`, `Pin-Priority: 1000`
6. **Purge Ubuntu's transitional deb** — `apt: name=firefox state=absent purge=true` (the `1:1snap1-0ubuntu5` stub that would otherwise pull snap back)
7. **Install firefox** — `apt` with `name=firefox` (latest) or `name=firefox=<version>` (pinned)
8. **Display version info** — `debug` task reading `ansible_facts.packages['firefox'][0].version`

## Idempotency

- snap removal: `snap` module is idempotent on `state: absent`
- keyring dir, GPG key file, source list, preferences file: each created by a standard idempotent module
- `apt_repository` no-ops if entry already present with same repo string
- `apt purge` and `apt install` are idempotent

## Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `firefox_remove_snap` | `true` | Set to `false` to skip snap cleanup |
| `firefox_version` | `"latest"` | Specific build string (e.g. `"151.0.2~build1"`) pins the version; `"latest"` follows the highest available in the Mozilla repo |
| `configure_proxy` | `false` | Use `proxy_env` for the GPG key download (China network users) |
| `proxy_env` | `http://127.0.0.1:7890` (http+https) | Mirrors `yq` role defaults; passed via `environment:` to the `get_url` task |

The Mozilla repo URL, suite, component, keyring path, and pin priority are intentionally hardcoded — they are Mozilla's official configuration and not user-tunable.

## Platform

- Linux only (Ubuntu 24.04 LTS primary target)
- Requires `snapd` (always present on Ubuntu 24.04) for the optional snap removal step
- No extra packages required: `get_url` uses Python's urllib for the HTTPS key download, and apt accepts the ASCII-armored `.asc` keyring file directly via `[signed-by=...]` — no `gnupg`/`gpg --dearmor` step needed. `prepare.yml` stays as a stub or can be omitted entirely.

## Apt Pinning Rationale

Ubuntu 24.04 ships a `firefox` deb (`1:1snap1-0ubuntu5`) whose only job is to depend on `firefox` snap. Without pinning, `apt install firefox` after enabling the Mozilla repo resolves ambiguously or pulls the snap back. Pinning the Mozilla origin at 1000 (vs Ubuntu archive's default 500) keeps the deb as the installed package and prevents future `apt upgrade` from reinstalling the snap.

## File Structure

```
roles/firefox/
├── defaults/
│   └── main.yml
├── tasks/
│   └── main.yml
└── molecule/
    └── default/
        ├── molecule.yml
        ├── prepare.yml      # empty stub (no extra system deps required)
        ├── converge.yml
        └── verify.yml
```

`meta/main.yml` is omitted (consistent with `roles/yq/`). `prepare.yml` is kept as a structural stub for visual parity with `roles/yq/molecule/default/`, but contains no tasks because the role has no system-package prereqs beyond what the molecule base image already provides.

## Molecule Verification Assertions

1. `/usr/bin/firefox` exists and is a regular file
2. `firefox --version` stdout contains "Mozilla Firefox"
3. `snap list firefox` exits non-zero (snap is removed)
4. `/etc/apt/sources.list.d/mozilla.list` content contains `packages.mozilla.org`
5. `/etc/apt/preferences.d/mozilla` content contains `packages.mozilla.org` and `Pin-Priority: 1000`
