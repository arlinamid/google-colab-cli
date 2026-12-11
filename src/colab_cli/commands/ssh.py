# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Connect to a Colab runtime through ssh.

Modes:

* ``colab ssh``                    use your only active session (or auto-create
                                   one) and open an interactive shell in
                                   ``/content``.
* ``colab ssh -s SESSION``         same, targeting SESSION explicitly.
* ``colab ssh --proxy-mode -s S``  act as an OpenSSH ProxyCommand-compatible
                                   WebSocket-stdio bridge for ``~/.ssh/config``.
* ``colab ssh [-s S] -- CMD``      run CMD in ``/content`` on an existing
                                   session and exit with its status.

Every ``colab ssh`` flag also works in ``--proxy-mode``: with ``-s NAME`` the
session is created if it does not exist (so a config host works on first
connect), ``--gpu/--tpu`` pick the accelerator for that auto-created runtime,
and ``--rm`` stops the runtime when you disconnect.

``--identity/-i`` overrides the default key order (``~/.ssh/id_ed25519`` ->
``id_ecdsa``); it accepts either a public key (``.pub``) or a private key path,
reading the ``.pub`` file directly when present and falling back to
``ssh-keygen -y -f`` to populate the ``X-Colab-Ssh-Pubkey`` header. RSA keys are
rejected by the server, so ``id_rsa`` is not auto-selected.
"""

import contextlib
import getpass
import json
import os
from pathlib import Path
import shlex
import shutil
import signal
import subprocess
import sys
import threading
from typing import Callable, List, Optional, Sequence
from urllib.parse import urlparse
import uuid

from colab_cli import secrets as colab_secrets
from colab_cli.utils import undo_msys_args
from colab_cli.auth import AuthProvider
from colab_cli.client import COLAB_CLIENT_AGENT_HEADER
from colab_cli.commands import execution
from colab_cli.keepalive import wait_with_keep_alive
from colab_cli.state import SessionState
import typer
from typing_extensions import Annotated
import websocket

_SSH_PATH = "/colab/ssh"
# ssh-rsa keys are rejected server-side, so they are not auto-selected.
_KEY_TYPES = ["id_ed25519.pub", "id_ecdsa.pub"]
_PUBKEY_HEADER = "X-Colab-Ssh-Pubkey"
_SSH_HOST = "root@colab-runtime"
# Colab's standard working directory; land here instead of root's home.
_DEFAULT_REMOTE_DIR = "/content"
_DEFAULT_SSH_MODE = "proxy"
_CMD_SSH_MODE = "cmd"
_SSH_MODES = ("interactive", _DEFAULT_SSH_MODE, _CMD_SSH_MODE)
_MAX_SSH_SESSIONS = 5


_CONNECT_TIMEOUT_SEC = 30
# Handle of the kill-on-close job this process is in (Windows); kept open for
# the life of the process. See _kill_children_with_this_process.
_JOB_HANDLE = None
# _JOB_HANDLE when the standalone binary's launcher holds the job handle.
_JOB_HELD_BY_LAUNCHER = "launcher"

# Set by the colab process that starts ssh, for its ProxyCommand child:
# whether a person can answer a passphrase prompt. The child's stdin is the ssh
# pipe, so it cannot tell by itself; getpass would wait forever without one.
_CAN_PROMPT_ENV = "COLAB_CLI_SSH_CAN_PROMPT"


def _openssh_tool(name: str) -> str:
    """The OpenSSH executable to run: Windows OpenSSH on Windows, else PATH.

    The ProxyCommand is quoted for Windows OpenSSH, which starts it with
    CreateProcess. Under Git Bash the first ``ssh`` on PATH is MSYS ssh, which
    runs it through /bin/bash and strips the backslashes from the python path
    ("exec: C:Users...python.exe: not found").
    """
    if sys.platform == "win32":
        path = os.path.join(
            os.environ.get("SystemRoot", r"C:\Windows"),
            "System32",
            "OpenSSH",
            f"{name}.exe",
        )
        if os.path.isfile(path):
            return path
    return name


def _kill_children_with_this_process() -> None:
    """Windows: make ssh and its ProxyCommand die with this colab process.

    Windows does not end child processes with their parent, so a colab that
    was killed (a closed terminal tab, a stopped tool) left ssh.exe and its
    proxy running. Putting this process in a job object with
    KILL_ON_JOB_CLOSE makes the system end every process started after it
    when the last handle closes, which happens when this process exits in
    any way. POSIX shells already send SIGHUP to the whole job.
    """
    global _JOB_HANDLE
    if sys.platform.startswith("linux"):
        _tie_to_launcher_linux()
        return
    if sys.platform != "win32" or _JOB_HANDLE is not None:
        return
    try:
        import ctypes
        from ctypes import wintypes

        class _BasicLimits(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_int64),
                ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD),
            ]

        class _IoCounters(ctypes.Structure):
            _fields_ = [(n, ctypes.c_uint64) for n in (
                "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                "ReadTransferCount", "WriteTransferCount", "OtherTransferCount",
            )]

        class _ExtendedLimits(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", _BasicLimits),
                ("IoInfo", _IoCounters),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        kernel32.OpenProcess.restype = wintypes.HANDLE
        job = kernel32.CreateJobObjectW(None, None)
        if not job:
            return
        info = _ExtendedLimits()
        info.BasicLimitInformation.LimitFlags = 0x2000  # KILL_ON_JOB_CLOSE
        extended_limit_information = 9
        if kernel32.SetInformationJobObject(
            wintypes.HANDLE(job),
            extended_limit_information,
            ctypes.byref(info),
            ctypes.sizeof(info),
        ) and kernel32.AssignProcessToJobObject(
            wintypes.HANDLE(job), wintypes.HANDLE(kernel32.GetCurrentProcess())
        ):
            _JOB_HANDLE = job
            if _hand_job_to_launcher(kernel32, job):
                _JOB_HANDLE = _JOB_HELD_BY_LAUNCHER
        else:
            kernel32.CloseHandle(wintypes.HANDLE(job))
    except Exception:  # Best effort: never block ssh over cleanup.
        pass


_PR_SET_PDEATHSIG = 1


def _set_parent_death_signal(sig) -> bool:
    """Linux: have the kernel send ``sig`` to this process when its parent dies."""
    if not sys.platform.startswith("linux"):
        return False
    try:
        import ctypes

        libc = ctypes.CDLL(None, use_errno=True)
        return libc.prctl(_PR_SET_PDEATHSIG, int(sig), 0, 0, 0) == 0
    except Exception:  # Best effort: never block ssh over cleanup.
        return False


def _ssh_preexec() -> None:
    """Runs in the forked ssh child before exec: die with this colab process.

    SIGHUP reaches ssh when the terminal closes, but not when colab itself
    is killed (SIGKILL); ssh then ends its ProxyCommand when it exits.
    """
    _set_parent_death_signal(signal.SIGTERM)


def _tie_to_launcher_linux() -> bool:
    """Standalone binary on Linux: end with the PyInstaller launcher.

    The onefile binary runs this code in a child of a launcher from the same
    exe. If the launcher is killed, this process gets SIGTERM, and ssh (see
    _ssh_preexec) follows it. Python installs and other parents: no change.
    """
    if not getattr(sys, "frozen", False):
        return False
    parent = os.getppid()
    try:
        parent_exe = os.readlink(f"/proc/{parent}/exe")
    except OSError:
        return False
    if os.path.realpath(parent_exe) != os.path.realpath(sys.executable):
        return False
    tied = _set_parent_death_signal(signal.SIGTERM)
    if tied and os.getppid() != parent:  # the launcher died before we asked
        os._exit(1)
    return tied


def _process_image(kernel32, process) -> Optional[str]:
    """Full exe path of an open process handle, or None (Windows)."""
    import ctypes

    size = ctypes.c_ulong(32768)
    buf = ctypes.create_unicode_buffer(size.value)
    if not kernel32.QueryFullProcessImageNameW(
        ctypes.c_void_p(process), 0, buf, ctypes.byref(size)
    ):
        return None
    return buf.value


def _hand_job_to_launcher(kernel32, job) -> bool:
    """Standalone binary: give the only handle of ``job`` to its launcher.

    The PyInstaller onefile binary is a launcher process that runs this code
    as its child, from the same exe. A forced kill of the launcher (a closed
    terminal tab, ``taskkill /F``) does not end the child, so a job handle
    held here stays open and ssh keeps running. Once the launcher holds the
    only handle, the job closes when the launcher ends in any way, which
    ends this process, ssh and its ProxyCommand. When the launcher exits
    normally this process has already finished.

    Returns:
      True if the launcher now holds the handle and this process closed its
      own; False (nothing changed) for a Python install, a parent that is
      another program, or any failure.
    """
    import ctypes

    if not getattr(sys, "frozen", False):
        return False
    process_dup_handle = 0x0040
    process_query_limited_information = 0x1000
    duplicate_same_access = 0x0002
    parent = kernel32.OpenProcess(
        process_dup_handle | process_query_limited_information,
        False,
        os.getppid(),
    )
    if not parent:
        return False
    try:
        image = _process_image(kernel32, parent)
        same_exe = image is not None and os.path.normcase(
            os.path.abspath(image)
        ) == os.path.normcase(os.path.abspath(sys.executable))
        if not same_exe:
            return False
        copy = ctypes.c_void_p()
        # Not DUPLICATE_CLOSE_SOURCE: it closes the source even on failure,
        # and closing the last handle would kill this process.
        if not kernel32.DuplicateHandle(
            ctypes.c_void_p(kernel32.GetCurrentProcess()),
            ctypes.c_void_p(job),
            ctypes.c_void_p(parent),
            ctypes.byref(copy),
            0,
            False,
            duplicate_same_access,
        ):
            return False
        kernel32.CloseHandle(ctypes.c_void_p(job))
        return True
    finally:
        kernel32.CloseHandle(ctypes.c_void_p(parent))


def _can_prompt_for_passphrase() -> bool:
    """True if a person can answer a passphrase prompt in this process."""
    flag = os.environ.get(_CAN_PROMPT_ENV)
    if flag is not None:
        return flag == "1"
    return colab_secrets._can_prompt()


def _run_ssh_keygen(identity: str, passphrase: str) -> subprocess.CompletedProcess:
    """Runs ``ssh-keygen -y`` to print the public key of ``identity``.

    ``-P`` supplies the passphrase so ssh-keygen never reads stdin. Under
    ProxyCommand stdin is the open ssh pipe, so a prompt there would block
    forever; DEVNULL and the timeout are a second guard.

    Raises:
      subprocess.CalledProcessError: If ssh-keygen exits non-zero (for example
        a wrong or missing passphrase on an encrypted key).
      subprocess.TimeoutExpired: If ssh-keygen does not finish in time.
      FileNotFoundError: If ssh-keygen is not installed.
    """
    return subprocess.run(
        [_openssh_tool("ssh-keygen"), "-y", "-f", identity, "-P", passphrase],
        check=True,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        timeout=20,
    )


def _derive_with_passphrase_prompt(identity: str) -> subprocess.CompletedProcess:
    """Asks for the passphrase on the terminal and derives the public key.

    getpass reads the controlling terminal (the console on Windows, /dev/tty on
    POSIX), so the prompt works even though stdin is the ssh pipe.

    Returns:
      The completed ``ssh-keygen`` run.

    Raises:
      typer.Exit: If there is no terminal to ask on, or the passphrase is wrong
        (exit code 2).
    """
    try:
        if not _can_prompt_for_passphrase():
            raise EOFError
        passphrase = getpass.getpass(
            f"[colab] Passphrase for {identity}: ", stream=sys.stderr
        )
    except (EOFError, OSError):
        typer.echo(
            f"[colab] {identity} is passphrase-protected and no terminal is "
            "available to ask for it. Run `colab ssh` from a terminal, or use "
            "a key without a passphrase.",
            err=True,
        )
        raise typer.Exit(code=2)
    try:
        return _run_ssh_keygen(identity, passphrase)
    except subprocess.CalledProcessError:
        typer.echo(f"[colab] wrong passphrase for {identity}.", err=True)
        raise typer.Exit(code=2)
    except subprocess.TimeoutExpired:
        typer.echo(
            f"[colab] ssh-keygen did not finish for {identity}.", err=True
        )
        raise typer.Exit(code=2)
    except FileNotFoundError as e:
        typer.echo(
            f"[colab] failed to derive public key from {identity}: {e}",
            err=True,
        )
        raise typer.Exit(code=2)


def _pubkey_from_identity(identity: str) -> str:
    """Derives the public key from a private key via ``ssh-keygen -y -f``.

    Args:
      identity: Path to the private key (``~`` is expanded).

    Returns:
      The public key text.

    Raises:
      typer.Exit: If the file is missing, ssh-keygen fails, or it yields no key
        (exit code 2).
    """
    identity = os.path.expanduser(identity)
    if not os.path.exists(identity):
        typer.echo(f"[colab] --identity {identity}: file not found.", err=True)
        raise typer.Exit(code=2)
    try:
        res = _run_ssh_keygen(identity, passphrase="")
    except subprocess.TimeoutExpired:
        typer.echo(
            f"[colab] ssh-keygen did not finish for {identity}; the key may be "
            "passphrase-protected. Use a key without a passphrase.",
            err=True,
        )
        raise typer.Exit(code=2)
    except subprocess.CalledProcessError as e:
        if "passphrase" not in (e.stderr or "").lower():
            typer.echo(
                f"[colab] failed to derive public key from {identity}: {e}",
                err=True,
            )
            raise typer.Exit(code=2)
        res = _derive_with_passphrase_prompt(identity)
    except FileNotFoundError as e:
        typer.echo(
            f"[colab] failed to derive public key from {identity}: {e}",
            err=True,
        )
        raise typer.Exit(code=2)
    pubkey = res.stdout.strip()
    if not pubkey:
        typer.echo(f"[colab] ssh-keygen produced no key for {identity}.", err=True)
        raise typer.Exit(code=2)
    return pubkey


def _resolve_pubkey(identity: Optional[str]) -> str:
    """Returns the public key for the ``X-Colab-Ssh-Pubkey`` header.

    With ``identity``, reads the matching ``.pub`` file directly if present
    (whether ``identity`` was passed with or without ``.pub``), falling back to
    deriving it from the private key via ``_pubkey_from_identity``; otherwise
    scans ``~/.ssh`` for the first existing ``id_<type>.pub`` in preference
    order.

    Args:
      identity: Path to a public or private key, or None to scan ``~/.ssh``.

    Returns:
      The public key text to send verbatim in the header.

    Raises:
      typer.Exit: If no usable key is found (exit code 2).
    """
    if identity:
        expanded = Path(os.path.expanduser(identity))
        if expanded.suffix == ".pub":
            pub_path = expanded
            priv_path = expanded.with_suffix("")
        else:
            priv_path = expanded
            pub_path = expanded.with_suffix(".pub")
        if pub_path.exists():
            if pubkey := pub_path.read_text().strip():
                return pubkey
        target = str(priv_path) if priv_path.exists() else identity
        return _pubkey_from_identity(target)

    ssh_dir = Path(os.path.expanduser("~/.ssh"))
    for name in _KEY_TYPES:
        candidate = ssh_dir / name
        if candidate.exists():
            return candidate.read_text().strip()
    typer.echo(_no_key_message(ssh_dir), err=True)
    raise typer.Exit(code=2)


def _default_identity(identity: Optional[str]) -> Optional[str]:
    """``-i``, else ``COLAB_CLI_SSH_IDENTITY``, else ``ssh_identity`` in settings.json.

    The tray's SSH and forward buttons pass no ``-i``; without a setting only
    ``~/.ssh/id_ed25519`` and ``id_ecdsa`` could be used from there.
    """
    if identity:
        return identity
    if env := os.getenv("COLAB_CLI_SSH_IDENTITY"):
        return env
    from colab_cli.common import state

    with contextlib.suppress(Exception):
        configured = state.settings_store.load().ssh_identity
        if isinstance(configured, str) and configured:
            return configured
    return None


def _ssh_dir() -> Path:
    return Path(os.path.expanduser("~/.ssh"))


def _no_key_message(ssh_dir: Path) -> str:
    """Says no default key exists, naming other usable keys in ``ssh_dir``."""
    message = (
        "[colab] no SSH public key found in ~/.ssh/. Run "
        "`ssh-keygen -t ed25519` to generate one, or pass --identity "
        '(to keep using a key, set "ssh_identity" in '
        "~/.config/colab-cli/settings.json or COLAB_CLI_SSH_IDENTITY)."
    )
    others = []
    with contextlib.suppress(OSError):
        for pub in sorted(ssh_dir.glob("*.pub")):
            with contextlib.suppress(OSError, UnicodeDecodeError):
                # The server takes ed25519 and ECDSA keys, not RSA.
                if pub.read_text().startswith(("ssh-ed25519", "ecdsa-")):
                    others.append(pub)
    if others:
        names = ", ".join(f"~/.ssh/{p.name}" for p in others)
        message += (
            f" Found {names}: pass it with -i, for example "
            f"`-i ~/.ssh/{others[0].stem}`."
        )
    return message


def _require_ssh_key(identity: Optional[str]) -> None:
    """Exits 2 when there is no key to send, before any runtime or ssh starts.

    The ProxyCommand child reads the key (see _resolve_pubkey), so without
    this check a missing key ended as ssh's exit 255, after an interactive
    ``colab ssh`` had already created a runtime. Only checks that a file
    exists; reading it, and any passphrase prompt, stay in the child.

    Raises:
      typer.Exit: If ``identity`` names no existing key file, or, without
        ``identity``, no default key exists (exit code 2).
    """
    if identity:
        expanded = Path(os.path.expanduser(identity))
        if expanded.suffix == ".pub":
            pair = (expanded, expanded.with_suffix(""))
        else:
            pair = (expanded, expanded.with_suffix(".pub"))
        if any(p.exists() for p in pair):
            return
        typer.echo(f"[colab] SSH key not found: {identity}", err=True)
        raise typer.Exit(code=2)
    ssh_dir = _ssh_dir()
    if any((ssh_dir / name).exists() for name in _KEY_TYPES):
        return
    typer.echo(_no_key_message(ssh_dir), err=True)
    raise typer.Exit(code=2)


def _resolve_session(name: Optional[str]) -> SessionState:
    """Resolves the named session, or exits with an actionable message.

    Args:
      name: The session name, or None to use the single active session.

    Returns:
      The resolved ``SessionState``.

    Raises:
      typer.Exit: If the session cannot be resolved (exit code 2).
    """
    from colab_cli.common import state

    resolved = state.resolve_session(name)
    s = state.get_session(resolved, ignore_missing_session=True)
    if not s:
        typer.echo(
            f"[colab] session '{resolved}' not found. "
            "Run `colab sessions` to list active sessions.",
            err=True,
        )
        raise typer.Exit(code=2)
    return s


def _session_exists(name: str) -> bool:
    """True if a session with this exact name is in the local store."""
    from colab_cli.common import state

    return state.store.get(name) is not None


def _has_local_sessions() -> bool:
    """True if the local store has any session.

    Gates bare ``colab ssh`` auto-create: we create only when there are zero
    sessions, matching ``state.resolve_session`` (which errors on an empty
    store).
    """
    from colab_cli.common import state

    return bool(state.store.list())


def _auto_create_session(
    gpu: Optional[str],
    tpu: Optional[str],
    name: Optional[str] = None,
    *,
    high_mem: bool = False,
) -> SessionState:
    """Creates a runtime via ``colab new`` and returns its session.

    Reuses ``colab new``'s creation path verbatim so the two commands cannot drift.

    Args:
      gpu: GPU accelerator to request, or None for CPU.
      tpu: TPU accelerator to request, or None for CPU.
      name: Session name to pin; a random one is generated when omitted.

    Returns:
      The newly created ``SessionState``.
    """
    from colab_cli.commands import session as session_cmd

    name = name or uuid.uuid4().hex[:6]
    typer.echo(f"[colab] Creating runtime '{name}'...")
    session_cmd.new(session=name, gpu=gpu, tpu=tpu, high_mem=high_mem)
    return _resolve_session(name)


def _stop_session(name: str) -> None:
    """Best-effort ``colab stop`` for a session (used by ``--rm``)."""
    from colab_cli.commands import session as session_cmd

    try:
        session_cmd.stop(session=name)
    except typer.Exit:
        raise
    except Exception as e:  # Cleanup must not mask the shell's own exit.
        typer.echo(f"[colab] --rm: failed to stop '{name}': {e}", err=True)


def _build_ws_url(session: SessionState, mode: str = _DEFAULT_SSH_MODE) -> str:
    """Builds the WebSocket URL for the session's SSH endpoint."""
    if mode not in _SSH_MODES:
        mode = _DEFAULT_SSH_MODE
    parsed = urlparse(session.url)
    scheme = "wss" if parsed.scheme == "https" else "ws"
    return (
        f"{scheme}://{parsed.netloc}{_SSH_PATH}"
        f"?colab-runtime-proxy-token={session.token}"
        f"&colab-client-agent={COLAB_CLIENT_AGENT_HEADER['value']}"
        f"&colab-client-agent=ssh-mode-{mode}"
    )


