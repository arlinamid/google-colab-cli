#!/usr/bin/env python3
"""CineMash: re-voices a song with words cut from films. See README.md."""

import argparse
import copy
import json
import sys
from pathlib import Path

import matching
import media
from corpus import Corpus, tokens
from gpu import Gpu

PROJECT = {
    "song": "",
    "artist": "",
    "section": [0.0, 30.0],
    "language": "hu",
    "gpu": "colab",
    "accelerator": "T4",
    "separation_model": "htdemucs_ft",
    "speech_model": "large-v3",
    "separate_clips": True,
    "clips_per_cut": 3,
    "rounds": 4,
    "size": [1920, 1080],
    "fit": "crop",
    "tempo_engine": "rubberband",
    "music_db": -3.0,
    "loudness": -14.0,
    "pins": {},
    "banned": [],
    "matching": matching.DEFAULTS,
}


class Stop(Exception):
    """A problem the user can fix; printed without a traceback."""


def load(path: Path, default=None):
    if not path.exists():
        if default is None:
            raise Stop(f"hiányzik: {path}")
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise Stop(f"hibás JSON: {path}: {error}") from None


def save(path: Path, value):
    partial = path.with_name(path.name + ".part")
    partial.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    partial.replace(path)


def overlay(base: dict, changes: dict) -> dict:
    result = copy.deepcopy(base)
    for key, value in changes.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            value = overlay(result[key], value)
        result[key] = value
    return result


class Project:
    def __init__(self, root: Path, name: str):
        self.root, self.name = root, name
        self.data = root / "data"
        self.folder = root / "projects" / name
        self.clips = self.folder / "clips"
        self.timeline = self.folder / "song_timeline.json"
        self.plan_file = self.folder / "edit_plan.json"
        self.transcript_file = self.folder / "transcripts.json"
        self.failed_file = self.folder / "failed.json"
        self.music = self.folder / "original.music.flac"
        self.vocals = self.folder / "original.vocals.flac"

    def open(self):
        self.config = overlay(PROJECT, load(self.folder / "project.json"))
        self.section = self.config["section"]
        if not 0 <= self.section[0] < self.section[1]:
            raise Stop("project.json: a section [kezdet, vég] másodpercben értendő")
        self.clips.mkdir(exist_ok=True)
        return self

    def gpu(self):
        config = self.config
        return Gpu(config["gpu"], config["accelerator"], config["language"])

    def films(self):
        films = load(self.data / "sources.json", {})
        return {title: film for title, film in films.items() if film.get("source")}

    def song(self):
        words = load(self.timeline)["words"]
        return [w for w in words if self.section[0] <= w["start"] < self.section[1]]

    def clip_file(self, key):
        return self.clips / f"{key}.mp4"

    def clip_audio(self, key):
        separated = self.clips / f"{key}.vocals.flac"
        return separated if separated.exists() else self.clip_file(key)


def init(project: Project, song="", artist=""):
    project.clips.mkdir(parents=True, exist_ok=True)
    (project.data / "subtitles").mkdir(parents=True, exist_ok=True)
    settings = {"song": song, "artist": artist, "section": PROJECT["section"]}
    created = [
        (project.folder / "project.json", settings),
        (project.data / "sources.json", {}),
    ]
    for path, value in created:
        if not path.exists():
            save(path, value)
    (project.folder / "lyrics.txt").touch()
    print(f"Projekt: {project.folder}")
    print("Következő: a kiválasztott szakasz szövege -> lyrics.txt,")
    print("a szakasz kezdete és vége -> project.json (section).")


def build_timeline(heard: list[dict], lyrics: list[str], section) -> list[dict]:
    """Song words with times; words the aligner skipped share the gap."""
    heard = matching.split_heard(
        [
            w if "start" in w and "end" in w else {**w, "start": -1.0, "end": -1.0}
            for w in heard
        ]
    )
    if lyrics and [w["word"] for w in heard] != lyrics:
        raise Stop("az időzítés szavai eltérnek a lyrics.txt szavaitól")
    words, position = [], 0
    while position < len(heard):
        if heard[position]["start"] >= 0:
            words.append(dict(heard[position]))
            position += 1
            continue
        stop = position
        while stop < len(heard) and heard[stop]["start"] < 0:
            stop += 1
        start = words[-1]["end"] if words else section[0]
        end = heard[stop]["start"] if stop < len(heard) else section[1]
        step = max(0.0, end - start) / (stop - position)
        for i in range(position, stop):
            offset = start + (i - position) * step
            words.append(
                {**heard[i], "start": offset, "end": offset + step, "score": 0.0}
            )
        position = stop
    return [
        {
            "id": i,
            "text": w["word"],
            "start": round(w["start"], 3),
            "end": round(w["end"], 3),
            "duration": round(w["end"] - w["start"], 3),
            "confidence": round(w.get("score", 0.0), 3),
        }
        for i, w in enumerate(words, 1)
    ]


