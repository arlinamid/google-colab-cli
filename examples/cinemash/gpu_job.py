"""The GPU steps: Demucs separation and WhisperX word times.

Usage: ``python gpu_job.py JOB_FOLDER``. Runs on a Colab VM (sent there by
gpu.py) or on any machine with demucs and whisperx installed. The folder holds
``job.json`` and the input files; results go to its ``out`` folder.
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path


def separate(folder, out, task):
    """Write NAME.vocals.flac and NAME.music.flac for every input."""
    work = folder / "demucs"
    files = [str(folder / name) for name in task["inputs"]]
    subprocess.run(
        [sys.executable, "-m", "demucs", "--two-stems", "vocals", "--flac"]
        + ["-n", task["model"], "-o", str(work), *files],
        check=True,
    )
    for file in map(Path, files):
        stems = work / task["model"] / file.stem
        shutil.move(stems / "vocals.flac", out / f"{file.stem}.vocals.flac")
        shutil.move(stems / "no_vocals.flac", out / f"{file.stem}.music.flac")


def listen(folder, out, tasks, language):
    """Word times: forced alignment for known text, recognition otherwise."""
    import torch
    import whisperx

    device = "cuda" if torch.cuda.is_available() else "cpu"
    kind = "float16" if device == "cuda" else "int8"
    aligner, metadata = whisperx.load_align_model(language, device)
    model = None
    for task in tasks:
        result = {}
        for name in task["inputs"]:
            source = out / name if (out / name).exists() else folder / name
            audio = whisperx.load_audio(str(source))
            if task["type"] == "align":
                segments = [
                    {"text": task["text"], "start": task["start"], "end": task["end"]}
                ]
            else:
                model = model or whisperx.load_model(
                    task["model"], device, compute_type=kind, language=language
                )
                segments = model.transcribe(audio, batch_size=8, language=language)[
                    "segments"
                ]
            words = []
            if segments:
                aligned = whisperx.align(segments, aligner, metadata, audio, device)
                words = [
                    {
                        key: word[key] if key == "word" else float(word[key])
                        for key in ("word", "start", "end", "score")
                        if key in word
                    }
                    for word in aligned["word_segments"]
                ]
            result[name] = words
        (out / task["output"]).write_text(
            json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8"
        )


def main(folder):
    folder = Path(folder)
    out = folder / "out"
    out.mkdir(exist_ok=True)
    job = json.loads((folder / "job.json").read_text(encoding="utf-8"))
    for task in job["tasks"]:
        if task["type"] == "separate":
            separate(folder, out, task)
    speech = [task for task in job["tasks"] if task["type"] != "separate"]
    if speech:
        listen(folder, out, speech, job["language"])


if __name__ == "__main__":
    main(sys.argv[1])
