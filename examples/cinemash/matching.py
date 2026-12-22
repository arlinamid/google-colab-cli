"""Matching engine: scores the film clips and picks the best sequence.

All times are seconds. A song word is ``{"text", "start", "end", "emphasis"}``.
"""

import hashlib
import math
from dataclasses import asdict, dataclass, field

from corpus import Cue, tokens

DEFAULTS = {
    "weights": {
        "text": 0.35,
        "timing": 0.25,
        "clarity": 0.15,
        "emphasis": 0.10,
        "quality": 0.10,
        "variety": 0.05,
    },
    "tempo_min": 0.8,
    "tempo_max": 1.25,
    "tempo_limit": 1.5,
    "onset_tolerance": 0.06,
    "min_clarity": 0.3,
    "cut_penalty": 0.15,
    "repeat_penalty": 0.15,
    "max_phrase": 8,
    "candidates_per_phrase": 12,
    "clip_padding": 4.0,
    "beam": 150,
}
HOLE_PENALTY = 3.0
NEUTRAL = 0.5


@dataclass(frozen=True)
class Piece:
    """A stretch of clip played at one speed from ``out_start`` in the song."""

    src_start: float
    src_end: float
    out_start: float
    tempo: float

    @property
    def out_end(self):
        return self.out_start + (self.src_end - self.src_start) / self.tempo


@dataclass
class Candidate:
    first: int
    last: int
    cue: Cue
    clip: str
    verified: bool
    pieces: list[Piece]
    score: float
    parts: dict = field(default_factory=dict)

    @property
    def length(self):
        return self.last - self.first + 1


def clip_key(cue: Cue) -> str:
    raw = f"{cue.film}|{cue.start:.3f}|{cue.end:.3f}"
    return hashlib.sha1(raw.encode()).hexdigest()[:12]


def clip_window(cue: Cue, config) -> tuple[float, float]:
    padding = config["clip_padding"]
    return max(0.0, cue.start - padding), cue.end + padding


def find_phrase(phrase: list[str], heard: list[str]) -> list[int]:
    size = len(phrase)
    return [i for i in range(len(heard) - size + 1) if heard[i : i + size] == phrase]


def estimate_words(cue: Cue, config) -> list[dict]:
    """Guess word times in the clip from the cue, by the length of the words."""
    words = tokens(cue.text)
    offset = cue.start - clip_window(cue, config)[0]
    per_letter = (cue.end - cue.start) / max(1, sum(len(w) + 1 for w in words))
    result, position = [], offset
    for word in words:
        room = (len(word) + 1) * per_letter
        spoken = min(room, 0.09 * len(word) + 0.05)
        result.append({"word": word, "start": position, "end": position + spoken})
        position += room
    return result


def split_heard(words: list[dict]) -> list[dict]:
    """One entry per token: recognisers return "le-föl" or "Jó." as one word."""
    result = []
    for word in words:
        parts = tokens(word["word"])
        step = (word["end"] - word["start"]) / max(1, len(parts))
        for i, part in enumerate(parts):
            start = word["start"] + i * step
            result.append({**word, "word": part, "start": start, "end": start + step})
    return result


def fit(source: list[tuple], targets: list[tuple], limit: float, config):
    """Place spoken words on the sung ones; None if they do not fit in time.

    The whole phrase keeps one speed when every word still starts within the
    onset tolerance. Otherwise each word gets its own speed and start. A word
    that would have to be slowed below ``tempo_min`` is followed by a pause.
    """

    def one_piece(src, target, end_limit):
        spoken = src[1] - src[0]
        if spoken <= 0 or end_limit <= target[0]:
            return None
        tempo = spoken / max(0.01, target[1] - target[0])
        tempo = min(max(tempo, config["tempo_min"]), config["tempo_max"])
        tempo = max(tempo, spoken / (end_limit - target[0]))
        if tempo > config["tempo_limit"] + 1e-9:
            return None
        return Piece(src[0], src[1], target[0], tempo)

    whole = one_piece(
        (source[0][0], source[-1][1]), (targets[0][0], targets[-1][1]), limit
    )
    if whole:
        errors = [
            abs(whole.out_start + (s[0] - whole.src_start) / whole.tempo - t[0])
            for s, t in zip(source, targets)
        ]
        if max(errors) <= config["onset_tolerance"]:
            return [whole]
    pieces = []
    for i, (src, target) in enumerate(zip(source, targets)):
        more = i + 1 < len(source)
        end = min(src[1], source[i + 1][0]) if more else src[1]
        piece = one_piece((src[0], end), target, targets[i + 1][0] if more else limit)
        if piece is None:
            return None
        pieces.append(piece)
    return pieces


def timing_score(source, targets) -> float:
    """1 for an equal length, 0 when the speech is half or twice as long."""
    scores = [
        max(0.0, 1 - abs(math.log2(max(0.01, s[1] - s[0]) / max(0.01, t[1] - t[0]))))
        for s, t in zip(source, targets)
    ]
    return sum(scores) / len(scores)


