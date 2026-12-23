"""The music teacher in the teacher family (ovos-teacher-core): where you are
in the courses kept per learner in the shared learners file - the old
progress.json moved there without losing anything - the staff room, the
safety layer, calm mode, the teacher pipeline and answers."""
import itertools
import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from ovos_bus_client.message import Message

from ovos_skill_music_teacher import learning

ROOT = Path(__file__).resolve().parents[1]
#: Emkay's languages (emkay-voice/design's languages.json) have every text. Other
#: languages come one file at a time from OVOS Localize, so they may be partial.
LANGS = ["ca-ES", "da-DK", "de-DE", "en-US", "es-ES", "eu-ES", "fr-FR", "gl-ES", "it-IT", "nb-NO", "nl-NL",
         "pt-BR", "pt-PT", "sv-SE"]
_ids = itertools.count(1)


@pytest.fixture
def skill(tmp_path, monkeypatch):
    """The real skill on a fake bus - initialize() and all - with a learners
    file and a skill folder of its own."""
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    from ovos_utils.fakebus import FakeBus
    from ovos_skill_music_teacher import MusicTeacherSkill
    MusicTeacherSkill.__del__ = lambda self: None
    s = MusicTeacherSkill(bus=FakeBus(), skill_id=f"ovos-skill-music-teacher.family{next(_ids)}")
    s.progress = learning.MusicProgress(str(tmp_path / "learners.json"), owner="music")
    monkeypatch.setattr(type(s), "progress_file", property(lambda self: tmp_path / "progress.json"))
    s.spoken = []
    s.bus.on("speak", lambda m: s.spoken.append(m.data["utterance"]))
    yield s
    s.stop()
    s.shutdown()


def sofie(skill, calm=False):
    ln = skill.progress.add("Sofie", "g3")
    if calm:
        skill.progress.set_calm(ln, True)
    skill.progress.save()
    return ln


def on_disk(skill):
    return json.loads(Path(skill.progress.path).read_text(encoding="utf-8"))["learners"]["sofie"]


# -- where you are in the course: the shared learners file ------------------------------

def test_the_old_progress_file_moves_to_the_learner(skill, tmp_path):
    (tmp_path / "progress.json").write_text(json.dumps({"instrument": "guitar", "done_guitar": 3, "done_reading": 1}))
    sofie(skill)
    assert skill.progress() == {"instrument": "guitar", "done_guitar": 3, "done_reading": 1}
    assert not (tmp_path / "progress.json").exists() and (tmp_path / "progress.json.moved").exists()
    music = on_disk(skill)["teachers"]["music"]
    assert music["instrument"] == "guitar"
    assert music["courses"]["guitar"]["done"] == 3 and music["courses"]["guitar"]["best"] == 3
    assert on_disk(skill)["sections"]["music"]["topics"][0]["step"] == 3


def test_the_move_keeps_the_furthest_each_course_has_come(skill, tmp_path):
    ln = sofie(skill)
    learning.unflat({"instrument": "piano", "done_piano": 5, "done_guitar": 1}, learning.mine(ln, create=True))
    skill.progress.save()
    (tmp_path / "progress.json").write_text(json.dumps({"instrument": "guitar", "done_guitar": 3, "done_piano": 2}))
    assert skill.progress() == {"instrument": "piano", "done_piano": 5, "done_guitar": 3}


def test_with_nobody_learning_the_device_keeps_its_own_record(skill, tmp_path):
    skill.save_progress({"instrument": "bass", "done_bass": 2})
    assert json.loads((tmp_path / "progress.json").read_text()) == {"instrument": "bass", "done_bass": 2}
    assert skill.progress()["done_bass"] == 2
    assert not Path(skill.progress.path).exists() or "sofie" not in Path(skill.progress.path).read_text()


def test_a_step_done_is_kept_for_the_learner(skill):
    sofie(skill)
    skill.speak_dialog = MagicMock()
    skill.save_progress({"instrument": "piano"})
    skill.step = {"inst": "piano", "course": "piano", "do": "scale", "key": "C"}
    assert skill.step_done()
    music = on_disk(skill)["teachers"]["music"]
    assert music["courses"]["piano"]["done"] == 1 and music["courses"]["piano"]["last_seen"]
    section = on_disk(skill)["sections"]["music"]
    assert section["title"] == "Music" and section["topics"][0]["title"] == "piano"
    assert section["topics"][0]["note"].startswith("next: ") and section["step_label"] == "Lesson"
    assert section["covered"] and section["covered"][0].startswith("piano: ")


