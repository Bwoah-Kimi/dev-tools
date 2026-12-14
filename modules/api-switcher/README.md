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
The command refuses to continue when a `codex` process is still running
(`CODEX_API_SKIP_PROCESS_CHECK=1` bypasses that check for automation), when a
session file is locked, or when it cannot acquire the SQLite write transaction.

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

## Provider profiles

Codex keeps the model, its context window, and the authentication mode in
`config.toml`, and different providers need different combinations. A provider
profile in `~/.codex/provider_models.json` describes all of it:

```json
{
  "PACIFIC-Lab": { "model": "gpt-6.2-sol", "model_reasoning_effort": "xhigh" },
  "kimi": {
    "model": "kimi-k3.1-pro",
    "model_context_window": 1048576,
    "auth": "env_key",
    "env_key": "KIMI_API_KEY"
  },
  "deepseek": {
    "model": "deepseek-flash",
    "model_reasoning_effort": "high",
    "auth": "bearer_token",
    "top_level": {
      "preferred_auth_method": "apikey",
      "forced_login_method": "api",
      "show_raw_agent_reasoning": true,
      "suppress_unstable_features_warning": true
    },
    "model_catalog": "deepseek.models.json",
    "features": { "standalone_web_search": true }
  }
}
```

- `auth` is `openai` (default) for providers that read the key from
  `auth.json`, `bearer_token` for providers that need the key inside their
  `[model_providers.<name>]` section as `experimental_bearer_token`, or
  `env_key` for providers that read the key from an environment variable.
  With `env_key`, `env_key` names that variable; set it once yourself (for
  example `setx KIMI_API_KEY "<key>"` on Windows or an `export` in your shell
  profile) and restart Codex. The switcher only checks that the variable exists
  and fails with a hint when it is missing, because a child process cannot
  persist an environment variable.
- `top_level` sets extra top-level keys while the provider is active.
- `model_catalog` points at a file under `~/.codex/model-catalogs/` and is
  exposed as `model_catalog_json`.
- `features` toggles keys under `[features]`.

On `--switch`, the target profile is applied and every profile-managed key is
removed first, so the previous provider's model, context window, auth mode,
token or `env_key` line, catalog, and feature flags never leak into the next
provider. Providers without a profile are switched with all profile-managed
settings cleared and a warning. `codex_api -l` shows the configured model, and
`codex_api -c` shows the active model, context window, and `env_key` state.

The installer merges the template into the local file without overwriting
existing entries, copies the bundled catalogs into `~/.codex/model-catalogs/`,
and preserves the active provider. Re-running the installer while a
`bearer_token` provider is active drops its token, so run `codex_api --switch`
again afterwards.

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