def _session_limit(body: bytes) -> Optional[int]:
    """Returns the session limit from a 429 body, or None if there is none.

    Args:
      body: The raw HTTP 429 response body.

    Returns:
      The limit when the body is the server's ``already-active-session``
      error with an integer limit from 1 to ``_MAX_SSH_SESSIONS``; otherwise
      None.
    """
    try:
        data = json.loads(body.decode("utf-8", errors="replace"))
    except (ValueError, RecursionError):
        return None
    if not isinstance(data, dict):
        return None
    if data.get("error") != "already-active-session":
        return None
    limit = data.get("limit")
    if isinstance(limit, bool) or not isinstance(limit, int):
        return None
    if not 1 <= limit <= _MAX_SSH_SESSIONS:
        return None
    return limit


def _explain_handshake_failure(status: Optional[int], body: bytes) -> str:
    """Maps an upgrade-handshake status/body to an actionable message.

    Args:
      status: The HTTP status of the failed upgrade, or None if there was no
        HTTP status (e.g. a network error).
      body: The raw response body, used to refine the 400 and 429 messages.

    Returns:
      A human-readable, actionable error message.
    """
    snippet = body.decode("utf-8", errors="replace").strip()[:200]
    match status:
        case 400 if "missing pubkey" in snippet:
            message = (
                "Server rejected request: missing pubkey header. This is "
                "likely a CLI bug; please file a colab-cli issue."
            )
        case 400 if "unsupported key type" in snippet:
            message = (
                "Server rejected pubkey: unsupported key type. Accepted "
                "key types: ssh-ed25519, ecdsa-sha2-nistp{256,384,521}. RSA "
                "keys (ssh-rsa) are NOT accepted. Generate an Ed25519 key "
                "with `ssh-keygen -t ed25519` and re-run (optionally with "
                "--identity)."
            )
        case 400:
            message = (
                f"Server rejected pubkey (HTTP 400): {snippet}. "
                "Re-check your key with `ssh-keygen -y -f <key>`."
            )
        case 401:
            message = (
                "Authentication failed (HTTP 401): the runtime-proxy token "
                "is invalid. The session may have expired - try `colab new`."
            )
        case 403:
            message = (
                "Forbidden (HTTP 403): the server refused this request; the "
                "runtime-proxy token may lack permission for this action. (A "
                "runtime without SSH enabled returns 404, not 403.)"
            )
        case 404:
            message = (
                "Endpoint not found (HTTP 404): this runtime does not expose "
                "the /colab/ssh endpoint. SSH is enabled at runtime creation, "
                "so an older or non-SSH runtime will not have it - run "
                "`colab new` for a fresh runtime with SSH."
            )
        case 429 if (limit := _session_limit(body)) is not None:
            message = (
                f"SSH session limit reached (HTTP 429): {limit} of {limit} "
                "SSH sessions in use on this runtime. Close another "
                "`colab ssh` or IDE connection to it and retry. If the "
                "previous client died, retry with `--force`. The limit "
                "depends on your Colab plan."
            )
        case 429:
            message = (
                "Already-active SSH session (HTTP 429): another `colab ssh` "
                "is connected to this runtime. Disconnect it and retry. "
                "If the previous client died, retry with `--force`."
            )
        case 502:
            message = (
                "Bad gateway (HTTP 502): the runtime's local sshd is "
                "unreachable. The runtime may be unhealthy; try `colab "
                "status`, then `colab stop` + `colab new`."
            )
        case None:
            message = (
                "WebSocket upgrade failed without an HTTP status: "
                f"{snippet}. Check your network."
            )
        case _:
            message = f"WebSocket upgrade rejected (HTTP {status}): {snippet}"
    return message