def prepare(project: Project, gpu, source=None, force=False):
    """Separate the song and time every word of the section."""
    original = project.folder / "original.wav"
    if source:
        media.fetch_audio(source, original)
    if not original.exists():
        raise Stop("nincs eredeti dal: prepare NÉV --source FÁJL_VAGY_URL")
    lyrics_file = project.folder / "lyrics.txt"
    text = " ".join(lyrics_file.read_text(encoding="utf-8").split())
    tasks, inputs = [], []
    if source or force or not (project.music.exists() and project.vocals.exists()):
        model = project.config["separation_model"]
        tasks.append({"type": "separate", "model": model, "inputs": ["original.flac"]})
        packed = project.folder / "original.flac"
        media.ffmpeg("-i", original, packed)
        inputs.append(packed)
    else:
        inputs.append(project.vocals)
    timed = project.timeline.exists() and not force
    if not timed:
        start, end = project.section
        task = {"inputs": [project.vocals.name], "output": "song_words.json"}
        if text:
            task |= {"type": "align", "text": text, "start": start, "end": end}
        else:
            task |= {"type": "transcribe", "model": project.config["speech_model"]}
        tasks.append(task)
    if tasks:
        gpu.run(tasks, inputs, project.folder)
    if timed:
        print(f"Megtartva: {project.timeline} (újraidőzítés: --force)")
        return
    heard = load(project.folder / "song_words.json")[project.vocals.name]
    words = build_timeline(heard, tokens(text), project.section)
    for word, level in zip(words, media.word_levels(project.vocals, words)):
        word["emphasis"] = level
    config = project.config
    save(
        project.timeline,
        {"song": config["song"], "artist": config["artist"], "words": words},
    )
    print(f"{len(words)} szó időzítve: {project.timeline}")
    print("Ellenőrizd kézzel: az énekelt szöveg időzítése pontatlan lehet.")
    unsure = [w["text"] for w in words if w["confidence"] < 0.4]
    if unsure:
        print("Bizonytalan: " + ", ".join(unsure))


def index(project: Project, paths):
    project.data.mkdir(parents=True, exist_ok=True)
    corpus = Corpus(project.data / "movies.sqlite")
    films = load(project.data / "sources.json", {})
    try:
        for path in map(Path, paths):
            if not path.exists():
                raise Stop(f"hiányzik: {path}")
            files = sorted(path.rglob("*")) if path.is_dir() else [path]
            for file in files:
                if file.suffix.lower() not in (".srt", ".csv"):
                    continue
                print(f"{corpus.import_file(file):6} felirat  {file.name}")
        titles = corpus.db.execute("SELECT DISTINCT film_title FROM subtitles")
        for (title,) in titles:
            films.setdefault(title, {"source": "", "offset": 0})
    except ValueError as error:
        raise Stop(str(error)) from None
    finally:
        corpus.close()
    save(project.data / "sources.json", films)
    empty = [title for title, film in films.items() if not film.get("source")]
    if empty:
        print(
            f"{len(empty)} filmnek nincs forrása a sources.json-ban, ezek kimaradnak."
        )


def match(project: Project):
    """Choose the clips and write candidates.json and edit_plan.json."""
    if not (project.data / "movies.sqlite").exists():
        raise Stop("nincs feliratadatbázis: futtasd előbb az index parancsot")
    song, config = project.song(), project.config
    if not song:
        raise Stop("a szakaszban nincs szó: ellenőrizd a section értékét")
    corpus = Corpus(project.data / "movies.sqlite")
    try:
        options = matching.collect(
            song,
            project.section[1],
            corpus,
            project.films(),
            load(project.transcript_file, {}),
            config["matching"],
            {*config["banned"], *load(project.failed_file, {})},
        )
    finally:
        corpus.close()
    ids = [word["id"] for word in song]
    pins = {}
    for word, clip in config["pins"].items():
        if int(word) in ids:
            pins[ids.index(int(word))] = clip
    chosen = matching.choose(song, options, config["matching"], pins)
    plan = matching.make_plan(song, project.section, chosen, options)
    save(
        project.folder / "candidates.json",
        [
            {
                "text": " ".join(w["text"] for w in song[first : last + 1]),
                "word_ids": ids[first : last + 1],
                "candidates": [
                    {
                        "clip": c.clip,
                        "film": c.cue.film,
                        "time": c.cue.start,
                        "line": c.cue.text,
                        "score": round(c.score, 3),
                        "verified": c.verified,
                    }
                    for c in found
                ],
            }
            for (first, last), found in options.items()
        ],
    )
    save(project.plan_file, plan)
    for entry in plan:
        mark = "✓" if entry.get("verified") else "?" if entry["clip"] else "✗"
        place = (
            f"{entry['film']} [{entry['clip']}]" if entry["clip"] else "NINCS TALÁLAT"
        )
        print(f"{mark} {ids[entry['words'][0]]:3}. {entry['text']:32} {place}")
    return plan


