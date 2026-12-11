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

import os
from unittest.mock import MagicMock

import keyring
import keyring.backends.null
import pytest
import typer

from colab_cli.auth import AuthProvider


def pytest_configure():
    """Permanently disable the host OS keyring for the pytest process."""
    os.environ["PYTHON_KEYRING_BACKEND"] = "keyring.backends.null.Keyring"
    keyring.set_keyring(keyring.backends.null.Keyring())


@pytest.fixture(autouse=True)
def block_real_browser(monkeypatch):
    """Never launch the host browser during unit tests.

    On Linux CI `webbrowser.open` silently fails, but on Windows/macOS it opens
    real tabs for any test that reaches a browser-opening path unmocked.
    """
    monkeypatch.setattr("webbrowser.open", lambda *a, **k: False)


@pytest.fixture(autouse=True)
def isolate_colab_log(mocker):
    """CLI commands run in tests must not write the user's ~/.config/colab-cli/colab.log.

    Tests of logging itself call common.setup_logging directly, with a
    redirected home.
    """
    mocker.patch("colab_cli.cli.setup_logging")


@pytest.fixture(autouse=True)
def mock_common_state(mocker):
    # Patch the state singleton in common.py
    mock_state = mocker.patch("colab_cli.common.state")

    # Setup standard mocks for properties
    mock_state.store = MagicMock()
    mock_state.client = MagicMock()
    mock_state.history = MagicMock()
    mock_state.auth_provider = AuthProvider.OAUTH2
    mock_state.config_path = None

    # Token refresh is covered in test_common.py; elsewhere just read the store.
    def get_session(name, ignore_missing_session=False):
        s = mock_state.store.get(name)
        if not s and not ignore_missing_session:
            typer.echo(f"[colab] Session '{name}' not found.")
            raise typer.Exit(1)
        return s

    mock_state.get_session.side_effect = get_session

    # Default behavior for sync_sessions
    mock_state.sync_sessions.return_value = ({}, [])

    # Global patch for ColabRuntime to prevent network calls
    # We patch it in the modules where it is imported and used
    mocker.patch("colab_cli.commands.session.ColabRuntime")
    mocker.patch("colab_cli.commands.execution.ColabRuntime")
    mocker.patch("colab_cli.commands.automation.ColabRuntime")
    mocker.patch("colab_cli.commands.run.ColabRuntime")

    return mock_state


@pytest.fixture(autouse=True)
def default_ssh_key(tmp_path_factory, monkeypatch):
    """Give `colab ssh`'s key pre-check a default key, whatever the host has.

    tests/test_ssh_key_precheck.py replaces it to test the check itself.
    """
    from colab_cli.commands import ssh

    ssh_dir = tmp_path_factory.mktemp("home") / ".ssh"
    ssh_dir.mkdir()
    (ssh_dir / "id_ed25519.pub").write_text("ssh-ed25519 AAAATEST test@host\n")
    monkeypatch.setattr(ssh, "_ssh_dir", lambda: ssh_dir)
    return ssh_dir


@pytest.fixture(autouse=True)
def plain_rich_output(monkeypatch):
    """Keep Typer's error panels free of ANSI colour codes, as on a terminal.

    Typer forces colour when GITHUB_ACTIONS (or FORCE_COLOR/PY_COLORS) is
    set, which splits words such as "--gpu" with escape codes in CI only.
    """
    import typer.rich_utils

    monkeypatch.setattr(typer.rich_utils, "FORCE_TERMINAL", None)
