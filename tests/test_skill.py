import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from ovos_bus_client.message import Message

import ovos_skill_music_teacher as sk
from ovos_skill_music_teacher import instruments as I
from ovos_skill_music_teacher.listen import Heard
from ovos_skill_music_teacher.theory import Scale, parse_chord
from sounds import piano, pluck, seq, strum


class FakeEar:
    """Plays what the test says the student played, one go at a time."""

    def __init__(self, goes):
        self.goes = goes                    # shared: a new ear goes on where the last stopped
        self.cancelled = MagicMock()
        self.cancelled.is_set.return_value = False

    def hear(self, **kw):
        return self.goes.pop(0) if self.goes else Heard()


@pytest.fixture
def skill(monkeypatch, tmp_path):
    monkeypatch.setattr(sk.OVOSSkill, "__init__", lambda self, *a, **k: None)
    monkeypatch.setattr(sk.ConversationalSkill, "__init__", lambda self, *a, **k: None)
    monkeypatch.setattr(sk.MusicTeacherSkill, "activate", lambda self, *a, **k: None, raising=False)
    s = sk.MusicTeacherSkill()
    s.skill_id = "ovos-skill-music-teacher.test"
    monkeypatch.setattr(sk.MusicTeacherSkill, "lang", "en-US", raising=False)
    bus = MagicMock()
    bus.band = {"engine": "builtin", "latency": 0.01}
    bus.wait_for_response.side_effect = lambda msg, reply, timeout=None: Message(reply, bus.band) if bus.band else None
    monkeypatch.setattr(sk.MusicTeacherSkill, "bus", bus, raising=False)
    monkeypatch.setattr(sk.MusicTeacherSkill, "gui", MagicMock(), raising=False)
    monkeypatch.setattr(sk.MusicTeacherSkill, "log", MagicMock(), raising=False)
    s.speak_dialog = MagicMock()
    s.file_system = MagicMock(path=str(tmp_path))
    s.goes = []
    monkeypatch.setattr(sk, "Ear", lambda bus: FakeEar(s.goes))
    # the examples take no time here
    monkeypatch.setattr(sk.MusicTeacherSkill, "_play_example",
                        lambda self, ex, tempo=None: self._send("ovos.midi.events", {"events": ex.example()}))
    yield s
    s.stop()


def said(skill):
    return [c[0][0] for c in skill.speak_dialog.call_args_list]


def data_of(skill, name):
    return [c[0][1] for c in skill.speak_dialog.call_args_list if c[0][0] == name and len(c[0]) > 1]


def sent(skill, t):
    return [c[0][0].data for c in skill.bus.emit.call_args_list if c[0][0].msg_type == t]


def done(skill, timeout=10):
    t0 = time.time()
    while skill.worker and skill.worker.is_alive() and time.time() - t0 < timeout:
        time.sleep(0.02)


def audio(notes, kind=piano):
    return Heard(audio=seq(notes, kind))


def teach(skill, utterance):
    skill.handle_teach(MagicMock(data={"utterance": utterance, "query": utterance}))
    done(skill)


def test_a_scale_played_right(skill):
    skill.goes.append(audio(Scale(0).notes(60)))
    teach(skill, "teach me the c major scale on piano")
    assert said(skill)[:3] == ["scale_piano", "your_turn", "right"]
    assert data_of(skill, "scale_piano")[0]["notes"] == "C, D, E, F, G, A and B"
    assert sent(skill, "ovos.midi.events")
    assert skill.gui.show_page.called


def test_a_wrong_note_is_named_then_right(skill):
    notes = Scale(7).notes(60)
    wrong = list(notes)
    wrong[6] = 65                                        # F for F sharp
    skill.goes += [audio(wrong), audio(notes)]
    teach(skill, "teach me the g major scale on piano")
    assert "wrong_note" in said(skill) and said(skill)[-1] == "right"
    d = data_of(skill, "wrong_note")[0]
    assert d == {"n": 7, "asked": "F sharp", "played": "F"}


def test_after_some_tries_it_shows_again_then_asks(skill):
    skill.goes += [audio([60, 61])] * 5
    teach(skill, "teach me the c major scale on piano")
    assert "show_again" in said(skill) and said(skill)[-1] == "pause" and skill.waiting
    # "once more": it listens again
    skill.goes.append(audio(Scale(0).notes(60)))
    assert skill.converse(Message("", {"utterances": ["once more"]}))
    done(skill)
    assert said(skill)[-1] == "right"


