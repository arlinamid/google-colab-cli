---
log:
2026-12-13: No workflow builds the standalone binary any more (GitHub turned Actions off on the fork again); the binary, tray included, is built by hand with `packaging/build_binary.py`, and `colab tray --self-check` is run on it by hand.
2026-11-20: File manager: a progress bar with files done / total, the file and the time (`--progress` lines from `upload`/`download`), a Cancel button that stops the whole process tree (taskkill /T on Windows; SIGTERM elsewhere, on which scp is killed), a red banner and a read-only remote side when the runtime is gone (from the tray's refresh or a "Session not found"), and a note that a failed or cancelled scp may leave a cut-short file. Section 5 documents the window in full. Tested live: per-file progress on a 30-file upload, cancel over the contents API (7 of 60 files copied) and over scp (no scp left running), and the banner after `colab stop` with the window open.
2026-11-20: A two-pane file manager (`tray/files.py`, argv in `tray/file_ops.py`), opened with the Files button of a local card, in the style of Total Commander: this computer on the left (drive list, Up), the runtime on the right from `content`. Copy by drag and drop, the Upload/Download buttons or F5; F7 new folder, F8 delete (a local file goes to the recycle bin, a remote one after a confirmation, `rm -r` for a folder), Enter or double-click opens, Backspace goes up. The line at the bottom runs a command in the runtime's folder (`colab ssh -- sh -c` over ssh, otherwise `colab exec` with Python on stdin, so no key is needed). Transfers go over the contents API or scp (`--via`), chosen at the top and saved as `tray_transfer`. Every action is a CLI subcommand run with QProcess, one at a time. Tested live: the window's runner uploaded, downloaded, ran a command and deleted on an attached web UI runtime; the user tried it from the tray.
2026-11-20: The SSH and forward buttons use `ssh_identity` from `settings.json` (or `COLAB_CLI_SSH_IDENTITY`) when the key is not `~/.ssh/id_ed25519` / `id_ecdsa`; before, they ended with "no SSH public key found".
2026-11-20: A card without a wrapped line (an idle runtime, such as one just attached with Connect) has no height for width, and Qt then returns about 1 px: the card list collapsed and the panel looked empty. Each card now takes the larger of its size hint and its height for the panel width.
2026-11-20: The card of a runtime with no local session also has a Connect button, which runs `colab attach --endpoint <id>`; the runtime then becomes a normal card with Log and SSH.
2026-11-20: A runtime with no local session (one opened in the Colab web UI or on another computer) can be stopped from the panel. Its card shows the endpoint instead of `?`, says where it may be open, and has only a Stop button (no session for Log or SSH); Stop runs `colab stop --endpoint <id>` after a dialog that says it stops there too. Before, the card had no buttons, only the `colab stop --orphans` hint. Dialogs have a fixed width with wrapped texts (the radio buttons do not wrap, so each choice is a wrapping label beside one) and are kept inside the screen. Card heights are measured after styling and with word wrap (`totalHeightForWidth(CARDS_WIDTH)`), which had cut off a card's last line and buttons. Tested live with two web UI runtimes stopped from the panel.
2026-11-19: The panel image (`docs/images/tray_panel_training.png`) rendered again with the fork's own logo; the 2026-11-13 image still showed the earlier orange logo. Same example data as before (the demo profile at epoch 2 of 5, no account balance or own profiles).
2026-11-18: About window (`TrayApp.open_about`): the logo, "Hybrid edition", the installed version (`auto_update.get_app_version`, selectable), what the fork adds, links to this fork, its releases and Google's original, and the Apache 2.0 license; English and Hungarian. Opened from the tray menu (Refresh now, Settings, About, Quit) and by clicking the logo in the panel header (`Panel.about_clicked`, tooltip "About"). Checked on screenshots of the dialog and the panel rendered with Windows fonts.
2026-11-14: The fork's own logo (`tray/colab.svg`): Colab's C, and a teal ring (#16A6B6, #087783) in place of the orange one, so the fork's tray and binary are told apart from Google's tools. The tray draws it with its status dot as before. The Windows binary has it as its icon: `packaging/build_binary.py` draws it with Qt on a transparent square at 16–256 px into `build/colab.ico` (PNG images in an .ico) and `colab.spec` sets `icon=`; Linux and macOS binaries have no icon of their own (a macOS icon needs an .app bundle). Live: the local Windows build shows the logo in Explorer (the 32 px icon read back from the exe: the C orange, the ring teal), `tray --self-check` ok.
2026-11-14: No terminal window for the tray on Windows. `--detach` used `CREATE_NO_WINDOW | DETACHED_PROCESS`; Windows ignores the first next to the second, so the binary's onefile child got a console window of its own, and closing it ended the tray. Now `CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP`. A tray alone on its console (a shortcut, Explorer, the binary's Run key at sign-in) restarts itself that way and exits (`_owns_console`: every other process on the console is one of its launchers, which for uv's colab.exe is argv[0] without `.exe`). Live on Windows, dev install and binary: started in a console of its own, the first process exits in 2.5–4 s and the tray runs on with no window (its conhost has none; no Windows Terminal process).
2026-11-14: The standalone binaries include the tray, on purpose and slim. Before, PySide6 got into them only because it is also a dev dependency, together with pytest and IPython; pyarrow (from jupyter-kernel-client) was more than half of the Windows binary. Built with `--no-dev --extra tray` and the exclusions in `packaging/colab.spec`, the Windows binary went from 109.7 MB to 44.3 MB (local build) with the panel inside. `colab tray --detach` from a binary failed silently: the onefile child reused the folder its parent had unpacked itself into, deleted when the parent exited; `packaging/colab_entry.py` now sets `PYINSTALLER_RESET_ENVIRONMENT=1`, so every child the binary starts unpacks itself. Hidden `colab tray --self-check` is the workflows' smoke test that Qt is inside. Live on the Windows binary: `--self-check`, `--snapshot`, the `--help` of every command, `tray --detach` keeps running.
2026-11-13: More tray settings (`settings.json`): the low-balance warning limit (`tray_low_balance_hours`, default 1 h at the current rate, 0 turns it off), the idle-runtime warning (`tray_idle_warn_minutes`, default 75), asking before a profile starts (`tray_confirm_start`, default on) and the terminal for Log and SSH (`tray_terminal`: empty is automatic, else a command with `{cmd}`; presets: Windows Terminal on Windows, GNOME Terminal, Konsole, Xfce Terminal, kitty, Alacritty, xterm on Linux; Terminal.app stays the automatic choice on macOS). `icon_state` and `events` take the limits as parameters; `colab tray --snapshot` uses the same settings.
2026-11-13: Start with the computer (`tray/autostart.py`, no Qt): per user and without administrator rights, a value in `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` (run with `pythonw.exe` next to `python.exe`, so no console window opens at sign-in), a LaunchAgent with `RunAtLoad` on macOS, an XDG autostart `.desktop` entry on Linux. The operating system keeps the setting (nothing in settings.json). A checkbox in the tray's settings (saving it again rewrites the command, e.g. after the install moved) and `colab tray --autostart on|off|status`. Live on Windows: `status` read the Run key and the command that would be written uses the venv's pythonw.exe; writing the Run key was left to the user (the agent's sandbox refuses persistent startup entries).
2026-11-13: Feedback while a profile starts. Creating a runtime takes 1–3 minutes and the panel showed nothing until it existed, so a GPU profile was clicked twice: two T4s, the first left as an orphan. Now a click is answered at once (a notification and a "Starting" card with a moving bar, the phase and the time so far: launching, getting a runtime, running the script, waiting for the service; the phase comes from the run's own lines in `tray-logs/NAME.log`, read from where this run starts). A kernel profile's runtime card says its script is still setting up, with the script's newest line. A profile cannot be started again while its run is alive (menu entry and main button disabled, a second click only notifies), and the tray refreshes every 10 s while a runtime is being created. `colab profile run` prints `Script finished on 'S'.` after a kernel script. Also: a runtime seen before its first job started (a profile's runtime is saved before its job) was looked at again only after IDLE_RECHECK_SEC (5 minutes); a new runtime is now watched on every refresh for its first NEW_RUNTIME_WATCH_SEC (3 minutes). Live (demo profile, CPU, through `TrayApp.start_profile`): the card appeared after 1 s, the second click started nothing, and the job's card showed "Running" 14 s after the click (before: idle for over 4 minutes).
2026-11-13: Screenshot of the panel during the demo profile (`docs/images/tray_panel_training.png`, rendered by the tray's own `Panel` from example data: no account balance or own profiles). The demo (`examples/tray_demo_train.py`, `examples/profiles.example.toml`) ran on a real desktop: progress, epochs and the falling loss on the card, and `stop_when_done` stopped the runtime after the job. Cost estimates in the tray and in budgets now use the runtime's own rate (docs/08_agent_feedback.md, D).
2026-11-13: The tray's own windows with help (`tray/windows.py`): a profile editor (list, a form whose fields follow the mode, file pickers, help for the focused field, validation that marks the field; saves through `profiles.py`, "Save and start", "Edit as text") and a log window (runs `colab job tail [-F]` or `colab log` with QProcess, Follow, Refresh, Copy; ANSI codes and progress-bar redraws are cleaned). Form logic without Qt: `tray/profile_form.py`. SSH stays in a terminal (interactive).
2026-11-13: `colab profile edit` (opens profiles.toml in $VISUAL/$EDITOR, creating it with commented examples, then validates it); the panel's profile menu has "Edit profiles…" and, with no profiles, the main button creates one. Refresh and Settings are icons in the header (no duplicate rows). Terminal actions (Log, SSH, job tail, profile edit) run through `python -m colab_cli.tray.hold`, so the window waits for Enter instead of closing when the command ends (Windows).
2026-11-13: Open port forwards are detected (`forwards.py`): the ssh processes that `colab forward` / `colab ssh -L` start (any tool, any CLI version) are found in the local process list, matched by session name and sessions file, and their local ports checked with a TCP connect. A runtime behind a forward is a service with an Open button. Live: the forward of a web UI (started by an older global `colab`) showed as a T4 service with `forward 8188`. Also fixed after the first try on a real desktop: sessions.json is read again on every refresh (a runtime created after the tray started was shown as an orphan), orphan cards have no actions, dialogs open on top of the panel.
2026-11-13: Initial design and implementation: progress over the whole run (`overall_percent`, epochs, notebook cells), notebooks as background jobs, `colab exec --var`, run profiles (`profiles.toml`, `colab profile`), the tray snapshot (`tray_model.py`, `colab tray --snapshot`) and the Qt tray panel (`colab tray`, the `[tray]` extra). Live: `integration/repro_tray_profiles/test.sh` (job profile with a snapshot while it runs and after, a notebook job with a `!` cell, a kernel profile that reuses the runtime and sets vars) and a kernel profile that forwards a web server (ready check through `colab forward`). The panel is checked offscreen in tests; on a real desktop it was not yet checked by a person.
---

# Design: Tray Panel, Progress and Run Profiles (`colab tray`, `colab profile`)

## Motivation

Following a run took commands: `colab sessions`, `colab job status`,
`colab usage`. The goal is a compact panel, opened from the system tray on
Windows, macOS and Linux, that shows at a glance what runs, how far it is and
how many compute units (CU) are left, and starts saved run setups
("profiles") with one click. The visual design is a dark panel with one card
per runtime (progress bar, ETA, main metric; Log, SSH and Stop buttons), a
compute-unit card and a "Start profile" split button.

## Principles

- **The tray is its own, optional, long-running process** (`colab tray`). It
  is the one exception to the fire-and-forget rule (AGENTS.md item 7); every
  other command keeps it.
- **The tray changes nothing by itself.** Every action runs one of the CLI's
  subcommands as a child process with the same global options
  (`common.colab_argv()`: the standalone binary runs itself, a Python install
  runs `python -m colab_cli`): `colab job stop`, `colab stop`,
  `colab profile run`, and `colab job tail` / `colab log` / `colab ssh` in a
  new terminal window.
- **The tray never keeps a runtime alive.** It sends no keep-alive and does
  not use the kernel. It reads a runtime's job files (Contents API) on every
  poll only while a job runs there; a runtime without a running job is looked
  at again every 5 minutes (to notice a job started from a terminal); an
  orphan (no local session) never. The account's CU info is read every 5
  minutes. A foreground `colab exec` is seen from the local state only.
- **No secrets** on the panel, in notifications or in profiles: a profile
  names `colab secret` entries.

## 1. Progress over the whole run

What `colab job status` already had: the tqdm bar of the current line
(percent, n/total, ETA), `colab_feedback.report()` metrics with their trend,
a stall flag, the last output and a diagnosis. Added:

- `report(epoch=, epochs=)` (epoch counted from 1) or `report(step=, total=)`
  give `overall_percent`: `(epoch - 1 + bar/100) / epochs`, or
  `step / total`. These counters are left out of the metric trend.
- **Notebooks as background jobs**: `colab job start -f nb.ipynb` and
  `colab run --detach nb.ipynb`. The CLI sends the non-empty code cells
  (`cells.json`, labels as in `colab exec`: `cell 3 (Setup)`) and a driver
  (`job_vm.NOTEBOOK_SOURCE`) that runs them in order in one IPython shell
  (`InteractiveShell`, plain tracebacks), so `!cmd`, `%magic` and `%%cell`
  magics work; the first failing cell ends the job with exit code 1. Each
  cell prints `##colab-cell I/N LABEL` first; the runner turns it into
  `status.cell` and resets the bar. Without IPython the cells run as plain
  Python. `colab run` without `--detach` refuses a notebook (exit 2), before
  a runtime is created.
- The job record (`colab job status --json`) gains `cell`, `epoch`
  (`{current, total}`), `overall_percent` (100 once succeeded) and
  `last_output_age_s` (also after the job ended).
- A foreground `colab exec` records the cell it runs in
  `SessionState.activity` (`file`, `cell`, `total`, `label`, `started_at`);
  `colab status` prints it and the tray reads it without touching the VM.

## 2. Run profiles

`profiles.toml`, next to `sessions.json` (it follows `--config`), read with
`tomllib`, written owner-only. `colab profile add` and `rm` rewrite the file
(comments are lost); `colab profile edit` opens it in `$VISUAL`/`$EDITOR` (created with commented examples when missing) and checks it afterwards; `colab profile path` prints its path.

```toml
[train-t4]                       # mode = "job" (default)
script = "C:/work/train.py"      # .py or .ipynb; relative to profiles.toml
args = ["--epochs", "3"]
gpu = "T4"                       # or tpu = "V5E1"; neither: CPU
high_mem = false
budget = 2.0                     # CU, enforced on the runtime
secrets = ["HF_TOKEN"]
env = { WANDB_MODE = "offline" }
stop_when_done = true            # default: the tray stops the runtime after the job
description = "Fine-tune on a T4"

[comfyui]                        # a server in the kernel, forwarded
script = "~/work/comfyui_server.py"
mode = "kernel"
session = "comfyui"              # fixed name; reused while it is alive
gpu = "T4"
vars = { SERVER_CONFIG = { access = "forward" } }
forward = [8188]                 # PORT, LOCAL:REMOTE or LOCAL:HOST:REMOTE
ssh_key = "~/.ssh/colab_key"
ready = "http://127.0.0.1:8188/system_stats"
open = "http://127.0.0.1:8188"
stop_when_done = false
```

Validation (pydantic `Profile`, unknown keys rejected by name): GPU/TPU from
the same tables as `colab new`; not both; `budget > 0` and only in job mode;
`vars` only in kernel mode (a job is its own process; use `env`); `args` only
in job mode; `vars` names must be Python names; `forward` entries must look
like ports. `ready` defaults to `open`.

`colab profile run NAME`:

- **job**: on its live `session`, `colab job start -f SCRIPT`; otherwise
  `colab run --detach -s NAME-MMDD-HHMMSS ...` (a new runtime). The session
  is marked with `profile` and `stop_when_done` (new optional
  `SessionState` fields); the tray stops it once the job ends. Without the
  tray the runtime keeps running, which the command says.
  `--foreground` runs `colab run` and waits (the runtime stops at the end).
- **kernel**: with `forward`, the SSH key is checked first (as `colab ssh`
  does). Then `colab new` (or reuse), `colab exec -f SCRIPT` with
  `--var NAME=JSON` for each `vars` entry (and `[colab] Script finished on
  'S'.` once it succeeds, which the tray follows), then `colab forward` in the
  foreground; once `ready` answers (any status below 500), `open` is opened
  in the browser (`--no-open` skips it). Ctrl+C closes the forward. With
  `stop_when_done` the runtime is stopped when the run ends (also after a
  failure).

`colab exec --var NAME=VALUE` (VALUE is JSON, else a string) sets Python
globals once, before the first cell; useful for any notebook or script that
reads settings from globals (e.g. `#@param` cells).

## 3. The snapshot (`tray_model.py`)

`collect_snapshot(state, prev)` returns `{schema, type: "tray_snapshot",
taken_at, last_ok_at, ok, error, account, sessions[]}`; each session has
name, endpoint, hardware, `local`, `profile`, `stop_when_done`, `running`,
`activity`, `last_execution_at`, the newest `job` record,
`jobs_checked_at` and `first_seen_at`. Job files are read on every refresh
while a job runs and during a runtime's first `NEW_RUNTIME_WATCH_SEC`
(3 minutes: a profile's runtime is saved before its job starts), otherwise
every `IDLE_RECHECK_SEC` (5 minutes). A failed refresh keeps the previous data (`ok` false,
`error` set). Pure functions on top of it:

- `icon_state(snap, now, interval)`: level, colour and the same in words.
  Worst first: **stale** (no successful refresh for two intervals), **error**
  (refresh failed, a failed job), **warning** (no output from a job, less than
  an hour of CU at the current rate, a runtime idle for more than 75 minutes,
  which Colab reclaims at about 90), running, idle, none. `reasons` carries
  the codes for translation.
- `card_model(entry)`: state (running, stalled, done, failed, stopped, idle,
  service), progress (`overall_percent`, or the cell of a foreground exec);
  without progress the card shows the age of the last output; main metric
  (`loss` if reported) with its trend; epoch, cell, ETA, diagnosis.
- `cu_model(account)`: balance, rate and hours left; always marked as an
  estimate (balance divided by the current rate).
- `events(prev, cur)`: job finished, failed (with its diagnosis code),
  stopped, stopped by the budget; a runtime gone; the balance dropping under
  an hour.
- `sessions_to_stop(snap, already)`: profile runtimes with `stop_when_done`
  whose job ended.
- `start_progress(log_text)`: where a `colab profile run` is, from its
  output: launching, allocating (`Creating session 'S'...`, which also names
  the runtime), setup (`Session READY` / `Reusing runtime`), waiting_ready
  (`Waiting for URL`), ready (`Started job`, `Script finished`, `Ready:`),
  plus the newest other line (of a progress bar, its last drawing).
  `merge_starts(cards, starts, now)`: a start whose runtime is not in the
  snapshot yet gets a card of its own (state `starting`, `pending`: no
  buttons); a kernel profile's idle or service card becomes `starting` with
  the script's newest line until the start is over.

`colab tray --snapshot [--json]` prints the snapshot (with `icon`, `cards`
and `cu`) and exits; it needs no GUI, so scripts, agents and the live test
use it.

### Port forwards

`forwards.scan_forwards()` finds the forwards open on this computer without
asking the runtime: `colab forward` and `colab ssh -L` run
`ssh -o ProxyCommand="... ssh --proxy-mode -s NAME ..." -L LOCAL:HOST:REMOTE`,
so the ssh processes are listed (Windows: `Get-CimInstance Win32_Process`,
Linux: `/proc/*/cmdline`, macOS: `ps`), parsed for the session name, the
`--config` of the ProxyCommand and the `-L` values, and each local port is
checked with a TCP connect to 127.0.0.1. Only forwards of the same sessions
file count. Each snapshot entry gets `forwards` (`local_port`, `remote`,
`listening`); the card becomes a **service** with "forward: 8188" and an
**Open** button (`http://127.0.0.1:PORT`, or the profile's `open` URL), and
a forwarded runtime is not warned about as idle (the forward keeps it alive).
Whichever tool started the forward does not matter, nor its CLI version.

## 4. The panel (`tray/`, the `[tray]` extra)

![The tray panel while the demo profile trains: epoch 2 of 5, the loss
falling, the CPU runtime's rate and the balance](images/tray_panel_training.png)

`uv tool install "google-colab-cli[tray] @ git+https://github.com/arlinamid/google-colab-cli"`
adds PySide6-Essentials. Qt was chosen over pystray (a native menu cannot
draw cards and progress bars) plus a separate window: one event loop for the
icon, the panel and notifications (no main-thread clash on macOS), a tray
icon on Linux without PyGObject (StatusNotifier), and native SVG.

The standalone binary includes the panel. It is built by hand (no workflow builds it since December 2026) with the `[tray]`
extra and without the dev tools (`uv run --locked --exact --no-dev --extra
tray`), and `packaging/colab.spec` leaves out what neither the CLI nor the
panel loads: pyarrow, pandas, IPython and jedi (jupyter-kernel-client pulls
them in to move variables between kernels), pytest, QtNetwork, Qt's
translations and the software OpenGL renderer (`packaging/build_binary.py`:
`EXCLUDED_MODULES`, `keep_file`). `colab tray --self-check` (hidden) loads the
panel's Qt code and draws the icons offscreen; run it on each binary you
build.

- `colab tray [--interval 30] [--detach]`: refuses without a desktop (no
  `DISPLAY`/`WAYLAND_DISPLAY`, or WSL: exit 2, pointing to `--snapshot`) or
  without the extra (exit 2 with the install command); one instance per
  config directory (`tray.lock`); `--detach` restarts itself without a
  console window. On Windows that is a hidden console of its own
  (`CREATE_NO_WINDOW`, never with `DETACHED_PROCESS`, which cancels it, so
  the binary's unpacked child opened a window of its own) and
  `COLAB_TRAY_DETACHED=1`. A tray that finds itself alone on its console
  (started from a shortcut, Explorer or the binary's Run key: only its own
  launchers there, `_console_is_ours`) does the same and exits, so the
  window closes after a moment; in a terminal it stays in the foreground.
- `colab tray --autostart on|off|status`: start the tray when the user signs
  in, stop doing so, or show the command that runs then; exits without the
  GUI. `tray/autostart.py` keeps it where the operating system looks, per
  user, no administrator rights: Windows
  `HKCU\Software\Microsoft\Windows\CurrentVersion\Run\Colab CLI tray`
  (python.exe becomes pythonw.exe so no console window stays open; the
  standalone binary is used as it is),
  macOS `~/Library/LaunchAgents/com.github.arlinamid.colab-cli.tray.plist`
  (`RunAtLoad`), Linux `$XDG_CONFIG_HOME/autostart/colab-cli-tray.desktop`
  (default `~/.config`). The command is `colab_argv()` plus `tray`, so the
  global options in use carry over; the tray's lock keeps a second copy out.
- `app.py`: a `QTimer` starts `collect_snapshot` on a `QThreadPool` worker
  (the only thread that uses the CLI state); the result arrives as a signal.
  The icon (`icon.py`) is the fork's logo with a coloured dot; the tooltip says
  the state in words (`actions.status_text`), errors and stale data included.
- `panel.py`, after the design: header (logo, which opens About; connection
  state; settings);
  "Active sessions" with a count; one card per runtime in a scroll area that
  shows three at most (more scroll); the CU card with "Estimated time left";
  the "Start profile" split button (main button: the last profile used;
  arrow: all profiles); Refresh, Settings; "Updated: ..." (yellow when stale)
  and Quit. Line icons are drawn in `glyphs.py`; the metric arrow is green
  when it moves the good way (a loss going down). The panel hides when it
  loses focus, except while one of its dialogs is open.
- **Stop** asks first, and each choice says what stops: only the job (the
  runtime keeps running and using CU) or the whole runtime (unsaved files
  are lost; a forward or service the tray started is closed too). Without a
  running job only the runtime can be stopped. A runtime with no local
  session is stopped by its endpoint (`colab stop --endpoint`), and the
  dialog says it may be open in the Colab web UI or on another computer.
- **Files** opens a two-pane file manager for the runtime; see section 5.
- **Log** opens a window that runs `colab job tail -n 200` (Follow adds
  `--follow` while the job runs) or, without a job, `colab log -n 200`, and
  shows the output as it comes; a help line says what it shows and where the
  full log is. **SSH** opens a terminal (an interactive shell needs one); it
  waits for Enter when the shell ends (`python -m colab_cli.tray.hold`).
- **Edit profiles** (in the profile menu, or the main button when there are
  none) opens the profile editor: the profiles on the left; on the right a
  form whose fields follow the mode (job: arguments, budget; kernel: Python
  variables, forwards, SSH key, URLs), file pickers for the script and the
  key, and a help box for the field in focus (the same text as its tooltip).
  Saving validates through the Profile model and marks the wrong field;
  "Save and start" starts it; "Edit as text" opens `colab profile edit`.
- **Start profile** asks first, naming the mode, hardware, the account's
  current rate and the session it reuses. The tray runs
  `colab profile run NAME` as a child (output appended to
  `tray-logs/NAME.log`; the tray reads it from where this run starts) and
  answers at once: a notification and a **Starting** card with a moving bar,
  the phase and the time so far ("Getting a runtime (1–3 min)… · 47 s
  elapsed"). While the run is alive the profile cannot be started again: its
  menu entry and the main button are disabled ("NAME starting…", then "NAME
  running" for a kernel profile that keeps a forward open), and a second
  click only notifies; creating a runtime takes minutes and a second click
  used to create a second runtime. The panel refreshes every 10 s until the
  runtime is there. A kernel profile that keeps running shows as a "service"
  card with an **Open** button; a non-zero exit is notified with the log path.
- **About** (tray menu, or a click on the panel's logo): logo, edition,
  version, what the fork adds, links to the fork, its releases and Google's
  original, and the license.
- Notifications follow `events()`; `stop_when_done` runtimes are stopped
  once (`colab stop`), with a notification.
- Settings (`settings.json`): refresh interval, notifications, language
  (system, Hungarian, English); **Ask before a profile starts**
  (`tray_confirm_start`); the warning limits, **low balance under N hours**
  at the current rate (`tray_low_balance_hours`, 0 turns it off) and **idle
  runtime after N minutes** (`tray_idle_warn_minutes`), which `icon_state`,
  `events` and `colab tray --snapshot` use; the **terminal for Log and SSH**
  (`tray_terminal`): empty is automatic (a new console on Windows,
  Terminal.app on macOS, the first terminal found on Linux), else a command
  where `{cmd}` stands for the command, as its own word (the arguments) or
  inside one (a quoted command line), e.g. `wt -w new {cmd}`,
  `alacritty -e {cmd}`; the list offers presets per platform; and **Start
  with the computer**, which the
  operating system keeps (see `--autostart`): saving with it on writes the
  command again, so a moved install is picked up; an error is notified. The panel's texts are in `i18n.py`; the CLI
  stays English.
- The fork's logo (`tray/colab.svg`, also the Windows binary's icon) is made
  from the Colab logo of homarr-labs/dashboard-icons (Apache-2.0): Colab's C
  and a teal ring. The Colab logo is a trademark of Google.

## 5. The file manager (`tray/files.py`)

The Files button of a local card opens a two-pane window for that runtime,
in the style of Total Commander. `tray/file_ops.py` (no Qt) turns every
action into argv for one of the CLI's own subcommands; the window runs them
with QProcess, one at a time, and never talks to the runtime itself.

### Layout

| Part | What it is |
|------|------------|
| Banner (red, hidden normally) | Shown when the runtime is gone; see *When the runtime goes away*. |
| Transfer | Contents API or SSH / scp; remembered as `tray_transfer` in `settings.json`. Refresh re-lists the remote folder. |
| Left pane: *This computer* | Drive list (`QDir.drives()`), path field (type a path and press Enter), up button (parent). A `QFileSystemModel` view of the folder. |
| Right pane: *Colab runtime* | Path field (contents-API path such as `content/data`), up button, and the listing from `colab ls --json`: name (folders end in `/`), size, modified. Starts at `content` (`/content`); `..` goes up, up to the runtime's root. |
| Button bar | Upload, Download, F7 New folder, F8 Delete. |
| Command line | `/content/...$` prompt and a field: runs a command in the remote folder. |
| Output | What every command printed (transfers, errors, command output). |
| Progress | A bar and a Cancel button while something runs; the status line under it. |

### Keys and mouse

| Action | How |
|--------|-----|
| Copy | Drag files or folders from one pane to the other (also from Explorer / Finder onto the right pane), the Upload / Download buttons, or F5 (copies the selection of the focused pane to the other pane's folder). Dropping on a folder copies into that folder. |
| Open | Enter or double-click: a folder opens; a local file opens in its default program; a remote file does nothing. |
| Up | Backspace, or the up button. |
| New folder | F7 (in the focused pane). |
| Delete | F8 (in the focused pane), after a confirmation. Local files go to the recycle bin (`QFile.moveToTrash`); remote ones are deleted for good (`colab rm`, `rm -r` for a folder). |
| Command | Type in the line at the bottom and press Enter. |

### Transfers

| | Contents API (default) | SSH / scp |
|---|---|---|
| Runs | `colab upload/download [-r] --via contents --progress` | `colab upload/download [-r] --via ssh` (OpenSSH scp through `colab ssh --proxy-mode`) |
| Needs | nothing | an SSH key: `ssh_identity` in `settings.json`, `COLAB_CLI_SSH_IDENTITY`, or `~/.ssh/id_ed25519` / `id_ecdsa`; no passphrase |
| Speed | base64 inside JSON: fine for code and small data | faster for big files |
| Progress | per file: "3 / 10 files, path, 0:12" and a filling bar (a download counts files without a total) | a moving bar and the time; no per-file data |
| A failure or cancel | each file is written whole or not at all; files copied before stay | the file being copied may be cut short (the window says so) |
| Limits | | a free CPU runtime takes one SSH connection at a time, so an open `colab ssh` makes scp fail with 429 |

A folder is copied with its subfolders, empty ones included. Copying onto an
existing remote folder of the same name merges into it over the contents
API; scp then puts the folder inside it.

### Command line

The command runs in the remote folder shown in the prompt. Over SSH it is
`colab ssh -s NAME -- sh -c "cd FOLDER && COMMAND"`; otherwise `colab exec`
gets Python on stdin that runs the command with `subprocess.run(shell=True,
cwd=FOLDER)` and prints its output and `[exit N]`, so it works without a key
(in the CLI's kernel, not a notebook's). The listing is refreshed after it.
If the connection ends, an ssh command ends with it; one run through
`colab exec` may go on running on the runtime.

### Cancel

Cancel stops the running command and drops the waiting ones. The window stops
the whole process tree: `taskkill /T /F` on Windows (a child such as scp
outlives its parent there), SIGTERM elsewhere, on which `colab upload/download
--via ssh` kills its scp. The output says what is left: over the contents API
the files copied before the cancel stay and the file being copied was not
written; over scp that file may be cut short.

### When the runtime goes away

On each refresh the tray tells every open file manager whether its runtime
is still a local session (`set_available`); a command that prints
`Session 'NAME' not found` does the same. Without the runtime the banner
says so, waiting commands are dropped, and the remote side (listing, path,
command line, transfer choice, Refresh, Upload, Download) is disabled; the
left pane still works. If the runtime comes back (for example it was only
missing from one refresh), the window lists it again.

### What it leaves behind

- On this computer: only what you download, in the folder you chose. Local
  deletes go to the recycle bin. `tray_transfer` is saved in `settings.json`,
  and every command adds its usual lines to
  `~/.config/colab-cli/history/NAME.jsonl` and `colab.log`. The window writes
  no temporary files.
- On the runtime: only what you upload or create. A delete through the
  contents API makes the Jupyter server create an empty `.ipynb_checkpoints`
  folder in the parent folder (seen live); it is harmless and stays visible,
  as hidden files are not hidden here.
- Everything on the runtime is lost when it stops.

### A runtime opened in the Colab web UI

Such a runtime has no local session, so its card has Connect and Stop only.
Connect runs `colab attach --endpoint ID`; the card then becomes a local one
with Log, SSH, Files and Stop, and the file manager works on the notebook's
`/content` (the CLI's commands run in their own kernel, not the notebook's).
Stop on that card stops it in the web UI too.

## Testing

- `tests/test_job_vm.py`: cell markers, the notebook driver with IPython and
  as plain Python. `tests/test_jobs.py`: `overall_percent`, `epoch`, `cell`,
  `last_output_age_s`, notebook cells and files. `tests/test_job_cmd.py`,
  `tests/test_run_json.py`: notebook jobs, `run` refusing a notebook without
  `--detach`. `tests/test_exec_notebook_options.py`: `activity`, `--var`.
- `tests/test_profiles.py`, `tests/test_profile_cmd.py`: the file, validation,
  writing, and `profile run` (the subcommands it calls, reuse, forward,
  readiness, stop_when_done, key check).
- `tests/test_tray_model.py`: the snapshot (no proxy access for idle runtimes
  between rechecks, a new runtime watched for its first job), icon levels,
  cards, CU, events, stop targets, start phases and starting cards.
  `tests/test_tray_actions.py`: texts in both languages, stop choices,
  commands, terminals. `tests/test_tray_cmd.py`: snapshot, desktop and extra
  checks, the lock, `--detach`. `tests/test_tray_panel.py`: the panel and
  controller on Qt's offscreen platform (skipped where Qt cannot load).
- Live: `uv run bash integration/repro_tray_profiles/test.sh`.

## Not done

- The panel on a real Linux desktop and on macOS was not tried (unit tests
  only; the autostart entries for both are tested as files). On Windows the
  tray ran on a real desktop (a CPU job profile, a GPU kernel profile); writing the
  sign-in Run key was tested with a fake registry and is checked by the
  user.
- A second `colab profile run NAME` from another terminal is not refused
  while the first is still creating its runtime; only the tray guards
  against a second start.