def _connect_websocket(url: str, pubkey: str) -> websocket.WebSocket:
    """Opens the WebSocket, mapping handshake failures to messages.

    Args:
      url: The ``wss://.../colab/ssh`` URL to connect to.
      pubkey: Public key to send in the ``X-Colab-Ssh-Pubkey`` header.

    Returns:
      A connected ``websocket.WebSocket``.

    Raises:
      typer.Exit: On any handshake or connection failure (exit code 1), after
        printing an actionable message.
    """
    ws = websocket.WebSocket()
    agent = COLAB_CLIENT_AGENT_HEADER
    header = [f"{_PUBKEY_HEADER}: {pubkey}", f"{agent['key']}: {agent['value']}"]
    try:
        # Bounded, so an unanswered handshake cannot leave the ProxyCommand
        # (and the ssh above it) waiting forever. The timeout stays on the
        # socket, so lift it: an idle ssh session must not time out.
        # The runtime rejects an upgrade that carries an Origin header with
        # 403, treating it as a cross-origin browser request. A CLI is not a
        # browser, so the header must not be sent at all.
        ws.connect(
            url, header=header, timeout=_CONNECT_TIMEOUT_SEC, suppress_origin=True
        )
        ws.settimeout(None)
        return ws
    except websocket.WebSocketBadStatusException as e:
        status = getattr(e, "status_code", None)
        body = getattr(e, "resp_body", b"") or b""
        if isinstance(body, str):
            body = body.encode("utf-8", errors="replace")
        msg = _explain_handshake_failure(status, body)
        typer.echo(f"[colab] {msg}", err=True)
        raise typer.Exit(code=1)
    except (
        websocket.WebSocketAddressException,
        websocket.WebSocketTimeoutException,
        ConnectionRefusedError,
        OSError,
    ) as e:
        typer.echo(
            f"[colab] WebSocket connection failed: {e}. Check your network "
            "and that the runtime is healthy (`colab status`).",
            err=True,
        )
        raise typer.Exit(code=1)