def test_nothing_heard_waits_for_ready(skill):
    skill.goes.append(Heard())
    teach(skill, "teach me the c major scale on piano")
    assert said(skill)[-1] == "nothing" and skill.waiting


def test_a_guitar_chord(skill):
    shape = I.guitar_chord(parse_chord("Am"))
    skill.goes.append(Heard(audio=strum(shape.notes())))
    teach(skill, "how do i play a minor on guitar")
    assert said(skill)[:3] == ["chord_guitar", "your_turn_chord", "right"]
    assert "middle finger on the D string, fret 2" in data_of(skill, "chord_guitar")[0]["fingers"]


def test_a_guitar_chord_with_a_string_that_doesnt_ring(skill):
    shape = I.guitar_chord(parse_chord("C"))
    notes = [n for n in shape.notes() if n != 60]       # the B string muffled: no high C... the low C remains
    notes = [n for n in notes if n != 48]               # ... and no C at all
    skill.goes += [Heard(audio=strum(notes)), Heard(audio=strum(shape.notes()))]
    teach(skill, "how do i play the c chord on guitar")
    assert "chord_missing_string" in said(skill)
    assert data_of(skill, "chord_missing_string")[0]["notes"] == "C"


def test_a_midi_keyboard_counts_exactly(skill):
    keys = []
    for i, n in enumerate(Scale(2).notes(62)):
        keys += [(i * 0.5, "on", n), (i * 0.5 + 0.4, "off", n)]
    skill.goes.append(Heard(keys=keys))
    teach(skill, "teach me the d major scale on piano")
    assert said(skill)[-1] == "right"


def test_asks_for_the_instrument_then_remembers_it(skill):
    skill.handle_teach(MagicMock(data={"utterance": "teach me the c major scale", "query": "the c major scale"}))
    assert said(skill)[-1] == "which_instrument"
    skill.goes.append(audio(Scale(0).notes(48), pluck))
    assert skill.converse(Message("", {"utterances": ["guitar"]}))
    done(skill)
    assert "scale_fretted" in said(skill) and said(skill)[-1] == "right"
    assert skill.progress()["instrument"] == "guitar"


def test_the_course_moves_on(skill):
    p = skill.progress()
    p["instrument"] = "piano"
    skill.save_progress(p)
    skill.goes.append(audio(Scale(0).notes(60)))
    skill.handle_lesson(MagicMock(data={"utterance": "music lesson"}))
    done(skill)
    assert said(skill)[-1] == "step_done" and skill.progress()["done_piano"] == 1
    # next: C, F and G
    for c in ("C", "F", "G"):
        skill.goes.append(Heard(audio=strum(parse_chord(c).notes(55), kind=piano, spread=0.0)))
    skill.handle_lesson(MagicMock(data={"utterance": "next lesson"}))
    done(skill)
    assert said(skill).count("chord_piano") == 3 and said(skill)[-1] == "step_done"
    assert skill.progress()["done_piano"] == 2


def test_a_song_a_piece_at_a_time_then_with_the_band(skill):
    from ovos_skill_music_teacher.songs import Song
    song = Song("saints", I.PIANO, skill.words())
    for piece in song.pieces():
        skill.goes.append(audio(piece.asked()))
    teach(skill, "teach me when the saints go marching in on piano")
    assert said(skill)[0] == "song_intro" and said(skill).count("right") == len(song.pieces())
    assert said(skill)[-1] == "song_learnt"
    assert skill.converse(Message("", {"utterances": ["yes"]}))
    time.sleep(0.5)
    assert "song_together" in said(skill) and skill.band is not None
    skill.band.base_tempo = 200                 # the rounds go faster from here
    skill.band.jam.change(tempo=220)
    t0 = time.time()
    while skill.band and time.time() - t0 < 60:
        time.sleep(0.1)
    assert "song_end" in said(skill)
    assert said(skill).count("along_faster") == 2      # three times round, a little faster each time


def test_guitar_songs_are_chords_in_a_good_key(skill):
    from ovos_skill_music_teacher.songs import Song
    song = Song("saints", I.GUITAR, skill.words(), key=2)
    assert song.mode == "chords" and [c.id for c in song.teacher_chords()] == ["D:maj", "A:7"]
    assert Song("saints", I.BASS, skill.words()).mode == "line"
    assert Song("saints", I.GUITAR, skill.words(), melody=True).mode == "melody"


