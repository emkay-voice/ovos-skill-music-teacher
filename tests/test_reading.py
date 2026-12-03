"""Reading music: the sheet music drawn, the topics, the quizzes, and how a
clapped rhythm is checked."""
import base64
import random

import numpy as np
import pytest

from ovos_skill_music_teacher import instruments as I
from ovos_skill_music_teacher import notation as N
from ovos_skill_music_teacher import reading as R
from ovos_skill_music_teacher import screen as S
from ovos_skill_music_teacher.listen import Heard
from ovos_skill_music_teacher.words import Words
from ovos_skill_jamband import tunes as T
from conftest import ROOT

W = Words(ROOT / "locale", "en-US")


def svg(parts):
    return base64.b64decode(S.page(parts).split(",")[1]).decode()


# ------------------------------------------------------------ the notation
@pytest.mark.parametrize("pitch,f,want", [(66, 1, (3, 1)), (66, 0, (3, 1)), (70, 0, (6, -1)), (71, -1, (6, 0)),
                                          (68, 0, (4, 1)), (61, -4, (1, -1))])
def test_spelling_in_a_key(pitch, f, want):
    assert N.spell(pitch, f) == want


def test_the_raised_seventh_of_a_minor_key():
    assert N.spell(68, 0, 9, True) == (4, 1)          # G sharp in A minor
    assert N.spell(73, -1, 2, True) == (0, 1)         # C sharp in D minor


def test_staff_positions():
    assert N.staff_position(64, "treble") == 0        # E4: the bottom line
    assert N.staff_position(77, "treble") == 8        # F5: the top line
    assert N.staff_position(43, "bass") == 0          # G2
    assert N.staff_position(60, "treble") == -2       # middle C, on a ledger line


def test_key_signatures():
    assert N.fifths(7) == 1 and N.fifths(5) == -1 and N.fifths(9, True) == 0 and N.fifths(2, True) == -1


@pytest.mark.parametrize("tune", sorted(T.TUNES) if hasattr(T, "TUNES") else ["ode_to_joy", "greensleeves",
                                                                                    "happy_birthday", "silent_night"])
def test_every_song_can_be_written(tune):
    m = T.melody(tune)
    k = T.key(tune)
    for start in range(0, min(m.bars, 16), 4):
        bars = [m.in_bar(b) for b in range(start, min(m.bars, start + 4))]
        st = N.Staff(bars, m.meter, k.tonic, k.minor, sp=24)
        out = svg(st.draw(50, 400, 980, now=1.0))
        assert "<path" in out
        for b, bar in enumerate(st.events):         # every bar adds up
            assert abs(sum(e[1] for e in bar) - m.meter) < 1e-6, (tune, start + b, bar)


def test_a_dotted_eighth_and_a_sixteenth_are_beamed_with_a_stub():
    st = N.Staff([[(0, 64, 0.75), (0.75, 62, 0.25), (1, 60, 3)]], 4)
    out = svg(st.draw(0, 400, 900))
    assert out.count("<rect") >= 3                   # the beam, the stub (and the page)
    assert [round(e[1], 2) for e in st.events[0]] == [0.75, 0.25, 3.0]


def test_a_note_played_short_is_written_to_the_next():
    st = N.Staff([[(0, 64, 0.95), (1, 64, 2.85)]], 4)
    st.draw(0, 400, 900)
    assert [e[1] for e in st.events[0]] == [1.0, 3.0]


def test_rests_fill_the_bar():
    st = N.Staff([[(1, 64, 1), (3, 64, 0.5)]], 4)
    st.draw(0, 400, 900)
    assert [(e[0], e[1], e[2]) for e in st.events[0]] == [(0.0, 1.0, None), (1, 1.0, 64), (2.0, 1.0, None),
                                                          (3, 0.5, 64), (3.5, 0.5, None)]


# ------------------------------------------------------------ the topics
def test_every_topic_has_its_words():
    for topic, pages in R.TOPICS.items():
        assert W.names["topics"][topic]
        for page in pages:
            assert (ROOT / "locale" / "en-US" / f"{page.say}.dialog").exists(), page.say


def test_the_course_reads_every_topic():
    import json
    steps = json.loads((ROOT / "lessons" / "reading.json").read_text())["steps"]
    assert {s["topic"] for s in steps if s["do"] == "read"} == set(R.TOPICS)
    assert all(s.get("notation") for s in steps if s["do"] == "song")


@pytest.mark.parametrize("topic", sorted(R.QUIZ))
def test_quizzes(topic):
    ex = R.quiz(topic, I.GUITAR, W, random.Random(1))
    assert ex
    for e in ex:
        assert e.view().startswith("data:image/svg+xml")
        if e.kind == "read_note":
            assert e.asked()[0] == e.pitch - 12            # a guitar sounds an octave below the written note


def test_reading_a_note_right_and_wrong():
    ex = R.ReadNoteExercise(I.PIANO, W, 66, "treble")
    assert ex.name() == "F♯" and not ex.example_first
    assert ex.check(Heard(keys=[(0.0, "on", 54), (0.4, "off", 54)])).ok          # any octave
    r = ex.check(Heard(keys=[(0.0, "on", 65), (0.4, "off", 65)]))
    assert not r.ok and r.say == "read_wrong" and r.data["played"] == "F"


