"""End to end on synthetic films, measured in the finished video.

Every word is a tone of its own pitch, and the picture is white exactly while
the tone sounds. The output then shows which word is where, and how far the
picture is from the sound. Only the speech models are replaced.
"""

import json
import math
import shutil

import pytest

import cinemash
import matching
import media

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")

SECTION = [2.0, 8.0]
SONG = [
    ("már", 2.5, 2.9),
    ("indul", 2.95, 3.5),
    ("a", 4.0, 4.2),
    ("gép", 4.3, 4.9),
    ("messze", 5.0, 5.4),
    ("száll", 6.3, 7.4),
]
PITCH = {
    "már": 400,
    "indul": 520,
    "a": 680,
    "gép": 880,
    "messze": 1150,
    "száll": 1500,
}
FILMS = {
    "Első": ("Már indul!", [("már", 10.4, 10.8), ("indul", 10.8, 11.4)]),
    "Második": ("A gép", [("a", 10.3, 10.55), ("gép", 10.7, 11.2)]),
    "Harmadik": ("Messze", [("messze", 1.2, 1.75)]),
    "Negyedik": ("Száll", [("száll", 10.7, 11.2)]),
    "Hamis": ("Már indul a gép, messze száll", [("valami", 10.5, 11.5)]),
}


def make_film(path, words):
    inside = "+".join(f"between(t,{a},{b - 1e-4})" for _, a, b in words)
    tones = "+".join(
        f"between(t,{a},{b})*sin(2*PI*{PITCH.get(w, 250)}*t)" for w, a, b in words
    )
    media.ffmpeg(
        *("-f", "lavfi", "-i", "color=black:s=320x240:r=25:d=20"),
        *("-f", "lavfi", "-i", f"aevalsrc='0.3*({tones})':s=48000:d=20"),
        *("-vf", f"drawbox=c=white:t=fill:enable='{inside}'"),
        *("-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", path),
    )


class FakeGpu:
    """Copies instead of separating; knows what each clip says."""

    def __init__(self, project):
        self.project = project

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def run(self, tasks, inputs, results):
        for task in tasks:
            if task["type"] == "separate":
                for file in inputs:
                    stem = results / file.stem
                    media.ffmpeg("-i", file, f"{stem}.vocals.flac")
                    media.ffmpeg("-i", file, "-af", "volume=0", f"{stem}.music.flac")
                continue
            if task["type"] == "align":
                heard = {name: SONG for name in task["inputs"]}
            else:
                heard = {file.name: self.heard(file.stem) for file in inputs}
            result = {
                name: [
                    {"word": w, "start": a, "end": b, "score": 0.9} for w, a, b in words
                ]
                for name, words in heard.items()
            }
            (results / task["output"]).write_text(json.dumps(result))

    def heard(self, key):
        config = self.project.config["matching"]
        found = json.loads((self.project.folder / "candidates.json").read_text())
        clip = next(c for f in found for c in f["candidates"] if c["clip"] == key)
        cue = matching.Cue(clip["film"], clip["time"], clip["time"] + 2, clip["line"])
        start = matching.clip_window(cue, config)[0]
        return [(w, a - start, b - start) for w, a, b in FILMS[clip["film"]][1]]


def pitch_power(samples, rate, start, pitch, length=0.02):
    window = samples[int(start * rate) : int((start + length) * rate)]
    parts = [
        sum(v * wave(2 * math.pi * pitch * i / rate) for i, v in enumerate(window))
        for wave in (math.sin, math.cos)
    ]
    return math.hypot(*parts) / max(1, len(window))


@pytest.fixture(params=["atempo", "rubberband"])
def finished(request, tmp_path, monkeypatch):
    if f" {request.param} " not in media.ffmpeg("-filters").decode():
        pytest.skip(f"this ffmpeg has no {request.param}")
    project = cinemash.Project(tmp_path, "dal")
    cinemash.init(project)
    (project.folder / "lyrics.txt").write_text("Már indul a gép,\nmessze száll")
    settings = {"section": SECTION, "size": [320, 180], "tempo_engine": request.param}
    cinemash.save(project.folder / "project.json", settings)
    sources = {}
    for film, (line, words) in FILMS.items():
        make_film(tmp_path / f"{film}.mp4", words)
        sources[film] = {"source": f"{film}.mp4"}
        begin = 1 if film == "Harmadik" else 10
        (project.data / "subtitles" / f"{film}.srt").write_text(
            f"1\n00:00:{begin:02},000 --> 00:00:{begin + 2:02},000\n{line}\n"
        )
    cinemash.save(project.data / "sources.json", sources)
    song = tmp_path / "song.wav"
    media.ffmpeg("-f", "lavfi", "-i", "sine=300:d=10", song)
    monkeypatch.setattr(cinemash.Project, "gpu", lambda self: FakeGpu(self))
    root = ["--root", str(tmp_path)]
    assert cinemash.main([*root, "index", str(project.data / "subtitles")]) == 0
    assert cinemash.main([*root, "run", "dal", "--source", str(song)]) == 0
    return project.open()


def test_finished_video(finished):
    plan = json.loads(finished.plan_file.read_text())
    assert [entry["text"] for entry in plan] == [
        "már indul",
        "a gép",
        "messze",
        "száll",
    ]
    assert "Hamis" not in {entry["film"] for entry in plan}
    video = finished.folder / "output" / "dal_mashup.mp4"
    streams = media.probe(video)["streams"]
    picture = next(s for s in streams if s["codec_type"] == "video")
    assert picture["avg_frame_rate"] == "25/1"
    assert int(picture["nb_frames"]) == (SECTION[1] - SECTION[0]) * 25

    rate = 16000
    sound = media.decode(video, rate=rate, channels=1)
    frames = media.ffmpeg(
        *("-i", video, "-vf", "scale=1:1,format=gray", "-f", "rawvideo", "-")
    )
    openers = {entry["text"].split()[0] for entry in plan}
    for word, start, _ in SONG:
        expected = start - SECTION[0]
        times = [expected + step / 200 for step in range(-40, 60)]
        power = [pitch_power(sound, rate, t, PITCH[word]) for t in times]
        heard = next(t for t, p in zip(times, power) if p > max(power) / 2) + 0.01
        print(f"{word}: sound {1000 * (heard - expected):+.0f} ms")
        assert abs(heard - expected) <= (0.04 if word in openers else 0.08)

    for word in openers:
        start = next(a for w, a, _ in SONG if w == word) - SECTION[0]
        around = range(round(start * 25) - 4, round(start * 25) + 5)
        seen = next(f for f in around if frames[f] > 128 and frames[f - 1] <= 128) / 25
        print(f"{word}: picture {1000 * (seen - start):+.0f} ms")
        assert abs(seen - start) <= 0.04


def test_render_refuses_a_plan_with_holes(finished, capsys):
    clip = json.loads(finished.plan_file.read_text())[0]["clip"]
    settings = json.loads((finished.folder / "project.json").read_text())
    settings["banned"] = [clip]
    cinemash.save(finished.folder / "project.json", settings)
    root = ["--root", str(finished.root)]
    assert cinemash.main([*root, "match", "dal"]) == 0
    assert cinemash.main([*root, "render", "dal"]) == 1
    assert "már" in capsys.readouterr().err
    assert cinemash.main([*root, "render", "dal", "--draft"]) == 0
