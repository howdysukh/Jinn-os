# Package manifests

Jinn OS does not hardcode a giant package list in the installer. Packages are described in small YAML manifests under `packages/`.

| File | Purpose |
| --- | --- |
| `core.yml` | Essential desktop components, always installed |
| `applications.yml` | Recommended user applications |
| `alternatives.yml` | Replaceable components such as file managers |
| `optional.yml` | Optional extras such as Chromium and Niri |
| `hardware.yml` | Hardware-dependent packages and firmware groups |

---

## Manifest shape

```yaml
packages:
  - id: kitty
    name: kitty
    description: GPU-accelerated terminal
    category: core
    mandatory: true
    architectures: [amd64, arm64]
```

Each entry may include:

- `id`: Jinn's internal name
- `name`: Debian package name
- `description`: what the user sees
- `category`: `core`, `application`, `alternative`, `optional`, `hardware`
- `mandatory`: whether it can be deselected
- `architectures`: supported architectures
- `depends_on`: other manifest ids
- `firmware`: whether this is non-free firmware
- `requires_confirm`: whether the installer must ask explicitly

---

## Validation rules

The installer accepts package names matching Debian's conservative package-name grammar only:

```text
^[a-z0-9][a-z0-9+.-]+$
```

User input is never passed to a shell. All apt commands are executed with argument lists and `shell=False`.

Before installation the installer runs:

```bash
apt-cache show <package>
apt-cache policy <package>
```

It displays the description, candidate version and dependency summary, then asks for confirmation.

---

## User-installed packages

A Jinn update must never remove a package the user installed independently. The updater only manages packages recorded in Jinn's install state as Jinn-managed.

Third-party repositories and downloaded `.deb` files are intentionally out of scope for v1. They require a separate advanced workflow.
