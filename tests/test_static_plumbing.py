import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _readme_and_docs():
    """README.md plus the docs/*.md explainers it links to."""
    paths = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]
    return "\n".join(path.read_text() for path in paths)


class PlebPlumbingTests(unittest.TestCase):
    def test_account_names_follow_debian_policy_before_autologin_rendering(self):
        valid = ("a", "a-b_c0", "a" + "b" * 31)
        invalid = ("", "-starts-with-dash", "_service", "Upper", "a" + "b" * 32,
                   "name;command", "name\nkey=value")
        for name in valid:
            with self.subTest(valid=name):
                subprocess.run(
                    ["bash", "-c", '. lib/common.sh; validate_account_name "$1"',
                     "account-test", name],
                    cwd=ROOT, check=True, capture_output=True, text=True,
                )
        for name in invalid:
            with self.subTest(invalid=name):
                result = subprocess.run(
                    ["bash", "-c", '. lib/common.sh; validate_account_name "$1"',
                     "account-test", name],
                    cwd=ROOT, capture_output=True, text=True,
                )
                self.assertNotEqual(result.returncode, 0)
        autologin = (ROOT / "lib" / "autologin.sh").read_text()
        self.assertLess(
            autologin.index('validate_regular_account "$user"'),
            autologin.index('write_root "$AUTOLOGIN_CONF"'),
        )

    def test_session_account_must_be_a_regular_non_root_user(self):
        current = subprocess.run(
            ["id", "-un"], check=True, capture_output=True, text=True,
        ).stdout.strip()
        subprocess.run(
            ["bash", "-c", '. lib/common.sh; validate_regular_account "$1"',
             "account-test", current],
            cwd=ROOT, check=True, capture_output=True, text=True,
        )
        for name in ("root", "daemon", "no-such-pleb-account"):
            with self.subTest(name=name):
                result = subprocess.run(
                    ["bash", "-c",
                     '. lib/common.sh; validate_regular_account "$1"',
                     "account-test", name],
                    cwd=ROOT, capture_output=True, text=True,
                )
                self.assertNotEqual(result.returncode, 0)

    def test_no_test_inherits_the_live_pleb_root(self):
        needle = "PLEB_ROOT=" + "{ROOT"
        offenders = []
        for path in sorted((ROOT / "tests").glob("*.py")):
            if needle in path.read_text():
                offenders.append(str(path.relative_to(ROOT)))
        self.assertEqual(offenders, [])

    def test_services_publish_the_login_session_the_capture_guard_binds(self):
        # The capture backend is D-Bus activated and reads this from the
        # activation environment; without it a startx login is not lock-guarded.
        # It is published as soon as the locker holds its sleep inhibitor;
        # test_session_processes proves the order against the WM's launch.
        source = (ROOT / "bin/pleb-session").read_text()
        services = source[source.index("_pleb_start_locker() {"):]
        services = services[:services.index("\n}\n")]
        confirmed = services.index("PY_INHIBITOR\n", services.index("<<'PY_INHIBITOR'"))
        export = services.index('export PLEB_DESKTOP_SESSION_ID="${XDG_SESSION_ID:-}"')
        update = services.index("dbus-update-activation-environment --systemd", export)
        self.assertLess(confirmed, export)
        published = services[update:services.index("2>/dev/null", update)].split()
        self.assertIn("PLEB_DESKTOP_SESSION_ID", published)
        portal = (ROOT / "lib/capture_portal.py").read_text()
        self.assertIn("session_id=physical.get('PLEB_DESKTOP_SESSION_ID')", portal)

    def test_every_nested_test_session_turns_desktop_services_off(self):
        # A nested or VT test session inherits the operator terminal's
        # XDG_SESSION_ID, so under `auto` it would start a second locker that
        # reports LockedHint for the operator's own login session.
        lines = [line for line in (ROOT / "lib/test.sh").read_text().splitlines()
                 if '"$_T_ENTRY"' in line and "[ -x" not in line]
        self.assertEqual(len(lines), 3)
        for line in lines:
            with self.subTest(line=line.strip()):
                self.assertIn("PLEB_SESSION_SERVICES=off", line)

    def test_release_readers_name_the_neuronte_pin(self):
        common = (ROOT / "lib" / "common.sh").read_text()
        session = (ROOT / "bin" / "pleb-session").read_text()
        controlled = common.split('PLEB_RELEASE_CONTROLLED_KEYS="', 1)[1].split('"', 1)[0].split()
        reader = session.split('_pleb_release_vars="', 1)[1].split('"', 1)[0].split()
        # The session reader may omit a build-only pin, never add one the
        # release report and override guard do not know.
        self.assertLessEqual(set(reader), set(controlled))
        for name in ("NEURONTE_REPO", "NEURONTE_REF"):
            self.assertIn(name, controlled)
            self.assertIn(name, reader)

    def test_shell_scripts_parse(self):
        scripts = [
            "bin/pleb",
            "bin/pleb-session",
            *(str(p.relative_to(ROOT)) for p in sorted((ROOT / "lib").glob("*.sh"))),
            *(str(p.relative_to(ROOT)) for p in sorted((ROOT / "scripts").glob("*.sh"))),
        ]
        subprocess.run(["bash", "-n", *scripts], cwd=ROOT, check=True)

    def test_session_uses_arrays_for_desktop_forwarding(self):
        text = (ROOT / "bin" / "pleb-session").read_text()
        self.assertTrue(text.startswith("#!/usr/bin/env bash"))
        self.assertIn("DESKTOP_ARGS=(", text)
        self.assertIn("KILIX_DESKTOP_COMMAND=$KILIX_DESKTOP_COMMAND", text)
        self.assertIn("KILIX_DESKTOP_NAME=$KILIX_DESKTOP_NAME", text)
        self.assertIn("KILIX_DESKTOP_FLAVOR=$KILIX_DESKTOP_FLAVOR", text)
        self.assertIn("KILIX_CAP_AUTO_INSTALL=$KILIX_CAP_AUTO_INSTALL", text)
        self.assertIn("KILIX_CAP_DIR=$KILIX_CAP_DIR", text)
        self.assertIn("KILIX_CAP_REPO=$KILIX_CAP_REPO", text)
        self.assertIn("KILIX_CAP_REF=$KILIX_CAP_REF", text)
        self.assertIn(
            "KILIX_CAP_TRUST_EXISTING_CHECKOUT=$KILIX_CAP_TRUST_EXISTING_CHECKOUT",
            text,
        )
        self.assertIn(
            "KILIX_CAP_ALLOW_MUTABLE_REF=$KILIX_CAP_ALLOW_MUTABLE_REF",
            text,
        )
        for name in (
            "KILIX_TUI_UTILS_AUTO_INSTALL",
            "KILIX_TUI_UTILS_DIR",
            "KILIX_TUI_UTILS_REPO",
            "KILIX_TUI_UTILS_REF",
            "KILIX_TUI_UTILS_TRUST_EXISTING_CHECKOUT",
            "KILIX_TUI_UTILS_ALLOW_MUTABLE_REF",
            "KILIX_LAND_DESKTOP_AUTO_INSTALL",
            "KILIX_LAND_DESKTOP_DIR",
            "KILIX_LAND_DESKTOP_REPO",
            "KILIX_LAND_DESKTOP_REF",
            "KILIX_LAND_DESKTOP_TRUST_EXISTING_CHECKOUT",
            "KILIX_LAND_DESKTOP_ALLOW_MUTABLE_REF",
            "KILIX_LAND_DESKTOP_ASSETS",
            "KILIX_LAND_DESKTOP_CONFIG_HOME",
            "KILIX_LAND_DESKTOP_EXTERNAL_APPS",
            "KILIX_LAND_DESKTOP_AUDIO",
        ):
            self.assertIn(f"{name}=${name}", text)
        self.assertIn("KILIX_REF=$KILIX_REF", text)
        self.assertIn("KILIX_ALLOW_MUTABLE_REF=$KILIX_ALLOW_MUTABLE_REF", text)
        self.assertIn("KILIX95_REF=$KILIX95_REF", text)
        self.assertIn("KILIX95_ALLOW_MUTABLE_REF=$KILIX95_ALLOW_MUTABLE_REF", text)
        self.assertIn("KILIX95_ALLOW_UNPINNED_INSTALL=$KILIX95_ALLOW_UNPINNED_INSTALL", text)
        self.assertIn("GPU_TERMINAL_SOURCE_HOME=$GPU_TERMINAL_SOURCE_HOME", text)
        self.assertIn("GPU_TERMINAL_SETTINGS_FILE=$GPU_TERMINAL_SETTINGS_FILE", text)
        self.assertIn("PLEB_DATA_HOME=$PLEB_DATA_HOME", text)
        self.assertIn("KILIX_DATA_HOME=$KILIX_DATA_HOME", text)
        self.assertIn("KILIX_BUILD_DIRECTORY=$KILIX_BUILD_DIRECTORY", text)
        self.assertIn("KILIX95_DATA_HOME=$KILIX95_DATA_HOME", text)
        for name in (
            "KILIX_CONFIG_HOME",
            "KILIX_STATE_DIRECTORY",
            "KILIX_CACHE_HOME",
            "KILIX_SESSION_HOME",
            "KILIX_PREBUILT_HOME",
            "KILIX95_CONFIG_HOME",
            "KILIX95_STATE_HOME",
            "KILIX95_CACHE_HOME",
            "KILIX95_SESSION_HOME",
        ):
            self.assertIn(f"{name}=${name}", text)
        self.assertIn("KILIX_DESKTOP_DIR=$KILIX_DESKTOP_DIR", text)
        self.assertNotIn("DESKTOP_CMD=", text)
        self.assertIn("none|off|disabled) return 1", text)

    def test_source_and_storage_roots_are_separate_and_session_logs_are_private(self):
        common = (ROOT / "lib" / "common.sh").read_text()
        session = (ROOT / "bin" / "pleb-session").read_text()
        readme = _readme_and_docs()
        for text in (common, session):
            self.assertIn('${GPU_TERMINAL_SOURCE_HOME:-$HOME/.local/gpu_terminal/sources}', text)
            self.assertIn('${GPU_TERMINAL_HOME:-$HOME/.local/gpu_terminal}', text)
            self.assertIn('$GPU_TERMINAL_SOURCE_HOME/kilix', text)
            self.assertIn(
                '$GPU_TERMINAL_SOURCE_HOME/kilix-desktops/kilix-95', text)
        self.assertIn('chmod 0600 -- "$PLEB_LOG"', session)
        self.assertIn('mv -- "$PLEB_LOG" "$PLEB_LOG.1"', session)
        self.assertIn("`GPU_TERMINAL_SOURCE_HOME`", readme)

    def test_kilix95_requirement_follows_provider(self):
        checks = [
            ("external", "kilix95_required"),
            ("xp", "kilix95_required"),
            ("kilix-xp", "kilix95_required"),
            ("command", "! kilix95_required"),
            ("cap", "! kilix95_required"),
            ("tui", "! kilix95_required"),
            ("land", "! kilix95_required"),
            ("none", "! kilix95_required"),
            ("builtin", "! kilix95_required"),
        ]
        for provider, predicate in checks:
            with self.subTest(provider=provider):
                cmd = (
                    ". lib/common.sh; "
                    "PLEB_DESKTOP=1; "
                    f"KILIX_DESKTOP_PROVIDER={provider}; "
                    f"{predicate}"
                )
                subprocess.run(["bash", "-c", cmd], cwd=ROOT, check=True)

    def test_provider_none_disables_desktop_even_when_desktop_requested(self):
        cmd = (
            ". lib/common.sh; "
            "PLEB_DESKTOP=1; "
            "KILIX_DESKTOP_PROVIDER=none; "
            "! desktop_enabled"
        )
        subprocess.run(["bash", "-c", cmd], cwd=ROOT, check=True)

    def test_install_clone_branches_use_arrays(self):
        text = (ROOT / "lib" / "install.sh").read_text()
        self.assertIn("local -a clone_args=()", text)
        self.assertIn('git clone "${clone_args[@]}" "$KILIX_REPO"', text)
        self.assertIn('git clone "${clone_args[@]}" "$KILIX95_REPO"', text)
        self.assertNotIn("${KILIX_BRANCH:+", text)
        self.assertNotIn("${KILIX95_BRANCH:+", text)

    def test_update_explicit_branches_are_checked_out_before_merge(self):
        text = (ROOT / "lib" / "update.sh").read_text()
        self.assertIn('checkout "$KILIX_BRANCH"', text)
        self.assertIn('checkout --track -b "$KILIX_BRANCH"', text)
        self.assertIn('checkout "$KILIX95_BRANCH"', text)
        self.assertIn('checkout --track -b "$KILIX95_BRANCH"', text)

    def test_kilix_parent_moves_are_nonrecursive_then_reconciled(self):
        common = (ROOT / "lib" / "common.sh").read_text()
        install = (ROOT / "lib" / "install.sh").read_text()
        update = (ROOT / "lib" / "update.sh").read_text()
        self.assertIn('-c submodule.recurse=false checkout --detach', common)
        self.assertIn('config --local --type=bool submodule.recurse true', common)
        self.assertIn('submodule update --init --recursive', common)
        self.assertIn('reconcile_kilix_submodules "$KILIX_DIR"', install)
        self.assertIn('reconcile_kilix_submodules "$KILIX_DIR"', update)
        self.assertIn('-c submodule.recurse=false', update)

    def test_update_moves_pleb_itself_last_and_reversibly(self):
        common = (ROOT / "lib" / "common.sh").read_text()
        update = (ROOT / "lib" / "update.sh").read_text()
        readme = _readme_and_docs()
        load_surface = (
            common.split("PLEB_RELEASE_CONTROLLED_KEYS=", 1)[1].split("\n", 1)[0]
            + common.split("vars=", 1)[1].split("\n", 1)[0]
        )
        for name in (
            "PLEB_DIR",
            "PLEB_REPO",
            "PLEB_BRANCH",
            "PLEB_REF",
            "PLEB_ALLOW_MUTABLE_REF",
            "PLEB_SELF_UPDATE",
        ):
            # Both halves matter: a default the CLI derives, and a name the
            # session env file is allowed to supply.
            self.assertIn(f'{name}="${{{name}:-', common)
            self.assertIn(name, load_surface)
        self.assertIn(
            'checkout_fetched_ref "$PLEB_ROOT" "$PLEB_REF" "pleb" PLEB_REF', update)
        self.assertIn('merge --ff-only "origin/$current"', update)
        self.assertIn("_pleb_self_update_runnable", update)
        self.assertIn("_pleb_self_update_restore", update)
        # Preconditions up front, the move itself after the component
        # transaction has committed, and nothing but the restart offer after.
        prepare = update.index("_prepare_pleb_self_update\n")
        commit = update.index("_update_transaction_commit\n", prepare)
        move = update.index("    _update_pleb_self\n", commit)
        restart = update.index("_offer_restart", move)
        self.assertLess(commit, move)
        self.assertLess(move, restart)
        self.assertIn("PLEB_SELF_UPDATE=0", readme)

    def test_the_present_marker_is_written_after_the_copy(self):
        update = (ROOT / "lib/update.sh").read_text()
        start = update.index("_snapshot_update_path()")
        end = update.index("_restore_update_path()", start)
        snapshot = update[start:end]
        self.assertLess(
            snapshot.index('cp -a -- "$path"'),
            snapshot.index(': >"$_UPDATE_TXN_DIR/$key.present"'),
        )
        self.assertGreaterEqual(snapshot.count("|| die"), 2)

    def test_the_rollback_submodule_set_is_not_hard_coded(self):
        update = (ROOT / "lib/update.sh").read_text()
        start = update.index("_update_transaction_begin()")
        end = update.index("_update_transaction_commit()", start)
        transaction = update[start:end]
        for path in (
            "third_party/kitty-frame-presenter",
            "third_party/kilix-content",
            "third_party/kitty-pty-broker",
        ):
            self.assertNotIn(path, transaction)
        self.assertIn("HEAD:.gitmodules", update)
        self.assertIn("$_UPDATE_TXN_DIR/submodules", transaction)

    def test_the_refusal_never_advises_removal(self):
        removal_advice = "remove those " + "changes"
        for directory in (ROOT / "lib", ROOT / "bin"):
            for path in directory.iterdir():
                if path.is_file():
                    text = path.read_text()
                    self.assertNotIn(removal_advice, text)
                    for line in text.splitlines():
                        if "refus" in line.lower():
                            self.assertNotIn("remove", line.lower())

        destructive_git = b"git " + b"clean"
        tracked = subprocess.check_output(
            ["git", "ls-files", "-z"], cwd=ROOT
        ).split(b"\0")
        offenders = []
        for relative in tracked:
            if not relative:
                continue
            if destructive_git in (ROOT / relative.decode()).read_bytes():
                offenders.append(relative.decode())
        self.assertEqual(offenders, [])

    def test_destructive_checkout_moves_recheck_cleanliness_adjacent_to_the_move(self):
        update = (ROOT / "lib/update.sh").read_text()
        restore_start = update.index("_restore_checkout_position()")
        restore_end = update.index("_deinit_new_kilix_submodule()", restore_start)
        self_restore_start = update.index("_pleb_self_update_restore()")
        self_restore_end = update.index("_pleb_self_update_runnable()", self_restore_start)
        self_update_start = update.index("_update_pleb_self()")
        self_update_end = update.index("_kilix_go_ok_script()", self_update_start)
        self.assertIn(
            '_assert_still_clean "$dir" "$key"',
            update[restore_start:restore_end],
        )
        self.assertIn(
            '_assert_still_clean "$PLEB_ROOT" pleb',
            update[self_restore_start:self_restore_end],
        )
        self.assertGreaterEqual(
            update[self_update_start:self_update_end].count(
                "_preserve_pleb_before_move"
            ),
            3,
        )
        preserve_move_start = update.index("_preserve_pleb_before_move()")
        preserve_move_end = update.index(
            "_restore_pleb_preservations_after_success()", preserve_move_start
        )
        self.assertIn(
            '_assert_still_clean "$PLEB_ROOT" pleb',
            update[preserve_move_start:preserve_move_end],
        )

    def test_update_preservation_precedes_forward_and_rollback_mutations(self):
        preserve = (ROOT / "lib" / "preserve.sh").read_text()
        update = (ROOT / "lib" / "update.sh").read_text()
        begin_start = update.index("_update_transaction_begin()")
        begin_end = update.index("_restore_transaction_preservations_after_success()")
        begin = update[begin_start:begin_end]
        self.assertLess(
            begin.index("_record_checkout_preservation"),
            begin.index("_UPDATE_TXN_ACTIVE=1"),
        )
        self.assertLess(
            begin.index("fsync_update_record"),
            begin.index("_UPDATE_TXN_ACTIVE=1"),
        )
        self.assertLess(
            begin.index("_prepare_recorded_preservation"),
            begin.index("_begin_kilix_engine_mutation"),
        )
        rollback_start = update.index("_update_transaction_rollback()")
        rollback_end = update.index("_update_cleanup()", rollback_start)
        rollback = update[rollback_start:rollback_end]
        self.assertLess(
            rollback.index("_preserve_before_forced_restore"),
            rollback.index("_deinit_new_kilix_submodule"),
        )
        self.assertIn("MANIFEST.sha256", preserve)
        self.assertIn("STATUS", preserve)
        self.assertIn("verify_snapshot(temporary)", preserve)
        self.assertIn("fsync_tree(temporary)", preserve)
        self.assertIn("_PLEB_PRESERVE_MAX_BYTES=1073741824", preserve)
        self.assertIn("_PLEB_PRESERVE_KEEP=10", preserve)

    def test_preserve_only_flag_is_implemented_and_documented(self):
        cli = (ROOT / "bin" / "pleb").read_text()
        update = (ROOT / "lib" / "update.sh").read_text()
        readme = _readme_and_docs()
        recovery = (ROOT / "docs" / "RECOVERY.md").read_text()
        for text in (cli, update, readme, recovery):
            self.assertIn("--preserve-only", text)
        self.assertIn("_preserve_only_update_checkouts", update)
        self.assertIn("sha256sum -c MANIFEST.sha256", recovery)
        self.assertIn(".from-<short-sha>", readme)
        self.assertIn(".local", readme)

    def test_release_hop_flags_are_implemented_and_documented(self):
        update = (ROOT / "lib/update.sh").read_text()
        closure = (ROOT / "lib/closure.sh").read_text()
        cli = (ROOT / "bin/pleb").read_text()
        readme = _readme_and_docs()
        recovery = (ROOT / "docs/RECOVERY.md").read_text()
        for flag in ("--show", "--to", "--latest", "--dry-run", "--rollback"):
            for text in (update, cli, readme):
                self.assertIn(flag, text)
        self.assertIn("--offline", update)
        self.assertIn("--offline", closure)
        self.assertIn("--rollback", recovery)
        self.assertIn("PLEB_CLOSURE_SYSTEM", (ROOT / "lib/common.sh").read_text())
        self.assertIn("PLEB_CLOSURE_SYSTEM", (ROOT / "bin/pleb-session").read_text())

    def test_pinned_component_moves_are_reported_and_downgrades_shouted(self):
        common = (ROOT / "lib" / "common.sh").read_text()
        install = (ROOT / "lib" / "install.sh").read_text()
        update = (ROOT / "lib" / "update.sh").read_text()
        changelog = (ROOT / "CHANGELOG.md").read_text()
        self.assertIn("announce_component_move()", common)
        self.assertIn("merge-base --is-ancestor", common)
        self.assertIn("DOWNGRADE", common)
        self.assertIn("PLEB_ENV_ORIGIN", common)
        self.assertIn("_pleb_value_origin", common)
        # Every pinned checkout names the variable that chose its ref, or the
        # report cannot say who decided the move.
        for text in (install, update):
            for line in text.splitlines():
                if "checkout_fetched_ref " in line and "()" not in line:
                    self.assertRegex(
                        line.strip(), r'"\s+[A-Z0-9_]+(?:\s+_[a-z0-9_]+)?$'
                    )
        self.assertIn("DOWNGRADE", changelog)

    def test_update_refreshes_installed_voice_without_ever_installing_it(self):
        install = (ROOT / "lib" / "install.sh").read_text()
        update = (ROOT / "lib" / "update.sh").read_text()
        readme = _readme_and_docs()
        self.assertIn("refresh_kilix_voice()", install)
        self.assertIn("refresh_kilix_voice", update)
        # The laziness is the point: no installed tools, no installer run.
        self.assertIn('[ ! -x "$KILIX_VOICE_TTS_BIN" ]', install)
        self.assertIn("an update never installs it", install)
        self.assertIn("args=(--without-dictation)", install)
        self.assertIn("41 MB", install)
        self.assertIn("lazily installed", readme)

    def test_update_rebuilds_or_fails_stale_fork(self):
        text = (ROOT / "lib" / "update.sh").read_text()
        self.assertIn("PLEBIAN_OS_BUILD_KILIX_FORK", text)
        self.assertIn("PLEBIAN_OS_KILIX_GO_MIN_VERSION", text)
        self.assertIn("PLEBIAN_OS_KILIX_GO_VERSION", text)
        self.assertIn("PLEBIAN_OS_KILIX_GO_SHA256_AMD64", text)
        self.assertIn("PLEBIAN_OS_KILIX_GO_SHA256_ARM64", text)
        self.assertIn("scripts/install-go.sh", text)
        self.assertIn("ensure_kilix_build_deps", text)
        self.assertIn("$KILIX_STATE_DIRECTORY/fork-built-ref", text)
        self.assertIn("$PLEB_STATE_HOME/kilix-fork-built-ref", text)
        self.assertIn("legacy-fork-stamp", text)
        self.assertNotIn("$KILIX_DIR/.kilix-fork-built-ref", text)
        self.assertIn("$KILIX_BUILD_DIRECTORY/current/source-id", text)
        self.assertIn("_verify_kilix_fork_build", text)
        self.assertIn('"$KILIX_DIR/kilix" --build || die "kilix fork build failed"', text)
        self.assertNotIn("fork build failed — keeping the previous engine binary", text)

    def test_pinned_pty_manager_is_installed_and_transactional(self):
        common = (ROOT / "lib" / "common.sh").read_text()
        install = (ROOT / "lib" / "install.sh").read_text()
        update = (ROOT / "lib" / "update.sh").read_text()
        self.assertIn("KILIX_PTY_BROKER_BUILD=", common)
        self.assertIn("install_pty_broker()", install)
        self.assertIn('"$KILIX_DIR/kilix" pty --install-only', install)
        self.assertIn("third_party/kitty-pty-broker", install)
        self.assertIn('${PLEB_DEFER_PTY_BROKER:-0}', install)
        self.assertIn("_write_kilix_submodule_map committed", update)
        self.assertIn(
            '"$KILIX_PTY_BROKER_BUILD" kilix-pty-broker-build', update)
        self.assertIn("install_pty_broker", update)

    def test_voice_defaults_to_the_available_read_aloud_closure(self):
        install = (ROOT / "lib" / "install.sh").read_text()
        readme = _readme_and_docs()
        changelog = (ROOT / "CHANGELOG.md").read_text()
        recovery = (ROOT / "docs" / "RECOVERY.md").read_text()
        self.assertIn('${PLEB_INSTALL_VOICE_MODEL:-0}', install)
        self.assertNotIn('${PLEB_INSTALL_VOICE_MODEL:-1}', install)
        self.assertIn('voice install --without-dictation', install)
        self.assertIn('if [ "$policy" = 1 ]', install)
        self.assertIn("no read-aloud-only fallback was selected", install)
        for text in (readme, changelog, recovery):
            self.assertIn("PLEB_INSTALL_VOICE_MODEL=0", text)
            self.assertIn("PLEB_INSTALL_VOICE_MODEL=1", text)
            self.assertIn("read-aloud", text)
        self.assertIn("returns nonzero", readme)
        self.assertIn("never silently accepted", changelog)
        self.assertIn("does not retry as read-aloud-only", recovery)

    def test_standalone_voice_dependencies_include_archive_extraction(self):
        command = r"""
set -euo pipefail
. lib/common.sh
. lib/install.sh
_install_missing_apt_packages() {
    shift
    printf '%s\n' "$@"
}
ensure_system_deps
"""
        result = subprocess.run(
            ["bash", "-c", command], cwd=ROOT, text=True,
            capture_output=True, check=True,
        )
        self.assertIn("unzip", result.stdout.splitlines())
        # xinit only recommends an X server; standalone installs use
        # --no-install-recommends and otherwise leave LightDM unable to start.
        self.assertIn("xserver-xorg", result.stdout.splitlines())
        # PDF Conversion deliberately does not depend on uv; Debian's venv
        # package supplies its isolated pip runtime even when an OS release
        # also installs uv as system tooling.
        self.assertIn("python3-venv", result.stdout.splitlines())

    def test_install_prepares_the_catalog_pinned_pdf_viewer(self):
        common = (ROOT / "lib" / "common.sh").read_text()
        install = (ROOT / "lib" / "install.sh").read_text()
        readme = _readme_and_docs()
        self.assertIn("KILIX_PDF_VIEWER_BIN=", common)
        self.assertIn("KILIX_PDF_CORE_BIN=", common)
        self.assertIn("install_kilix_pdf_viewer()", install)
        self.assertIn('"$KILIX_DIR/kilix" pdf-view --install-only', install)
        self.assertIn('[ -x "$KILIX_PDF_VIEWER_BIN" ]', install)
        self.assertIn('[ -x "$KILIX_PDF_CORE_BIN" ]', install)
        amp = install.index("    install_kilix_amp\n")
        viewer = install.index("    install_kilix_pdf_viewer\n", amp)
        self.assertLess(amp, viewer)
        self.assertIn("complete CPU path", readme)
        self.assertIn("checksum-verified `uv`", readme)

    def test_update_restart_uses_transient_systemd_unit(self):
        text = (ROOT / "lib" / "update.sh").read_text()
        self.assertIn("systemd-run", text)
        self.assertIn("pleb-restart-lightdm-$$", text)
        self.assertIn("systemctl stop \"$svc\" --no-block", text)
        self.assertIn("systemctl kill -s KILL \"$svc\"", text)
        self.assertIn("systemctl start \"$svc\"", text)

    def test_update_delegates_the_complete_build_manifest_to_kilix(self):
        text = (ROOT / "lib" / "install.sh").read_text()
        update = (ROOT / "lib" / "update.sh").read_text()
        self.assertIn('$KILIX_DIR/scripts/install-build-deps.sh', text)
        self.assertGreaterEqual(text.count('"$installer" --verify'), 2)
        self.assertIn('${PLEB_SKIP_DEPS:-0}', text)
        self.assertIn("libxxhash", text)
        for stale_pkg in ("libxxhash-dev", "libx11-dev", "python3-dev"):
            self.assertNotIn(stale_pkg, text)
        verify = update.index("ensure_kilix_build_deps")
        build = update.index('"$KILIX_DIR/kilix" --build', verify)
        self.assertLess(verify, build)

    def test_standalone_install_owns_validated_wallpaper_but_managed_os_skips_it(self):
        install = (ROOT / "lib" / "install.sh").read_text()
        validator = (ROOT / "scripts" / "validate-artwork.py").read_text()
        self.assertIn("install_standalone_pleb_wallpaper", install)
        self.assertIn('${PLEBIAN_OS_MANAGED_INSTALL:-0}', install)
        self.assertIn("$KILIX_DESKTOP_DIR", install)
        self.assertNotIn('$KILIX_DATA_HOME/desktop', install)
        self.assertNotIn('$KILIX95_DATA_HOME/desktop', install)
        self.assertIn("os.link(temporary, state_path, follow_symlinks=False)", install)
        self.assertIn("WALLPAPER_SHA256", validator)
        self.assertIn("validate_png", validator)

    def test_recovery_doc_has_stable_install_and_help_contract(self):
        common = (ROOT / "lib" / "common.sh").read_text()
        install = (ROOT / "lib" / "install.sh").read_text()
        readme = _readme_and_docs()
        recovery = (ROOT / "docs" / "RECOVERY.md").read_text()
        changelog = (ROOT / "CHANGELOG.md").read_text()
        stable = "/usr/local/share/doc/pleb/RECOVERY.md"
        self.assertIn(f"PLEB_RECOVERY_DOC_DST:-{stable}", common)
        self.assertGreaterEqual(install.count("install_recovery_document"), 2)
        self.assertIn("install -D -m 0644", install)
        self.assertIn('"$PLEB_RECOVERY_DOC_DST"', install)
        self.assertIn(
            '"$XSESSION_DST" "$SESSION_BIN_DST" "$PLEB_RECOVERY_DOC_DST"',
            install,
        )
        self.assertIn("sudo /usr/local/sbin/plebian-os-install-deps", recovery)
        self.assertIn("sudo apt-get update", recovery)
        self.assertIn("sudo apt-get install libxxhash-dev", recovery)
        self.assertIn("complete, release-matched Kilix build", recovery)
        packages, source = recovery.split("## Failed frontend", 1)
        for step in ("fresh installation of 0.2.4", "sudo dpkg --configure -a",
                     "sudo apt install --reinstall PACKAGE", "Restore lost data",
                     "no package rollback command"):
            self.assertIn(step, packages)
        self.assertNotIn("pleb update --rollback", packages)
        self.assertIn("--prepare-offline-voice", source)
        self.assertIn("/usr/share/plebian-os/kilix-voice.bundle", source)
        self.assertIn(stable, changelog)

    def test_screen_size_passthrough_and_new_env_knobs_are_documented(self):
        cli = (ROOT / "bin" / "pleb").read_text()
        common = (ROOT / "lib" / "common.sh").read_text()
        readme = _readme_and_docs()
        self.assertIn("screen-size|font-size)", cli)
        self.assertIn('"$KILIX_DEFAULT" screen-size "$@"', cli)
        self.assertIn("KILIX_PREBUILT_VERSION", common)
        self.assertIn("KILIX_PREBUILT_SHA256", common)
        self.assertIn("PLEB_SKIP_DEPS", readme)
        self.assertIn("pleb screen-size larger", readme)

    def test_shared_chrome_settings_and_widget_tools_are_installed(self):
        cli = (ROOT / "bin" / "pleb").read_text()
        common = (ROOT / "lib" / "common.sh").read_text()
        install = (ROOT / "lib" / "install.sh").read_text()
        readme = _readme_and_docs()
        self.assertIn("settings)   cmd_settings", cli)
        self.assertIn("$KILIX_DIR/kilix-settings", cli)
        self.assertIn("$GPU_TERMINAL_HOME/settings.conf", common)
        self.assertIn("KILIX_SETTINGS_LINK", common)
        self.assertIn("network-manager", install)
        self.assertIn("pulsemixer", install)
        self.assertIn("build-essential", install)
        # CMake builds the model store's CPU runtime on the machine itself.
        self.assertIn("cmake", install)
        self.assertIn('python3 "$KILIX_DIR/kilix-settings" --ensure', install)
        self.assertIn('link_command "$KILIX_DIR/kilix-settings"', install)
        self.assertIn('"$installer" --print-path', install)
        self.assertIn('link_command "$KILIX_TEMPS_BIN"', install)
        self.assertIn("KILIX_MEMORY_BIN", common)
        self.assertNotIn("KILIX_TEMPS_LIBRARY", common)
        self.assertNotIn("KILIX_TEMPS_STAMP", common)
        self.assertIn("tmux", install)
        self.assertIn('"$KILIX_DIR/kilix" tmux --install-only --with-tb', install)
        self.assertIn('link_command "$TMUX_TUI_BIN"', install)
        self.assertIn('link_command "$TMUX_CLI_BIN"', install)
        self.assertIn("TMUX_TUI_LINK", common)
        self.assertIn("TMUX_CLI_LINK", common)
        update = (ROOT / "lib" / "update.sh").read_text()
        managed_paths = (
            ("KILIX_TEMPS_BIN", "kilix-temps-bin"),
            ("KILIX_MEMORY_BIN", "kilix-memory-bin"),
            ("TMUX_TUI_BIN", "tmux-tui-bin"),
            ("TMUX_CLI_BIN", "tmux-cli-bin"),
            ("TMUX_TUI_STAMP", "tmux-tui-stamp"),
        )
        for variable, key in managed_paths:
            self.assertIn(f'_snapshot_update_path "${variable}" {key}', update)
            self.assertIn(f'_restore_update_path "${variable}" {key} file', update)
        self.assertIn("thermometer", readme)
        self.assertIn("pleb settings --set temperature=on", readme)
        self.assertIn("kilix-temps", readme)
        self.assertIn("tmux-tui", readme)
        self.assertIn("`tb.py` as `tb`", readme)

    def test_tb_shell_alias_is_guarded_and_resolves_the_sibling_checkout(self):
        common = (ROOT / "lib" / "common.sh").read_text()
        install = (ROOT / "lib" / "install.sh").read_text()
        readme = _readme_and_docs()
        # the sibling checkout and the aliases file are resolved the same way
        # as every other sibling checkout: overridable, rooted at the shared
        # source root, never a fixed home path
        self.assertIn(
            'KILIX_APPS_DIR="${KILIX_APPS_DIR:-$GPU_TERMINAL_SOURCE_HOME/kilix-apps}"',
            common,
        )
        self.assertIn(
            'TMUX_CLI_ALIAS_FILE="${TMUX_CLI_ALIAS_FILE:-$HOME/.bash_aliases}"',
            common,
        )
        self.assertIn("provision_tb_shell_alias() {", install)
        # a taken `tb` name is detected — live shell lookup plus both
        # published command paths — and reported instead of clobbered
        self.assertIn("type -t tb", install)
        self.assertIn("command -v tb", install)
        self.assertIn('[ -x "$TMUX_CLI_BIN" ]', install)
        self.assertIn("skipping the tb shell alias", install)
        # dotfile definitions are scanned in both files interactive shells
        # read, and an unreadable aliases file is never rewritten blind
        self.assertIn("dotfile_defines_tb() {", install)
        self.assertIn('for dotfile in "$aliases_file" "$HOME/.bashrc"', install)
        self.assertIn('[ -r "$aliases_file" ]', install)
        self.assertIn('if ! cat -- "$aliases_file" >"$tmp"; then', install)
        # the written alias resolves the checkout at use time, with the same
        # override-then-source-root fallback order the CLI itself uses
        self.assertIn(
            "\\${KILIX_APPS_DIR:-\\${GPU_TERMINAL_SOURCE_HOME:-"
            "\\$HOME/.local/gpu_terminal/sources}/kilix-apps}/tmux-cli/tb.py",
            install,
        )
        # do_install provisions the alias only after publishing the links, so
        # a complete install keeps the real command as the one `tb`
        link = install.index('link_command "$TMUX_CLI_BIN" "$TMUX_CLI_LINK" "tb"')
        self.assertIn("provision_tb_shell_alias", install[link:])
        self.assertIn("~/.bash_aliases", readme)

    def test_session_disables_x_keyboard_bell(self):
        text = (ROOT / "bin" / "pleb-session").read_text()
        self.assertIn("xset b off", text)
        self.assertIn("xset -b", text)

    def test_session_preserves_kilix_chrome_with_wm_by_default(self):
        text = (ROOT / "bin" / "pleb-session").read_text()
        self.assertIn("_PLEB_KILIX_ARGS_DEFAULT", text)
        self.assertIn("HAVE_WM=0", text)
        self.assertIn(
            "KILIX_ARGV=(--start-as=maximized -o hide_window_decorations=yes)",
            text,
        )
        self.assertNotIn(
            'KILIX_ARGV=(--start-as=fullscreen)',
            text,
        )
        self.assertNotIn('PLEB_KILIX_ARGS="${PLEB_KILIX_ARGS:---start-as=fullscreen}"', text)

    def test_no_advice_sends_the_operator_to_run_pleb_install_as_root(self):
        """`pleb install` refuses to run as root, so no advice may ask for it.

        `_pleb_validate_private_storage_layout` dies on uid 0 — private storage
        has to be managed by the desktop user, and the privileged steps escalate
        one at a time through `run_root`. Two messages told the operator the
        opposite: the usage block said "(needs sudo)" and the post-update
        warning said "(needs root)". Following either lands on a refusal, at the
        exact moment the operator is trying to recover a stale launcher.
        """
        guard = (ROOT / "lib" / "storage.sh").read_text()
        self.assertIn(
            "must be managed as the desktop user; run Pleb without sudo", guard,
            "the guard this test reasons about has moved; re-check the advice",
        )

        sources = [ROOT / "bin" / "pleb"] + sorted((ROOT / "lib").glob("*.sh"))
        offenders = []
        for path in sources:
            for lineno, line in enumerate(path.read_text().splitlines(), 1):
                if "pleb install" not in line:
                    continue
                low = line.lower()
                if "needs sudo" in low or "needs root" in low or "sudo pleb install" in low:
                    offenders.append("%s:%d: %s" % (path.name, lineno, line.strip()))
        self.assertEqual(
            [], offenders,
            "advice tells the operator to run 'pleb install' with elevated "
            "privileges, which storage.sh refuses:\n" + "\n".join(offenders),
        )


if __name__ == "__main__":
    unittest.main()