def _close_quietly(ws: websocket.WebSocket) -> None:
    """Closes a WebSocket, ignoring any error (best-effort teardown)."""
    try:
        ws.close()
    except Exception:  # Best-effort close.
        pass


def _killStaleSshd(session: SessionState) -> None:
    """Kills existing SSH sessions on the runtime via the kernel."""
    from colab_cli.runtime import ColabRuntime

    typer.echo("[colab] --force: killing stale SSH sessions...", err=True)
    rt = ColabRuntime(session.url, session.token, kernel_id=session.kernel_id)
    try:
        rt.execute_code(
            "import os; os.system('pkill -P $(pgrep -o -x sshd)')",
            timeout=10.0,
        )
    except Exception as e:
        typer.echo(f"[colab] --force: failed to kill sshd: {e}", err=True)
    finally:
        rt.stop()


_DATA_OPCODES = (websocket.ABNF.OPCODE_BINARY, websocket.ABNF.OPCODE_TEXT)


def _bridge_proxy_mode(ws: websocket.WebSocket) -> int:
    """Bridges the WebSocket <-> stdin/stdout as an OpenSSH ProxyCommand.

    Args:
      ws: The connected WebSocket to bridge.

    Returns:
      0 when either side closes.
    """
    stdin_fd = sys.stdin.buffer.fileno()

    def stdin_to_ws():
        try:
            while True:
                data = os.read(stdin_fd, 8192)
                if not data:
                    break
                ws.send_binary(data)
        except (OSError, websocket.WebSocketException):
            pass
        finally:
            _close_quietly(ws)

    threading.Thread(target=stdin_to_ws, daemon=True).start()

    try:
        while True:
            opcode, frame = ws.recv_data(control_frame=True)
            if opcode == websocket.ABNF.OPCODE_CLOSE:
                break
            if opcode not in _DATA_OPCODES:
                continue
            if isinstance(frame, str):
                frame = frame.encode("utf-8")
            sys.stdout.buffer.write(frame)
            sys.stdout.buffer.flush()
    except (websocket.WebSocketException, OSError):
        pass
    finally:
        _close_quietly(ws)
    return 0