def test_a_course_gone_through_stays_good_at_when_begun_again(skill):
    ln = sofie(skill)
    total = len(skill.course_steps("bass"))
    skill.speak_dialog = MagicMock()
    skill.save_progress({"done_bass": total})
    skill.course("bass", "bass")                # "you have done the whole course" - round again
    assert skill.progress()["done_bass"] == 0
    section = learning.section(on_disk(skill), {"bass": total}, skill._course_name,
                               lambda c, n: [str(i) for i in range(n)], "Music")
    assert ln is not None
    assert section["strong"] == ["bass"] and section["topics"][0]["full"] and section["topics"][0]["step"] == 0


def test_the_other_teachers_parts_are_left_alone(skill):
    from ovos_teacher_core.progress import Progress
    sofie(skill)
    math = Progress(skill.progress.path, owner="math")
    math.record(math.learner("Sofie"), "math", "times_tables", "t1", "right")
    math.save()
    skill.save_progress({"done_piano": 1})
    ln = on_disk(skill)
    assert ln["teachers"]["math"]["times_tables"]["levels"] and ln["teachers"]["music"]["courses"]["piano"]["done"] == 1
    assert skill.progress.due(ln, "music") == [] and skill.progress.due(ln, "math") == []


def test_the_staff_room_pdf(skill):
    import base64
    sofie(skill)
    skill.save_progress({"instrument": "guitar", "done_guitar": 2})
    answers = []
    skill.bus.on("ovos.music_teacher.staffroom.response", lambda m: answers.append(m.data))
    skill.bus.emit(Message("ovos.music_teacher.staffroom", {"name": "Sofie"}))
    assert base64.b64decode(answers[-1]["pdf"]).startswith(b"%PDF")
    rows = []
    skill.bus.on("ovos.music_teacher.learners.response", lambda m: rows.append(m.data))
    skill.bus.emit(Message("ovos.music_teacher.learners"))
    assert rows[-1]["items"][0]["topics"].startswith("guitar 2/")
    assert len(rows) == 1           # one answer: teacher-core hears the page's prefix, nobody twice


# -- what teacher-core knows of it -------------------------------------------------

def test_every_course_is_a_topic_the_pipeline_hears(skill):
    a = skill.announcement()
    assert a["teacher_id"] == "music"
    for lang in LANGS:
        assert a["langs"][lang]["subject"], lang
        assert set(a["langs"][lang]["topics"]) == {"piano", "guitar", "bass", "voice", "reading", "ear"}, lang


def test_the_texts_are_there_in_every_language():
    for lang in LANGS:
        d = ROOT / "locale" / lang
        teacher = json.loads((d / "teacher.json").read_text(encoding="utf-8"))
        assert teacher["subject"] and all(teacher[f"topic_{c}"] for c in ("piano", "reading", "ear")), lang
        for name in ("calm_next", "calm_band", "calm_band_ends", "qa_chord", "qa_offer_style", "qa_offer_chord"):
            assert (d / f"{name}.dialog").read_text(encoding="utf-8").strip(), (lang, name)
        for voc in ("subject", "counted"):
            assert (d / f"{voc}.voc").read_text(encoding="utf-8").strip(), (lang, voc)


def test_the_golden_utterances_still_have_their_intents():
    from ovos_utils.fakebus import FakeBus
    from ovos_skill_music_teacher import MusicTeacherSkill
    seen = []
    bus = FakeBus()
    # the intent's name, with or without ".intent" (ovos-workshop versions differ)
    bus.on("padatious:register_intent",
           lambda m: seen.append(m.data["name"].split(":")[-1].removesuffix(".intent")))
    s = MusicTeacherSkill(bus=bus, skill_id="ovos-skill-music-teacher.golden")
    try:
        labels = set()
        for path in (ROOT / "test" / "end2end").glob("golden_utterances_*.jsonl"):
            labels |= {json.loads(line)["intent_label"].removesuffix(".intent")
                       for line in path.read_text(encoding="utf-8").splitlines() if line.strip()}
        assert labels and labels <= set(seen)
    finally:
        s.shutdown()


