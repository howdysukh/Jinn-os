# Package manifests

Jinn OS does not hardcode a giant package list in the installer. Packages are described in small YAML manifests under `packages/`.

| File | Purpose |
| --- | --- |
| `core.yml` | Essential desktop components, always installed |
| `applications.yml` | Recommended user applications and the file manager |
| `alternatives.yml` | Reserved for future optional sessions (empty in v1) |
| `optional.yml` | Optional extras |
| `hardware.yml` | Hardware-dependent packages and firmware groups |

---

## Manifest shape

```yaml
name: core
title: Core desktop
description: Packages that make up the Jinn shell
packages:
  - name: i3
    description: tiling window manager
    required: true
    default: true
    role: window-manager
```

Each entry may include:

- `name`: Debian package name (required)
- `description`: what the user sees
- `required`: always install
- `default`: preselected but optional
- `advanced_only`: only offered on Advanced (unused in v1)
- `allowed_missing`: skip with a note if Debian does not package it
- `role`: selection role such as `file-manager`
- `when`: hardware tags that must all be present
- `tags`: extra tags attached to the package

Top-level `components` entries describe bundled data that the installer copies
into the user's data dir (for example the cursor theme).

---

## Validation rules

The installer accepts package names matching Debian's conservative package-name grammar only:

```text
^[a-z0-9][a-z0-9+.-]{1,254}$
```

User input is never passed to a shell. All apt commands are executed with argument lists and `shell=False`.

Before installation the installer runs:

```bash
apt-cache policy <package>
apt-cache show <package>
```

It displays the description, candidate version and dependency summary, then asks for confirmation.

---

## User-installed packages

Updates never run apt and never remove a package the user installed
independently. The only privileged removals happen during installation, are
opt-in, and are limited to the allowlist in `installer/cleanup.py` (no
`autoremove`).

Third-party repositories and downloaded `.deb` files are intentionally out of scope for v1.