def _proxy_command(session: SessionState, identity: Optional[str], mode: str) -> str:
    """Builds the OpenSSH ProxyCommand that bridges this session's WebSocket.

    Re-invoked by the interactive shell in ``--proxy-mode``. The session
    already exists by then, so it passes ``-s NAME`` and the identity, and
    keeps a non-default global ``--auth`` or ``--config`` because the child is
    a fresh CLI.
    """
    from colab_cli.common import state

    win = sys.platform == "win32"

    def path_arg(p: str) -> str:
        """Forward slashes on Windows: Git for Windows' ssh runs ProxyCommand
        through bash, which eats unquoted backslashes as escapes, while
        CreateProcessW and Python accept `D:/...` paths just the same."""
        return p.replace("\\", "/") if win else p

    if getattr(sys, "frozen", False):
        # The standalone binary (PyInstaller) has no separate Python to run
        # `-m colab_cli.cli` with; the binary itself is the CLI.
        argv = [path_arg(sys.executable)]
    else:
        argv = [path_arg(sys.executable), "-m", "colab_cli.cli"]
    if state.auth_provider is not AuthProvider.OAUTH2:
        argv += ["--auth", state.auth_provider.value]
    if state.config_path:
        argv += ["--config", path_arg(os.path.abspath(state.config_path))]
    argv += ["ssh", "--proxy-mode", "-s", session.name]
    if identity:
        argv += ["--identity", path_arg(identity)]
    argv += ["--colab-internal-mode", mode]
    if win:
        command = subprocess.list2cmdline(argv)
    else:
        command = shlex.join(argv)
    # OpenSSH expands %-tokens (%h, %p, ...) in ProxyCommand before running
    # it, so a literal '%' in a session name or identity path must be '%%'.
    return command.replace("%", "%%")


def _parse_forward(spec: str) -> str:
    """Turns ``PORT``, ``LOCAL:REMOTE`` or ``LOCAL:HOST:REMOTE`` into an ``-L`` value.

    The remote host defaults to ``localhost`` on the runtime.

    Raises:
      typer.Exit: On a malformed spec or a port outside 1-65535 (exit code 2).
    """
    parts = spec.split(":")
    if len(parts) == 1:
        parts = [parts[0], "localhost", parts[0]]
    elif len(parts) == 2:
        parts = [parts[0], "localhost", parts[1]]
    if len(parts) != 3 or not parts[1]:
        typer.echo(
            f"[colab] Invalid forward {spec!r}. Use PORT, LOCAL:REMOTE or "
            "LOCAL:HOST:REMOTE.",
            err=True,
        )
        raise typer.Exit(code=2)
    for port in (parts[0], parts[2]):
        if not port.isdigit() or not 1 <= int(port) <= 65535:
            typer.echo(
                f"[colab] Invalid port in forward {spec!r}: expected 1-65535.",
                err=True,
            )
            raise typer.Exit(code=2)
    return ":".join(parts)


def _ssh_null_device() -> str:
    """Null device path understood by the ``ssh`` that `colab ssh` runs.

    Native Windows OpenSSH wants ``nul``, but MSYS/Cygwin builds (Git for
    Windows' ``/usr/bin/ssh``) treat ``nul`` as a regular file and write the
    host key into ``./nul``. Those builds ship ``msys-2.0.dll`` or
    ``cygwin1.dll`` next to ``ssh.exe`` and understand ``/dev/null``.
    """
    if sys.platform != "win32":
        return os.devnull
    ssh_path = shutil.which(_openssh_tool("ssh"))
    if ssh_path:
        bin_dir = os.path.dirname(ssh_path)
        if any(
            os.path.exists(os.path.join(bin_dir, dll))
            for dll in ("msys-2.0.dll", "cygwin1.dll")
        ):
            return "/dev/null"
    return os.devnull