def test_the_catalogue_reads_it():
    from ovos_teacher_core.catalog import read_teacher
    t = read_teacher(str(ROOT))
    assert t["teacher_id"] == "music" and not t["guarded"] and "guitar" in t["langs"]["en-US"]["topics"]


def test_the_pipelines_lesson_in_reading_music(skill):
    sofie(skill)
    skill.save_progress({"instrument": "piano"})
    skill.course = MagicMock()
    skill.handle_teacher_request(Message("ovos.teacher.music.request",
                                         {"mode": "lesson", "topic": "reading", "utterance": "teach me reading music"}))
    skill.course.assert_called_with("reading", "piano")


def test_the_pipelines_lesson_on_an_instrument(skill):
    skill.course = MagicMock()
    skill.handle_teacher_request(Message("ovos.teacher.music.request",
                                         {"mode": "lesson", "topic": "guitar", "utterance": "teach me guitar"}))
    skill.course.assert_called_with("guitar")


def test_the_control_panel_has_the_shared_learners():
    page = json.loads((ROOT / "controlpanel.json").read_text(encoding="utf-8"))
    learners = [b for b in page["blocks"] if b.get("query") == "ovos.music_teacher.learners"][0]
    assert {a.get("send") or a.get("download") for a in learners["actions"]} == {
        "ovos.music_teacher.report", "ovos.music_teacher.staffroom", "ovos.music_teacher.calm"}
    fields = {f["name"] for b in page["blocks"] if b["type"] == "form" for f in b["fields"]}
    assert "answer_questions" in fields and "practice_count" not in fields


# -- the safety layer -----------------------------------------------------------------

def test_something_serious_in_the_middle_of_a_lesson(skill):
    sofie(skill)
    skill.save_progress({"instrument": "piano"})
    skill.step = {"inst": "piano", "course": "piano", "do": "scale", "key": "C"}
    skill.waiting = True                        # a lesson waits for you to play
    heard = Message("", {"utterances": ["someone at home hits me"]})
    assert skill.can_converse(heard) and skill.converse(heard)
    assert not skill.busy and skill.step is None and skill.stopped.is_set()
    assert any("not your fault" in s.lower() or "grown-up" in s.lower() for s in skill.spoken)
    assert skill.progress().get("done_piano", 0) == 0


def test_i_need_a_break_pauses(skill):
    skill.current = MagicMock()
    assert skill.understand("i need a break") == "pause"
    skill.current = None


# -- calm mode --------------------------------------------------------------------------

def test_calm_mode_says_the_same_words_and_warns(skill):
    sofie(skill, calm=True)
    for _ in range(5):
        skill.speak_dialog("right")
    assert len(set(skill.spoken)) == 1
    skill.spoken.clear()
    skill.speak_dialog("calm_band", wait=False)
    assert skill.spoken == ["Now the band starts playing."]


def test_calm_mode_warns_before_a_new_lesson_and_the_band(skill):
    sofie(skill, calm=True)
    warned = []
    skill._calm_warn = lambda key, data=None: warned.append((key, data))
    skill.start_exercises = MagicMock()
    skill.do_step("piano", {"do": "scale", "key": "C"}, course="piano")
    assert warned[0][0] == "calm_next" and "C" in warned[0][1]["what"]


def test_without_calm_mode_no_warnings(skill):
    sofie(skill)
    skill.speak_dialog = MagicMock()
    skill._calm_warn("calm_band")
    skill.speak_dialog.assert_not_called()


# -- answers ------------------------------------------------------------------------------

def test_what_is_reggae(skill):
    a = skill.answer_question("what is reggae")
    assert a and a.title.lower().startswith("reggae") and a.offer == "qa_offer_style" and a.then == "style"
    assert any("beats a minute" in said for said, _ in a.lines)
    assert a.drawing["kind"] == "svg" and "<svg" in a.drawing["svg"]


def test_what_is_an_a_minor_chord(skill):
    a = skill.answer_question("what is an a minor chord")
    assert a and a.lines[0][0].endswith("A, C and E.") and a.offer == "qa_offer_chord"


def test_no_answer_without_a_question(skill):
    assert skill.answer_question("play reggae") is None
    assert skill.answer_question("what is the weather") is None


def test_yes_to_the_style_after_the_answer(skill):
    skill._run = MagicMock()
    data = skill.prepared(skill.answer_question("what is reggae")).to_data()
    skill.after_answer(data)
    skill._run.assert_called_with(skill.tell_style, "reggae")
