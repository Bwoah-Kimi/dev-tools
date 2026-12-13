# api-switcher

Provider switchers for Claude Code and Codex.

## Contents

```text
bin/        cc_api, codex_api, and Windows .bat launchers
install/    Linux/WSL and Windows installers
lib/        JSON and Codex TOML merge helpers
templates/  sanitized provider, auth, model, and permission templates
```

## Prerequisites

**Linux / WSL**

- `~/.claude/` must already exist before running `install_cc_api.sh`.
- `~/.codex/` must already exist before running `install_codex_api.sh`.
- `python3` must be available.

**Windows**

- `%USERPROFILE%\.claude\` must already exist before running `install_cc_api_windows.ps1`.
- `%USERPROFILE%\.codex\` must already exist before running `install_codex_api_windows.ps1`.
- a working Python 3 is available: the installers try `PYTHON`, `python`, `py -3`, miniconda/Anaconda, and `%LOCALAPPDATA%\Programs\Python\Python3*`. The Microsoft Store `python` stub is ignored.

## Install

Canonical module installers:

```bash
bash modules/api-switcher/install/install_cc_api.sh
bash modules/api-switcher/install/install_codex_api.sh
```

Root compatibility wrappers are also available:

```bash
bash install/install_cc_api.sh
bash install/install_codex_api.sh
```

Windows:

```powershell
.\modules\api-switcher\install\install_cc_api_windows.ps1
.\modules\api-switcher\install\install_codex_api_windows.ps1
```

or through root wrappers:

```powershell
.\install\install_cc_api_windows.ps1
.\install\install_codex_api_windows.ps1
```

Windows installers copy both the Python script and a `.bat` launcher to `%USERPROFILE%\.local\bin\`. Add that directory to your `PATH` if it is not already there.

## What the installers do

### `install_cc_api`

- copies `bin/cc_api` to `~/.local/bin/cc_api` and `cc_api.bat` on Windows
- merges `templates/claude/provider_list.json` into `~/.claude/provider_list.json`
- preserves existing provider entries and tokens
- leaves `~/.claude/settings.json` untouched

### `install_codex_api`

- copies `bin/codex_api` to `~/.local/bin/codex_api` and `codex_api.bat` on Windows
- merges `templates/codex/auth_list.json` into `~/.codex/auth_list.json`
- preserves existing API keys
- merges helper-managed provider config from `templates/codex/config.providers.toml` into `~/.codex/config.toml`
- merges `templates/codex/provider_models.json` into `~/.codex/provider_models.json`
- preserves the active provider when it still exists in the provider template
- preserves unrelated local Codex config, including project trust settings

## Usage

```bash
cc_api -l, --list              # list providers with key status and active match
cc_api -c, --current           # show active provider
cc_api -s, --switch <provider> # switch to a provider

codex_api -l, --list              # list providers with key, model, and active marker
codex_api -c, --current           # show active provider
codex_api -s, --switch <provider> # switch to a provider

codex_api --sync-history [provider]             # assign all history to a provider
codex_api --sync-history [provider] --dry-run   # preview a history migration
codex_api --switch <provider> --sync-history    # migrate history, then switch
codex_api --history-backups                     # list migration backups
codex_api --restore-history <backup-id>         # restore provider assignments
codex_api --delete-history [backup-id|all]      # delete migration backups
```

## Codex history migration

Codex records a session's provider in both the session JSONL metadata and the
SQLite thread index. `--sync-history` updates both so the normal `codex resume`
picker and Codex clients such as the VS Code extension can see the sessions
under the target provider. If the provider is omitted, the active provider in
`config.toml` is used.

Close Codex CLI sessions and the VS Code Codex extension before a migration.
The command refuses to continue when it detects an active session or cannot
acquire the SQLite write transaction.

Before changing history, the tool writes a small provider-assignment manifest
under `~/.codex/history-provider-backups/`. It does not copy conversation
contents. `--restore-history` restores assignments from a manifest and creates
a new manifest for the pre-restore state. `--delete-history` with no argument,
or with `all`, deletes every manifest; it never deletes or changes a Codex
conversation and does not undo a completed migration.

History migration validates the known JSONL and SQLite fields before writing.
Compressed `.jsonl.zst` sessions are supported when a `zstd` binary is available
(on `PATH`, in a local Miniconda/Anaconda install, or through the `ZSTD`
environment variable); they are decompressed, rewritten, and recompressed
atomically. Unsupported session formats still stop without making a best-effort
partial conversion.

## Provider model mapping

Codex keeps the model and its context window in top-level `config.toml` fields,
so a provider switch also has to change them. `~/.codex/provider_models.json`
maps each provider to the fields it needs:

```json
{
  "PACIFIC-Lab": { "model": "gpt-6.2-sol", "model_reasoning_effort": "xhigh" },
  "kimi": { "model": "kimi-k3.1-pro", "model_context_window": 1048576 }
}
```

On `--switch`, `model`, `model_context_window`, and `model_reasoning_effort`
are set from the entry, and fields the entry omits are removed so the previous
provider's values do not leak into the next one. Providers without an entry
are left untouched and print a warning. `codex_api -l` shows the configured
model, and `codex_api -c` shows the active model and context window.

The installer merges the template into the local file without overwriting
existing entries, so provider-specific values can be edited locally.

## Manual follow-up

The repo intentionally does not store real API keys or private tokens.

After first-time installation, fill in real secrets in:

- `~/.codex/auth_list.json` — one key per Codex provider alias
- `~/.codex/provider_models.json` — model, context window, and reasoning effort per Codex provider
- `~/.claude/provider_list.json` — env vars per Claude Code provider

Re-running an installer after adding new providers to the templates adds the new entries without touching your existing keys.

If multiple Codex provider aliases share the same upstream API key, repeat that key under each alias in `~/.codex/auth_list.json`.

## Permission templates

Curated approval rules live in:

- `templates/claude/settings.json`
- `templates/codex/default.rules`

See [`../../docs/permission-migration.md`](../../docs/permission-migration.md) for how to apply them without overwriting credentials.
