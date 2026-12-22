"""FFmpeg and yt-dlp work: fetching clips, voice track, video cuts, final mix."""

import array
import hashlib
import json
import math
import shutil
import subprocess
import wave
from pathlib import Path

RATE = 48000
FPS = 25
VOICE_LEVEL = -20.0
VOICE_PEAK = 0.8
HANDLES = (0.03, 0.06)
INNER_HANDLE = 0.005


class MediaError(Exception):
    """An external program failed; the message says which one and why."""


class MissingTool(MediaError):
    """A program is not installed, so no clip can be blamed for the failure."""


def execute(command: list) -> bytes:
    command = [str(part) for part in command]
    try:
        done = subprocess.run(
            command, stdin=subprocess.DEVNULL, capture_output=True, check=False
        )
    except FileNotFoundError:
        raise MissingTool(f"nincs telepítve: {command[0]}") from None
    if done.returncode:
        detail = done.stderr.decode(errors="replace").strip()[-800:]
        raise MediaError(f"{command[0]} hiba ({done.returncode}): {detail}")
    return done.stdout


def ffmpeg(*arguments) -> bytes:
    return execute(["ffmpeg", "-v", "error", "-y", *arguments])


def probe(path: Path) -> dict:
    return json.loads(
        execute(
            ["ffprobe", "-v", "error", "-of", "json", "-show_streams"]
            + ["-show_format", path]
        )
    )


def height(path: Path) -> int:
    return max((s.get("height", 0) for s in probe(path)["streams"]), default=0)


def is_url(source: str) -> bool:
    return source.startswith(("http://", "https://"))


def ytdlp() -> list[str]:
    if shutil.which("yt-dlp"):
        return ["yt-dlp"]
    if shutil.which("uvx"):
        return ["uvx", "yt-dlp"]
    raise MissingTool("nincs telepítve: yt-dlp")


def fetch_audio(source: str, target: Path):
    """The song as WAV, from a URL or a local file."""
    if is_url(source):
        name = target.with_suffix(".%(ext)s")
        execute([*ytdlp(), "-x", "--audio-format", "wav", "-o", name, "--", source])
    else:
        ffmpeg("-i", source, "-vn", "-ar", RATE, "-ac", 2, target)


def fetch_clip(source: str, start: float, end: float, target: Path):
    """Only the needed part of a film; clip time 0 is film time ``start``."""
    partial = target.with_name(f"{target.stem}.part.mp4")
    if is_url(source):
        execute(
            [*ytdlp(), "--force-overwrites", "--no-playlist"]
            + ["--download-sections", f"*{start:.3f}-{end:.3f}"]
            + ["--force-keyframes-at-cuts", "-f", "bv*[height<=1080]+ba/b"]
            + ["--merge-output-format", "mp4", "-o", partial, "--", source]
        )
    else:
        ffmpeg(
            *("-ss", f"{start:.3f}", "-i", source, "-t", f"{end - start:.3f}"),
            *("-map", "0:v:0", "-map", "0:a:0", "-c:v", "libx264", "-crf", 16),
            *("-preset", "veryfast", "-c:a", "aac", "-b:a", "256k", partial),
        )
    partial.replace(target)