def test_jam_lesson(skill, monkeypatch):
    teach(skill, "teach me to jam a blues in a on guitar")
    assert said(skill)[0] == "jam_intro"
    d = data_of(skill, "jam_intro")[0]
    assert d["style"] == "blues" and d["scale"] == "A blues"
    band = skill.band
    assert band and band.running
    time.sleep(0.3)
    assert sent(skill, "ovos.midi.events")
    assert skill.converse(Message("", {"utterances": ["faster"]}))
    assert skill.converse(Message("", {"utterances": ["enough"]}))
    assert skill.band is None


def test_jam_feedback():
    from ovos_skill_music_teacher.jamlesson import judge_turn, turn_words
    from ovos_skill_jamband.music import Chord as BC
    sc = Scale(9, "minor_pentatonic")
    chords = [BC(9, "7")] * 4
    t = judge_turn([69, 72, 74, 76, 69], sc, chords)
    assert t["share"] == 1.0 and t["landed"]
    w = sk.Words(sk.SKILL_ROOT / "locale", "en-US")
    assert turn_words(t, w, sc)[0] == "jam_good"
    assert turn_words(judge_turn([70, 71, 73, 69], sc, chords), w, sc)[0] == "jam_outside"
    assert turn_words(judge_turn([69, 72, 74, 75], sc, chords), w, sc)[0] == "jam_land"
    assert turn_words(judge_turn([], sc, chords), w, sc)[0] == "jam_quiet"


def test_tuner(skill):
    goes = []
    for s, o in enumerate(I.GUITAR.tuning):
        if s == 1:
            goes.append(Heard(audio=(pluck(o, dur=2.5, cents=-25), 16000)))
        goes.append(Heard(audio=(pluck(o, dur=2.5, cents=2), 16000)))
    skill.goes += goes
    skill.handle_tune(MagicMock(data={"utterance": "tune my guitar", "query": "guitar"}))
    done(skill, 20)
    assert said(skill).count("tune_ok") == 6 and "tune_low" in said(skill) and said(skill)[-1] == "tune_done"


def test_no_band_for_a_jam(skill):
    skill.bus.band = None
    teach(skill, "teach me to jam on piano")
    assert said(skill)[-1] == "no_midi"


def test_stop(skill):
    skill.goes += [Heard()]
    teach(skill, "teach me the c major scale on piano")
    assert skill.waiting
    assert skill.stop()
    assert not skill.busy


def test_not_busy_converse_takes_nothing(skill):
    assert not skill.can_converse(Message("", {"utterances": ["next"]}))
    assert not skill.converse(Message("", {"utterances": ["what's the weather"]}))


def test_list(skill):
    skill.handle_list(MagicMock(data={}))
    assert said(skill) == ["list"] and "Ode to Joy" in data_of(skill, "list")[0]["songs"]


# ------------------------------------------------------------ the control panel's page
def answered(skill):
    return skill.bus.emit.call_args_list[-1][0][0].data


def test_the_page_lists_every_course(skill):
    skill.save_progress({"instrument": "guitar", "done_guitar": 2})
    skill.handle_courses(Message("ovos.music_teacher.courses"))
    d = answered(skill)
    assert d["instrument"] == "guitar" and d["midi"] == "builtin"
    courses = {c["id"]: c for c in d["items"]}
    assert set(courses) == {"piano", "guitar", "bass", "voice", "reading", "ear"}
    assert courses["reading"]["next"] == "read"
    guitar = courses["guitar"]
    assert guitar["done"] == 2 and guitar["total"] == len(skill.course_steps("guitar"))
    assert guitar["next"] == skill.course_steps("guitar")[2]["do"]
    assert courses["piano"]["done"] == 0


def test_the_page_says_when_a_course_is_done(skill):
    n = len(skill.course_steps("bass"))
    skill.save_progress({"done_bass": n + 3})
    skill.handle_courses(Message("ovos.music_teacher.courses"))
    bass = {c["id"]: c for c in answered(skill)["items"]}["bass"]
    assert bass["done"] == n and bass["next"] == "done"


def test_without_midi_the_page_says_so(skill):
    skill.bus.band = None
    skill.handle_courses(Message("ovos.music_teacher.courses"))
    assert answered(skill)["midi"] is None


def test_a_course_starts_again_from_the_page(skill):
    skill.save_progress({"instrument": "piano", "done_piano": 5, "done_bass": 3})
    skill.step = {"inst": "piano", "do": "scale"}
    skill.handle_course_reset(Message("ovos.music_teacher.course.reset", {"id": "piano"}))
    assert skill.progress()["done_piano"] == 0 and skill.progress()["done_bass"] == 3
    assert skill.step is None
    assert {c["id"]: c["done"] for c in answered(skill)["items"]}["piano"] == 0


