"""The Colab side of the GPU jobs, without a Colab session."""

import tarfile

import pytest

import gpu
from media import MediaError


class FakeColab(gpu.Gpu):
    def __init__(self, fail=None):
        super().__init__("colab")
        self.fail, self.calls, self.sent = fail, [], []

    def colab(self, *arguments, code=None):
        self.calls.append(arguments[0])
        if arguments[0] == self.fail:
            raise MediaError("hiba")
        if arguments[0] == "upload":
            with tarfile.open(arguments[3]) as archive:
                self.sent = sorted(m.name for m in archive if m.isfile())
        if arguments[0] == "exec":
            compile(code, "launcher", "exec")
        if arguments[0] == "download":
            source = arguments[4].with_name("words.json")
            source.write_text("{}")
            with tarfile.open(arguments[4], "w") as archive:
                archive.add(source, "words.json")


def test_one_session_serves_all_jobs_and_is_stopped(tmp_path):
    clip = tmp_path / "clip.flac"
    clip.touch()
    with FakeColab() as colab:
        colab.run([], [clip], tmp_path / "results")
        colab.run([], [clip], tmp_path / "results")
    job = ["upload", "exec", "download"]
    assert colab.calls == ["new", *job, *job, "stop"]
    assert colab.sent == ["./clip.flac", "./gpu_job.py", "./job.json"]
    assert (tmp_path / "results" / "words.json").exists()


def test_session_is_stopped_after_a_failure(tmp_path):
    colab = FakeColab(fail="exec")
    with pytest.raises(MediaError), colab:
        colab.run([], [], tmp_path)
    assert colab.calls[-1] == "stop"