def _ssh_base_args(
    proxy_command: str, identity: Optional[str], forwards: Sequence[str] = ()
) -> list[str]:
    """Builds the shared ``ssh`` invocation (ProxyCommand + hardening).

    ``forwards`` are ready ``-L`` values; with any, ssh exits instead of
    running without a forward that failed to bind (port already in use).
    """
    args = [
        _openssh_tool("ssh"),
        "-o",
        f"ProxyCommand={proxy_command}",
        "-o",
        "StrictHostKeyChecking=no",
        "-o",
        f"UserKnownHostsFile={_ssh_null_device()}",
        "-o",
        "ControlMaster=no",
        "-o",
        "ControlPath=none",
        "-o",
        "LogLevel=ERROR",
    ]
    if identity:
        ssh_identity = os.path.expanduser(identity)
        if ssh_identity.endswith(".pub"):
            priv_path = ssh_identity.removesuffix(".pub")
            if os.path.exists(priv_path):
                ssh_identity = priv_path
        args.extend(["-i", ssh_identity])
    if forwards:
        args.extend(["-o", "ExitOnForwardFailure=yes"])
        for fwd in forwards:
            args.extend(["-L", fwd])
    return args


def scp_transfer(
    session: SessionState,
    identity: Optional[str],
    source: str,
    target: str,
    *,
    upload: bool,
    recursive: bool,
) -> int:
    """Copies with OpenSSH scp through this session's WebSocket bridge.

    The remote side is a path on the runtime (``content/x`` or ``/content/x``);
    returns scp's exit code.
    """
    identity = _default_identity(identity)
    _require_ssh_key(identity)
    args = _ssh_base_args(_proxy_command(session, identity, _DEFAULT_SSH_MODE), identity)
    args[0] = _openssh_tool("scp")
    args.insert(1, "-q")
    if recursive:
        args.insert(1, "-r")
    remote = f"{_SSH_HOST}:/{target.lstrip('/') if upload else source.lstrip('/')}"
    args += [source, remote] if upload else [remote, target]
    proc = subprocess.Popen(args)

    def stop(_signum, _frame):
        raise KeyboardInterrupt

    previous = signal.signal(signal.SIGTERM, stop)
    try:
        return proc.wait()
    except KeyboardInterrupt:
        # Cancelled (the tray's file manager sends SIGTERM): scp must not
        # go on copying in the background.
        return 130
    finally:
        signal.signal(signal.SIGTERM, previous)
        if proc.poll() is None:
            proc.kill()
            proc.wait()


def _call_ssh(args: list[str], session: SessionState, keep_alive: bool) -> int:
    """Runs ssh and returns its exit code, pinging keep-alive while it runs.

    The backend only counts kernel activity as use, so a forward alone would
    let the runtime idle out; ``keep_alive`` pings from this process.
    """
    # Without a person at a terminal, nothing may prompt: tell the ProxyCommand
    # child (which derives the public key), and keep ssh itself from asking
    # for a key passphrase (BatchMode) instead of waiting forever.
    can_prompt = colab_secrets._can_prompt()
    env = {**os.environ, _CAN_PROMPT_ENV: "1" if can_prompt else "0"}
    _kill_children_with_this_process()
    if not can_prompt:
        args = [args[0], "-o", "BatchMode=yes", *args[1:]]
    extra = {"preexec_fn": _ssh_preexec} if sys.platform.startswith("linux") else {}
    if not keep_alive:
        return subprocess.call(args, env=env, **extra)
    from colab_cli.common import state

    proc = subprocess.Popen(args, env=env, **extra)
    return wait_with_keep_alive(proc, state.client, session.endpoint)


def _run_forward_only(
    session: SessionState,
    identity: Optional[str],
    forwards: Sequence[str],
    keep_alive: bool,
) -> int:
    """Holds the forwards open with ``ssh -N`` (no shell) until Ctrl+C."""
    ssh_args = _ssh_base_args(
        _proxy_command(session, identity, "interactive"), identity, forwards
    )
    ssh_args.extend(["-N", _SSH_HOST])
    for fwd in forwards:
        local, host, remote = fwd.split(":")
        typer.echo(f"[colab] Forwarding http://localhost:{local} -> {host}:{remote} on '{session.name}'")
    typer.echo(
        "[colab] Press Ctrl+C to stop."
        + (" The runtime is kept alive meanwhile." if keep_alive else "")
    )
    return _call_ssh(ssh_args, session, keep_alive)


def _run_interactive_ssh(
    session: SessionState,
    identity: Optional[str],
    forwards: Sequence[str] = (),
    keep_alive: bool = False,
) -> int:
    """Spawns an interactive ``ssh`` that uses this CLI as its ProxyCommand.

    The subprocess connects to the abstract host ``colab-runtime``; its
    ProxyCommand re-invokes ``colab ssh --proxy-mode`` to bridge the WebSocket.

    A remote command ``cd``s into ``/content`` (Colab's working dir) and then
    execs the login shell, so the user lands where their notebooks/uploads live
    rather than in root's home. ``-t`` forces a PTY (required once a remote
    command is present) so the exec'd shell is interactive; a missing
    ``/content`` is tolerated (stderr suppressed, the shell still starts).

    Args:
      session: The session to connect to.
      identity: Optional private key path forwarded to ``ssh``.

    Returns:
      The exit code of the ``ssh`` subprocess.
    """
    ssh_args = _ssh_base_args(
        _proxy_command(session, identity, "interactive"), identity, forwards
    )
    ssh_args.append("-t")
    ssh_args.append(_SSH_HOST)
    ssh_args.append(
        f"cd {_DEFAULT_REMOTE_DIR} 2>/dev/null; exec ${{SHELL:-/bin/bash}} -l"
    )
    return _call_ssh(ssh_args, session, keep_alive)


def _run_remote_command(
    session: SessionState,
    identity: Optional[str],
    cmd: list[str],
    forwards: Sequence[str] = (),
    keep_alive: bool = False,
) -> int:
    """Runs CMD in ``/content`` over ``ssh`` and returns ssh's exit code.

    One argument is a shell command line, as with OpenSSH; several are an exact
    argv. ``-t`` only when stdin and stdout are terminals, else ``-T``.

    Args:
      session: The session to connect to.
      identity: Optional private key path forwarded to ``ssh``.
      cmd: The command and its arguments.

    Returns:
      The exit code of the ``ssh`` subprocess.
    """
    proxy = _proxy_command(session, identity, _CMD_SSH_MODE)
    ssh_args = _ssh_base_args(proxy, identity, forwards)
    tty = execution.is_stdin_tty() and execution.is_stdout_tty()
    ssh_args.append("-t" if tty else "-T")
    ssh_args.append(_SSH_HOST)
    line = cmd[0] if len(cmd) == 1 else shlex.join(cmd)
    ssh_args.append(f"cd {_DEFAULT_REMOTE_DIR} 2>/dev/null; {line}")
    return _call_ssh(ssh_args, session, keep_alive)


