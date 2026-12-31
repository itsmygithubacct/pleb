# Changelog

## 0.2.4 — Unreleased

- Packaged updates now explain how to finish an interrupted install,
  reinstall a damaged package and restore data from a backup.
- Pleb passes the six Kilix Voice settings from session and closure
  files to Kilix at login. Explicit environment values still win.
- The Debian package installs `startx` even when recommended packages are
  disabled. The desktop status command finds the packaged temperature
  and memory dashboards under `/usr/bin`. Checkout installs continue to
  use the commands in `~/.local/bin`.
- Pleb uses the packaged Kilix when the configured checkout is missing.
  A new login also cleans up processes left by an earlier desktop session.

## 0.2.3 — 2026-11-16

Released as part of the coordinated Plebian-OS 0.2.3 release. The exact stack
closure, qualification and known issues are owned by Plebian-OS in
`releases/0.2.3.env` and `releases/0.2.3-notes.md`.

- **Move a release candidate to its final.** Selections record
  `PLEBIAN_OS_RELEASE_TAG` and `PLEBIAN_OS_RELEASE_TAG_OBJECT`. A recorded
  candidate moves to its published final on `pleb update --latest`, the bare
  `pleb update` names that move, and a final never moves to a candidate.
  Machines on the 0.2.3 release candidates record no tag and move once with
  `pleb update --to 0.2.3`.
- **A hangup during an update rolls back in order.** Every `pleb update` now
  defers SIGHUP as it does Ctrl-C and SIGTERM. A release hop's closure rollback
  therefore runs after the interrupted update has rolled back, and
  `/etc/pleb/session.env` returns to its pre-hop contents. If the selector
  reports that the update is still running (status 13), the hop says to run
  `pleb update --rollback` once it has finished.
  With this Pleb, a hop whose closure rollback already ran but whose marker
  was never cleared is settled by the next `pleb update`. On an image the stack
  is reconciled with `plebian-os-update --revalidate-current`; on a standalone
  machine it is reconciled with a nested `pleb update` pinned to the closure
  (or to the checkout positions recorded before the first selection). A plain
  `pleb update` hands the update lock it holds to either, so they no longer
  collide with it. The marker is then cleared instead of reporting the hop as
  blocked, and if the reconcile fails the message names the command to run.
  The 0.2.2 Pleb recovers through the 0.2.2 updater, which moves to the latest
  published release, and its plain `pleb update` cannot finish a recovery (it
  holds the lock the updater needs); the 0.2.3 selector therefore settles the
  marker after a successful rollback, so that case needs none.
- **The rescue terminal takes typing at once.** The xterm opened when Kilix is
  missing or crash-loops, or a required window manager fails, no longer waits
  for a click. It starts with a distinct instance name (`xterm -name
  pleb-recovery`; the class stays XTerm, so it keeps its X resources and
  colours). One Openbox application rule focuses that name (`focusNew` stays
  off for every other window), and `xdotool` focuses it when no window manager
  runs; `pleb install` now lists `xdotool`.
- **First standalone selection.** A standalone machine that never selected a
  closure can run `pleb update --to 0.2.3`. Its checkout positions are
  recorded first, and a rollback or failed apply returns Pleb, Kilix and Kilix
  95 to them. A Pleb at VERSION 0.2.1 runs a bare `pleb update` first.
- **Durable Debian Go.** Install the pinned `golang-1.27-go` and
  `golang-1.27-src` files from snapshot.debian.org or the release mirror once
  trixie-backports has replaced the selected upload; nothing is installed
  unless every file matches. Release-selected Debian Go is installed on build
  and upgrade and reconciled when a newer Debian package is present.