def test_an_unknown_course_is_an_error(skill):
    skill.handle_course_reset(Message("ovos.music_teacher.course.reset", {"id": "tuba"}))
    assert "error" in answered(skill)


def test_the_page_only_sends_what_the_skill_handles():
    import json
    page = json.loads((Path(sk.__file__).parent / "controlpanel.json").read_text())
    sent = set()

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k in ("query", "send"):
                    sent.add(v)
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(page)
    assert sent == {"ovos.music_teacher.courses", "ovos.music_teacher.course.reset", "ovos.music_teacher.lessons",
                    "ovos.music_teacher.lesson.start", "ovos.music_teacher.styles",
                    "ovos.music_teacher.style.play", "ovos.music_teacher.stop",
                    # teacher-core's shared learners list, under the page's own prefix
                    "ovos.music_teacher.learners", "ovos.music_teacher.calm"}
    # every text the page uses is there in every language
    used = set()

    def texts(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if isinstance(v, str) and v.startswith("mt."):
                    used.add(v)
                texts(v)
        elif isinstance(o, list):
            for v in o:
                texts(v) if not isinstance(v, str) else (used.add(v) if v.startswith("mt.") else None)
    texts(page)
    from test_locale import LOCALES
    for d in (Path(sk.__file__).parent / "locale" / lang for lang in LOCALES):
        have = json.loads((d / "controlpanel.json").read_text(encoding="utf-8"))
        assert used <= set(have) | {u for u in used if u.startswith(("mt.inst.", "mt.next."))}, (d.name, used - set(have))


def test_the_page_lists_the_styles_and_plays_one(skill):
    skill.handle_styles_list(Message("ovos.music_teacher.styles"))
    items = answered(skill)["items"]
    waltz = next(i for i in items if i["id"] == "waltz")
    assert waltz["meter"] == 3 and waltz["text"] and "Moon River" in waltz["examples"]
    skill.handle_style_play(Message("ovos.music_teacher.style.play", {"id": "polka"}))
    assert answered(skill) == {"ok": True}
    done(skill)
    assert skill.band and skill.band.mode == "demo" and said(skill) == []       # only the band, no talk
    skill.handle_stop_message(Message("ovos.music_teacher.stop"))
    assert skill.band is None


def test_settings(skill, monkeypatch):
    monkeypatch.setattr(sk.MusicTeacherSkill, "settings",
                        {"instrument": "bass", "along_rounds": "2", "along_faster": False}, raising=False)
    assert skill.known_instrument() == "bass" and skill.setting("along_rounds") == 2
    assert skill.setting("jam_turns") == 6 and skill.setting("along_faster") is False


def test_songs_in_three_are_waltzes(skill):
    from ovos_skill_music_teacher.songs import Song
    song = Song("amazing_grace", I.PIANO, skill.words())
    assert song.meter == 3 and song.style == "waltz"
    pieces = song.pieces()
    assert pieces and all(b < 3 * 2 for p in pieces for b, _, _ in p.notes)
    bass = Song("silent_night", I.BASS, skill.words()).pieces()
    assert all(n[0] in (0, 3) and n[2] < 3 for p in bass for n in p.notes)


def test_tell_me_about_a_style(skill):
    skill.speak = MagicMock()
    skill.ask_yes_no = MagicMock(return_value="no")
    skill.handle_style(MagicMock(data={"style": "reggae", "utterance": "tell me about reggae music"}))
    done(skill)
    assert said(skill)[:4] == ["style_count", "style_examples", "style_scale", "style_listen"]
    assert data_of(skill, "style_count")[0]["count"] == "four"
    assert "Bob Marley" in skill.speak.call_args_list[0][0][0]
    band = skill.band
    assert band and band.mode == "demo"
    band.jam.change(tempo=220)
    t0 = time.time()
    while skill.band and time.time() - t0 < 30:
        time.sleep(0.1)
    time.sleep(0.3)
    skill.ask_yes_no.assert_called_once()
    assert skill.ask_yes_no.call_args[0][0] == "style_jam_ask"


def test_a_style_and_then_a_jam_in_it(skill):
    skill.speak = MagicMock()
    skill.ask_yes_no = MagicMock(return_value="yes")
    p = skill.progress()
    p["instrument"] = "guitar"
    skill.save_progress(p)
    skill.bus.band = None                   # no band: told about, then the jam is offered (and can't start)
    teach(skill, "teach me the waltz")
    assert "style_count" in said(skill) and data_of(skill, "style_count")[0]["count"] == "three"
    assert said(skill)[-1] == "no_midi"


def test_what_is_a_style_not_known(skill):
    skill.handle_style(MagicMock(data={"style": "gregorian chant", "utterance": "what is gregorian chant music"}))
    assert said(skill) == ["style_unknown"]


def test_listen_to_music_and_jam_along(skill):
    import numpy as np
    sr = 16000
    t = np.arange(int(sr * 12)) / sr
    x = np.zeros_like(t)
    beat = 60 / 92
    click = np.exp(-np.arange(800) / 130.0) * np.random.default_rng(1).standard_normal(800)
    for k in range(int(12 / beat)):
        i = int(k * beat * sr)
        x[i:i + 800] += (1.0 if k % 3 == 0 else 0.35) * click[:len(x[i:i + 800])]
        j = int((k + 0.5) * beat * sr)
        x[j:j + 800] += 0.3 * click[:len(x[j:j + 800])]
    for f in (146.83, 293.66, 293.66 * 2 ** (4 / 12), 440.0):
        x += 0.08 * np.sin(2 * np.pi * f * t)
    skill.goes.append(Heard(audio=(x, sr)))
    skill.speak = MagicMock()
    skill.ask_yes_no = MagicMock(return_value="yes")
    p = skill.progress()
    p["instrument"] = "piano"
    skill.save_progress(p)
    skill.handle_listen(MagicMock(data={"utterance": "what key is this song in"}))
    done(skill, 20)
    assert said(skill)[:2] == ["listen_music", "heard_music"]
    d = data_of(skill, "heard_music")[0]
    assert d["style"] == "waltz" and d["count"] == "three" and "D" in d["key"]
    assert said(skill)[-1] == "jam_intro"
    assert skill.band and skill.band.mode == "improvise" and skill.band.jam.state.style.name == "waltz"
    assert skill.band.jam.state.key.tonic == 2


def test_heard_nothing(skill):
    skill.goes.append(Heard())
    skill.handle_listen(MagicMock(data={"utterance": "what key is this song in"}))
    done(skill)
    assert said(skill) == ["listen_music", "heard_nothing"]


def test_every_lesson_on_the_page_and_started_from_it(skill):
    skill.handle_lessons_list(Message("ovos.music_teacher.lessons"))
    items = answered(skill)["items"]
    assert {i["id"].split(":")[0] for i in items} == {"piano", "guitar", "bass", "voice", "reading", "ear"}
    names = [i["name"] for i in items]
    assert "1. Scale: C major" in names and "1. Tuning" in names and any("Song: Ode to Joy" in n for n in names)
    assert any(n.endswith("Treble clef") for n in names) and "1. Higher or lower" in names
    assert all(not n.endswith((". scale", ". chord", ". song", ". read", ". ear")) for n in names)
    skill.speak = MagicMock()
    skill.handle_lesson_start(Message("ovos.music_teacher.lesson.start", {"id": "piano:4"}))
    assert any(c[0][0].data == {"ok": True} for c in skill.bus.emit.call_args_list)
    assert skill.step and skill.step["tune"] == "ode_to_joy" and skill.progress()["done_piano"] == 4
    skill.stop_activity()


def test_pause_and_continue(skill):
    skill.speak = MagicMock()
    skill.goes.extend([Heard()] * 5)
    from ovos_skill_music_teacher.exercises import ScaleExercise
    skill.start_exercises("piano", [ScaleExercise(I.PIANO, skill.words(), Scale(0, "major"))])
    time.sleep(0.5)
    assert skill.understand("pause") == "pause"
    skill.do("pause")
    assert skill.paused and "paused" in said(skill) and skill.busy
    assert skill.understand("next") is None and skill.understand("continue") == "resume"
    skill.do("resume")
    assert skill.paused is None and skill.current
    skill.stop_activity()


def test_singing(skill):
    from ovos_skill_music_teacher.exercises import ScaleExercise
    from ovos_skill_music_teacher.songs import Song
    v = I.INSTRUMENTS["voice"]
    ex = ScaleExercise(v, skill.words(), Scale(0, "major"))
    assert ex.explain()[0] == "scale_voice" and all(f == 0 for _, f in ex.places)
    song = Song("ode_to_joy", v, skill.words())
    assert song.mode == "melody" and song.pieces()
    assert skill.words().instrument("teach me to sing") == "voice"
    assert skill.words().instrument("tune my bass") == "bass"
    skill.speak = MagicMock()
    teach(skill, "teach me to sing")
    assert skill.step and skill.step["course"] == "voice"
    skill.stop_activity()
