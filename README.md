# E47 Agent Lab

Plugin marketplace for Codex, Claude Code, and Xkodr.

## Plugins

| Plugin | Version | Description | Hosts |
| --- | --- | --- | --- |
| [Reviewers](plugins/reviewers/README.md) | `1.0.0` | Incremental implementation review, PR finalization, and broad reviewer-team workflows. | Xkodr, Codex, Claude Code |
| [Auto Compaction](plugins/auto-compaction/README.md) | `0.1.0` | Claude Code auto-compaction gate with setup skill and checkpoint hooks. | Claude Code |
| [Inline Discussion](plugins/inline-discussion/README.md) | `3.0.0` | Keep document editing, focused AI side threads, and main-agent updates in one view. | Xkodr, Codex, Claude Code |
| [Project Context Curator](plugins/project-context-curator/README.md) | `7.0.0` | Portable project and domain knowledge in main or dedicated Git stores. | Xkodr, Codex, Claude Code |
| [Matrix](plugins/matrix/README.md) | `1.0.2` | Connect Xkodr sessions and an always-on host chat to private Matrix rooms. | Xkodr |

## Install

### Windows (PowerShell)

Install [Git for Windows](https://git-scm.com/download/win) (including Git Bash)
and the target host CLI first, then reopen PowerShell. Install for Xkodr:

```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/apohl79/e47-agent-lab/main/install.ps1))) -Xkodr
```

Use `-Claude`, `-Codex`, or `-All` instead to select other hosts. From a local
clone, run `.\install.ps1 -Xkodr`; add `-Action uninstall` to uninstall,
`-Source PATH` to select a checkout, or `-WithContextRuntime` to provision the
optional context runtime. No administrator or symlink privileges are needed.
Standalone tools install into `~/bin` if it exists, otherwise `~/.local/bin`;
add that directory to your Windows user `PATH` to use their `.cmd` launchers.
This installs the marketplace; individual plugins and optional services may
have additional platform requirements.

### macOS / Linux / WSL (Bash)

Install the target host CLI first. Inline Discussion requires Node.js 20+ and
npm. If either is missing or unusable, the installer downloads checksum-verified
Node.js 22.24.0 on Linux and macOS (x64/ARM64), without sudo, before changing
plugins. Other platforms require an existing Node.js installation.
The managed runtime lives under `~/.local/share/e47-node`; its `node`, `npm`,
and `npx` launchers go into `~/bin` if it exists, otherwise `~/.local/bin`.
Keep that bin directory on `PATH` when starting your host CLI. The runtime
is retained on uninstall because other tools may use it.

Install for Xkodr:

```bash
curl -fsSL https://raw.githubusercontent.com/apohl79/e47-agent-lab/main/install.sh | bash -s -- --xkodr
```

Install for Claude Code:

```bash
curl -fsSL https://raw.githubusercontent.com/apohl79/e47-agent-lab/main/install.sh | bash -s -- --claude
```

Install for Codex:

```bash
curl -fsSL https://raw.githubusercontent.com/apohl79/e47-agent-lab/main/install.sh | bash -s -- --codex
```

From a local clone, `./install.sh` installs for Xkodr. Pass `--xkodr`,
`--claude`, or `--codex` to select one harness, or `--all` to require and
install all three. Claude Code and Codex are never selected implicitly.
`auto-compaction` remains Claude Code only.
