"""Corpus and matching engine tests; no media files needed."""

import copy

import pytest

import cinemash
import matching
from corpus import Corpus, Cue, parse_time, tokens

CONFIG = matching.DEFAULTS


def song(*words):
    return [
        {"id": i, "text": t, "start": a, "end": b, "emphasis": 0.5}
        for i, (t, a, b) in enumerate(words, 1)
    ]


@pytest.fixture
def corpus(tmp_path):
    corpus = Corpus(tmp_path / "movies.sqlite")
    yield corpus
    corpus.close()


def add(corpus, tmp_path, film, *lines):
    text = "\n\n".join(
        f"{i}\n00:00:{10 * i:02},000 --> 00:00:{10 * i + 2:02},000\n{line}"
        for i, line in enumerate(lines, 1)
    )
    path = tmp_path / f"{film}.srt"
    path.write_text(text, encoding="utf-8")
    return corpus.import_file(path)


def test_tokens_keep_accents_and_drop_punctuation():
    assert tokens("<i>Már</i> INDUL, a repülő! {\\an8}") == [
        "már",
        "indul",
        "a",
        "repülő",
    ]


@pytest.mark.parametrize(
    "text,seconds",
    [("00:12:34,500", 754.5), ("1:02:03.25", 3723.25), ("12:34", 754.0)],
)
def test_parse_time(text, seconds):
    assert parse_time(text) == seconds


def test_search_is_exact_on_accents_order_and_word_form(corpus, tmp_path):
    add(corpus, tmp_path, "A", "Már indul a gép", "Indul már", "Mar indul", "Indulna")
    assert [c.text for c in corpus.search(["már", "indul"])] == ["Már indul a gép"]
    assert len(corpus.search(["indul"])) == 3


def test_reimport_replaces_the_old_lines(corpus, tmp_path):
    add(corpus, tmp_path, "A", "régi szöveg")
    add(corpus, tmp_path, "A", "új szöveg")
    assert corpus.search(["régi"]) == []
    assert len(corpus.search(["szöveg"])) == 1


def test_cp1250_subtitles_and_csv(corpus, tmp_path):
    old = tmp_path / "Régi.srt"
    old.write_bytes("1\r\n00:00:01,0 --> 00:00:02,0\r\nrepülő\r\n".encode("cp1250"))
    corpus.import_file(old)
    hits = tmp_path / "mmkk.csv"
    hits.write_text("film,start,end,text\nB,01:02,01:04,A repülő\n", encoding="utf-8")
    corpus.import_file(hits)
    assert [c.film for c in corpus.search(["repülő"])] == ["Régi", "B"]


def test_slow_word_is_followed_by_a_pause():
    [piece] = matching.fit([(1.0, 1.5)], [(10.0, 12.0)], 12.0, CONFIG)
    assert piece.tempo == CONFIG["tempo_min"]
    assert piece.out_end == pytest.approx(10.625)


def test_fast_word_uses_the_silence_before_the_next_one():
    [piece] = matching.fit([(0.0, 1.0)], [(5.0, 5.4)], 5.8, CONFIG)
    assert piece.tempo == pytest.approx(1.25)
    assert matching.fit([(0.0, 1.0)], [(5.0, 5.4)], 5.5, CONFIG) is None


def test_phrase_keeps_one_speed_only_when_words_stay_on_the_beat():
    source = [(0.0, 0.5), (0.5, 1.0)]
    even = matching.fit(source, [(5.0, 5.5), (5.52, 6.0)], 7.0, CONFIG)
    assert len(even) == 1
    uneven = matching.fit(source, [(5.0, 5.5), (6.0, 6.5)], 7.0, CONFIG)
    assert [piece.out_start for piece in uneven] == [5.0, 6.0]


FILMS = {name: {"source": "x"} for name in "ABCD"}


def plan(corpus, words, transcripts=None, pins=None, skip=(), films=FILMS):
    end = words[-1]["end"] + 0.5
    options = matching.collect(
        words, end, corpus, films, transcripts or {}, CONFIG, skip
    )
    return matching.choose(words, options, CONFIG, pins)


WORDS = song(("már", 0, 0.4), ("indul", 0.4, 0.9), ("a", 0.9, 1.1), ("gép", 1.1, 1.6))


def test_longest_match_wins_over_single_words(corpus, tmp_path):
    add(corpus, tmp_path, "A", "Már indul a gép")
    add(corpus, tmp_path, "B", "már", "indul", "a", "gép")
    assert [(c.first, c.last) for c in plan(corpus, WORDS)] == [(0, 3)]


def test_missing_word_leaves_a_hole_and_keeps_the_rest(corpus, tmp_path):
    add(corpus, tmp_path, "A", "már indul", "gép")
    assert [c and (c.first, c.last) for c in plan(corpus, WORDS)] == [
        (0, 1),
        None,
        (3, 3),
    ]


def test_films_without_a_source_are_ignored(corpus, tmp_path):
    add(corpus, tmp_path, "Z", "Már indul a gép")
    assert plan(corpus, WORDS) == [None] * 4


def test_repeated_word_takes_a_different_film(corpus, tmp_path):
    for film in "ABC":
        add(corpus, tmp_path, film, "gép")
    words = song(*[("gép", i, i + 0.4) for i in range(3)])
    assert {c.cue.film for c in plan(corpus, words)} == set("ABC")


def heard(*words):
    return {
        "words": [
            {"word": w, "start": a, "end": b, "score": 0.9, "level": 0.5}
            for w, a, b in words
        ],
        "height": 1080,
    }


def test_clip_where_the_word_is_not_spoken_is_rejected(corpus, tmp_path):
    add(corpus, tmp_path, "A", "gép")
    words = song(("gép", 0, 0.4))
    [candidate] = plan(corpus, words)
    assert not candidate.verified
    transcripts = {candidate.clip: heard(("masina", 4.0, 4.4))}
    assert plan(corpus, words, transcripts) == [None]
    transcripts = {candidate.clip: heard(("Gép!", 4.3, 4.7))}
    [checked] = plan(corpus, words, transcripts)
    assert checked.verified and checked.pieces[0].src_start == 4.3


def test_pinned_and_banned_clips(corpus, tmp_path):
    for film in "AB":
        add(corpus, tmp_path, film, "gép")
    words = song(("gép", 0, 0.4))
    keys = {f: matching.clip_key(Cue(f, 10.0, 12.0, "gép")) for f in "AB"}
    for film, key in keys.items():
        assert plan(corpus, words, pins={0: key})[0].cue.film == film
        assert plan(corpus, words, skip={key})[0].cue.film != film


def test_film_offset_moves_the_clip(corpus, tmp_path):
    add(corpus, tmp_path, "A", "gép")
    films = {"A": {"source": "x", "offset": 2.5}}
    [candidate] = plan(corpus, song(("gép", 0, 0.4)), films=films)
    assert candidate.cue.start == 12.5


def test_timeline_fills_words_the_aligner_skipped():
    words = [
        {"word": "Egy,", "start": 1.0, "end": 1.4, "score": 0.9},
        {"word": "2"},
        {"word": "három", "start": 2.0, "end": 2.5, "score": 0.9},
    ]
    timeline = cinemash.build_timeline(
        copy.deepcopy(words), ["egy", "2", "három"], [0, 5]
    )
    assert [w["text"] for w in timeline] == ["egy", "2", "három"]
    assert (timeline[1]["start"], timeline[1]["end"]) == (1.4, 2.0)
    with pytest.raises(cinemash.Stop):
        cinemash.build_timeline(words, ["egy", "más"], [0, 5])
