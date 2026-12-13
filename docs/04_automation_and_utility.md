---
log:
2026-12-13: Releases no longer include standalone binaries (GitHub turned Actions off on the fork again, and the binary builds were removed from the workflows). For a binary, the upgrade hint and `colab update --install` now give `uv tool install <wheel URL>` for the release's wheel instead of a download from the releases page.
2026-12-11: Merged upstream's version-gated notices (#276) into this fork's updater: `colab update` and the daily check fetch `notices_url` next to the fork release and Google's PyPI, and print matching notices as `[colab] Notice: ...`. Unsolicited notices go to stderr like the upgrade banner. Google's notices describe Google's versions; they are matched against this fork's version, whose first three parts are the Google base. `check_for_updates` returns the fork version it found, and `colab update --install` installs only when that is newer (a failed check installs nothing). Upstream's stricter version parsing (no prerelease, dev, local or yanked versions) applies to both sources. `colab logout` is upstream's now (#266 merged); it was taken early on 2026-11-25.
2026-11-25: Took upstream PR #266 (`colab logout`, by Koji Shukawa) before Google merged it.
2026-11-20 (upstream #212 and #259, not merged here): upstream made the inline Drive hook in `commands/automation.py` parse propagation responses defensively and report failures instead of dumping HTML and retrying. This fork already does all of that in `drive_auth.perform_drive_authorization` (`parse_colab_json`, `explain_propagation_failure` with the multi-account guidance, an error reply to the kernel so the mount does not wait out its timeout), so the sync kept the fork's hook and tests.
2026-11-20: The unsolicited upgrade banner (daily background fetch and the cached banner) is printed to stderr, not stdout. With an older install it ended up in machine-readable stdout and broke `colab exec --json`, `colab run --json`, `colab tray --snapshot --json` and the other JSON outputs. An explicit `colab update` still prints its result to stdout.
2026-11-19: Added `colab logout` to clear stored OAuth2 credentials across all chained OS keyring backends (disambiguating missing entries from real keychain/KWallet failures and warning on `NoKeyringError`) and legacy `~/.config/colab-cli/token.json` without revoking Google Cloud SDK's shared OAuth client grant. Under `--auth=adc`, prints `gcloud auth application-default revoke`. Also invalidates cached runtime proxy tokens in `sessions.json` (warning if local sessions remain), resets cached API capability flags in `settings.json`, and suppresses the daily auto-update banner.
2026-11-13: `_get_adc_credentials` in `auth.py` now catches `DefaultCredentialsError` from `google.auth.default()` so missing local ADC prints the 4-scope `gcloud auth application-default login` command and exits 1 instead of surfacing `google-auth`'s stock unscoped setup message. Updated scope documentation to clarify that both `colaboratory` and `userinfo.email` are required by `colab.research.google.com`.
2026-11-12: `colab usage --json` prints one `colab.v1` record of type `usage` (`balance_cu`, `rate_cu_per_hour`, `hours_left_at_rate`, `assignments`); agents use it with the cost feedback of docs/08_agent_feedback.md.
2026-11-03: A uv tool install is detected on Windows too (`\uv\tools\` paths), so the upgrade hint and `--install` use uv there instead of pip.
2026-11-03: The update check watches two sources: this fork's latest GitHub release (offered and installed by `colab update --install`, as its wheel) and Google's PyPI package (only announced when it is newer than the Google version the install is based on, never installed: that would drop the fork's changes).
2026-11-03: Added section 11 (secrets, Hugging Face, clone, share, keepalive; details in 07_secrets_tunnels_integrations.md). `run_automation` now returns its outputs, can run in the session's own kernel (`session_kernel=True`), and `HistoryLogger.add_redaction` writes registered secret values as `***`.
2026-11-07: Optimized `_get_adc_credentials` in `auth.py` to stub `google.auth._cloud_sdk.get_project_id` around `google.auth.default()`. When ADC user credentials lack a `quota_project_id`, `google-auth` otherwise spawns `gcloud config get-value project` on every CLI invocation to resolve a `project_id` that `_get_adc_credentials` immediately discards (`_`).
2026-11-04 (upstream #210, not merged here): upstream moved the Drive consent prompt into `commands/automation.py::show_drive_auth_url`. This fork keeps `drive_auth.perform_drive_authorization`, which already printed the URL and opened it in the browser (`terminal.open_url_in_browser`).
2026-11-02: Added `_check_linux_keyring_locked` in `auth.py` to inspect the active Linux `SecretService` collection via `secretstorage` before `get_password`/`set_password`, warning immediately when the keyring is locked so users know why the CLI is waiting on an unlock prompt (and suggesting `--auth=adc`).
2026-10-29: Session history files are created readable only by the owner (0600), and existing ones are tightened to 0600 whenever the history logger starts.
2026-10-22: Added hidden `colab test-public-api` subcommand and `Client.check_api_access()` to probe both `colaboratory.googleapis.com/v1beta/runtimes` and `colab.research.google.com/tun/m/assignments`, caching `public_api_supported` and `tunnel_api_supported` in `Settings` for targeted HTTP 401/403 error hints.
2026-10-21: Migrated OAuth2 token persistence in `auth.py` from `~/.config/colab-cli/token.json` to the OS native password storage via the `keyring` library (`KEYRING_SERVICE_NAME = "google-colab-cli"`, `KEYRING_USERNAME = "oauth_token"`). When the keyring is empty, locked, or inaccessible, `_run_remote_flow` is invoked; keyring read/write failures print a warning to stderr without failing the command. An existing `~/.config/colab-cli/token.json` (`LEGACY_TOKEN_PATH`) is used when the keyring has no token, copied into the keyring, and deleted only after the keyring write succeeds; it is also deleted when the keyring already holds a token.
2026-09-25: Cleaned up references to keep-alive background daemon and pre-flight pings. VM liveness is automatically maintained by the Colab backend based on active kernel activity.
2026-08-10: Added `colab usage` for account-level compute-unit rate/balance via `GET /tun/m/ccu-info` on the session backend (same bearer token as `colab new`).
2026-06-11: Replaced the `oauth2` provider's `run_local_server()` (localhost redirect) with a remote copy-paste flow (`_run_remote_flow` in `auth.py`). The CLI now prints an authorization URL built with `redirect_uri=https://sdk.cloud.google.com/applicationdefaultauthcode.html` and `token_usage=remote`, then reads the pasted authorization code via `input()` and exchanges it with `flow.fetch_token(code=...)`. This is the same flow `gcloud auth application-default login` uses and works identically in local and remote/headless/container environments, removing the heuristic of whether to auto-open a browser. Confirmed server-side acceptance with a live GET-only check against the bundled cloud-SDK client (`764086051850-...`); the OOB redirect and a non-bundled client id were both verified to be rejected (`OOB flow has been blocked` / `redirect_uri_mismatch`). Unit tests in `tests/test_auth.py` assert no localhost server is started, the redirect URI + `token_usage=remote` are set, and the pasted code is exchanged.
2026-06-01: Enabled `colab update --install` self-update on macOS in addition to Linux. Refactored platform check logic to keep the implementation DRY and updated both tests and documentation. Also, on these platforms, an additional message is shown recommending `colab update --install` to upgrade in place, positioned above the standard `pip`/`uv` installation command.
2026-05-29: Added default OAuth2 client config (`oauth_config.json`) as a bundled package resource and restored fallback loading logic in `get_credentials()`. The CLI now falls back to using these default credentials when no explicit local config is found. Added `integration/repro_bundled_oauth` integration test.
2026-05-27: Refactored `colab README` and `colab AGENT` to bundle `README.md` and `AGENTS.md` via Hatchling's `force-include` and read them using `importlib.resources` instead of `importlib.metadata`. `colab AGENT` now correctly prints `AGENTS.md`.
2026-05-27: Extended `colab update --install` to detect if the CLI was installed via `uv tool install` (by checking if `sys.executable` contains `/uv/`) and if so, use `uv tool install -U google-colab-cli` to upgrade.
2026-05-27: Updated auto-update upgrade hint to recommend `pip install --upgrade google-colab-cli` instead of `colab`, aligning with the PyPI package name.
2026-05-27: `colab url` now emits BOTH the `?dbu=<urlencoded path>` query parameter (existing) AND a new `#datalabBackendUrl=<full URL>` hash fragment (new). Format: `https://<host>/notebooks/empty.ipynb?dbu=%2Ftun%2Fm%2F<endpoint>#datalabBackendUrl=<host>/tun/m/<endpoint>`. Why both: some Colab frontend code paths consult the hash fragment first and ignore `dbu` entirely, so the previously-emitted query-only form failed silently for those users (the frontend fell through to allocating a fresh VM via `/tun/m/assign`). The fragment value is a FULL URL with scheme + host (NOT just the path) and is emitted RAW (no URL encoding) because browsers don't decode the fragment before passing `location.hash` to page JS — Colab's parser calls `new URL(rawString)` directly. The fragment host always matches `--host` so Colab's same-origin enforcement on embedded backend URLs doesn't block the connection, and sandbox/dev users (`--host https://colab.sandbox.google.com`) get a sandbox fragment automatically. Three new test cases in `tests/test_url.py` cover the raw-encoding requirement (`%3A`/`%2F` must NOT appear in the fragment), the both-signals-present invariant, and `--open` propagating the fragment to `webbrowser.open()`. Integration-verified live against synthetic session state with three host shapes (default, sandbox, trailing-slash); all produced correctly-shaped URLs with no `//` artifacts.
2026-05-07: Added a developer-only `colab whoami` subcommand (hidden from `colab --help`). Mints an access token via the same `auth.get_credentials(...)` path the rest of the CLI uses (honoring the global `--auth=...` flag), refreshes the credentials, then queries `https://oauth2.googleapis.com/tokeninfo` to print the email, scopes, audience, and expiry of whatever the CLI is about to send. Built specifically to short-circuit the "why is my call to colab.pa.googleapis.com 403-ing" debugging loop — the answer is almost always "missing scope" or "wrong identity", both of which `whoami` makes immediately visible. Hidden via `app.command(hidden=True)`; reachable via `colab whoami` or `colab whoami --help`. Suppressed from the daily-update banner check (added to `_AUTO_UPDATE_SUPPRESSED` in `cli.py`) so the banner doesn't obscure the auth output.
2026-05-11: Removed the local-file update source (`update_file_path` setting and `_fetch_local` helper); `colab update` now consults PyPI only. Switched the default `update_url` to the canonical PyPI JSON API (`https://pypi.org/pypi/google-colab-cli/json`), which already exposes the `info.version` schema the auto-update subsystem expects. Re-added `colab update --install` as a public self-install path that runs `pip install -U google-colab-cli` against the current `sys.executable`; Linux-only (other platforms exit non-zero with an explanatory message), and a silent no-op when the cached `latest_version` is already at or below the current install.
2026-05-12: Added an optional `timeout=` parameter to `ColabRuntime.execute_code` that flows through to both the `execute()` and `execute_interactive()` branches. `colab auth` and `colab drivemount` now pass `timeout=600` (10 min) via a shared `INTERACTIVE_AUTOMATION_TIMEOUT_SEC` constant in `commands/automation.py`. Background: `jupyter_kernel_client` defaults to a 10s wall-clock timeout that is consumed even when the kernel is idle waiting on `input_request`. With the drivefs hook intercepting that request and prompting the user to OAuth in their browser, any user that takes >10s to click through (essentially everyone) hit `TimeoutError` and saw "drivemount failed" even though the mount had actually succeeded server-side. The fix is scoped narrowly to the two human-in-the-loop subcommands; non-interactive paths (`colab exec`, `colab run`, `colab install`, `colab repl --pipe`, `colab console --pipe`) keep the upstream default since they receive continuous iopub traffic that resets the practical inactivity ceiling.
---

# Design: Automation and Utility (`auth`, `install`, `log`, `pay`, `usage`, `version`, `update`, `whoami`)

## Overview

These subcommands are implemented by executing Python code on the Colab VM,
managing local state, or inspecting the environment.

## Authentication Strategies (CLI Backend)

The CLI supports two authentication strategies for talking to the Colab
backend, selected via the global `--auth=<provider>` flag:

1.  **`oauth2`** (default): Public `InstalledAppFlow` via
    `google-auth-oauthlib`, but run with a **remote copy-paste flow** rather
    than a localhost server. The CLI prints an authorization URL (with
    `token_usage=remote`) using the registered HTTPS landing page
    `https://sdk.cloud.google.com/applicationdefaultauthcode.html`; the user
    signs in, copies the code Google displays, and pastes it back at the
    prompt. The refresh token is cached in the OS native keyring via the
    `keyring` library (`service_name="google-colab-cli"`, `username="oauth_token"`),
    falling back to running `_run_remote_flow` if the keyring is not accessible
    or locked. On Linux, `_check_linux_keyring_locked` inspects the active
    `SecretService` collection via `secretstorage` before reading or writing
    and prints an immediate warning if the collection is locked while waiting
    on the unlock prompt. Keyring read/write failures are printed to stderr, since a
    failed write means the user is prompted again on every command. A token
    left at the pre-keyring path `~/.config/colab-cli/token.json` is migrated
    into the keyring on first use and the file is deleted once the keyring
    write succeeds (it is kept if the write fails). If the keyring already
    holds a token, the legacy file is deleted.
    This is the same mechanism `gcloud auth application-default login` uses,
    and it behaves identically on local, remote, headless, and container
    hosts (no auto-opened browser, no bound port). We deliberately do **not**
    use `run_local_server()` (environment-dependent) or the out-of-band (OOB)
    redirect `urn:ietf:wg:oauth:2.0:oob` (blocked by Google in 2022 — see
    `_run_remote_flow` / `REMOTE_REDIRECT_URI` in `auth.py`). The
    `sdk.cloud.google.com` redirect is registered to the cloud-SDK OAuth
    client (`764086051850-...`), which is also the client shipped in the
    bundled `oauth_config.json`; reusing it with any other client id yields
    `redirect_uri_mismatch`. If no local config is provided via
    `-c/--client-oauth-config` or found at `~/.colab-cli-oauth-config.json`,
    it falls back to that bundled `oauth_config.json`.
2.  **`adc`**: Application Default Credentials via `google.auth.default()`.
    Honors the standard ADC discovery chain
    (`GOOGLE_APPLICATION_CREDENTIALS`, `gcloud auth application-default
    login`, GCE/GKE metadata server). Useful when running the CLI from
    environments that already have ambient Google credentials.

The choices are encoded as the `AuthProvider` string-enum in `auth.py`. The
`get_credentials(config_path, provider)` entry point dispatches on this enum,
allowing the core `Client` to remain authentication-agnostic — it only sees a
`requests.AuthorizedSession`.

### Required Scopes

The CLI talks to the Colab session backend at `colab.research.google.com`
for assignment, unassignment, CCU info, and the contents API. Both the
`colaboratory` and `userinfo.email` scopes are required for this host.

How each provider supplies the scopes:

-   **`oauth2`**: `PUBLIC_SCOPES` includes both `colaboratory` and
    `userinfo.email`, so the InstalledAppFlow consent screen lists them.
    Existing cached tokens in the keyring that were minted before a scope
    change must be cleared to trigger a fresh consent flow.
-   **`adc`**: `google.auth.default(scopes=PUBLIC_SCOPES)` is called, and for
    credential subclasses that support `with_scopes` (service accounts,
    GCE/GKE metadata, impersonated) we re-apply via `creds.with_scopes(...)`.
    User credentials from `gcloud auth application-default login` ignore the
    `scopes=` kwarg AND raise `NotImplementedError` on `with_scopes`; those
    users must explicitly re-authenticate:

    ```bash
    gcloud auth application-default login \
        --scopes=openid,https://www.googleapis.com/auth/cloud-platform,https://www.googleapis.com/auth/userinfo.email,https://www.googleapis.com/auth/colaboratory
    ```

    `colaboratory` and `userinfo.email` are required for the session backend at
    `colab.research.google.com` (otherwise assign/unassign/sessions return HTTP
    401); `openid` and `cloud-platform` are mandated by `gcloud` itself
    (`gcloud auth application-default login` rejects scope lists that omit
    `cloud-platform` with `Invalid value for [--scopes]`).

## Approach

### 1. Authentication (`colab auth`)

-   **Action**: Execute code on the VM to trigger user-interactive
    authentication using the classic Gcloud fallback.
-   **Code**: `python import os os.environ['USE_AUTH_EPHEM'] = '0' from
    google.colab import auth auth.authenticate_user()`
-   **Handling**: Setting `USE_AUTH_EPHEM` to `'0'` forces the kernel to print a
    standard `gcloud` verification URL and trigger an `input_request` message on
    the `iopub` channel. The CLI intercepts this via a `stdin_hook` and prompts
    the user locally, returning the code to unlock the kernel.

### 2. Package Installation (`colab install`)

-   **Action**: Execute `pip` on the VM.
-   **Code**: `python import sys, subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "..."])`
-   **Requirements File**: Upload `requirements.txt` if provided with `-r` and
    then run `pip install -r`.

### 3. Drive Mounting (`colab drivemount`)

-   **Action**: Execute `drive.mount()` and transparently proxy Colab's
    proprietary credential propagation flow.
-   **Code**: `python from google.colab import drive
    drive.mount('/content/drive')`
-   **Handling**: Because `drivefs` enforces the ephemeral side-channel
    propagation (`colab_request` over websocket), the CLI intercepts these
    messages using `ColabRuntime.colab_request_hook`. When intercepted, the CLI
    automatically interacts with the Colab backend
    (`/tun/m/credentials-propagation/`), prompts the user with the Google OAuth
    consent URL if needed, and dispatches the required `colab_reply` message to
    the `stdin` channel to unlock the kernel thread. The consent URL is also
    passed to `webbrowser.open` (see `utils.open_url_in_browser`); when no
    browser opener is available (SSH, containers, CI) the URL stays on screen
    and the flow continues to wait for the user, unchanged.
-   **Timeout**: The kernel is silent (no iopub traffic) the entire time the
    user is OAuthing in their browser. To avoid the upstream 10s
    `jupyter_kernel_client` default raising `TimeoutError` mid-flow, this
    subcommand passes `timeout=INTERACTIVE_AUTOMATION_TIMEOUT_SEC` (600s) to
    `ColabRuntime.execute_code`. Same applies to `colab auth`.
-   **Multi-account browsers**: Drive propagation is attributed to the Google
    account that approves the consent page, which may not be the account the
    CLI authenticated as. If the browser shows an account chooser, select the
    account reported by `colab whoami`; approving with another account fails
    with HTTP 400 even though the consent itself succeeded. A private window
    only helps if it is already signed in to that account.
-   **Failure reporting**: errors from the propagation endpoint never echo the
    raw response body (often HTML). The CLI prints the status, points at
    `colab whoami`, logs the body to the history file, and answers the waiting
    kernel request so `drivemount` exits instead of hanging until its timeout.

### 4. Logging and Notebook Capture (`colab log`)

-   **Action**: Capture the session's command history and outputs.
-   **Storage**: Maintain a local JSON-L file of all major operations,
    executions, and stdin interactions in
    `~/.config/colab-cli/history/<session_name>.jsonl`, readable only by the
    owner (mode 0600).
-   **Viewing**: `colab log list` and `colab log show <session>`.
-   **Conversion (Planned)**: Future expansion to convert history logs to
    `.ipynb` or `.html`.
-   **Redaction**: Commands that read a secret (`--secret`, `colab secret set`,
    `colab hf login`, `colab clone --token`, `colab share --via ngrok`)
    register the value with `HistoryLogger.add_redaction`; every later event in
    that process is written with `***` in place of the raw value and its
    `repr()` form, in code, outputs and stdin events alike. A separate later
    command that prints the value is not covered, because it does not know it.

### 5. Compute-Unit Usage (`colab usage`)

-   **Action**: Print account-level compute-unit (CU) usage rate and balance.
-   **Data source**: `GET https://colab.research.google.com/tun/m/ccu-info`
    (balance, hourly rate, assignment count). Same bearer token and session
    backend as `colab new`.
-   **Output**: `Current balance: … compute units`, `Usage rate: {rate}/hr`
    (aggregate CU/hour across assigned VMs), `Active assignments: N`.
-   **`--json`** (or `COLAB_CLI_JSON=1`): one record, `{"schema": "colab.v1",
    "type": "usage", "balance_cu", "rate_cu_per_hour", "hours_left_at_rate",
    "assignments"}`; `hours_left_at_rate` is `null` when the rate is 0. The
    cost blocks and `--budget` of `exec`, `run` and `job` use the same rate
    (see [08_agent_feedback.md](08_agent_feedback.md)).

### 6. Subscription Management (`colab pay`)

-   **Action**: Open the Colab signup page in the user's browser.
-   **Implementation**: Uses
    `webbrowser.open("https://colab.research.google.com/signup")`.

### 7. Version Information (`colab version`)

-   **Action**: Show the current version of the Colab CLI.
-   **Implementation**:
    -   Attempts to retrieve the version using
        `importlib.metadata.version("colab")`.
    -   If not installed (e.g., running from source), it falls back to the short
        Git commit hash using `git rev-parse --short HEAD`.
    -   Dynamic versioning is supported in the build system via `hatch-vcs`.

### 8. Auto-Update & Standalone Notices (`colab update`)

-   **Action**: Check if a new version of the Colab CLI or any standalone
    version-gated advisory notice is available.
-   **Auto-check**: The CLI automatically fetches PyPI and the standalone
    notices feed once every 24 hours during the execution of any non-suppressed
    command. Independently, the cached `latest_version` and `update_notices`
    are consulted on **every** invocation so upgrade and standalone notice
    banners remain visible between fetches without requiring a network
    round-trip.
-   **Suppressed subcommands**: To keep machine-parseable output clean, the
    daily fetch and the cached banner are suppressed for `update` (which
    runs its own check), `version`, `log`, `pay`, `url`, `help`, and
    `whoami`. The list lives as `_AUTO_UPDATE_SUPPRESSED` in the global
    Typer callback in `cli.py`.
-   **Manual-check**: `colab update` forces a check and prints the status plus
    any matching notices.
-   **Two sources** (this repository is a fork of Google's CLI):
    -   **Fork releases** (`fork_release_url`, default
        `https://api.github.com/repos/arlinamid/google-colab-cli/releases/latest`):
        the release tag (`v0.7.5.1` -> `0.7.5.1`) and its `.whl` asset. This is
        the only source of offered and installed upgrades.
    -   **Google's PyPI package** (`update_url`, default
        `https://pypi.org/pypi/google-colab-cli/json`): `info.version` is only
        announced, as `Google released Colab CLI X; this fork is based on Y`,
        when it is newer than the Google version the install is based on
        (`_base_version`: the first three parts, `0.7.5.1` -> `0.7.5`), and not
        already included in a pending fork upgrade. It is never offered for
        installation: installing Google's package would replace the fork and
        drop its changes.
    -   **Google's notices** (`notices_url`, default
        `https://raw.githubusercontent.com/googlecolab/google-colab-cli/refs/tags/notices/notices.json`,
        upstream #276, managed with `tools/notices.py`, see
        [10_update_notices.md](10_update_notices.md)): a JSON array
        `[{"affects": "<1.0.0", "message": "..."}]` (or `{"notices": [...]}`).
        Each `affects` is a PEP 440 specifier matched against the installed
        version (prereleases included). ANSI and control characters are
        stripped, messages are cut at 500 characters, and at most 3 distinct
        notices are printed, also when no upgrade is pending. HTTP 404 (no
        `notices` tag) clears the cached notices silently; other failures keep
        them.
    -   Versions are compared with PEP 440; only stable releases are offered
        (no prerelease, dev or local versions), and an unparseable current
        version is never upgraded. Requests send a `User-Agent` (GitHub requires
        one). One failed source does not stop the other.
    -   Persisted in `~/.config/colab-cli/settings.json`: `update_url`,
        `fork_release_url`, `last_check` (daily throttle), `enable_update_check`
        (master switch for the fetch and the cached banner), `latest_version`
        (highest fork version seen, never downgraded, kept across failed checks),
        `latest_wheel_url` (that release's wheel), `notices_url` and
        `update_notices` (the last fetched notices, re-matched on every run).
-   **Notification**: a newer fork release prints the upgrade banner with
    `Run 'pip install --upgrade <wheel URL>' to update.` (or
    `uv tool install --force <wheel URL>` for a uv tool install, on every OS); a release
    without a wheel points to the releases page. In the standalone binary the
    hint is `uv tool install <wheel URL>` too, because releases have no binary
    any more; `--install` refuses there and prints the same command. On Linux and macOS the banner
    also says `You can run 'colab update --install' to upgrade in place.` The
    cached banner shown between fetches uses `Run 'colab update' to update.`
    Matching notices follow as `[colab] Notice: <message>`; when a banner and
    notices are shown unsolicited, the silence hint is printed once.
-   **Self-install (`--install`)**: an opt-in flag that installs the cached
    `latest_wheel_url` in place (**Linux and macOS**): `uv tool install --force
    <wheel>` when `sys.executable` is inside a `uv/tools` directory (either
    path separator, so it is also detected on Windows), otherwise
    `<sys.executable> -m pip install -U <wheel>`. With no known wheel it exits 1
    and points to the releases page. When the check finds no fork release newer
    than the install, or the check fails, it is a silent no-op; a failing install command's
    exit code is propagated. Other platforms exit non-zero with a message.

### 9. Identity Inspection (`colab whoami`) [developer-only]

-   **Action**: Resolve the active credentials, mint an access token, and
    print the email, audience, scopes, and expiry of that token.
-   **Visibility**: Registered with `hidden=True` so it does not appear in
    `colab --help`. Discoverable via source code, `colab whoami --help`, or
    word-of-mouth. The intent is to keep the public surface focused on
    end-user commands while still giving developers a one-shot debugging
    aid.
-   **Implementation**:
    -   Calls `auth.get_credentials(state.client_oauth_config,
        provider=state.auth_provider)` — the exact same code path the
        `Client` uses — so the token reflects what the rest of the CLI
        would actually send.
    -   Always calls `creds.refresh(Request())` before reading
        `creds.token`. Service-account, GCE/GKE-metadata, and some
        impersonated credentials lazy-mint the token; without an explicit
        refresh `creds.token` is `None` even for valid credentials.
    -   Hits `https://oauth2.googleapis.com/tokeninfo?access_token=<token>`
        via stdlib `urllib.request` rather than the already-authorized
        `requests.AuthorizedSession`. The tokeninfo endpoint accepts the
        token as a query parameter and does NOT want a `Bearer` header
        alongside it.
    -   Renders `expires_in` (seconds) as minutes for readability.
    -   On HTTP 4xx from tokeninfo (typical for revoked/expired tokens),
        the JSON error body is surfaced verbatim rather than being
        swallowed; the developer needs to see *why* the token was
        rejected.
-   **Output shape**:
    ```
    Auth provider: adc
    Email:         user@example.com
    Audience:      764086051850-...apps.googleusercontent.com
    Expires in:    47m
    Scopes:
      - email
      - https://www.googleapis.com/auth/cloud-platform
      - https://www.googleapis.com/auth/colaboratory
      - https://www.googleapis.com/auth/userinfo.email
      - openid
    ```

### 10. README and AGENT (`colab README`, `colab AGENT`)

-   **Action**: Print the bundled `README.md` or `AGENTS.md` file.
-   **Implementation**:
    -   Uses `importlib.resources.files("colab_cli").joinpath(...)` to read the
        bundled `README.md` (for `colab README`) or `AGENTS.md` (for `colab AGENT`)
        from the package resources.
    -   The files are bundled into the package via Hatchling's `force-include`
        configuration in `pyproject.toml`.
    -   If reading from resources fails (e.g. during development when not
        installed), it falls back to reading the files from the project root.
    -   Prints the content to stdout.

### 11. Secrets, Hugging Face, Clone, Share, Keep-Alive

Full design in [07_secrets_tunnels_integrations.md](07_secrets_tunnels_integrations.md).

| Command | What it runs on the VM |
| --- | --- |
| `colab secret set [-s S] NAME[=SOURCE]...` | `os.environ[...] = ...` in the session's kernel (the one `colab exec` uses) |
| `colab hf login [-s S] [--token SOURCE]` | `HF_TOKEN` in the session kernel + `huggingface_hub.login(add_to_git_credential=False)` |
| `colab hf download [-s S] REPO_ID [--repo-type] [--revision] [--local-dir]` | `huggingface_hub.snapshot_download(...)` (1 h timeout) |
| `colab clone [-s S] REPO [DEST] [--branch] [--depth] [--token SOURCE\|none]` | `git clone` with the token as an `http.extraHeader` set via `GIT_CONFIG_*` for that one process (1 h timeout) |
| `colab share [-s S] PORT [--via cloudflared\|ngrok] [--detach]`, `--list`, `--stop [PORT]` | Installs the tool from its vendor's signed apt repository and starts it detached; the public URL is read from its log |
| `colab keepalive [-s S] [--minutes N]` | Nothing: pings the TFE keep-alive endpoint from the local process |

SOURCE is `env` (default), `env:VAR`, `prompt` (needs an interactive
console; otherwise exit 2), `hf-cli` or `gh-cli`. Literal values are refused.
### 12. Public & Tunnel API Probe (`colab test-public-api`)

-   **Action**: Hidden diagnostic command (`hidden=True`, suppressed from auto-update banner) that runs `state.client.check_api_access()`.
-   **Implementation**:
    -   Issues read-only GET probes to `https://colaboratory.googleapis.com/v1beta/runtimes` and `https://colab.research.google.com/tun/m/assignments`.
    -   Persists `public_api_supported` and `tunnel_api_supported` booleans in `~/.config/colab-cli/settings.json` and prints `OK` or `FAILED` for each backend.
    -   When `Client._issue_request` receives HTTP 401/403, it updates the failed backend's cached flag and appends a targeted remediation hint (`--no-public-api` or `--public-api`) if the alternate backend is cached as supported.

### 12. Sign Out (`colab logout`)

-   **Action**: Clear locally cached OAuth2 credentials and cached runtime proxy tokens so the user can sign out or switch accounts on the next command.
-   **Implementation**:
    -   Under `--auth=oauth2` (default), deletes `(google-colab-cli, oauth_token)` across all chained keyring backends (disambiguating missing entries from real keychain/KWallet errors and warning on stderr on `NoKeyringError`) and removes any leftover `~/.config/colab-cli/token.json`, attempting both stores even if one errors. Does not call Google's `/revoke` endpoint because the bundled OAuth client is shared with Google Cloud SDK.
    -   Under `--auth=adc`, leaves local ADC untouched and directs the user to `gcloud auth application-default revoke`.
    -   Blanks cached `token` and `token_expires_at` on local `sessions.json` entries (so `-s NAME` cannot bypass re-auth with stale proxy tokens), resets cached `public_api_supported`/`tunnel_api_supported` flags in `settings.json`, and warns on stderr if local sessions exist.
    -   Suppressed from the daily auto-update banner (`_AUTO_UPDATE_SUPPRESSED`).

## Implementation Details

-   **Code Injection**: `run_automation(name, op, code, ...)` runs code via
    `ColabRuntime`, prints and returns the outputs; `exit_if_failed(outputs)`
    exits 1 on a kernel error. By default it uses a fresh kernel (fine for
    filesystem work such as `install`); `session_kernel=True` reuses and records
    the session's kernel, for state in the kernel process such as `os.environ`.
-   **History Management**: Use `HistoryLogger` class to append structured
    events to session-specific `.jsonl` files.
-   **Interactive Prompts**: Instrumented `stdin_hook` and `colab_request_hook`
    to record interactive user input and proprietary backend requests.

## Testing Strategy

TDD is mandatory for all automation features.

### 1. Mock Kernel Injection

-   **Test Case**: Verify `colab auth` correctly injects `from google.colab
    import auth; auth.authenticate_user()`.
-   **Test Case**: Verify `colab install` correctly injects `pip install` or `uv
    install` commands to the remote VM kernel.
-   **Test Case**: Verify `colab drivemount` correctly injects `drive.mount()`
    commands and registers the `colab_request_hook` to intercept credential
    propagation events.

### 2. History Capture

-   **Test Case**: Verify all code sent via `exec` is correctly appended to the
    JSON-L history file for that session.
-   **Test Case**: Verify `colab log` correctly generates an `.ipynb` from a
    populated history file.

### 3. `whoami` Identity Resolution

-   **Test Case**: Mock the credentials + `urllib.request.urlopen` to return a
    fake tokeninfo payload; verify the printed output contains the email, the
    active auth provider name, the scopes (one per line), and a human-readable
    expires-in (minutes, not raw seconds).
-   **Test Case**: When `urlopen` raises `HTTPError(400)` (revoked/expired
    token), `whoami` exits non-zero with a message identifying the failure
    rather than emitting an unhandled traceback.
-   **Test Case**: `colab --help` does NOT mention `whoami` (regression
    against accidental un-hiding) but `colab whoami --help` still shows the
    command's own help text.
-   **Test Case**: `creds.refresh()` is called before `creds.token` is read
    (regression against silently-`None` tokens for service-account /
    GCE-metadata creds).

### 4. `README` and `AGENT` Commands

-   **Test Case**: Verify `colab README` prints the expected content when package metadata is available.
-   **Test Case**: Verify `colab AGENT` prints the same content.
-   **Test Case**: Verify fallback to local `README.md` file when metadata is not available.
-   **Test Case**: Verify error exit when both metadata and local file are unavailable.

### 5. `logout` Account Sign-Out

-   **Test Case**: Verify `clear_oauth_token()` removes both keyring entries (including across `ChainerBackend` backends) and `LEGACY_TOKEN_PATH`, handles concurrent `FileNotFoundError` and macOS `NotFound` cleanly, and re-raises locked/denied/cancelled `PasswordDeleteError` and `OSError` without skipping the remaining store.
-   **Test Case**: Verify `colab logout` invalidates cached runtime tokens in `sessions.json`, resets cached capability flags in `settings.json`, suppresses auto-update checks, emits warnings/errors to stderr, and prints the `gcloud` hint under `--auth=adc`.