def decode(path, start=0.0, duration=None, filters="anull", rate=RATE, channels=2):
    """Samples of a file as interleaved 16-bit integers."""
    limit = [] if duration is None else ["-t", f"{duration:.6f}"]
    raw = ffmpeg(
        *("-ss", f"{start:.6f}", *limit, "-i", path, "-vn", "-af", filters),
        *("-ar", rate, "-ac", channels, "-f", "s16le", "-"),
    )
    samples = array.array("h")
    samples.frombytes(raw[: len(raw) // 2 * 2])
    return samples


def rms(samples) -> float:
    return math.sqrt(math.sumprod(samples, samples) / len(samples)) if samples else 0.0


def word_levels(path, words: list[dict]) -> list[float]:
    """Loudness of each word, relative to the loudest one."""
    rate = 16000
    samples = decode(path, rate=rate, channels=1)
    levels = [
        rms(samples[int(w["start"] * rate) : int(w["end"] * rate)]) for w in words
    ]
    top = max(levels, default=0) or 1
    return [round(level / top, 3) for level in levels]


def tempo_filter(engine: str, tempo: float) -> str:
    return f"{engine}=tempo={tempo:.6f}" if tempo != 1 else "anull"


def voice_piece(audio: Path, piece: dict, before: float, after: float, engine: str):
    """One stretched piece of speech and its start in the song, in seconds."""
    start = max(0.0, piece["src_start"] - before)
    lead = piece["src_start"] - start
    length = piece["src_end"] + after - start
    samples = decode(
        audio,
        start,
        length,
        f"highpass=f=90,{tempo_filter(engine, piece['tempo'])}",
    )
    del samples[round(length / piece["tempo"] * RATE) * 2 :]
    ramp = min(len(samples) // 4, round(min(before, after) * RATE))
    for i in range(ramp):
        for channel in (0, 1):
            samples[2 * i + channel] = int(samples[2 * i + channel] * i / ramp)
            end = len(samples) - 2 - 2 * i + channel
            samples[end] = int(samples[end] * i / ramp)
    return samples, piece["out_start"] - lead / piece["tempo"]


def voice_track(plan, clip_audio, section, target: Path, engine: str):
    """All speech on one sample-exact track, every clip at the same loudness."""
    total = round((section[1] - section[0]) * RATE) * 2
    track = array.array("i", bytes(4 * total))
    for entry in plan:
        pieces = entry.get("pieces") or []
        placed = []
        for i, piece in enumerate(pieces):
            before = HANDLES[0] if i == 0 else INNER_HANDLE
            after = HANDLES[1] if i == len(pieces) - 1 else INNER_HANDLE
            placed.append(
                voice_piece(clip_audio(entry["clip"]), piece, before, after, engine)
            )
        joined = array.array("h")
        for samples, _ in placed:
            joined.extend(samples)
        if not joined:
            continue
        gain = 32768 * 10 ** (VOICE_LEVEL / 20) / (rms(joined) or 1)
        peak = max(max(joined), -min(joined)) or 1
        gain = min(gain, 32767 * VOICE_PEAK / peak)
        for samples, start in placed:
            position = round((start - section[0]) * RATE) * 2
            for i, sample in enumerate(samples, position):
                if 0 <= i < total:
                    track[i] += int(sample * gain)
    clipped = array.array("h", (max(-32768, min(32767, s)) for s in track))
    with wave.open(str(target), "wb") as out:
        out.setnchannels(2)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes(clipped.tobytes())


def time_map(pieces: list[dict], origin: float, src_origin: float) -> str:
    """FFmpeg ``setpts`` expression that keeps the picture with the speech.

    It turns clip time into song time (relative to ``origin``), one straight
    line per piece and per gap between pieces, and normal speed outside them.
    """
    knots = []
    for piece in pieces:
        length = (piece["src_end"] - piece["src_start"]) / piece["tempo"]
        knots.append((piece["src_start"], piece["out_start"]))
        knots.append((piece["src_end"], piece["out_start"] + length))
    knots = [(src - src_origin, out - origin) for src, out in knots]
    expression = f"T-({knots[-1][0]:.6f})+({knots[-1][1]:.6f})"
    for (src_a, out_a), (src_b, out_b) in reversed(list(zip(knots, knots[1:]))):
        if src_b - src_a < 1e-6:
            continue
        slope = (out_b - out_a) / (src_b - src_a)
        line = f"({out_a:.6f})+(T-({src_a:.6f}))*{slope:.6f}"
        expression = f"if(lt(T,{src_b:.6f}),{line},{expression})"
    first = f"T-({knots[0][0]:.6f})+({knots[0][1]:.6f})"
    return f"if(lt(T,{knots[0][0]:.6f}),{first},{expression})"


def video_cut(entry, clip, origin, frames, size, fit, folder: Path) -> Path:
    """Render one silent cut of exactly ``frames`` frames, reusing old ones."""
    width, tall = size
    encoder = ["-frames:v", frames, "-an", "-c:v", "libx264", "-crf", 12]
    encoder += ["-preset", "veryfast", "-pix_fmt", "yuv420p"]
    if clip is None:
        black = f"color=black:s={width}x{tall}:r={FPS}"
        command = ["-f", "lavfi", "-i", black, *encoder]
        stamp = None
    else:
        first = entry["pieces"][0]
        lead = first["out_start"] - origin
        src_origin = max(0.0, first["src_start"] - max(0.0, lead))
        ratio = "increase" if fit == "crop" else "decrease"
        shape = (
            f"crop={width}:{tall}"
            if fit == "crop"
            else f"pad={width}:{tall}:(ow-iw)/2:(oh-ih)/2"
        )
        filters = (
            f"setpts='({time_map(entry['pieces'], origin, src_origin)})/TB',"
            f"fps={FPS}:start_time=0,"
            f"tpad=stop=-1:stop_mode=clone,"
            f"scale={width}:{tall}:force_original_aspect_ratio={ratio},{shape},setsar=1"
        )
        command = ["-ss", f"{src_origin:.6f}", "-i", clip, "-vf", filters, *encoder]
        stamp = clip.stat().st_mtime_ns
    digest = hashlib.sha1(repr((command, stamp)).encode()).hexdigest()[:16]
    target = folder / f"{digest}.mp4"
    if not target.exists():
        partial = folder / f"{digest}.part.mp4"
        ffmpeg(*command, partial)
        partial.replace(target)
    return target


def loudness(path: Path) -> float:
    command = ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path)]
    command += ["-af", "loudnorm=print_format=json", "-f", "null", "-"]
    done = subprocess.run(
        command, stdin=subprocess.DEVNULL, capture_output=True, check=False
    )
    text = done.stderr.decode(errors="replace")
    if done.returncode:
        raise MediaError(f"ffmpeg hiba: {text[-800:]}")
    return float(json.loads(text[text.rindex("{") : text.rindex("}") + 1])["input_i"])


def mix(voice: Path, music: Path, section, target: Path, config):
    """Duck the music a little under the speech, then set the loudness."""
    length = section[1] - section[0]
    raw = target.with_name("mix_raw.wav")
    fade = min(0.5, length / 4)
    graph = (
        "[0:a]acompressor=threshold=0.1:ratio=3:attack=5:release=80,asplit[v][key];"
        f"[1:a]aresample={RATE},volume={config['music_db']}dB,"
        f"afade=t=in:d=0.05,afade=t=out:st={length - fade:.3f}:d={fade:.3f}[m];"
        "[m][key]sidechaincompress=threshold=0.05:ratio=2.5:attack=10:release=200[d];"
        "[v][d]amix=inputs=2:duration=first:normalize=0"
    )
    ffmpeg(
        *("-i", voice, "-ss", f"{section[0]:.6f}", "-t", f"{length:.6f}"),
        *("-i", music, "-filter_complex", graph, "-c:a", "pcm_f32le"),
        *("-ar", RATE, "-ac", 2, raw),
    )
    measured = loudness(raw)
    gain = config["loudness"] - measured if math.isfinite(measured) else 0.0
    ffmpeg(
        *("-i", raw, "-af"),
        f"volume={gain:.2f}dB,alimiter=limit=0.84:level=0:latency=1",
        *("-ar", RATE, "-c:a", "pcm_s16le", target),
    )
    raw.unlink()


def render(plan, section, clip_file, clip_audio, music, folder: Path, config) -> Path:
    """Build the video from the edit plan."""
    cuts, output = folder / "cuts", folder / "output"
    cuts.mkdir(exist_ok=True)
    output.mkdir(exist_ok=True)
    begin = section[0]
    files = []
    for entry in plan:
        first = round((entry["start"] - begin) * FPS)
        frames = round((entry["end"] - begin) * FPS) - first
        if frames <= 0:
            continue
        clip = clip_file(entry["clip"]) if entry["clip"] else None
        files.append(
            video_cut(
                entry,
                clip,
                begin + first / FPS,
                frames,
                config["size"],
                config["fit"],
                cuts,
            )
        )
    voice, mixed = output / "voice.wav", output / "mix.wav"
    voice_track(plan, clip_audio, section, voice, config["tempo_engine"])
    mix(voice, music, section, mixed, config)
    listing = output / "cuts.txt"
    listing.write_text(
        "".join(f"file '../cuts/{file.name}'\n" for file in files), encoding="utf-8"
    )
    target = output / f"{folder.name}_mashup.mp4"
    ffmpeg(
        *("-f", "concat", "-safe", 0, "-i", listing, "-i", mixed),
        *("-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-crf", 18),
        *("-preset", "medium", "-pix_fmt", "yuv420p", "-r", FPS),
        *("-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", target),
    )
    return target