def wanted(project: Project, plan) -> dict:
    """Clips of the plan and its best alternatives that nobody checked yet."""
    known = {*load(project.transcript_file, {}), *load(project.failed_file, {})}
    result = {}
    for entry in plan:
        if not entry["clip"] or entry["verified"]:
            continue
        choices = [entry, *entry["alternatives"]][: project.config["clips_per_cut"]]
        for choice in choices:
            if choice["clip"] not in known:
                result[choice["clip"]] = matching.Cue(**choice["cue"])
    return result


def fetch(project: Project, plan=None):
    """Download the planned scenes; a clip that fails is not used again."""
    plan = plan or load(project.plan_file)
    films, failed = project.films(), load(project.failed_file, {})
    for key, cue in wanted(project, plan).items():
        target = project.clip_file(key)
        if target.exists():
            continue
        source = films[cue.film]["source"]
        if not media.is_url(source):
            source = str(project.root / source)
        start, end = matching.clip_window(cue, project.config["matching"])
        try:
            media.fetch_clip(source, start, end, target)
            print(f"letöltve  {key}  {cue.film}  {cue.start:.1f} mp")
        except media.MissingTool:
            raise
        except media.MediaError as error:
            failed[key] = str(error)
            print(f"SIKERTELEN {key}  {cue.film}: {error}")
    save(project.failed_file, failed)


def verify(project: Project, gpu, plan=None):
    """Listen to the new clips: is the word there, and exactly when?"""
    plan = plan or load(project.plan_file)
    transcripts = load(project.transcript_file, {})
    fresh = [k for k in wanted(project, plan) if project.clip_file(k).exists()]
    if not fresh:
        print("Nincs új klip.")
        return
    config, packed = project.config, []
    try:
        for key in fresh:
            audio = project.clips / f"{key}.flac"
            media.ffmpeg("-i", project.clip_file(key), "-vn", audio)
            packed.append(audio)
        names = [audio.name for audio in packed]
        output = "clip_words.json"
        tasks = [
            {
                "type": "transcribe",
                "model": config["speech_model"],
                "inputs": names,
                "output": output,
            }
        ]
        if config["separate_clips"]:
            tasks.append({"type": "separate", "model": "htdemucs", "inputs": names})
        gpu.run(tasks, packed, project.clips)
    finally:
        for audio in packed:
            audio.unlink(missing_ok=True)
    heard = load(project.clips / output)
    for key in fresh:
        words = [w for w in heard[f"{key}.flac"] if "start" in w and "end" in w]
        for word, level in zip(
            words, media.word_levels(project.clip_audio(key), words)
        ):
            word["level"] = level
        transcripts[key] = {
            "words": words,
            "height": media.height(project.clip_file(key)),
        }
        print(f"{key}: {' '.join(w['word'] for w in words)}")
    save(project.transcript_file, transcripts)


def render(project: Project, draft=False):
    plan = load(project.plan_file)
    missing = [e["text"] for e in plan if not e["clip"]]
    unchecked = [e["text"] for e in plan if e["clip"] and not e["verified"]]
    if missing and not draft:
        raise Stop(f"nincs klip ezekhez: {', '.join(missing)} (vázlat: --draft)")
    if unchecked and not draft:
        raise Stop(f"nincs ellenőrizve: {', '.join(unchecked)} (vázlat: --draft)")
    for entry in plan:
        if entry["clip"] and not project.clip_file(entry["clip"]).exists():
            raise Stop(f"nincs letöltve: {entry['clip']} (fetch)")
    if not project.music.exists():
        raise Stop("nincs zenei alap: futtasd előbb a prepare parancsot")
    target = media.render(
        plan,
        project.section,
        project.clip_file,
        project.clip_audio,
        project.music,
        project.folder,
        project.config,
    )
    print(f"Kész: {target}")
    return target