def _select_proxy_session(
    session: Optional[str],
    gpu: Optional[str],
    tpu: Optional[str],
    *,
    high_mem: bool = False,
) -> tuple[SessionState, bool]:
    """Resolves (or creates) the session for ``--proxy-mode``.

    With ``-s NAME`` and no such session, creates it -- routing creation
    output to stderr so stdout stays the clean ssh byte stream -- so a
    ``~/.ssh/config`` host works on first connect. Otherwise resolves the
    named (or single active) session.

    Args:
      session: The requested session name, or None.
      gpu: GPU accelerator for an auto-created runtime.
      tpu: TPU accelerator for an auto-created runtime.

    Returns:
      A ``(session_state, created)`` pair.
    """
    if session and not _session_exists(session):
        with contextlib.redirect_stdout(sys.stderr):
            return _auto_create_session(gpu, tpu, name=session, high_mem=high_mem), True
    return _resolve_session(session), False


def _select_interactive_session(
    session: Optional[str],
    gpu: Optional[str],
    tpu: Optional[str],
    *,
    high_mem: bool = False,
) -> tuple[SessionState, bool]:
    """Resolves (or auto-creates) the session for an interactive shell.

    Bare ``colab ssh`` with an empty store auto-creates a runtime (like
    ``colab new``); otherwise the named or single active session is resolved.

    Args:
      session: The requested session name, or None.
      gpu: GPU accelerator for an auto-created runtime.
      tpu: TPU accelerator for an auto-created runtime.

    Returns:
      A ``(session_state, created)`` pair.
    """
    if not session and not _has_local_sessions():
        return _auto_create_session(gpu, tpu, high_mem=high_mem), True
    return _resolve_session(session), False


def _warn_accelerator_ignored(
    gpu: Optional[str],
    tpu: Optional[str],
    created: bool,
    *,
    high_mem: bool = False,
) -> None:
    """Warns that ``--gpu/--tpu/--high-mem`` are no-ops when no runtime was created."""
    if (gpu or tpu or high_mem) and not created:
        typer.echo(
            "[colab] --gpu/--tpu/--high-mem ignored: only applies to a "
            "created runtime.",
            err=True,
        )


def _install_rm_signal_handlers(do_rm: Callable[[], None]) -> None:
    """Routes terminating signals to ``do_rm`` then a clean exit.

    OpenSSH ends a ProxyCommand on disconnect by sending SIGHUP (not just
    stdin EOF); Python's default SIGHUP action would terminate us WITHOUT
    running teardown, leaking the runtime. Convert
    SIGHUP/SIGTERM/SIGINT into ``do_rm`` + ``os._exit`` so ``--rm`` teardown
    always runs.

    Args:
      do_rm: Idempotent teardown callback to run before exiting.
    """

    def _on_signal(signum, frame):
        do_rm()
        os._exit(0)

    for name in ("SIGHUP", "SIGTERM", "SIGINT"):
        sig = getattr(signal, name, None)
        if sig is None:
            continue
        try:
            signal.signal(sig, _on_signal)
        except (ValueError, OSError):
            pass  # e.g. not running in the main thread


def _run_proxy_bridge(
    s: SessionState, identity: Optional[str], rm: bool, mode: str = _DEFAULT_SSH_MODE
) -> int:
    """Runs the ``--proxy-mode`` WebSocket-stdio bridge, honoring ``--rm``.

    Args:
      s: The session to bridge.
      identity: Optional private key path for the pubkey header.
      rm: If True, stop the session when the bridge closes or a terminating
        signal arrives.
      mode: The ssh mode to tag the WebSocket with.

    Returns:
      The bridge exit code.
    """
    # --rm teardown must be idempotent: it can fire from either a terminating
    # signal (how OpenSSH ends a ProxyCommand) or the `finally` clean-close
    # path. Output goes to stderr because our stdout is the ssh byte stream.
    done = {"stopped": False}

    def _do_rm() -> None:
        if rm and not done["stopped"]:
            done["stopped"] = True
            with contextlib.redirect_stdout(sys.stderr):
                _stop_session(s.name)

    if rm:
        _install_rm_signal_handlers(_do_rm)

    pubkey = _resolve_pubkey(identity)
    ws = _connect_websocket(_build_ws_url(s, mode), pubkey)
    try:
        return _bridge_proxy_mode(ws)
    finally:
        _do_rm()


def _run_interactive_shell(
    s: SessionState,
    identity: Optional[str],
    created: bool,
    rm: bool,
    forwards: Sequence[str] = (),
    keep_alive: bool = False,
) -> int:
    """Runs the interactive ssh shell, honoring ``--rm`` on exit.

    Args:
      s: The session to connect to.
      identity: Optional private key path forwarded to ssh.
      created: Whether this command auto-created the runtime.
      rm: If True, stop an auto-created runtime on exit.

    Returns:
      The exit code of the ssh subprocess.
    """
    if rm and not created:
        typer.echo(
            "[colab] --rm ignored: only a runtime auto-created by `colab ssh` "
            "is removed on exit.",
            err=True,
        )
    try:
        return _run_interactive_ssh(s, identity, forwards, keep_alive)
    finally:
        if created and rm:
            _stop_session(s.name)


