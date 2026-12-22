"""Subtitle import and phrase search (SQLite FTS5)."""

import csv
import re
import sqlite3
import unicodedata
from dataclasses import dataclass
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS subtitles (
    id INTEGER PRIMARY KEY,
    film_title TEXT NOT NULL,
    origin TEXT NOT NULL,
    start_ms INTEGER NOT NULL,
    end_ms INTEGER NOT NULL,
    original_text TEXT NOT NULL,
    normalized_text TEXT NOT NULL
);
CREATE VIRTUAL TABLE IF NOT EXISTS subtitle_search
USING fts5(normalized_text, tokenize='unicode61 remove_diacritics 0');
"""

TIME = r"(?:(\d+):)?(\d{1,2}):(\d{1,2})(?:[,.](\d{1,3}))?"


@dataclass(frozen=True)
class Cue:
    """One subtitle line; times are seconds in the film."""

    film: str
    start: float
    end: float
    text: str


def tokens(text: str) -> list[str]:
    """Lowercase words without punctuation; Hungarian accents are kept."""
    text = re.sub(r"<[^>]*>|\{[^}]*\}", " ", text)
    text = unicodedata.normalize("NFC", text).lower()
    return re.findall(r"[^\W_]+", text)


def parse_time(value: str) -> float:
    match = re.fullmatch(TIME, value.strip())
    if not match:
        raise ValueError(f"hibás időpont: {value!r} (várt alak: 00:12:34,500)")
    hours, minutes, seconds, fraction = match.groups()
    return (
        int(hours or 0) * 3600
        + int(minutes) * 60
        + int(seconds)
        + int((fraction or "0").ljust(3, "0")) / 1000
    )


def read_text(path: Path) -> str:
    """Read UTF-8, or cp1250, which older Hungarian subtitle files use."""
    raw = path.read_bytes()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1250", errors="replace")


def read_srt(path: Path) -> list[Cue]:
    cues = []
    blocks = re.split(r"\n\s*\n", read_text(path).replace("\r\n", "\n"))
    for block in blocks:
        lines = block.strip().split("\n")
        for number, line in enumerate(lines):
            if "-->" not in line:
                continue
            start, end = line.split("-->")
            text = " ".join(lines[number + 1 :]).strip()
            if text:
                cues.append(
                    Cue(
                        path.stem,
                        parse_time(start),
                        parse_time(end.split()[0]),
                        text,
                    )
                )
            break
    return cues


def read_csv(path: Path) -> list[Cue]:
    """Hits collected by hand (e.g. from MMKK): film,start,end,text."""
    rows = csv.DictReader(read_text(path).splitlines())
    if not {"film", "start", "end", "text"} <= set(rows.fieldnames or []):
        raise ValueError(f"{path}: a fejléc legyen film,start,end,text")
    return [
        Cue(
            row["film"].strip(),
            parse_time(row["start"]),
            parse_time(row["end"]),
            row["text"],
        )
        for row in rows
    ]


class Corpus:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.executescript(SCHEMA)

    def close(self):
        self.db.close()

    def import_file(self, path: Path) -> int:
        """Import one .srt or .csv file, replacing what it added before."""
        cues = read_csv(path) if path.suffix.lower() == ".csv" else read_srt(path)
        origin = path.name
        with self.db:
            self.db.execute(
                "DELETE FROM subtitle_search WHERE rowid IN "
                "(SELECT id FROM subtitles WHERE origin = ?)",
                (origin,),
            )
            self.db.execute("DELETE FROM subtitles WHERE origin = ?", (origin,))
            for cue in cues:
                normalized = " ".join(tokens(cue.text))
                row = self.db.execute(
                    "INSERT INTO subtitles (film_title, origin, start_ms, end_ms,"
                    " original_text, normalized_text) VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        cue.film,
                        origin,
                        round(cue.start * 1000),
                        round(cue.end * 1000),
                        cue.text,
                        normalized,
                    ),
                )
                self.db.execute(
                    "INSERT INTO subtitle_search (rowid, normalized_text)"
                    " VALUES (?, ?)",
                    (row.lastrowid, normalized),
                )
        return len(cues)

    def search(self, phrase: list[str]) -> list[Cue]:
        """Every cue that contains exactly these consecutive words."""
        rows = self.db.execute(
            "SELECT s.film_title, s.start_ms, s.end_ms, s.original_text"
            " FROM subtitle_search f JOIN subtitles s ON s.id = f.rowid"
            " WHERE subtitle_search MATCH ? ORDER BY s.id",
            ('"' + " ".join(phrase) + '"',),
        )
        return [Cue(film, a / 1000, b / 1000, text) for film, a, b, text in rows]