def report(project: Project) -> bool:
    """Compare the result with the prototype's success criteria."""
    plan, song, config = load(project.plan_file), project.song(), project.config
    used = [e for e in plan if e["clip"]]
    covered = sum(e["words"][1] - e["words"][0] + 1 for e in used)
    checked = sum(e["verified"] for e in used)
    errors, tempos = [0.0], [1.0]
    for entry in used:
        pieces = entry["pieces"]
        tempos += [piece["tempo"] for piece in pieces]
        transcript = load(project.transcript_file, {}).get(entry["clip"])
        if len(pieces) > 1 or not transcript:
            continue
        piece = pieces[0]
        heard = matching.split_heard(transcript["words"])
        first = min(
            range(len(heard)),
            key=lambda i: abs(heard[i]["start"] - piece["src_start"]),
        )
        for i, word in enumerate(song[entry["words"][0] : entry["words"][1] + 1]):
            offset = (heard[first + i]["start"] - piece["src_start"]) / piece["tempo"]
            errors.append(abs(piece["out_start"] + offset - word["start"]))
    films = len({e["film"] for e in used})
    low, high = config["matching"]["tempo_min"], config["matching"]["tempo_max"]
    length = project.section[1] - project.section[0]
    rows = [
        ("Hossz", f"{length:.1f} mp", 20 <= length <= 30),
        ("Lefedettség", f"{covered}/{len(song)} szó", covered == len(song)),
        ("Ellenőrzött vágás", f"{checked}/{len(plan)}", checked == len(plan)),
        ("Szókezdés eltérése", f"{max(errors) * 1000:.0f} ms", max(errors) <= 0.08),
        (
            "Beszédsebesség",
            f"{min(tempos):.2f}-{max(tempos):.2f}x",
            low - 1e-6 <= min(tempos) and max(tempos) <= high + 1e-6,
        ),
        ("Különböző filmek", str(films), films >= 8),
    ]
    output = project.folder / "output" / f"{project.name}_mashup.mp4"
    if output.exists():
        info = media.probe(output)
        video = next(s for s in info["streams"] if s["codec_type"] == "video")
        shape = f"{video['width']}x{video['height']}, {video['avg_frame_rate']} FPS"
        good = video["height"] == 1080 and video["avg_frame_rate"] == "25/1"
        rows.append(("Kép", shape, good))
    for name, value, good in rows:
        print(f"{'✓' if good else '✗'} {name:20} {value}")
    print("A szókezdés eltérése a beszédfelismerő időpontjaiból számolt érték.")
    return all(good for *_, good in rows)


def run(project: Project, source=None, draft=False):
    """Everything: match, fetch and verify repeat until the plan is checked."""
    with project.gpu() as gpu:
        if source or not (project.timeline.exists() and project.music.exists()):
            prepare(project, gpu, source)
        plan = match(project)
        for _ in range(project.config["rounds"]):
            if not wanted(project, plan):
                break
            fetch(project, plan)
            verify(project, gpu, plan)
            plan = match(project)
    render(project, draft)
    report(project)


def parser():
    main = argparse.ArgumentParser(prog="cinemash", description=__doc__)
    main.add_argument("--root", type=Path, default=Path.cwd(), help="munkakönyvtár")
    commands = main.add_subparsers(dest="command", required=True)
    helps = {
        "init": "projekt létrehozása",
        "prepare": "dal szétválasztása és a szavak időzítése",
        "match": "filmrészletek kiválasztása",
        "fetch": "jelenetek letöltése",
        "verify": "letöltött jelenetek ellenőrzése beszédfelismeréssel",
        "render": "videó összeállítása",
        "report": "összevetés a sikerkritériumokkal",
        "run": "minden lépés egymás után",
    }
    subs = {}
    for name, text in helps.items():
        subs[name] = commands.add_parser(name, help=text)
        subs[name].add_argument("project")
    subs["index"] = commands.add_parser("index", help="feliratok (.srt, .csv) importja")
    subs["index"].add_argument("paths", nargs="+")
    subs["init"].add_argument("--song", default="")
    subs["init"].add_argument("--artist", default="")
    for name in ("prepare", "run"):
        subs[name].add_argument("--source", help="a dal fájlja vagy URL-je")
    subs["prepare"].add_argument("--force", action="store_true")
    for name in ("render", "run"):
        subs[name].add_argument(
            "--draft", action="store_true", help="hiányos tervből is készüljön videó"
        )
    return main


def main(arguments=None) -> int:
    args = parser().parse_args(arguments)
    project = Project(args.root, getattr(args, "project", ""))
    try:
        if args.command == "init":
            init(project, args.song, args.artist)
        elif args.command == "index":
            index(project, args.paths)
        else:
            project.open()
            if args.command == "prepare":
                with project.gpu() as gpu:
                    prepare(project, gpu, args.source, args.force)
            elif args.command == "match":
                match(project)
            elif args.command == "fetch":
                fetch(project)
            elif args.command == "verify":
                with project.gpu() as gpu:
                    verify(project, gpu)
            elif args.command == "render":
                render(project, args.draft)
            elif args.command == "report":
                return 0 if report(project) else 1
            else:
                run(project, args.source, args.draft)
    except (Stop, media.MediaError) as error:
        print(f"[cinemash] {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
