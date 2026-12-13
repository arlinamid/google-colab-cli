# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

The package version is derived from the git tag via `hatch-vcs`; each release
below corresponds to a tag of the same name.

## [Unreleased]

## [0.8.1.1] - 2026-12-13

Based on Google's Colab CLI 0.8.1, with Google's changes up to [#350](https://github.com/googlecolab/google-colab-cli/pull/350): `colab ssh` works again after Colab began refusing it with 403 Forbidden, Google's update notices, `colab start`, and exit codes that follow `sys.exit`. Google plans to move its 1.0.0 release to the Colab Public API, which will need a new sign-in and a Google Cloud project (upstream issue [#289](https://github.com/googlecolab/google-colab-cli/issues/289)); this release does not change sign-in yet.

### Changed

- **exec, run:** a script's `sys.exit(0)` now ends `colab exec` and `colab run` with exit code 0, and `sys.exit(N)` with N; an exception still gives 1. IPython's "To exit: use 'exit'" warning is no longer shown. A notebook still runs its remaining cells unless you pass `--stop-on-error`, and the exit code is that of the last failed cell (upstream [#280](https://github.com/googlecolab/google-colab-cli/pull/280), [#293](https://github.com/googlecolab/google-colab-cli/pull/293)).
- **status, stop:** `colab status -s NAME` exits 1 when there is no such session, and `colab stop` writes that message to stderr. `colab stop -s NAME --all` is refused with exit 2 (upstream [#298](https://github.com/googlecolab/google-colab-cli/pull/298), [#330](https://github.com/googlecolab/google-colab-cli/pull/330), [#331](https://github.com/googlecolab/google-colab-cli/pull/331)).
- **stop:** `-s` also takes a runtime endpoint, and a session whose release fails stays in `sessions.json` so it can be stopped again; `--endpoint` and `--orphans` work as before (upstream [#315](https://github.com/googlecolab/google-colab-cli/pull/315)).
- **new:** requests without a body now always carry the two-byte body `{}`, with or without a proxy. This replaces this fork's own proxy-only fix for 411 Length Required from 0.8.0.6 (upstream [#316](https://github.com/googlecolab/google-colab-cli/pull/316)).
- **new:** `--high-mem` is checked against what each accelerator offers, G4 and H100 included (upstream [#345](https://github.com/googlecolab/google-colab-cli/pull/345)).
- **settings:** `use_public_api` in `settings.json` takes effect when `--public-api` is not given (upstream [#329](https://github.com/googlecolab/google-colab-cli/pull/329)).

### Added

- **update:** `colab update` and the daily update check also print Google's notices that apply to your version, as `[colab] Notice: ...`; unasked, they go to stderr like the upgrade message. `"enable_update_check": false` in `settings.json` turns off the daily check, notices included. The notices are matched against the first three parts of this fork's version, which is Google's version (upstream [#276](https://github.com/googlecolab/google-colab-cli/pull/276)).
- **new:** `colab start` is another name for `colab new` (upstream [#302](https://github.com/googlecolab/google-colab-cli/pull/302)).
- **plugin:** a plugin manifest for Google Antigravity (upstream [#337](https://github.com/googlecolab/google-colab-cli/pull/337)).

### Fixed

- **ssh:** `colab ssh`, `colab forward`, scp transfers and the tray's SSH file transfers work again: since 2026-12-02 Colab answered every fresh runtime with 403 Forbidden, because the connection sent an Origin header (upstream issue [#320](https://github.com/googlecolab/google-colab-cli/issues/320), fixed by [#325](https://github.com/googlecolab/google-colab-cli/pull/325)).
- **ssh:** `colab ssh` works with Git for Windows' own ssh (MSYS): key and helper paths use forward slashes, and the null device is the one that ssh understands (upstream [#295](https://github.com/googlecolab/google-colab-cli/pull/295)).
- **new:** when Colab answers 502, 503 or 504, or does not answer in time, `colab new` and `colab run` say what to try instead of printing the raw error (upstream [#308](https://github.com/googlecolab/google-colab-cli/pull/308)).
- **files:** error messages of `upload`, `download`, `ls`, `rm` and `edit` no longer contain the runtime's access token (upstream [#335](https://github.com/googlecolab/google-colab-cli/pull/335), [#347](https://github.com/googlecolab/google-colab-cli/pull/347)).
- **update:** `colab update --install` installs only when the release it found is newer than yours; when the check fails, it installs nothing. A uv tool install is recognised with Windows path separators too (upstream [#303](https://github.com/googlecolab/google-colab-cli/pull/303), [#349](https://github.com/googlecolab/google-colab-cli/pull/349)).

## [0.8.0.6] - 2026-11-25

Sign out with `colab logout`, uploads of large files, and fixes for connections that drop without closing, `colab ssh` with OpenSSH connection sharing and `colab new` behind a proxy; Google's changes up to [#279](https://github.com/googlecolab/google-colab-cli/pull/279). Still based on Google's Colab CLI 0.8.0.

### Changed

- **stop:** `colab stop -s NAME` exits 1 when there is no such session, like the other commands that take `-s` (upstream [#277](https://github.com/googlecolab/google-colab-cli/pull/277)). `--all` with no sessions still exits 0 (#24).

### Added

- **auth:** `colab logout` signs you out so you can switch Google accounts: it removes the stored sign-in from the OS keyring and the runtime tokens cached in `sessions.json`, without stopping runtimes (they keep running on the old account, and it says so). With `--auth=adc` it prints the `gcloud` command to use instead (upstream PR [#266](https://github.com/googlecolab/google-colab-cli/pull/266) by Koji Shukawa, taken before Google merged it) (#24).

### Fixed

- **files:** files larger than about 75 MB can be uploaded: Colab refused requests over 100 MB with 400 Bad Request. `colab upload`, `upload -r`, `colab edit` and the tray's file manager send such a file in 16 MB parts; smaller files go in one request as before. A part whose connection drops is sent again (twice at most) without writing it twice; if it still fails, the message says the remote file may be incomplete (upstream PR [#272](https://github.com/googlecolab/google-colab-cli/pull/272) by yschoi9733, taken before Google merged it) (#24).
- **new:** `colab new` and `colab stop` work behind an HTTP(S) proxy (`HTTPS_PROXY`), where Colab answered 411 Length Required: requests through a proxy that have no body are sent without a `Content-Length` header. Without a proxy nothing changes (upstream issue [#270](https://github.com/googlecolab/google-colab-cli/issues/270)) (#24).
- **exec:** a connection that drops without closing (a network that stops passing data) no longer keeps `colab exec` and `colab repl` waiting forever, with `--timeout 0` too, while the runtime uses compute units: the CLI checks that its pings are answered and reports the lost session (exit 3) about 80 s at most after the drop. `COLAB_CLI_WS_PING_TIMEOUT` sets the wait, `0` turns it off (upstream discussion [#283](https://github.com/googlecolab/google-colab-cli/discussions/283)) (#24).
- **ssh:** `colab ssh -s B` no longer runs on session A's runtime when `~/.ssh/config` turns on connection sharing (`ControlMaster auto`); the CLI's own ssh and scp never share a connection (upstream discussion [#247](https://github.com/googlecolab/google-colab-cli/discussions/247)) (#24).
- **files:** `colab upload`, `download`, `ls`, `rm`, `edit` and the tray's file manager no longer hang forever when the connection drops: each request gives up after 30 s without a connection or 300 s without data (upstream [#279](https://github.com/googlecolab/google-colab-cli/pull/279)) (#24).
- **exec:** Google's CLI now also exits 1 when the code raises (upstream [#278](https://github.com/googlecolab/google-colab-cli/pull/278)). This fork already did; a notebook still runs its remaining cells unless you pass `--stop-on-error` (#24).

## [0.8.0.5] - 2026-11-20

A file manager in the tray, folder upload and download, and runtimes opened in the Colab web UI usable and stoppable from the CLI and the tray; fixes for runtimes that were left running, a `colab exec` that could hang for an hour, and Google's changes up to [#259](https://github.com/googlecolab/google-colab-cli/pull/259). Still based on Google's Colab CLI 0.8.0.

### Added

- **tray:** a two-pane file manager, like Total Commander, from the Files button of a runtime's card: this computer on the left (drive list), the runtime's `/content` on the right. Copy by drag and drop, the Upload / Download buttons or F5; F7 new folder, F8 delete (local files go to the recycle bin), Enter opens, Backspace goes up; a command line runs commands in the runtime's folder. Transfers go over the contents API (no key) or SSH / scp, with a progress bar (files done / total) and a Cancel button. If the runtime stops or the connection ends, a banner says so and only the local pane stays usable (docs/09, section 5). (#23)
- **files:** `colab upload -r` and `colab download -r` copy whole folders, empty ones included (upstream PR [#267](https://github.com/googlecolab/google-colab-cli/pull/267) by Koji Shukawa, taken before Google merged it, with its review applied). (#22)
- **files:** `colab ls --json`, `colab mkdir`, `colab rm -r` (a folder with everything in it), `--via ssh` on `upload`/`download` (copies with scp through the SSH bridge) and `--progress` (a line per copied file). (#23)
- **ssh:** a default SSH key for `colab ssh` and `colab forward` without `-i`: `ssh_identity` in `settings.json` or `COLAB_CLI_SSH_IDENTITY`. The tray's SSH and forward buttons use it, so a key not named `id_ed25519` / `id_ecdsa` works there too. (#21)
- **attach:** `colab attach --endpoint ID` uses a runtime opened elsewhere, such as in the Colab web UI, as a local session, so you can upload files to a notebook's runtime with `colab upload`, `colab ssh` or scp, or run code on it with `colab exec` (in the CLI's own kernel; `/content` is shared). The tray's card for such a runtime has a Connect button. (#20)
- **stop:** `colab stop --endpoint ID` stops one runtime by the endpoint `colab sessions` lists, also one with no local session, such as a runtime opened in the Colab web UI. A local session's endpoint stops that session like `-s`; an unknown endpoint exits 1 (upstream issue [#263](https://github.com/googlecolab/google-colab-cli/issues/263)). (#14)
- **tray:** a runtime with no local session can be stopped from the panel: its card shows the endpoint instead of `?`, says it may be open in the Colab web UI or on another computer, and has a Stop button. Before, the card had no buttons. (#14)
- **ssh:** `colab ssh --force` kills the runtime's stale SSH sessions before connecting, for when a dead client holds the slot and the server answers 429 (upstream [#254](https://github.com/googlecolab/google-colab-cli/pull/254)). It works with `-L`, `-N`, `-- CMD` and `--proxy-mode`. (#18)

### Fixed

- **new:** when the request for a runtime timed out, the runtime Colab created afterwards was not saved and kept using compute units as a `[?]` orphan. `colab new` and `colab run` now check once more and save it; if there is still none, one line says how to find and stop it instead of a traceback (upstream issue [#263](https://github.com/googlecolab/google-colab-cli/issues/263)). (#13)
- **exec:** a slow kernel connection no longer loses the code and hangs the CLI. `colab exec` and `colab repl` wait for the connection to open (`COLAB_CLI_WS_CONNECT_TIMEOUT`, default 60 s) before sending anything, say so if it does not, and always close it, so the process exits (upstream discussion [#264](https://github.com/googlecolab/google-colab-cli/discussions/264), which saw a 71-minute hang). (#16)
- **update:** the upgrade notice shown around other commands goes to stderr. With an older install it was printed into the JSON of `colab exec --json`, `colab run --json` and `colab tray --snapshot --json`, which could then not be read. (#17)
- **tray:** the stop dialog wraps its text at a fixed width and stays on the screen; a card with a long detail line no longer cuts off its last line and buttons. (#14)
- **examples:** the fine-tuning example marks its imports after the runtime `pip install` (upstream [#222](https://github.com/googlecolab/google-colab-cli/pull/222)). (#18)
- **tray:** after Connect on a web UI runtime the panel looked empty: an idle card with no detail line was sized to about 1 px. (#21)

## [0.8.0.4] - 2026-11-18

Google's changes since 0.8.0 merged in (up to 17 November 2026, before Google's next release), next to everything this fork adds; the fork's own logo; an About window in the tray. Still based on Google's Colab CLI 0.8.0.

### Added

- **stop:** `colab stop --all` stops every local session the server still has (upstream [#256](https://github.com/googlecolab/google-colab-cli/pull/256)). It sits next to this fork's `--orphans`, which stops the server's runtimes that have no local session; the two cannot be combined with each other or with `-s` (exit 2). (#12)
- **api:** `--public-api` (or `COLAB_CLI_PUBLIC_API=1`, or `use_public_api` in `settings.json`) lists runtimes through Google's new Colab Public API (`colaboratory.googleapis.com`) instead of the tunnel API; off by default, and creating or stopping runtimes still uses the tunnel API. The hidden `colab test-public-api` checks which of the two your credentials can reach, and a 401/403 error says which flag to try. Google's API currently refuses this CLI's sign-in (403), so leave it off for now (upstream [#238](https://github.com/googlecolab/google-colab-cli/pull/238)). (#12)
- **tray:** an About window, from the tray menu or a click on the panel's logo: the version, what the fork adds, links to the fork, its releases and Google's original, and the license. (#12)

### Changed

- **tray, binary:** the fork's own logo (Colab's C with a teal ring) in the tray and the panel, and as the Windows binary's icon; the tray's status dot sits in the bottom-right corner. (#12)

- **binary:** the macOS binary is built for Apple silicon (`colab-<version>-macos-arm64`) instead of Intel (`macos-x64`): GitHub's Intel macOS runners were not available. On an Intel Mac, install with uv or pip. (#12)

### Fixed

- **auth:** signing in no longer fails when you approve only some of the requested permissions; the CLI keeps the permissions you granted (upstream [#235](https://github.com/googlecolab/google-colab-cli/pull/235)). (#12)
- **auth:** `--auth=adc` without Application Default Credentials prints the `gcloud auth application-default login --scopes=...` command to run instead of a traceback, and the README names `oauth2` as the default (upstream [#245](https://github.com/googlecolab/google-colab-cli/pull/245)). (#12)
- **deps:** tornado 6.6.1 (upstream [#246](https://github.com/googlecolab/google-colab-cli/pull/246)). (#12)

## [0.8.0.3] - 2026-11-13

The desktop release: a tray panel for the runtimes, saved run profiles, progress over the whole run and notebooks as background jobs (docs/09_tray_and_profiles.md). Still based on Google's Colab CLI 0.8.0.

### Added

- **tray:** `colab tray` shows the active runtimes in the system tray (Windows, macOS, Linux; optional `[tray]` extra with Qt). Its panel has a card per runtime with progress, ETA, the main metric and Log/SSH/Stop buttons, the compute units left (estimated) and a button to start profiles; the icon's colour and tooltip say the state, errors and stale data. Stopping asks whether only the job or the whole runtime stops. Notifications for finished or failed jobs, lost runtimes and a low balance. A runtime behind a `colab forward` (from any tool) shows as a service with an Open button. The tray never keeps a runtime alive. `colab tray --snapshot [--json]` prints the same without a GUI.
- **tray:** the panel answers a profile start at once: a "Starting" card with a moving bar, the phase (getting a runtime, running the script, waiting for the service) and the time so far; a kernel profile's card shows its script's newest line while it sets up. A profile cannot be started a second time while its run is alive.
- **tray:** its own windows: a profile editor (a form whose fields follow the mode, file pickers, help for each field, validation, "Save and start") and a log window that follows a job's output (Follow, Refresh, Copy).
- **tray:** start with the computer, per user and without administrator rights (Windows Run key with `pythonw.exe`, macOS LaunchAgent, Linux XDG autostart): a checkbox in the settings and `colab tray --autostart on|off|status`.
- **tray:** more settings: the low-balance warning limit (hours at the current rate), the idle-runtime warning (minutes), asking before a profile starts, and the terminal for Log and SSH (automatic, a preset per platform, or a command with `{cmd}`). `colab tray --snapshot` uses the same warning limits.
- **profile:** `colab profile` saves run setups in `profiles.toml`. `colab profile run NAME` starts a script or notebook as a background job on a new runtime (or its fixed session), or runs a server in the kernel, forwards its ports and opens its URL once it answers. With `stop_when_done` (the default) the tray stops the runtime after the job. `colab profile edit` opens the file in your editor (with commented examples when it is new) and checks it.
- **job:** `colab job start -f notebook.ipynb` (and `colab run --detach notebook.ipynb`) runs a notebook's code cells in order in IPython on the runtime; `colab job status` names the running cell. `report(epoch=, epochs=)` or `report(step=, total=)` gives the progress of the whole run (`overall_percent`); the status also shows the epoch and how long ago the last output came.
- **exec:** `--var NAME=JSON` sets a Python global before the code runs. A running `colab exec` records its cell, which `colab status` shows.
- **examples:** `examples/tray_demo_train.py` (a small CPU training to watch in the tray) and `examples/profiles.example.toml`.

### Changed

- **cost:** estimates and `--budget` use the runtime's own hourly rate instead of the account's, which counts every runtime: a 0.05 CU budget on a CPU next to a T4 stopped after 2.4 minutes instead of about 37. The rate is learned per accelerator while a runtime runs alone; the `cost` block says how it was found (`rate_basis`) and keeps the account rate.
- **logging:** `colab.log` rotates at 10 MB (two old files kept); a long-running tray had grown it to 200 MB.
- **binary:** the standalone binaries include the tray (`colab tray` works without Python) and are less than half the size: the Windows binary went from 110 MB to 44 MB. They no longer carry pyarrow, pandas, IPython or the test tools, which the CLI never loads. (#11)

### Fixed

- **tray:** a job started on a new runtime showed after up to 5 minutes (the runtime was seen before its job started); new runtimes are now watched for their first 3 minutes.
- **tray:** a runtime created after the tray started showed as an orphan; dialogs opened behind the panel; terminal windows (Log, SSH) closed when their command ended.
- **logging:** the same line was written several times when the CLI ran more than one command in one process.
- **tray:** on Windows the tray no longer opens a terminal window: `--detach` starts it hidden, and a tray started from a shortcut or at sign-in restarts itself without its window. From the binary, `colab tray --detach` stopped right after it started. (#11)

## [0.8.0.2] - 2026-11-12

The agent feedback loop: results, background jobs, inspection, cost and history for scripts and AI agents (docs/08_agent_feedback.md). Still based on Google's Colab CLI 0.8.0, and includes everything from 0.8.0.1, whose release had no binaries attached.

### Added

- **run:** `colab run --detach` creates the runtime, starts the script as a background job and returns at once; the runtime is kept until `colab stop`.
- **history:** the CLI learns from earlier runs. A failure that happened before says so in its `--json` record (`diagnosis.seen_before`), with what fixed it last time (packages installed, files uploaded, a code change). `colab history errors` lists recurring failures with their fixes; `colab history stats [FILE]` shows runs, success rate and the usual duration and cost of each file. History is read locally only; older history entries are used too.
- **inspect:** `colab inspect -s NAME [--vars] [--gpu] [--disk] [--packages] [--files PATH] [--json]` shows the kernel's variables by type and shape (never their values), GPU memory, disk, memory, and the packages installed since the first inspect. A busy kernel is reported instead of waited for.
- **cost:** `--json` results and `colab job status --json` estimate the compute units used, from the account's hourly rate. `--budget CU` on `exec`, `run` and `job start` stops the run when the estimate reaches the budget (exit 5; a job is stopped on the runtime itself). `colab usage --json`.
- **job:** `colab job start -s NAME -f train.py` (or `-- CMD`) runs long work in the background on the runtime and returns at once; `colab exec` stays usable meanwhile and the job keeps running without a connected client. `colab job status|tail|wait|stop|list` show its state, tqdm progress, the metrics a Python job reports with `from colab_feedback import report`, the last output, a stall flag and, for a failed job, a diagnosis with next steps. `wait` keeps the runtime alive and exits with the job's own code.
- **exec, run:** `--json` for scripts and AI agents: one JSON record per cell and a summary on stdout, other output on stderr. A failed cell's record gives the failing line in your local file or notebook cell, a diagnosis code (`missing_module`, `cuda_oom`, `no_gpu`, `disk_full`, `file_not_found`, `syntax_error`, `idle_timeout`, `session_lost`, ...) and the `colab` commands to try next. Exit codes: 1 code error, 3 lost session, 4 timeout; `run` keeps the script's own exit code. `COLAB_CLI_JSON=1` turns it on everywhere; `colab exec --json-stream` also streams output as it arrives; `--output-dir` sets where images are saved.

### Fixed

- **ssh, job, run (Git Bash on Windows):** remote paths in `colab ssh -- CMD`, `colab job start -- CMD` and `colab run` script arguments are no longer rewritten to `C:/Program Files/Git/...`.
- **ssh (Linux):** killing `colab` (even with SIGKILL), or the launcher of the standalone binary, also ends ssh and its proxy.

## [0.8.0.1] - 2026-11-12

Now based on Google's Colab CLI 0.8.0. The version is Google's base version plus a fork release number, so Google's next release (0.8.1) still sorts above it.

### Changed

- **exec, run:** `--timeout` is now an idle limit: it fails only after that many seconds without output, so code that keeps printing is never cut off. The wait no longer polls the kernel library's busy loop (upstream [#185](https://github.com/googlecolab/google-colab-cli/pull/185)). Unlike Google's CLI, the default is still no limit, and a timeout still interrupts the kernel so the code stops too.
- **ssh:** `--identity/-i` accepts a public key (`.pub`) as well as a private key; the matching `.pub` file is read directly when present (upstream [#225](https://github.com/googlecolab/google-colab-cli/pull/225)).
- **auth:** `--auth=adc` no longer runs `gcloud config get-value project` on every command (upstream [#218](https://github.com/googlecolab/google-colab-cli/pull/218)).

### Added

- **auth:** on Linux, a warning when the keyring collection is locked, so you know why the CLI is waiting on an unlock prompt (upstream [#204](https://github.com/googlecolab/google-colab-cli/pull/204)).

### Removed

- **console:** **BREAKING:** `colab console` is removed, following Google's CLI (upstream [#205](https://github.com/googlecolab/google-colab-cli/pull/205)). Use `colab ssh -s NAME` for an interactive shell and `colab ssh -s NAME -- CMD` for one command; where ssh can't work, pipe `!`-prefixed shell commands to `colab exec -s NAME`.

### Fixed

- **security:** the debug log, `sessions.json`, `settings.json` and session history files are created readable only by their owner, and older copies are tightened the next time the CLI uses them (upstream [#196](https://github.com/googlecolab/google-colab-cli/pull/196)).
- **security:** access tokens, runtime proxy tokens, OAuth codes, client secrets, auth headers and cookies are no longer written to the debug log. Logs from older versions may contain credentials and can be deleted (upstream [#196](https://github.com/googlecolab/google-colab-cli/pull/196)).
- **download:** notebooks downloaded as JSON are valid JSON again (upstream [#232](https://github.com/googlecolab/google-colab-cli/pull/232)).
- **new, run, ssh:** unknown `--gpu`/`--tpu` values are rejected with the supported list instead of silently picking A100 or v6e1 (upstream [#211](https://github.com/googlecolab/google-colab-cli/pull/211)).
- **security:** when a file command fails (`upload`, `download`, `ls`, `rm`), the error no longer shows the runtime proxy token from the request URL.
- **ssh, forward (Windows binary):** closing the terminal tab or force-killing the standalone `colab.exe` also ends ssh.exe and its proxy. Before, they kept running in the background.
- **ssh, forward:** without an SSH key, `colab ssh` and `colab forward` exit 2 with a clear message before creating a runtime, instead of ssh's exit 255 after one was created. The message names other ed25519/ECDSA keys found in `~/.ssh` and how to pass one with `-i`.
- **edit:** a failing editor gives a one-line error (exit 1) instead of a traceback.
- **files (Git Bash on Windows):** `colab ls /content` and the other file commands work from Git Bash, which rewrote the remote path to `C:/Program Files/Git/content`.
- **version:** a local install (`uv run colab version`) and binaries built from it report the current commit's version, not the one from when the environment was created.

## [0.7.5.2] - 2026-11-03

Still based on Google's Colab CLI 0.7.5.

### Added

- **release:** standalone `colab` binaries for Windows, Linux and macOS (x64) are attached to every release, built with PyInstaller: no Python or uv needed. The binary runs itself as the ssh ProxyCommand, so `colab ssh` and `colab forward` work from it; `colab update` points binary users to the download.
- **stop:** `colab stop --orphans` lists the server-side runtimes that have no local session (`[?]` in `colab sessions`) and stops them after asking (`--yes` to skip the question). They may include runtimes opened in the Colab web UI or on another machine, so nothing is stopped without that list.

### Fixed

- **ssh, windows:** `ssh.exe` and its proxy no longer keep running after the `colab` process that started them is killed (a closed terminal tab, a stopped tool): they are tied to it with a kill-on-close job object.
- **ssh:** the proxy's WebSocket handshake gives up after 30 s instead of waiting forever; an open session has no time limit.
- **ssh, windows:** `colab ssh` and `colab forward` work from Git Bash: they run Windows OpenSSH instead of the MSYS `ssh` first on PATH, which broke the ProxyCommand (`exec: C:Users...python.exe: not found`).
- **ssh:** a passphrase-protected key no longer hangs `colab ssh`/`colab forward` when there is no terminal to ask on; it exits with a message instead.
- **update:** on Windows, a CLI installed with `uv tool install` is now recognized, so the upgrade hint suggests `uv tool install --force <wheel>` instead of `pip`.
- **release:** the release workflow no longer shows as failed when GitHub cannot provide a macOS runner; macOS is tested by CI on every push to main.
- **ci:** macOS jobs run on `macos-15-intel` instead of `macos-latest` (macOS 26 arm64), whose runners often were not available, so macOS checks no longer stay pending or get cancelled.

## [0.7.5.1] - 2026-11-03

First release of this fork: Google's Colab CLI 0.7.5 with Windows fixes and extra features on top. Versions are numbered 0.7.5.N to show the Google release they are based on.

### Changed

- **update:** `colab update` and the daily check offer this fork's GitHub releases (and `colab update --install` installs the release wheel). Google's PyPI releases are only announced when Google ships a newer base version, never installed, so an update can no longer replace the fork with Google's package.
- **ssh:** Every `colab ssh` WebSocket now sends `X-Colab-Client-Agent: colab-cli` and the query values `colab-client-agent=colab-cli` and `colab-client-agent=ssh-mode-<mode>`, where the mode is `interactive` for plain `colab ssh`, `cmd` for `colab ssh -- CMD`, and `proxy` otherwise.
- **ssh:** When the server rejects a connection with HTTP 429 and reports its
  SSH session limit, `colab ssh` now says the limit is reached (N of N sessions
  in use on the runtime) and that the limit depends on the Colab plan. A 429
  without a usable limit keeps the previous message.
- **exec, run:** `--timeout` now defaults to no limit; a value interrupts the kernel when it is exceeded and exits 1 with one line. Before, code that ran longer than the old 30 s default could fail with `Timeout waiting for reply` after it had finished.

### Added

- **secrets:** `colab secret set NAME[=SOURCE]...` and `--secret` on `colab exec` and `colab run` put tokens into the kernel's environment without taking the value on the command line. SOURCE is `env` (default), `env:VAR`, `prompt`, `hf-cli` or `gh-cli`; values are written as `***` in the session history.
- **ssh:** `colab ssh -L PORT` (repeatable, also `LOCAL:REMOTE` and `LOCAL:HOST:REMOTE`), `-N/--no-shell`, and `colab forward PORT...` forward local ports to the runtime. The runtime is kept alive while a forward is open (`--no-keep-alive` to turn it off).
- **share:** `colab share PORT [--via cloudflared|ngrok]` gives a runtime port a public URL; it keeps the runtime alive until Ctrl+C, or `--detach` leaves the tunnel running. `--list` and `--stop [PORT]` manage shares.
- **keepalive:** `colab keepalive [--minutes N]` keeps a runtime alive without running code.
- **hf:** `colab hf login` and `colab hf download REPO_ID` for Hugging Face on the runtime.
- **clone:** `colab clone REPO [DEST]` clones `owner/name` or an https URL onto the runtime; private GitHub repositories use `GH_TOKEN`, `GITHUB_TOKEN` or the local `gh` login, and the token is not stored in the URL or `.git/config`.
- **ssh:** `colab ssh [-s NAME] -- CMD` runs one command on an existing runtime and exits with its status. Output is byte-exact when piped (a PTY only when stdin and stdout are terminals), and it never creates a runtime. Its handshake is tagged `ssh-mode-cmd`.
- **prompts:** `COLAB_CLI_PROMPT_FROM_STDIN=1` makes CLI prompts read their answer from stdin, for programs that drive the CLI and own the terminal.

### Fixed

- **ssh:** `colab --config FILE ssh` and `colab --auth adc ssh` now keep those options in the ProxyCommand that `colab ssh` starts, so it uses the same sessions file and auth provider instead of the defaults.
- **windows:** `colab console` works in PowerShell and cmd.exe (raw keys, ANSI color), and `colab drivemount` shows the consent link and waits for Enter on the console.
- **windows:** `colab edit` no longer fails with `PermissionError` on its temporary file, and Windows `$EDITOR` paths (backslashes, `.cmd` launchers) work.
- **console:** piped `colab console` no longer cuts off its output on a fresh runtime or leaks terminal replies into the next prompt.
- **exec:** `colab exec` exits 1 when the code or a notebook cell raises; `--cells`, `--stop-on-error`, `--check` and `--check-only` select and pre-check notebook cells.
- **sessions:** a running command reports a stopped session in one line instead of a traceback, and no longer puts a stopped session back into `sessions.json`.
- **ssh:** a `%` in a session name or identity path no longer breaks the ProxyCommand; a passphrase-protected `--identity` key asks for its passphrase instead of hanging.
- **windows:** non-ASCII scripts and output work in every Windows code page. `colab exec -f` and `colab run` read scripts like Python does (coding cookie or BOM, else UTF-8) instead of failing with `UnicodeDecodeError`, and redirected output and `colab.log` are UTF-8, so Japanese and other text no longer raises `UnicodeEncodeError` in a pipe or file.

## [0.7.1] - 2026-09-14

### Fixed

- **build:** Pin core metadata to version 2.4 for both the wheel and the sdist.
  hatchling 1.32.0 bumped its default to 2.5, which our publishing pipeline
  rejects, so 0.7.0 was built but never reached PyPI. `colab ssh` (added in
  0.7.0) was therefore unavailable to anyone installing from PyPI.

## [0.7.0] - 2026-09-03

### Changed

- **deps:** Bump cryptography from 49.0.0 to 50.0.0 ([#98](https://github.com/googlecolab/google-colab-cli/pull/98)), and pyasn1 from 0.6.3 to 0.6.4 ([#87](https://github.com/googlecolab/google-colab-cli/pull/87)).
- **lockfile:** Upgrade lockfile dependencies via `uv lock --upgrade`. ([#67](https://github.com/googlecolab/google-colab-cli/pull/67))
- **skill:** Move the CLI help skill details into a dedicated `SKILL.md`. ([#55](https://github.com/googlecolab/google-colab-cli/pull/55))
- **docs:** Update `AGENTS.md` with instructions for the release tagging workflow. ([#66](https://github.com/googlecolab/google-colab-cli/pull/66))

### Added

- **ssh:** Add `colab ssh` command to provide secure SSH-over-WebSocket direct access to the Colab runtime VM. ([#88](https://github.com/googlecolab/google-colab-cli/pull/88))
- **execution:** Add `--env KEY=VALUE` flag to `colab run` and `colab exec` commands to allow injecting custom environment variables into the running kernel. ([#65](https://github.com/googlecolab/google-colab-cli/pull/65))
- **session:** Add `--high-mem` flag to machine shape selection when creating a new session to support high-RAM resources. ([#105](https://github.com/googlecolab/google-colab-cli/pull/105))

### Fixed

- **session:** Surface a friendly error message on 412 GPU/TPU allocation failure instead of printing a raw traceback. ([#112](https://github.com/googlecolab/google-colab-cli/pull/112))
- **runtime:** Support both `ColabKernelClient` and standard `KernelClient` in the runtime layer to improve compatibility across environments. ([#95](https://github.com/googlecolab/google-colab-cli/pull/95))

## [0.6.0] - 2026-06-16

### Changed

- **auth:** OAuth2 login now uses a remote copy-paste flow instead of a
  localhost callback server. The CLI prints an authorization URL with
  `redirect_uri=https://sdk.cloud.google.com/applicationdefaultauthcode.html`
  and `token_usage=remote`, then reads the pasted code from stdin. This works
  in headless/remote environments where a browser cannot reach a local
  callback port. ([#54](https://github.com/googlecolab/google-colab-cli/pull/54))

### Added

- **display output:** Rich rendering for `display_data` output via a shared
  `render_display_data()` helper. HTML is converted with `html2text` and
  rendered as Markdown, following a `text/markdown > text/html > text/plain`
  priority; `text/plain` is wrapped with `Text.from_ansi` to preserve embedded
  ANSI escapes. Applied consistently across `exec`, `console`/`repl`, and
  automation call sites. ([#58](https://github.com/googlecolab/google-colab-cli/pull/58))

### Fixed

- **keep-alive:** Replace the `RuntimeService/KeepAliveAssignment` RPC on
  `colab.pa.googleapis.com` with a Tunnel Frontend (TFE) HTTP ping
  (`GET /tun/m/<endpoint>/keep-alive/` with `X-Colab-Tunnel: Google`) on
  `colab.research.google.com`, authenticated by the user's own bearer token.
  The old RPC required `serviceusage` consumer access to Colab's internal
  project and returned HTTP 403 `USER_PROJECT_DENIED` for every external user,
  causing their sessions to be idle-pruned within minutes. The TFE ping needs
  no project entitlement; because the VM often does not answer on this path, a
  `ReadTimeout` is treated as success while genuine HTTP errors propagate.
  ([#14](https://github.com/googlecolab/google-colab-cli/issues/14), [#61](https://github.com/googlecolab/google-colab-cli/pull/61))

### Removed

- Dead grpc-web client-registry / API-key code path and the now-irrelevant
  `colaboratory`-scope / `pa.googleapis.com` pre-flight remediation messaging,
  superseded by the TFE keep-alive ping. ([#61](https://github.com/googlecolab/google-colab-cli/pull/61))

[0.8.1.1]: https://github.com/arlinamid/google-colab-cli/releases/tag/v0.8.1.1
[0.8.0.6]: https://github.com/arlinamid/google-colab-cli/releases/tag/v0.8.0.6
[0.8.0.5]: https://github.com/arlinamid/google-colab-cli/releases/tag/v0.8.0.5
[0.8.0.4]: https://github.com/arlinamid/google-colab-cli/releases/tag/v0.8.0.4
[0.8.0.3]: https://github.com/arlinamid/google-colab-cli/releases/tag/v0.8.0.3
[0.8.0.2]: https://github.com/arlinamid/google-colab-cli/releases/tag/v0.8.0.2
[0.8.0.1]: https://github.com/arlinamid/google-colab-cli/releases/tag/v0.8.0.1
[0.7.5.2]: https://github.com/arlinamid/google-colab-cli/releases/tag/v0.7.5.2
[0.7.5.1]: https://github.com/arlinamid/google-colab-cli/releases/tag/v0.7.5.1
[0.7.0]: https://github.com/googlecolab/google-colab-cli/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/googlecolab/google-colab-cli/compare/v0.5.11...v0.6.0
