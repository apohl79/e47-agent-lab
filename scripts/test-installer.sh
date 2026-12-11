#!/usr/bin/env bash

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TEST_ROOT="$(mktemp -d)"
trap 'rm -rf "$TEST_ROOT"' EXIT

FAKE_BIN="${TEST_ROOT}/bin"
TEST_HOME="${TEST_ROOT}/home"
LOG_FILE="${TEST_ROOT}/host.log"
mkdir -p "$FAKE_BIN" "$TEST_HOME"

FAKE_HOST="${FAKE_BIN}/fake-host"
cat >"$FAKE_HOST" <<'EOF'
#!/usr/bin/env bash
printf '%s %s\n' "$(basename "$0")" "$*" >>"$E47_INSTALLER_TEST_LOG"
EOF
chmod +x "$FAKE_HOST"
ln -s "$FAKE_HOST" "${FAKE_BIN}/xkodr"
ln -s "$FAKE_HOST" "${FAKE_BIN}/claude"
ln -s "$FAKE_HOST" "${FAKE_BIN}/codex"

# Most cases exercise target selection without downloading a runtime.
for command in node npm; do
    printf '#!/usr/bin/env bash\nexit 0\n' >"${FAKE_BIN}/${command}"
    chmod +x "${FAKE_BIN}/${command}"
done

run_installer() {
    : >"$LOG_FILE"
    env \
        HOME="$TEST_HOME" \
        XDG_CACHE_HOME="${TEST_ROOT}/cache" \
        XDG_CONFIG_HOME="${TEST_ROOT}/config" \
        XDG_DATA_HOME="${TEST_ROOT}/data" \
        XKODR_HOME="${TEST_ROOT}/xkodr" \
        E47_INSTALLER_TEST_LOG="$LOG_FILE" \
        PATH="${FAKE_BIN}:${PATH}" \
        bash "${REPO_ROOT}/install.sh" "$@" --source "$REPO_ROOT" \
        >"${TEST_ROOT}/stdout.log" 2>"${TEST_ROOT}/stderr.log"
}

assert_logged() {
    local expected="$1"
    if ! grep -Fq "$expected" "$LOG_FILE"; then
        printf 'Expected installer log to contain: %s\n' "$expected" >&2
        cat "$LOG_FILE" >&2
        exit 1
    fi
}

assert_host_not_logged() {
    local host="$1"
    if grep -Eq "^${host} " "$LOG_FILE"; then
        printf 'Expected installer not to invoke %s\n' "$host" >&2
        cat "$LOG_FILE" >&2
        exit 1
    fi
}

# A failed bootstrap must stop before any plugin removal or installation.
printf '#!/usr/bin/env bash\nexit 1\n' >"${FAKE_BIN}/node"
printf '#!/usr/bin/env bash\nexit 22\n' >"${FAKE_BIN}/curl"
chmod +x "${FAKE_BIN}/curl"
if run_installer; then
    printf 'Expected missing runtime and failed download to fail installation.\n' >&2
    exit 1
fi
test ! -s "$LOG_FILE"
grep -Fq 'Node.js download failed' "${TEST_ROOT}/stderr.log"
test -z "$(find "${TEST_HOME}/.local/share/e47-node" -name '.download.*' -print)"

# Reject a corrupt download without extracting it or touching plugins.
cat >"${FAKE_BIN}/curl" <<'EOF'
#!/usr/bin/env bash
while [ "$#" -gt 0 ]; do
    if [ "$1" = "-o" ]; then printf 'corrupt archive\n' >"$2"; exit 0; fi
    shift
done
exit 1
EOF
if run_installer; then
    printf 'Expected a corrupt runtime archive to fail installation.\n' >&2
    exit 1
fi
test ! -s "$LOG_FILE"
grep -Fq 'Node.js checksum mismatch' "${TEST_ROOT}/stderr.log"
test -z "$(find "${TEST_HOME}/.local/share/e47-node" -name '.download.*' -print)"

# Never replace an unrelated runtime launcher to bootstrap a dependency.
mkdir -p "${TEST_HOME}/.local/bin"
printf 'user node\n' >"${TEST_HOME}/.local/bin/node"
if run_installer; then
    printf 'Expected an unmanaged Node.js launcher to block bootstrap.\n' >&2
    exit 1
fi
test ! -s "$LOG_FILE"
grep -Fq 'Refusing to replace' "${TEST_ROOT}/stderr.log"
grep -Fxq 'user node' "${TEST_HOME}/.local/bin/node"
rm "${TEST_HOME}/.local/bin/node"

