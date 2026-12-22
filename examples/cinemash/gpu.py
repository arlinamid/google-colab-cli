"""Runs gpu_job.py on this machine or on a Colab GPU through the colab CLI."""

import json
import shutil
import subprocess
import sys
import tarfile
import tempfile
import uuid
from pathlib import Path

from media import MediaError

SCRIPT = Path(__file__).with_name("gpu_job.py")
PACKAGES = ["whisperx==3.8.6", "demucs==4.1.0", "soundfile"]

LAUNCHER = """
import pathlib, shutil, subprocess, tarfile
root = pathlib.Path("/content/cinemash")
job = root / "job"
shutil.rmtree(job, ignore_errors=True)
job.mkdir(parents=True)
tarfile.open("/content/cinemash_in.tar").extractall(job, filter="data")
python = root / "env/bin/python"
def run(*command):
    process = subprocess.Popen(
        [str(c) for c in command],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    for line in process.stdout:
        print(line, end="", flush=True)
    if process.wait():
        raise RuntimeError(f"failed: {command[0]} ({process.returncode})")
if not (root / "ready").exists():
    run("pip", "install", "-q", "uv")
    run("uv", "venv", "-q", "--clear", "--python", "3.12", root / "env")
    run("uv", "pip", "install", "-q", "--python", python, *PACKAGES)
    (root / "ready").touch()
run(python, job / "gpu_job.py", job)
with tarfile.open("/content/cinemash_out.tar", "w") as archive:
    archive.add(job / "out", ".")
"""


class Gpu:
    """Runs jobs; a Colab session is opened once and stopped by ``close``."""

    def __init__(self, mode: str, accelerator: str = "T4", language: str = "hu"):
        if mode not in ("colab", "local"):
            raise MediaError(f"ismeretlen gpu beállítás: {mode} (colab vagy local)")
        self.mode, self.accelerator, self.language = mode, accelerator, language
        self.session = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def colab(self, *arguments, code=None):
        try:
            subprocess.run(
                ["colab", *map(str, arguments)], input=code, text=True, check=True
            )
        except FileNotFoundError:
            raise MediaError("nincs telepítve: colab") from None
        except subprocess.CalledProcessError as error:
            raise MediaError(
                f"colab {arguments[0]} hiba ({error.returncode})"
            ) from None

    def close(self):
        if self.session:
            name, self.session = self.session, None
            self.colab("stop", "-s", name)

    def run(self, tasks: list[dict], inputs: list[Path], results: Path):
        """Run the tasks on the input files and put the outputs in ``results``."""
        results.mkdir(parents=True, exist_ok=True)
        job = {"language": self.language, "tasks": tasks}
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary) / "job"
            folder.mkdir()
            (folder / "job.json").write_text(
                json.dumps(job, ensure_ascii=False), encoding="utf-8"
            )
            for file in [*inputs, SCRIPT]:
                shutil.copy(file, folder / file.name)
            if self.mode == "local":
                command = [sys.executable, str(folder / SCRIPT.name), str(folder)]
                if subprocess.run(command, check=False).returncode:
                    raise MediaError(
                        "a gpu_job.py hibával leállt (telepítve van a whisperx"
                        " és a demucs?)"
                    )
                shutil.copytree(folder / "out", results, dirs_exist_ok=True)
                return
            sent, received = Path(temporary) / "in.tar", Path(temporary) / "out.tar"
            with tarfile.open(sent, "w") as archive:
                archive.add(folder, ".")
            if not self.session:
                name = f"cinemash-{uuid.uuid4().hex[:6]}"
                self.colab("new", "-s", name, "--gpu", self.accelerator)
                self.session = name
            self.colab("upload", "-s", self.session, sent, "/content/cinemash_in.tar")
            self.colab(
                "exec", "-s", self.session, code=f"PACKAGES = {PACKAGES!r}\n{LAUNCHER}"
            )
            self.colab(
                "download", "-s", self.session, "/content/cinemash_out.tar", received
            )
            with tarfile.open(received) as archive:
                archive.extractall(results, filter="data")
