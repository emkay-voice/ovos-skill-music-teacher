"""The music styles: what each is, in every language, and its rhythm."""
import json

import pytest
from ovos_skill_jamband.styles import STYLES

from ovos_skill_music_teacher import screen as S
from ovos_skill_music_teacher import styleinfo as SI
from conftest import ROOT

#: Emkay's languages (emkay-voice/design's languages.json) have every text. Other
#: languages come one file at a time from OVOS Localize, so they may be partial.
LOCALES = ["ca-ES", "da-DK", "de-DE", "en-US", "es-ES", "eu-ES", "fr-FR", "gl-ES", "it-IT", "nb-NO", "nl-NL",
           "pt-BR", "pt-PT", "sv-SE"]


def test_every_style_the_band_plays_is_told_about():
    assert set(SI.styles()) == set(STYLES)
    assert set(SI.EXAMPLES) == set(STYLES)
    assert all(len(v) >= 2 for v in SI.EXAMPLES.values())


@pytest.mark.parametrize("lang", LOCALES)
def test_what_each_style_is_in_every_language(lang):
    texts = json.loads((ROOT / "locale" / lang / "styles.json").read_text(encoding="utf-8"))
    assert set(texts) == set(STYLES)
    for style, t in texts.items():
        assert t["what"].strip() and t["feel"].strip(), (lang, style)
    words = json.loads((ROOT / "locale" / lang / "words.json").read_text(encoding="utf-8"))
    assert set(words["count"]) == {"2", "3", "4"} and set(words["counting"]) == {"2", "3", "4"}
    assert "{tempo}" in words["beats_a_minute"]


@pytest.mark.parametrize("style", sorted(STYLES))
def test_the_rhythm_of_a_bar(style):
    beats, steps, rows = SI.rhythm(style)
    assert beats == STYLES[style].meter and steps in (2, 4)
    assert rows and all(0 <= s < beats * steps for hits in rows.values() for s in hits)
    for now in (None, 0, beats - 1):
        assert S.page(S.rhythm(beats, steps, rows, {}, now=now)).startswith("data:image/svg+xml")


def test_a_waltz_goes_oom_pa_pa():
    beats, steps, rows = SI.rhythm("waltz")
    assert beats == 3
    assert set(rows["kick"]) == {0}                     # oom ...
    assert set(rows["chords"]) == {2, 4}                # ... pa-pa


def test_salsa_shows_its_clave():
    _, _, rows = SI.rhythm("salsa")
    assert "clave" in rows and "cowbell" in rows


@pytest.mark.parametrize("inst", ["piano", "guitar", "bass"])
def test_every_course_step_can_be_done(inst):
    from ovos_skill_music_teacher import instruments as I
    from ovos_skill_music_teacher.songs import Song
    from ovos_skill_music_teacher.theory import parse_chord, parse_note
    from ovos_skill_music_teacher.words import Words
    w = Words(ROOT / "locale", "en-US")
    steps = json.loads((ROOT / "lessons" / f"{inst}.json").read_text())["steps"]
    for step in steps:
        if step["do"] == "song":
            song = Song(step["tune"], I.INSTRUMENTS[inst], w, key=parse_note(step["key"]) if step.get("key") else None)
            assert song.pieces(), step
        elif step["do"] == "jam":
            assert step.get("style", "blues") in STYLES
            if step.get("key"):
                parse_note(step["key"].rstrip("m"))
        elif step["do"] == "chord":
            for c in step["chord"]:
                assert parse_chord(c)
    assert any(Song(s["tune"], I.PIANO, w).meter == 3 for s in steps if s["do"] == "song")
