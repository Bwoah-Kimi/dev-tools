#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODULE_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
REPO_ROOT="$(cd "${MODULE_ROOT}/../.." && pwd)"

# shellcheck source=/dev/null
source "${REPO_ROOT}/shared/install_common.sh"

HOME_DIR="${HOME:?HOME must be set}"
CODEX_DIR="${HOME_DIR}/.codex"
BIN_DIR="${HOME_DIR}/.local/bin"
TARGET_SCRIPT="${BIN_DIR}/codex_api"
TARGET_AUTH_LIST="${CODEX_DIR}/auth_list.json"
TARGET_PROVIDER_MODELS="${CODEX_DIR}/provider_models.json"
TARGET_MODEL_CATALOGS="${CODEX_DIR}/model-catalogs"
TARGET_CONFIG="${CODEX_DIR}/config.toml"

print_step "Installing codex_api"
require_existing_dir "${CODEX_DIR}"
ensure_dir "${BIN_DIR}"

backup_file "${TARGET_SCRIPT}"
backup_file "${TARGET_AUTH_LIST}"
backup_file "${TARGET_PROVIDER_MODELS}"
backup_file "${TARGET_CONFIG}"

copy_file "${MODULE_ROOT}/bin/codex_api" "${TARGET_SCRIPT}"
normalize_line_endings "${TARGET_SCRIPT}"
set_executable "${TARGET_SCRIPT}"
PYTHON_BIN="$(find_python)"
"${PYTHON_BIN}" "${MODULE_ROOT}/lib/merge_json_template.py" \
    "${TARGET_AUTH_LIST}" \
    "${MODULE_ROOT}/templates/codex/auth_list.json"

"${PYTHON_BIN}" "${MODULE_ROOT}/lib/merge_json_template.py" --deep \
    "${TARGET_PROVIDER_MODELS}" \
    "${MODULE_ROOT}/templates/codex/provider_models.json"

ensure_dir "${TARGET_MODEL_CATALOGS}"
cp -R "${MODULE_ROOT}/templates/codex/model-catalogs/." "${TARGET_MODEL_CATALOGS}/"

"${PYTHON_BIN}" "${MODULE_ROOT}/lib/merge_codex_config.py" \
    "${TARGET_CONFIG}" \
    "${MODULE_ROOT}/templates/codex/config.providers.toml"

printf 'Installed: %s\n' "${TARGET_SCRIPT}"
printf 'Merged auth keys into: %s\n' "${TARGET_AUTH_LIST}"
printf 'Merged provider models into: %s\n' "${TARGET_PROVIDER_MODELS}"
printf 'Installed model catalogs into: %s\n' "${TARGET_MODEL_CATALOGS}"
printf 'Note: existing API keys were preserved; new entries use placeholder values\n'
printf 'Merged helper-managed providers into: %s\n' "${TARGET_CONFIG}"