def ssh(
    session: Annotated[
        Optional[str], typer.Option("-s", "--session", help="Session name")
    ] = None,
    proxy_mode: Annotated[
        bool,
        typer.Option(
            "--proxy-mode",
            help=(
                "Act as an OpenSSH ProxyCommand-compatible WebSocket-stdio "
                "bridge (reads stdin, writes stdout). Use in ~/.ssh/config "
                "as `ProxyCommand colab ssh --proxy-mode -s SESS`. All flags "
                "below also apply here."
            ),
        ),
    ] = False,
    identity: Annotated[
        Optional[str],
        typer.Option(
            "--identity",
            "-i",
            help=(
                "SSH key (public `.pub` or private key path) whose public key "
                "is sent in the X-Colab-Ssh-Pubkey header (default: first of "
                "~/.ssh/id_ed25519.pub, id_ecdsa.pub)."
            ),
        ),
    ] = None,
    gpu: Annotated[
        Optional[str],
        typer.Option(
            "--gpu",
            help=(
                "GPU accelerator for a runtime created by this command "
                "(T4, L4, G4, H100, A100). Used when the session is "
                "auto-created."
            ),
        ),
    ] = None,
    tpu: Annotated[
        Optional[str],
        typer.Option(
            "--tpu",
            help=(
                "TPU accelerator for a runtime created by this command "
                "(v5e1, v6e1). Used when the session is auto-created."
            ),
        ),
    ] = None,
    high_mem: Annotated[
        bool,
        typer.Option(
            "--high-mem",
            help=(
                "Request a high-RAM machine shape when this command "
                "auto-creates a runtime."
            ),
        ),
    ] = False,
    rm: Annotated[
        bool,
        typer.Option(
            "--rm",
            help=(
                "Stop the runtime when the session ends. In interactive "
                "mode this applies only to a runtime `colab ssh` "
                "auto-created; in --proxy-mode it stops the bridged session "
                "on disconnect (ephemeral ~/.ssh/config host)."
            ),
        ),
    ] = False,
    forward: Annotated[
        Optional[List[str]],
        typer.Option(
            "-L",
            "--forward",
            help=(
                "Forward a local port to the runtime: PORT, LOCAL:REMOTE or "
                "LOCAL:HOST:REMOTE (host defaults to localhost on the "
                "runtime). Repeat for several ports. The runtime is kept "
                "alive while the forward is open."
            ),
        ),
    ] = None,
    no_shell: Annotated[
        bool,
        typer.Option(
            "-N",
            "--no-shell",
            help="With -L: only hold the forwards open, no shell (Ctrl+C stops).",
        ),
    ] = False,
    no_keep_alive: Annotated[
        bool,
        typer.Option(
            "--no-keep-alive",
            help="With -L: do not ping keep-alive; the runtime may idle out.",
        ),
    ] = False,
    force: Annotated[
        bool,
        typer.Option(
            "--force",
            help=(
                "Kill all existing SSH sessions on the runtime before "
                "connecting. Use when a dead client causes HTTP 429 on "
                "reconnect."
            ),
        ),
    ] = False,
    ssh_mode: Annotated[
        str, typer.Option("--colab-internal-mode", hidden=True)
    ] = _DEFAULT_SSH_MODE,
    cmd: Annotated[
        Optional[list[str]],
        typer.Argument(
            metavar="[-- CMD [ARGS]...]",
            help="Command to run on an existing session instead of a shell.",
        ),
    ] = None,
):
    """Connect to a Colab runtime via SSH.

    Bare ``colab ssh`` uses your only active session, or auto-creates one (like
    ``colab new``) if you have none, and opens a shell in ``/content``. With
    --proxy-mode it is a ProxyCommand-compatible WebSocket-stdio bridge; every
    flag above still applies (``-s NAME`` creates the session if missing,
    ``--gpu/--tpu`` set its accelerator, ``--rm`` stops it on disconnect).
    With ``-- CMD`` it runs CMD in ``/content`` on an existing session and
    exits with its status, using a PTY only when stdin and stdout are terminals.
    """
    if proxy_mode and cmd:
        typer.echo("[colab] --proxy-mode takes no command.", err=True)
        raise typer.Exit(code=2)
    identity = _default_identity(identity)
    forwards = [_parse_forward(f) for f in forward or []]
    keep_alive = bool(forwards) and not no_keep_alive
    if no_shell and not forwards:
        typer.echo("[colab] -N/--no-shell needs at least one -L forward.", err=True)
        raise typer.Exit(code=2)
    if proxy_mode and forwards:
        typer.echo(
            "[colab] -L ignored with --proxy-mode: set LocalForward in "
            "~/.ssh/config instead.",
            err=True,
        )
    if not proxy_mode:
        _require_ssh_key(identity)
    if cmd:
        # Remote arguments: undo Git Bash's rewrite of /content/... paths.
        cmd = undo_msys_args(cmd)
        with contextlib.redirect_stdout(sys.stderr):
            s = _resolve_session(session)
        if force:
            _killStaleSshd(s)
        _warn_accelerator_ignored(gpu, tpu, False, high_mem=high_mem)
        if rm:
            typer.echo("[colab] --rm ignored with -- CMD.", err=True)
        raise typer.Exit(
            code=_run_remote_command(s, identity, cmd, forwards, keep_alive)
        )
    if proxy_mode and ssh_mode == _CMD_SSH_MODE:
        with contextlib.redirect_stdout(sys.stderr):
            s = _resolve_session(session)
        raise typer.Exit(code=_run_proxy_bridge(s, identity, rm, ssh_mode))
    if proxy_mode:
        s, created = _select_proxy_session(session, gpu, tpu, high_mem=high_mem)
        if force:
            _killStaleSshd(s)
        _warn_accelerator_ignored(gpu, tpu, created, high_mem=high_mem)
        raise typer.Exit(code=_run_proxy_bridge(s, identity, rm, ssh_mode))

    s, created = _select_interactive_session(session, gpu, tpu, high_mem=high_mem)
    if force:
        _killStaleSshd(s)
    _warn_accelerator_ignored(gpu, tpu, created, high_mem=high_mem)
    if no_shell:
        raise typer.Exit(code=_run_forward_only(s, identity, forwards, keep_alive))
    raise typer.Exit(
        code=_run_interactive_shell(s, identity, created, rm, forwards, keep_alive)
    )


def forward(
    ports: Annotated[
        List[str],
        typer.Argument(
            metavar="PORT...",
            help="PORT, LOCAL:REMOTE or LOCAL:HOST:REMOTE, as for `colab ssh -L`.",
        ),
    ],
    session: Annotated[
        Optional[str], typer.Option("-s", "--session", help="Session name")
    ] = None,
    identity: Annotated[
        Optional[str],
        typer.Option("--identity", "-i", help="SSH private key, as for `colab ssh`."),
    ] = None,
    no_keep_alive: Annotated[
        bool,
        typer.Option(
            "--no-keep-alive",
            help="Do not ping keep-alive; the runtime may idle out.",
        ),
    ] = False,
):
    """Forward local ports to a runtime over ssh until Ctrl+C.

    Same as ``colab ssh -s S -N -L PORT...``: open a Gradio, Streamlit,
    Jupyter or TensorBoard server on the runtime at http://localhost:PORT.
    Only your machine can reach it. The runtime is kept alive meanwhile.
    """
    forwards = [_parse_forward(p) for p in ports]
    identity = _default_identity(identity)
    _require_ssh_key(identity)
    s = _resolve_session(session)
    raise typer.Exit(
        code=_run_forward_only(s, identity, forwards, not no_keep_alive)
    )


def register(app: typer.Typer):
    # Options after the first CMD word belong to CMD, not to `colab ssh`.
    app.command(context_settings={"allow_interspersed_args": False})(ssh)
    app.command()(forward)