- **Release packages.** In release mode on an installed Plebian-OS,
  `pleb install` refuses a missing runtime package by name ("release package
  closure is incomplete; missing …") instead of installing it from the system
  apt, so an operator apt source never supplies one. A package held with
  `apt-mark hold`, or installed for a second architecture, counts as
  installed. The refusal says what to do ("run 'plebian-os-update --revalidate-current' to reinstall this release's
  packages; if it is still missing, report it"). Outside release
  mode, or on a machine that is not Plebian-OS, it uses the system apt as
  before.
- **Interrupted updates.** An interrupted same-version reselect is reported as
  `reselect-interrupted` and leaves the closure unchanged. A hop whose
  interrupted selection replaced nothing is not rolled back.
- **Desktop session.** Notifications stack in one window, and a pane is
  focused by clicking its notification icon; icons resolve managed
  configuration links. Zell runtime settings are carried through Pleb
  sessions, and GUI routing and screen-lock controls are preserved across
  release hops.
- **Release reporting.** Kilix Secrets and Neuronte are named in the
  release-controlled report. Release bootstrap runs from verified source
  blobs, and an explicit candidate identity is preserved through upgrades and
  recovery.
- **Maintenance releases.** Release upgrades accept a four-part maintenance
  version such as `0.2.2.1`.

## 0.2.2 — 2026-09-23

Released as part of the coordinated Plebian-OS 0.2.2 release. Its exact stack
closure and acceptance evidence are owned by Plebian-OS in
`releases/0.2.2.env` and `releases/0.2.2-notes.md`.

## 0.2.1 — 2026-08-25

Selected for the coordinated Plebian-OS 0.2.1 candidate. The exact stack
closure and acceptance evidence are owned by Plebian-OS in
`releases/0.2.1.env` and `releases/0.2.1-notes.md`.

- **Preserve operator checkout data automatically during updates.** Before any
  participating Pleb, Kilix, Kilix 95, or initialized Kilix-submodule checkout
  moves—and again before a rollback overwrites an edit made during the
  run—`pleb update` copies every modified tracked and untracked path outside
  the source trees, preserves mode and mtime, writes `STATUS` and
  `MANIFEST.sha256`, verifies the copy, and fsyncs it. Untracked paths keep
  their names while release collisions become `.from-<short-sha>`; release
  versions of modified tracked paths win while the operator copies become
  `.local`. `pleb update --preserve-only` snapshots without moving anything.
  A checkout snapshot is capped at 1 GiB with a 64 MiB free-space reserve, and
  the last ten verified snapshots per checkout are retained. Updates never run
  Git's destructive clean operation or advise removing untracked work.
- **Ship coordinated release hops for image and standalone installs.**
  `pleb update --show`, `--to`, `--latest`, `--dry-run`, and one-generation
  `--rollback` execute the selector from the exact published target tag,
  enforce adjacent-hop policy, bind offline use to a recorded tag object,
  verify public component commits, and report downgrade/divergence explicitly.
  Managed images delegate to the target OS updater; standalone machines use a
  private object cache and need neither an OS checkout nor installed OS tools.
- **Separate operator choices from release pins.** Both runtime readers load
  `session.env` plus `closure.env`; selection transactionally migrates release
  keys into root-owned mode-0644 image configuration or user-owned mode-0600
  standalone configuration while retaining comments and operator settings.
  A durable outer phase record and the selector/component transactions restore
  the previous coherent generation after failure or an interrupted hop.

## 0.2.0 — 2026-08-19

Selected for the coordinated Plebian-OS 0.2.0 candidate. The exact stack
closure and acceptance evidence are recorded by Plebian-OS in
`releases/0.2.0.env` and `releases/0.2.0-notes.md`.

- Provision a guarded `tb` alias for interactive shells whose `PATH` misses
  the installed command link. Existing commands, aliases, functions, and
  plausible definitions in either `~/.bash_aliases` or `~/.bashrc` are left
  untouched; unreadable or user-managed alias files are skipped safely.

## 0.1.9 — 2026-08-14

Published as part of the coordinated
[Plebian-OS 0.1.9 release](https://github.com/itsmygithubacct/plebian-os/releases/tag/v0.1.9).
The final stack closure and acceptance evidence are owned by Plebian-OS release
metadata; this repository's public `v0.1.9` tag identifies the selected Pleb
component.

- Persist recursive submodule handling in the managed Kilix checkout after a
  parent-first move. This lets the published 0.1.8 Plebian-OS updater restore
  changed and newly introduced 0.1.9 submodules during an outer rollback even
  though that older updater could not know their names.
- Refresh installed Kilix Voice runtimes to the 0.1.9 shared speech-model
  control plane. The pinned `kilix-stt --models --json` contract lists local
  state without downloading; CLI, TUI, Kilix 95, built-in WM, and terminal
  chrome all hand explicit installation/defaulting to that same runtime.
- Preinstall Kilix's catalog-pinned PDF Viewer during `pleb install`. Its
  Poppler/Cairo renderer remains a complete CPU path, and a missing native
  build warns without disabling the Evince fallback or first-use retry.
- Install `python3-venv` for standalone sessions so catalog-pinned PDF
  Conversion can build its hash-locked Python 3.11 runtime independently of
  `uv`; Plebian-OS 0.1.9 separately ships its verified system `uv` pin.
- Provision a guarded `tb` alias in `~/.bash_aliases` during `pleb install`,
  as a fallback for shells whose `PATH` misses the published command links.
  The alias resolves tmux-cli's logger inside the sibling `kilix-apps`
  checkout through the shared source-root convention at use time. A `tb` that
  already exists — binary, alias, or function, including Pleb's own command
  link and any plausible definition in `~/.bash_aliases` or `~/.bashrc` — is
  reported and left alone, never clobbered, and a user-managed (symlinked,
  foreign-owned, or unreadable) `~/.bash_aliases` is skipped with a note
  instead of failing the install.

## 0.1.8 — 2026-08-09

Prepared 2026-08-07 and published 2026-08-09. Supported upgrade source: 0.1.7;
the coordinated acceptance and provenance record is published with the
[Plebian-OS release](https://github.com/itsmygithubacct/plebian-os/releases/tag/v0.1.8).

- **`pleb update` now updates Pleb itself.** It could move Kilix, Kilix 95 and
  the pinned utility closures, but never the component it runs from: two
  provisioned machines stayed on the 0.1.7 Pleb commit through repeated
  updates, with `PLEB_REF` exported or not, because only the root-only OS-layer
  updater knew how to move that checkout. `PLEB_REF`, `PLEB_BRANCH`, `PLEB_REPO`
  and `PLEB_ALLOW_MUTABLE_REF` now behave exactly like their Kilix equivalents.
  The move happens last, after every other component is coherent, so a changed
  updater can only take effect on the next invocation; a checkout that does not
  parse or cannot answer `pleb version` is restored to the previous commit, so
  a failed self-update always leaves a working installation. `PLEB_DIR` must
  resolve to the running checkout, an outer updater that lent Pleb its lock
  keeps ownership of the checkout, and `PLEB_SELF_UPDATE=0` opts out entirely.
- **Report every pinned component move, and never downgrade in silence.** A ref
  override is per-run, so a later plain update reinstates the persisted pin and
  a delivered fix disappears without a word — which is how a test machine's
  Kilix 95 went back to its 0.1.7 pin. Precedence is unchanged; pinned moves now
  print `component: <before> -> <after> (pinned by <source>)`, naming the
  environment or the exact `session.env` responsible, and a move that walks an
  installed component backwards is reported as a `DOWNGRADE` with the variable
  to export to keep the newer commit.
- **Refresh an installed Kilix Voice closure during updates.** Voice is
  installed lazily and must stay that way — reading a pane aloud may not start a
  41 MB download — so updates never installed it either, and a bumped voice pin
  reached every fresh machine and no existing one. An update now refreshes the
  closure to its pinned commit when the voice tools are already installed,
  leaves the machine alone when they are not, and preserves the installed
  read-aloud/dictation shape so a refresh cannot quietly add the recognition
  closure.
- **Document the self-update in the guide a machine ships with.** The recovery
  guide installed at `/usr/local/share/doc/pleb/RECOVERY.md` now describes the
  step that moves the checkout the CLI runs from: that the new code takes
  effect on the next command, that a checkout which cannot answer
  `pleb version` is put back, how to restore one by hand, and how to opt out.
  It also says what a `DOWNGRADE` line means when one appears — that the
  delivered commit never made it into the pin.
- Install `cmake` with Pleb's runtime packages, alongside the rest of the build
  toolchain the pinned components compile with.
- **A failed update that had rebuilt the engine left a machine permanently
  un-updatable.** Where an update parks the outgoing Kilix generation while its
  transaction is in flight is a contract with the engine's generation
  collector, and the two sides disagreed: `kilix --build` recognized a parked
  generation only under `.update-rollback.*/*.entry`, while this updater parked
  at `.pleb-update.*/previous`. The nested build a transaction runs therefore
  reclaimed the very generation being held for rollback, and the rollback
  restored `previous` onto a deleted directory; every later `pleb update`
  refused to start with `refusing unsafe Kilix previous generation entry`, and
  so did `plebian-os-update`, leaving hand surgery in the build directory as
  the only way back. Updates now park in the shape the collector already
  anticipates, and a `previous` entry naming a generation that is gone is
  retired with a warning rather than refused, so a machine already in that
  state repairs itself on the next update.
- **Say so before waiting on the Kilix build/update lock.** Blocking there is
  deliberate — a concurrent build or update has to finish first — but it was
  silent, and a silent block reads as a hung command. A contended lock now
  prints what it is waiting for; an uncontended one still says nothing.

## 0.1.7 — 2026-08-02

Version numbers 0.1.3 through 0.1.6 were never published coordinated stack
releases; Pleb goes 0.1.2 → 0.1.7 alongside Plebian-OS, Kilix, and Kilix-95.
0.1.5 was prepared but never built or accepted. 0.1.6 reached a local candidate
image and acceptance run, but later safety and cross-repository validation found
release-blocking defects before any tag or artifact was published. Their work is
folded in here rather than left under numbers nothing ships. See Plebian-OS
RELEASING.md. 0.1.7 is the fresh-install upgrade baseline; installations older
than 0.1.7 are reinstalled, while every later stack release must preserve data
and settings when upgrading from the immediately previous published release.

- Start the main Pleb session maximized and without host decorations instead
  of using Kilix's content-only fullscreen mode. The old default hid Kilix's
  page strip and pane controls, making a successful login look like a plain
  terminal; the new default fills the display while keeping Kilix visibly
  identifiable and leaves F11 as the explicit content-only toggle.
- Support **Kilix Cap desktop sessions**: the session layer accepts `cap` as a
  desktop provider and passes its `KILIX_CAP_*` configuration through, so a Pleb
  session can run Kilix Cap in place of external Kilix 95.
- Support **Kilix TUI desktop sessions**: the session layer accepts `tui`,
  carries the `KILIX_TUI_UTILS_*` source/pin contract into Kilix, and installs
  the pinned unified checkout so the text-native desktop is ready on first
  selection. Kilix TUI is an optional Kilix-pinned desktop, not an additional
  coordinated release-core repository.
- Support **Kilix Land desktop sessions**: the session layer accepts `land`
  and carries its source, build, profile, application-launch, and audio
  settings into Kilix. Kilix owns the immutable first-install pin; Land remains
  an optional desktop rather than an additional release-core repository.
- Treat the `xp` and `kilix-xp` session-provider aliases as requiring the
  external Kilix 95 checkout during standalone installation, matching the
  launcher's existing XP selection behavior.
- Install `espeak-ng` for Kilix's read-aloud widget, and attempt the optional
  `mbrola` quality tier separately: `mbrola` is Debian contrib and its voice
  databases are non-free, so a machine with neither component enabled installs
  the default engine and reports the tier as unavailable instead of failing the
  install. Capture needs no new package — `pulseaudio-utils` was already
  installed for the volume widget.
- Install Kilix's pinned Kilix Voice closure during `pleb install` and publish
  `kilix-tts` and `kilix-stt` on `PATH`. Kilix's coordinated 0.1.7 pin closes
  transitively over the exact voice source, `libvosk` release and digest, and
  acoustic-model URL and digest. The standalone dependency closure includes
  `unzip`, which extracts the checksum-verified Vosk wheel and model archives.
  `PLEB_INSTALL_VOICE_MODEL=0` remains the standalone default: it installs that
  pinned runtime for read-aloud without the speech library or model, and a
  voice-only failure does not stop Pleb.
  `PLEB_INSTALL_VOICE_MODEL=1` instead requires the complete dictation closure;
  a missing installer, library, model, or failed download now stops the install
  with a nonzero result and is never silently accepted as read-aloud-only.
- Report voice in `pleb status` — widgets, engines, daemon state from Kilix,
  plus whether the synthesizer, speech library and selected model are actually
  present — alongside the existing session-logging line.
- Document recovery for "no speech / no microphone" in `docs/RECOVERY.md`,
  including that the microphone is click-to-talk and never submits what it
  hears.

- Install the shared clickable-chrome settings file at
  `~/.local/gpu_terminal/settings.conf` and symlink `kilix-settings` onto
  `PATH`, so `pleb settings`, `kilix settings`, and Kilix-95's Settings app all
  edit one file.
- Install `pulsemixer` for the top-bar volume widget, and document the thermal
  widget's integration with the shared settings contract.
- Build and install Kilix's exact pinned Kilix Temps dashboard and graphics
  closure during `pleb install`, so the page-strip thermometer resolves without
  a pre-existing developer checkout.
- Install Kilix's pinned `tmux-tui`/`tmux-cli` closure and publish Tmux Manager
  plus tmux-cli's `tb.py` as `tb` on `PATH`.
- Install the pinned persistent PTY session manager used for crash-persistent
  panes.
- Install `zstd`, which Kilix uses to archive older pane transcripts.
- Report Kilix's default-on session logging in `pleb status` — current policy
  plus how many pane transcripts exist — and accept `KILIX_TRANSCRIPT_DIR` in
  the persisted session environment.
- Snapshot and restore the content and presenter submodules — and any newly
  added Kilix submodule — during update rollback, so a failed update no longer
  leaves a partially advanced submodule state.
- Run a Pleb-managed **Openbox** window manager, so native application windows
  can be focused, raised, closed and reached with `Alt-Tab`. Previously a
  fullscreen kilix covered every other client permanently: a browser could be
  running and focused but invisible. Adds `openbox` to Pleb's runtime
  dependencies and installs a reduced, Pleb-owned profile at
  `/usr/local/share/pleb/openbox/rc.xml` (one desktop, no root menu, no panel,
  no launcher or screenshot keys, and no rule pinning kilix above other
  windows).
- Replace the best-effort `PLEB_WM` hook with a real lifecycle: the full
  `_NET_SUPPORTING_WM_CHECK` handshake — including validating that the check
  window points at itself, so a stale property from a dead WM is not mistaken
  for a live one — bounded readiness polling that also watches the WM process,
  and joint supervision of the WM and kilix. `PLEB_WM=openbox` now fails the
  session instead of silently downgrading, and a window manager that dies is
  fatal rather than leaving unmanaged clients behind. An already-running EWMH
  window manager is adopted, never replaced or killed.
- Default installed GUI commands to `kilix run`, keeping Chromium and other
  graphical applications inside Kilix tabs even when Openbox is present.
  `KILIX_RUN_ALIASES=0` remains an explicit native-window opt-out, with
  extension and exclusion lists available for site policy.
- Report the window-manager mode, Openbox availability, profile drift and
  active WM in `pleb status`, and check them in `pleb doctor` — which now also
  flags an installed `pleb-session` or Openbox profile that differs from the
  checkout, the drift that silently broke a deployed box.

## 0.1.2 — 2026-07-15

- Use `~/.local/gpu_terminal/sources` as the shared source-checkout root and
  `~/.local/gpu_terminal` as the shared writable-data root.
- Apply persisted storage and source-path settings before deriving dependent
  defaults, while preserving explicit process-environment precedence.
- Export the complete source/data path contract into Pleb and Kilix desktop
  sessions.
- Preserve explicit caller precedence for all coordinated Kilix and Kilix 95
  config, state, cache, session, and data paths while loading persisted session
  defaults, and export those category paths through the self-contained launcher.
- Keep session logs and persisted kiosk configuration private, safely rotate
  oversized session logs, and reject unsafe log/configuration targets.
- Reconcile the complete Pleb storage root and its config, state, cache,
  session, and data categories to user-owned `0700` directories during managed
  and standalone install, update, direct Go fetches, testing, kiosk changes,
  and login; preserve contents and reject broad, linked, or escaped overrides
  before changing modes.
- Apply the same private-cache preflight to Go fetch and direct install,
  canonicalize before containment checks, and reject linked, traversing,
  loosely permissioned, or unsafely owned external cache paths before sudo
  stages an archive.
- Require direct Go installs to authenticate a cached manifest against a pinned
  SHA-256 or a freshly derived official checksum before root stages or executes
  archive content; ignore caller PATH, shell/Python/curl startup hooks, and
  privileged-command environment when deriving or consuming that trust, and
  restrict staging/link destinations to validated root-owned `/usr/local`
  parents; fail closed with offline pinning advice.
- Keep generated Kilix fork artifacts outside the source checkout and include
  their state in update rollback.
- Coordinate Pleb, direct Kilix, Plebian-OS update, and first-boot builds
  through Kilix's private shared transaction lock. Treat Kilix's contained
  generation, exact `source-id`, and `state/fork-built-ref` as the single
  engine identity, retiring the older duplicate Pleb stamp only after commit.
- Preserve the exact pre-update `current` and `previous` generation links
  during rebuilds, protect an older rollback generation while a new one is
  promoted, and atomically restore both links and the canonical stamp after any
  later failure. Coherence checks now reject escaping generation topology,
  malformed source/stamp bytes, non-regular launchers, and a broken `kitten`
  probe before an update can commit.
- Bundle and exact-validate the approved Plebian wallpaper, attribution, and
  GPL text; standalone installs copy it under Pleb-owned data and atomically
  seed only an absent Pleb-isolated desktop state without changing provider
  defaults such as Kilix-95's XP wallpaper.
- Make Kilix's `scripts/install-build-deps.sh` the authoritative pre-build
  dependency gate, including its `libxxhash` pkg-config check; verify before
  installation and again before `kilix --build`.
- Reject unsafe standalone artwork storage roots and symlinked or non-private
  directory trees, use race-safe descriptor-based artwork reads, and restore
  the previous full bundle after a publication error.
- Install a concise dependency/update recovery guide at the stable,
  user-readable `/usr/local/share/doc/pleb/RECOVERY.md` path, including the
  preferred Plebian-OS helper and `libxxhash-dev` fallback.

## 0.1.1 — 2026-07-12

- Add exact, architecture-specific Go version and SHA-256 pinning for Plebian-OS.
- Stage, re-verify, validate, and rollback Go toolchain replacements on failure.
- Record root-owned Go source provenance and enforce it for pinned fork builds.
- Serialize updates and refuse dirty Kilix or Kilix 95 checkouts.
- Validate and borrow the parent Plebian-OS updater's inherited lock without
  releasing its ownership.
- Roll back both component positions, the fork engine, and its build stamp when
  any pre-commit update step fails.
- Resolve pinned component refs from the current remote fetch rather than
  trusting potentially stale or poisoned local tags.
- Require full component commit SHAs and an immutable ref for automatic external
  provider installs unless the matching mutable/unpinned trust override is set.
- Move the Kilix fork-build stamp from the checkout to XDG state.
- Make `pleb update --restart` restart an active kiosk without prompting.
- Make `pleb status` use the effective system and user session configuration.
- Make `pleb kiosk off` override a system-wide respawn default.
- Revalidate configured prebuilt pins, verify bootstrap postconditions, and show
  the unverified asset URL before asking for consent.
- Add behavioral coverage for pinning, rollback, locking, restart, persisted
  status, dirty checkouts, and state placement.

## 0.1.0 — 2026-07-10

- Initial Pleb LightDM session, kiosk controls, installer, updater, and Kilix
  desktop integration.
