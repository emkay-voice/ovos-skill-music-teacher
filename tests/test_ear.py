"""Ear training: higher or lower, major or minor (answered by voice), and
tunes played back."""
import random
import time
from unittest.mock import MagicMock

from ovos_skill_music_teacher import ear as E
from ovos_skill_music_teacher import instruments as I
from ovos_skill_music_teacher.listen import Heard
from test_skill import done, said, skill  # noqa: F401  (the fixture)


def test_questions():
    rng = random.Random(3)
    for _ in range(50):
        a, b, answer = E.updown(rng)
        assert answer == ("same" if a == b else "higher" if b > a else "lower")
        assert abs(a - b) <= 7
        notes, kind = E.majmin(rng)
        assert notes[1] - notes[0] == (3 if kind == "minor" else 4)


def test_voice_quiz(skill, monkeypatch):
    monkeypatch.setattr(E, "QUESTIONS", 4)
    skill.speak = MagicMock()
    answers = iter(["higher", "it went down", "the same", "lower"])
    skill.listen_for_answer = MagicMock(side_effect=lambda *a, **k: next(answers))
    monkeypatch.setattr(E, "question_events", lambda kind, notes, beat=0.7: ([], 0.0))
    picks = iter([(60, 62, "higher"), (60, 58, "lower"), (60, 60, "same"), (60, 64, "higher")])
    monkeypatch.setattr(E, "updown", lambda rng, close=False: next(picks))
    skill.save_progress({"instrument": "piano"})
    skill.handle_ear(MagicMock(data={"utterance": "train my ear"}))
    done(skill)
    s = said(skill)
    assert s[0] == "ear_intro_updown"
    assert s.count("right") == 3 and s.count("ear_wrong") == 1
    assert ("ear_score", {"right": 3, "count": 4}) in [(c[0][0], c[0][1]) for c in skill.speak_dialog.call_args_list
                                                        if len(c[0]) > 1]
    assert skill.progress()["done_ear"] == 1


def test_major_or_minor_in_danish(skill, monkeypatch):
    from ovos_skill_music_teacher.words import Words
    from conftest import ROOT
    w = Words(ROOT / "locale", "da-DK")
    assert w.has("det var mol", "s_minor") and w.has("dur", "s_major") and w.has("den er højere", "higher")


def test_play_it_back(skill):
    ex = E.playbacks(I.PIANO, skill.words(), 3, random.Random(2))[0]
    assert len(ex.asked()) == 3
    svg = ex.view()
    import base64
    assert "?" in base64.b64decode(svg.split(",")[1]).decode()
    keys = []
    for i, n in enumerate(ex.asked()):
        keys += [(i * 0.5, "on", n), (i * 0.5 + 0.4, "off", n)]
    assert ex.check(Heard(keys=keys)).ok