# Opt in to the real, checksum-verified download (also exercised by Linux CI).
if [ "${E47_INSTALLER_TEST_DOWNLOAD:-0}" = 1 ]; then
    rm "${FAKE_BIN}/curl"
    run_installer
    runtime_bin="${TEST_HOME}/.local/bin"
    test -L "${runtime_bin}/node"
    test -L "${runtime_bin}/npm"
    test -L "${runtime_bin}/npx"
    test "$("${runtime_bin}/node" --version)" = v22.24.0
    PATH="${runtime_bin}:${PATH}" "${runtime_bin}/npm" --version
    assert_logged "xkodr plugin add inline-discussion@e47"

    # A cached runtime works offline even when the caller's Node is too old.
    printf '#!/usr/bin/env bash\nexit 22\n' >"${FAKE_BIN}/curl"
    chmod +x "${FAKE_BIN}/curl"
    run_installer
    assert_logged "xkodr plugin add inline-discussion@e47"
    if grep -Fq 'Downloading user-local Node.js' "${TEST_ROOT}/stderr.log"; then
        printf 'Expected the cached Node.js runtime to be reused.\n' >&2
        exit 1
    fi
fi

# Uninstallation does not need Node.js or attempt a download.
run_installer uninstall
assert_logged "xkodr plugin remove reviewers@e47"
printf '#!/usr/bin/env bash\nexit 0\n' >"${FAKE_BIN}/node"

# Xkodr is the sole implicit target even when all three CLIs are available.
run_installer
assert_logged "xkodr plugin add reviewers@e47"
assert_logged "xkodr plugin add inline-discussion@e47"
assert_logged "xkodr plugin add project-context-curator@e47"
assert_logged "xkodr plugin add matrix@e47"
assert_logged "xkodr plugin remove signal@e47"
assert_logged "xkodr plugin remove matrix@e47"
assert_host_not_logged claude
assert_host_not_logged codex

# Claude Code and Codex require their explicit command-line selectors.
run_installer --claude
assert_logged "claude plugin install reviewers@e47"
assert_logged "claude plugin install auto-compaction@e47"
assert_host_not_logged xkodr
assert_host_not_logged codex

run_installer --codex
assert_logged "codex plugin add reviewers@e47"
assert_logged "codex plugin add project-context-curator@e47"
assert_host_not_logged xkodr
assert_host_not_logged claude

# Exercise the Git Bash branch without requiring symlink privileges.
cat >"${FAKE_BIN}/uname" <<'EOF'
#!/usr/bin/env bash
echo MINGW64_NT
EOF
cat >"${FAKE_BIN}/cygpath" <<'EOF'
#!/usr/bin/env bash
printf '%s\n' "$2"
EOF
chmod +x "${FAKE_BIN}/uname" "${FAKE_BIN}/cygpath"
# Do not replace an existing Unix launcher during the platform simulation.
TEST_HOME="${TEST_ROOT}/windows home"
mkdir -p "$TEST_HOME"
run_installer
launcher="${TEST_HOME}/.local/bin/inline-discussion"
test -f "$launcher" && test ! -L "$launcher"
grep -Fq '@rem e47-managed-cli-launcher' "${launcher}.cmd"
# The existing tool's usage path exits 1.
if "$launcher" --help >"${TEST_ROOT}/tool-help.log" 2>&1; then
    printf 'Expected the tool usage exit status (1).\n' >&2
    exit 1
else
    test "$?" -eq 1
fi
grep -Fq 'Usage:' "${TEST_ROOT}/tool-help.log"
# Reinstallation must recognize its own launchers.
run_installer --codex
grep -Fq '# e47-managed-cli-launcher' "$launcher"
run_installer uninstall
test ! -e "$launcher"
test ! -e "${launcher}.cmd"

# Keep unrelated user launchers on both installation and removal.
printf 'user tool\n' >"$launcher"
printf 'user cmd\n' >"${launcher}.cmd"
run_installer
grep -Fxq 'user tool' "$launcher"
grep -Fxq 'user cmd' "${launcher}.cmd"
run_installer uninstall
grep -Fxq 'user tool' "$launcher"
grep -Fxq 'user cmd' "${launcher}.cmd"

# Dangling symlinks must not bypass Windows launcher ownership checks.
outside_launcher="${TEST_ROOT}/outside-launcher"
outside_cmd="${TEST_ROOT}/outside-launcher.cmd"
rm -f "$launcher" "${launcher}.cmd"
ln -s "$outside_launcher" "$launcher"
ln -s "$outside_cmd" "${launcher}.cmd"
run_installer
test -L "$launcher"
test -L "${launcher}.cmd"
test ! -e "$outside_launcher"
test ! -e "$outside_cmd"

printf 'Installer target tests passed.\n'