def make_candidate(song, first, last, cue, transcript, limit, config):
    """Score one cue for song words first..last; None if it is unusable.

    ``transcript`` is what speech recognition heard in the downloaded clip, or
    None before the clip was checked. Exact text is a condition, so the "text"
    part rewards long phrases rather than a partial match.
    """
    phrase = [word["text"] for word in song[first : last + 1]]
    estimate = estimate_words(cue, config)
    expected = [
        estimate[i]["start"]
        for i in find_phrase(phrase, [word["word"] for word in estimate])
    ]
    heard = split_heard(transcript["words"]) if transcript else estimate
    places = find_phrase(phrase, [word["word"] for word in heard])
    if not places or not expected:
        return None
    targets = [(word["start"], word["end"]) for word in song[first : last + 1]]
    weights = config["weights"]
    best = None
    for place in places:
        words = heard[place : place + len(phrase)]
        source = [(word["start"], word["end"]) for word in words]
        pieces = fit(source, targets, limit, config)
        if pieces is None:
            continue
        parts = {
            "text": min(1.0, len(phrase) / 4),
            "timing": timing_score(source, targets),
            "clarity": NEUTRAL,
            "emphasis": NEUTRAL,
            "quality": NEUTRAL,
        }
        if transcript:
            clarity = [word.get("score", NEUTRAL) for word in words]
            if min(clarity) < config["min_clarity"]:
                continue
            sung = [word.get("emphasis", NEUTRAL) for word in song[first : last + 1]]
            spoken = [word.get("level", NEUTRAL) for word in words]
            parts["clarity"] = sum(clarity) / len(clarity)
            parts["emphasis"] = 1 - sum(abs(a - b) for a, b in zip(sung, spoken)) / len(
                sung
            )
            parts["quality"] = min(1.0, transcript.get("height", 540) / 1080)
        score = sum(weights[name] * value for name, value in parts.items())
        if best is None or score > best.score:
            best = Candidate(
                first, last, cue, clip_key(cue), bool(transcript), pieces, score, parts
            )
    return best


def collect(song, section_end, corpus, films, transcripts, config, skip=()):
    """Usable candidates for every phrase, best first, varied by film."""
    result = {}
    for first in range(len(song)):
        for last in range(first, min(len(song), first + config["max_phrase"])):
            cues = corpus.search([word["text"] for word in song[first : last + 1]])
            if not cues:
                break
            limit = song[last + 1]["start"] if last + 1 < len(song) else section_end
            found = {}
            for cue in cues:
                if cue.film not in films:
                    continue
                shift = films[cue.film].get("offset", 0)
                shifted = Cue(cue.film, cue.start + shift, cue.end + shift, cue.text)
                candidate = make_candidate(
                    song,
                    first,
                    last,
                    shifted,
                    transcripts.get(clip_key(shifted)),
                    limit,
                    config,
                )
                if candidate and candidate.clip not in skip:
                    found.setdefault(cue.film, []).append(candidate)
            ranked = []
            for group in found.values():
                group.sort(key=lambda c: -c.score)
                ranked += [(rank, -c.score, c.clip, c) for rank, c in enumerate(group)]
            ranked.sort(key=lambda item: item[:3])
            kept = [item[3] for item in ranked[: config["candidates_per_phrase"]]]
            if kept:
                result[first, last] = sorted(kept, key=lambda c: -c.score)
    return result


def choose(song, options, config, pins=None):
    """Best sequence for the whole section, by beam search.

    Plain dynamic programming cannot price repeated films, because the price
    depends on the whole path; the beam keeps the best ``beam`` paths at every
    word instead. A word without a usable clip becomes a ``None`` entry.
    ``pins`` maps a word index to the clip that must start there.
    """
    pins = pins or {}
    beams = [[] for _ in range(len(song) + 1)]
    beams[0] = [(0.0, ())]
    by_first = {}
    for (first, _), candidates in options.items():
        by_first.setdefault(first, []).extend(candidates)
    for position in range(len(song)):
        beams[position].sort(key=lambda state: -state[0])
        for score, path in beams[position][: config["beam"]]:
            used = [c for c in path if c]
            beams[position + 1].append((score - HOLE_PENALTY, path + (None,)))
            for c in by_first.get(position, ()):
                if position in pins and c.clip != pins[position]:
                    continue
                if any(position < pin <= c.last for pin in pins):
                    continue
                films = [u.cue.film for u in used]
                price = config["cut_penalty"]
                price += config["repeat_penalty"] * films.count(c.cue.film)
                price += (
                    config["repeat_penalty"] * 2 * sum(u.clip == c.clip for u in used)
                )
                if path and path[-1] and path[-1].cue.film == c.cue.film:
                    price += config["repeat_penalty"]
                variety = config["weights"]["variety"] / (1 + films.count(c.cue.film))
                beams[c.last + 1].append(
                    (score + (c.score + variety) * c.length - price, path + (c,))
                )
    return list(max(beams[-1], key=lambda state: state[0])[1])


def make_plan(song, section, chosen, options):
    """The JSON edit plan: one entry per cut, with the runner-up clips."""
    entries, position = [], 0
    for candidate in chosen:
        last = candidate.last if candidate else position
        entry = {
            "words": [position, last],
            "text": " ".join(word["text"] for word in song[position : last + 1]),
            "start": song[position]["start"],
            "clip": None,
        }
        if candidate:
            entry |= {
                "clip": candidate.clip,
                "film": candidate.cue.film,
                "cue": asdict(candidate.cue),
                "verified": candidate.verified,
                "score": round(candidate.score, 3),
                "parts": {k: round(v, 3) for k, v in candidate.parts.items()},
                "pieces": [asdict(piece) for piece in candidate.pieces],
                "alternatives": [
                    {
                        "clip": c.clip,
                        "film": c.cue.film,
                        "cue": asdict(c.cue),
                        "verified": c.verified,
                        "score": round(c.score, 3),
                    }
                    for c in options[position, last]
                    if c.clip != candidate.clip
                ],
            }
        entries.append(entry)
        position = last + 1
    if entries:
        entries[0]["start"] = section[0]
    for entry, following in zip(entries, entries[1:]):
        entry["end"] = following["start"]
    if entries:
        entries[-1]["end"] = section[1]
    return entries