# ------------------------------------------------------------ rhythm
def _claps(times, sr=16000, total=8.0):
    rng = np.random.default_rng(0)
    x = np.zeros(int(total * sr))
    c = np.exp(-np.arange(600) / 80) * rng.standard_normal(600)
    for t in times:
        i = int(t * sr)
        x[i:i + 600] += c[:len(x[i:i + 600])]
    return x


@pytest.mark.parametrize("change,want", [(None, ["ok"] * 4), ((2, 0.25), ["ok", "ok", "late", "ok"]),
                                         ((2, None), ["ok", "ok", "missing", "ok"]),
                                         ((1, -0.22), ["ok", "early", "ok", "ok"])])
def test_a_clapped_rhythm(change, want):
    ex = R.RhythmExercise(I.PIANO, W, [(1, 1), (0.5, 1), (0.5, 1), (2, 1)])
    beat = 60 / ex.tempo
    lag, ci = 0.37, ex.count_in_seconds(ex.tempo)
    hits = [lag + ci + o * beat for o in ex.onsets]
    if change:
        i, d = change
        if d is None:
            hits.pop(i)
        else:
            hits[i] += d
    clicks = [lag + i * beat for i in range(4)]                   # the count-in, heard through the microphone
    r = ex.check(Heard(audio=(_claps(clicks + hits), 16000)))
    assert [("ok" if m else "x") for m in ex.marks] == [("ok" if w == "ok" else "x") for w in want]
    assert r.ok == (want == ["ok"] * 4)
    if not r.ok:
        assert r.say == {"late": "rhythm_late", "early": "rhythm_early", "missing": "rhythm_missing"}[
            next(w for w in want if w != "ok")]


def test_a_rhythm_on_a_midi_keyboard():
    ex = R.RhythmExercise(I.PIANO, W, [(1, 1), (1, 0), (2, 1)])
    beat = 60 / ex.tempo
    t0 = 1000.0 + ex.count_in_seconds(ex.tempo)
    keys = [(t0, "on", 60), (t0 + 0.2, "off", 60), (t0 + 2 * beat, "on", 62), (t0 + 2 * beat + 0.3, "off", 62)]
    assert ex.check(Heard(keys=keys)).ok


def test_steady_beats_without_the_clicks_heard_are_not_taken_for_the_count_in():
    ex = R.RhythmExercise(I.PIANO, W, [(1, 1), (1, 1), (1, 1), (1, 1), (4, 1)])
    beat = 60 / ex.tempo
    start = 0.4 + ex.count_in_seconds(ex.tempo)
    hits = [start + o * beat for o in ex.onsets]
    assert ex.check(Heard(audio=(_claps(hits, total=10), 16000))).ok


from test_skill import skill  # noqa: E402,F401  (the fixture)


def test_the_reading_course_in_the_skill(skill):
    from unittest.mock import MagicMock
    from test_skill import said, done
    skill.speak = MagicMock()
    p = skill.progress()
    p["instrument"] = "piano"
    skill.save_progress(p)
    skill.tempo = 900                       # the pages' examples, quickly
    skill.handle_read(MagicMock(data={"utterance": "teach me to read music"}))
    done(skill, 20)
    assert said(skill)[:3] == ["read_staff_1", "read_staff_2", "read_staff_3"]
    assert "step_done" in said(skill)
    assert skill.progress()["done_reading"] == 1


def test_a_quiz_after_the_pages(skill):
    from unittest.mock import MagicMock
    from test_skill import said, done
    skill.speak = MagicMock()
    skill.tempo = 900
    skill.save_progress({"instrument": "piano", "done_reading": 1})       # the treble clef
    skill.goes.extend([Heard()] * 3)                                       # nothing played: it waits
    skill.handle_read(MagicMock(data={"utterance": "next reading lesson"}))
    import time
    t0 = time.time()
    while "read_note" not in said(skill) and time.time() - t0 < 30:
        time.sleep(0.1)
    done(skill, 20)
    s = said(skill)
    assert s[:4] == ["read_treble_1", "read_treble_2", "read_treble_3", "read_treble_4"]
    assert "read_quiz_notes" in s and "read_note" in s
    assert skill.current and skill.current.kind == "read_note"
    page = data_lines = [c for c in skill.speak_dialog.call_args_list if c[0][0] == "read_treble_2"][0][0][1]
    assert page["notes"] == "E, G, B, D and F"


def test_a_song_read_from_the_notes_and_played_along(skill):
    import time
    from unittest.mock import MagicMock
    from test_skill import said
    shown = []
    skill._show = lambda img: shown.append(img)
    skill.speak = MagicMock()
    skill.save_progress({"instrument": "guitar"})
    skill.start_song("guitar", "happy_birthday", notation=True)
    t0 = time.time()
    while not skill.current and time.time() - t0 < 10:
        time.sleep(0.05)
    assert skill.current.notation == (3, 0, False)
    assert "gClef" not in shown[-1]                 # (a data URL - drawn: check it decodes)
    svg = base64.b64decode(shown[-1].split(",")[1]).decode()
    assert svg.count("<path") >= 8                   # clef, time, notes
    song = skill.song
    skill.stop_activity()
    skill.song = song
    skill.play_along()
    t0 = time.time()
    while (not skill.band or not skill.band.jam) and time.time() - t0 < 5:
        time.sleep(0.05)
    assert skill.band.notation
    time.sleep(1.5)
    svg = base64.b64decode(shown[-1].split(",")[1]).decode()
    assert 'opacity="0.18"' in svg                   # the cursor
    skill.stop_activity()
