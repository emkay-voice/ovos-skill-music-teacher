"""ovos-skill-music-teacher: piano, guitar and bass lessons - it shows you,
plays it for you, then listens to you play it.

  "teach me the C major scale on piano"   the keys and fingers on the screen,
                                          played for you; then "Now you" - and
                                          what was right, or the first mistake
  "how do I play A minor on guitar"       the chord chart, said finger by finger;
                                          strum it, and it tells you which string
                                          didn't ring
  "teach me Ode to Joy on piano"          a song, two bars at a time, then the
                                          whole song with the band
  "teach me to jam a blues in A on guitar"  the scale to jam with; the band plays
                                          four bars, you play four, and it says
                                          how it went
  "tune my guitar"                        string by string, with a needle
  "music lesson" / "next lesson"          the course for your instrument, step
                                          by step (remembered)

While a lesson is on: "again", "play it", "slower", "next", "enough".

It hears you through the microphone (OVOS' recording mode, as
ovos-skill-jamband hears a hummed melody) or exactly, through a MIDI
keyboard on ovos-phal-plugin-midi, which also plays the examples and the
band (ovos-skill-jamband's jam).

The pieces: theory.py (notes, scales, chords, spelled and named in every
language), instruments.py (where a note is played, with which finger),
hearing.py (notes, chords and pitch from sound), listen.py (the microphone
and the keyboard), exercises.py (a scale, a chord, a piece of a song),
songs.py (the songs), jamlesson.py (with the band), screen.py (the
pictures), words.py (what is said and asked), lessons/ (the courses).

It is one of the teacher family on ovos-teacher-core (TeacherSkill), but it
teaches its own way - listening to your instrument and playing with the band
- so there is no engine contract and no "I show you, we do it together, you
try". What it takes from teacher-core: the shared learners - where you are
in each course is kept per learner in the shared learners file, and shown in
the staff room (learning.py) - the safety layer, calm mode, the teacher
pipeline and the catalogue (subject.voc, topic_<course>.voc), answers
through answer_question ("what is reggae?", "what is a minor chord?") and
the shared control panel.
"""
from __future__ import annotations

import json
import random
import threading
import time
from pathlib import Path

from ovos_bus_client.message import Message
from ovos_teacher_core import report
from ovos_teacher_core.answer import Answer
from ovos_teacher_core.engine import Topic
from ovos_teacher_core.skill import TeacherSkill
from ovos_workshop.decorators import intent_handler
from ovos_workshop.skills import OVOSSkill

try:   # ovos-workshop 8: converse is ConversationalSkill's
    from ovos_workshop.skills.converse import ConversationalSkill
except ImportError:  # before it, every OVOSSkill could converse
    ConversationalSkill = OVOSSkill

from ovos_skill_jamband.music import Key
from ovos_skill_jamband.styles import STYLES
from ovos_skill_jamband.words import Words as BandWords

from .asking import Asking
from . import learning
from . import hearing as H
from . import instruments as I
from . import screen as S
from . import songs as SG
from . import ear as E
from . import notation as N
from . import reading as R
from . import styleinfo as SI
from .exercises import ChordExercise, ScaleExercise
from .jamlesson import BandLesson, scale_for
from .listen import Ear
from .theory import Scale, parse_chord, parse_note
from .words import Words

SKILL_ROOT = Path(__file__).resolve().parent
BAND_LOCALE = Path(__import__("ovos_skill_jamband").__file__).resolve().parent / "locale"
MIDI_WAIT = 3.0
TRIES = 3                    # wrong this many times: it plays it again, slowly
GIVE_UP = 5                  # ... and after this many, asks whether to go on
TUNE_TRIES = 8               # a string
IN_TUNE = 7                  # cents either way
FAR = 30
JAM_TURNS = 6                # your turns in a jam lesson, then the ending
#: the settings (the control panel's form, or settings.json) and what they are when not set
CHANNEL_EXAMPLE = 0
DEFAULTS = {"instrument": "ask", "example_tempo": 84, "notation": False, "left_handed": False, "count_in": True, "along_rounds": 3, "along_faster": True, "jam_turns": JAM_TURNS,
            "style_examples": True}
ANSWER_WAIT = 30.0
COURSES = ("piano", "guitar", "bass", "voice", "reading", "ear")   # reading and ear training: on your own instrument
DEMO_BARS = 8                # the band plays a style this long, to hear it
LISTEN_SECONDS = 10.0        # "listen to this music": this long


class _Learners:
    """``self.progress``: teacher-core's shared learners file (its Progress -
    the learners, the staff room), and, called - ``self.progress()`` - the
    music teacher's own course record, as it has always looked."""

    def __init__(self, skill):
        self._skill = skill
        self.core = None

    def __call__(self) -> dict:
        return self._skill.course_record()

    def __bool__(self):
        return self.core is not None

    def __getattr__(self, name):
        if name.startswith("__") or self.__dict__.get("core") is None:
            raise AttributeError(name)
        return getattr(self.core, name)


class MusicTeacherSkill(Asking, TeacherSkill):
    teacher_id = "music"           # learning.TEACHER_ID; written out, so the catalogue can read it
    QA_CONF_MUSIC = 0.85           # a chord: the teacher's answer before a general one
    QA_CONF_STYLE = 0.75           # a style: its name can be an everyday word too ("rock")

    @property
    def progress(self):
        learners = self.__dict__.get("_learners")
        if learners is None:
            learners = self.__dict__["_learners"] = _Learners(self)
        return learners

    @progress.setter
    def progress(self, value):
        # TeacherSkill.initialize sets the shared learners file here
        self.progress.core = value

    def __init__(self, *args, **kwargs):
        self._words: dict = {}
        self._lock = threading.RLock()
        self.queue: list = []           # the exercises still to do
        self.current = None             # the exercise being done
        self.step: dict | None = None   # the course step being done (to count it done after)
        self.song = None                # a song being learnt
        self.band: BandLesson | None = None
        self.tuning = False
        self.waiting = False            # paused: a question asked, an answer expected
        self.tries = 0
        self.tempo = DEFAULTS["example_tempo"]
        self.ear: Ear | None = None
        self.worker: threading.Thread | None = None
        self.stopped = threading.Event()
        self.asked_instrument: str | None = None     # "which instrument?" - what for
        self.midi_latency: float | None = None
        self.jam_wish: dict | None = None            # a jam offered (style, key, tempo), waiting for an instrument
        self.paused: dict | None = None              # what "continue" picks up again
        super().__init__(*args, **kwargs)

    # ------------------------------------------------------------ helpers
    def setting(self, key: str):
        try:
            value = (getattr(self, "settings", None) or {}).get(key, DEFAULTS[key])
        except Exception:
            value = DEFAULTS[key]
        default = DEFAULTS[key]
        if isinstance(default, bool):
            return bool(value)
        if isinstance(default, int):
            try:
                return int(value)
            except (TypeError, ValueError):
                return default
        return value

    def known_instrument(self) -> str | None:
        """The instrument you play: the last one used, else the one set in the settings."""
        inst = self.progress().get("instrument")
        if inst in I.INSTRUMENTS:
            return inst
        inst = self.setting("instrument")
        return inst if inst in I.INSTRUMENTS else None

    def words(self) -> Words:
        if self.lang not in self._words:
            self._words[self.lang] = Words(SKILL_ROOT / "locale", self.lang)
        return self._words[self.lang]

    def band_words(self) -> BandWords:
        key = "band:" + self.lang
        if key not in self._words:
            self._words[key] = BandWords(BAND_LOCALE, self.lang)
        return self._words[key]

    @property
    def progress_file(self) -> Path:
        try:
            return Path(self.file_system.path) / "progress.json"
        except Exception:
            return Path.home() / ".local/share/ovos-skill-music-teacher/progress.json"

    def _learner_now(self):
        """The learner on the device now ("it's Sofie's turn"), or None. Their
        part has the device's old progress.json moved into it the first time."""
        core = self.progress.core
        if core is None:
            return None
        try:
            core.reload()
            learner = core.learner()
        except Exception:  # noqa: BLE001 - no learners file yet
            return None
        if learner is not None and self.progress_file.exists():
            if learning.migrate(learner, self.progress_file):
                core.save()
                self.publish_sections([learner])
        return learner

    def course_record(self) -> dict:
        """Where you are in the courses, and your instrument: the learner's own
        (the shared learners file), or the device's while nobody is learning."""
        learner = self._learner_now()
        if learner is not None:
            return learning.flat(learning.mine(learner))
        return learning.read_old(self.progress_file) or {}

    def save_progress(self, data: dict):
        learner = self._learner_now()
        if learner is not None:
            learning.unflat(data, learning.mine(learner, create=True))
            try:
                self.progress.core.save()
            except OSError:
                pass
            self.publish_sections([learner])
            return
        try:
            self.progress_file.parent.mkdir(parents=True, exist_ok=True)
            self.progress_file.write_text(json.dumps(data))
        except OSError:
            pass

    def _midi(self) -> dict | None:
        r = self.bus.wait_for_response(Message("ovos.midi.status"), "ovos.midi.status.response", timeout=MIDI_WAIT)
        if r is None or r.data.get("engine") in (None, "none"):
            return None
        self.midi_latency = float(r.data.get("latency", 0.3))
        return r.data

    def _send(self, msg_type: str, data: dict):
        self.bus.emit(Message(msg_type, data, {"skill_id": self.skill_id}))

    def _show(self, image: str):
        self.gui["image"] = image
        self.gui["title"] = ""
        self.gui["caption"] = ""
        self.gui["fill"] = "PreserveAspectFit"
        self.gui["background_color"] = S.BG
        self.gui.show_page("SYSTEM_ImageFrame", override_idle=True)

    def _keep_active(self):
        activate = getattr(self, "activate", None) or getattr(self, "make_active", None)
        if activate:
            try:
                activate()
            except Exception:
                pass

    def _instrument(self, utterance: str) -> str | None:
        """The instrument said, else the last one used."""
        name = self.words().instrument(utterance)
        if name:
            p = self.progress()
            p["instrument"] = name
            self.save_progress(p)
            return name
        return self.known_instrument()

    # ------------------------------------------------------------ the control panel's page
    # ------------------------------------------------------------ what teacher-core needs to know
    def make_engines(self):
        return []                      # no engines: the music teacher teaches its own way

    def make_topics(self):
        # the courses - so the teacher pipeline, the catalogue and school time know them
        return [Topic(course, "k", "a") for course in COURSES]

    @property
    def curriculum_dir(self):
        return str(SKILL_ROOT / "curriculum")     # none: a course has its own lessons/

    def make_progress(self, path, owner):
        return learning.MusicProgress(path, owner=owner)

    def initialize(self):
        super().initialize()
        if self.pipeline_on():
            # the teacher pipeline hears "teach me guitar" first; what it leaves
            # still reaches the music teacher's own intent, as before
            self.register_intent_file("lesson.intent", self.handle_lesson)
        self._learner_now()            # the old progress.json moved, if someone is learning
        # controlpanel.json: the courses and how far you have come, and starting one again
        self.add_event("ovos.music_teacher.courses", self.handle_courses)
        self.add_event("ovos.music_teacher.course.reset", self.handle_course_reset)
        self.add_event("ovos.music_teacher.lessons", self.handle_lessons_list)
        self.add_event("ovos.music_teacher.lesson.start", self.handle_lesson_start)
        self.add_event("ovos.music_teacher.styles", self.handle_styles_list)
        self.add_event("ovos.music_teacher.style.play", self.handle_style_play)
        self.add_event("ovos.music_teacher.stop", self.handle_stop_message)
        # teacher-core's shared learners list, under this page's own prefix (the
        # control panel only lets a page send messages that start with it)
        for name, handler in (("learners", self.handle_panel_learners), ("report", self.handle_panel_report),
                              ("staffroom", self.handle_panel_staffroom), ("calm", self.handle_panel_calm)):
            self.add_event(f"ovos.music_teacher.{name}", handler)

    def lesson_label(self, course: str, step: dict) -> str:
        """What a lesson is, in a few words."""
        w = self.words()
        t = w.names.get("lessons", {})
        kind = step["do"]
        try:
            if kind == "scale":
                return t.get("scale", "{scale}").format(
                    scale=w.scale_name(Scale(parse_note(step["key"]), step.get("scale", "major"))))
            if kind == "chord":
                chords = step["chord"] if isinstance(step["chord"], list) else [step["chord"]]
                return t.get("chord", "{chords}").format(chords=w.join([w.chord_name(parse_chord(c)) for c in chords]))
            if kind == "song":
                return t.get("song", "{tune}").format(tune=SG.title(step["tune"], self.lang))
            if kind == "jam":
                return t.get("jam", "{style}").format(style=STYLES[step.get("style", "blues")].title(self.lang))
            if kind == "read":
                return w.names.get("topics", {}).get(step["topic"], step["topic"])
            if kind == "ear":
                return t.get(f"ear_{step['quiz']}", step["quiz"]).format(n=step.get("notes", 2))
            if kind == "tune":
                return t.get("tune", "tune")
        except (KeyError, ValueError):
            pass
        return kind

    def lessons_list(self) -> dict:
        """Every lesson of every course, to start from the control panel."""
        items = []
        p = self.progress()
        for course in COURSES:
            try:
                steps = self.course_steps(course)
            except (OSError, ValueError):
                continue
            done = int(p.get(f"done_{course}", 0))
            for i, step in enumerate(steps):
                items.append({"id": f"{course}:{i}", "name": f"{i + 1}. {self.lesson_label(course, step)}",
                              "text": "", "course": self._course_name(course), "n": i + 1, "done": i < done,
                              "next": i == done})
        return {"items": items}

    def handle_lessons_list(self, message):
        self.bus.emit(message.response(self.lessons_list()))

    def handle_lesson_start(self, message):
        """A lesson started from the control panel - the course goes on from there."""
        try:
            course, n = (message.data or {}).get("id", "").split(":")
            n = int(n)
            steps = self.course_steps(course)
            assert course in COURSES and 0 <= n < len(steps)
        except (ValueError, AssertionError, OSError):
            return self.bus.emit(message.response({"error": "no such lesson"}))
        p = self.progress()
        p[f"done_{course}"] = n
        self.save_progress(p)
        self.bus.emit(message.response({"ok": True}))
        inst = course if course in I.INSTRUMENTS else self.known_instrument()
        if not inst:
            self._ask_instrument(course)
            return
        self.course(course, inst)

    def styles_list(self) -> dict:
        """The styles for the control panel: name, what it is, how it is counted."""
        texts = SI.texts(SKILL_ROOT / "locale", self.lang)
        items = []
        for s in SI.styles():
            st = STYLES[s]
            items.append({"id": s, "name": st.title(self.lang).capitalize(), "text": texts.get(s, {}).get("what", ""),
                          "meter": st.meter, "tempo": st.tempo, "examples": ", ".join(SI.EXAMPLES.get(s, []))})
        return {"items": items}

    def handle_styles_list(self, message):
        self.bus.emit(message.response(self.styles_list()))

    def handle_style_play(self, message):
        """The band plays a style (from the control panel), its rhythm on the screen."""
        style = (message.data or {}).get("id")
        if style not in STYLES:
            return self.bus.emit(message.response({"error": f"no style {style!r}"}))
        if not self._midi():
            return self.bus.emit(message.response({"error": "no_midi"}))
        self._run(self.tell_style, style, None, None, True, False)
        self.bus.emit(message.response({"ok": True}))

    def handle_stop_message(self, message):
        self.stop()
        self.bus.emit(message.response({"ok": True}))

    def courses(self) -> dict:
        """Each instrument's course: how many lessons there are, how many are done, what comes next."""
        p = self.progress()
        items = []
        for inst in COURSES:
            try:
                steps = self.course_steps(inst)
            except (OSError, ValueError, KeyError):
                continue
            done = min(int(p.get(f"done_{inst}", 0)), len(steps))
            items.append({"id": inst, "done": done, "total": len(steps),
                          "next": steps[done]["do"] if done < len(steps) else "done"})
        midi = self._midi()
        return {"instrument": p.get("instrument"), "items": items,
                "midi": (midi or {}).get("engine")}

    def handle_courses(self, message):
        self.bus.emit(message.response(self.courses()))

    def handle_course_reset(self, message):
        inst = message.data.get("id")
        if inst not in COURSES:
            return self.bus.emit(message.response({"error": f"no course for {inst!r}"}))
        with self._lock:
            if self.step and self.step.get("course", self.step.get("inst")) == inst:
                self.step = None        # a lesson going on now is not counted after this
            p = self.progress()
            p[f"done_{inst}"] = 0
            self.save_progress(p)
        self.bus.emit(message.response(self.courses()))

    # ------------------------------------------------------------ intents
    @intent_handler("teach.intent")
    def handle_teach(self, message):
        utterance = message.data.get("utterance", "")
        query = message.data.get("query") or utterance
        self.route(query, utterance)

    # lesson.intent is registered by teacher-core's TeacherSkill (and by
    # initialize when the teacher pipeline is on): the pipeline's requests -
    # lesson, explain, quick, quiz, review, school time - come here too
    def handle_lesson(self, message):
        data = message.data or {}
        course = self._course_asked(data)
        utterance = f"{data.get('topic') or ''} {data.get('utterance', '')}".strip()
        if course in ("reading", "ear"):
            inst = self.words().instrument(utterance) or self.known_instrument()
            if not inst:
                self._ask_instrument(course)
                return
            self.course(course, inst)
            return
        inst = self._instrument(course if course in I.INSTRUMENTS else utterance)
        if not inst:
            self._ask_instrument("course")
            return
        self.course(inst)

    def _course_asked(self, data: dict) -> str | None:
        """The course the pipeline (or the sentence) names: piano, guitar, bass,
        voice, reading music or ear training - None when none is named."""
        topic = data.get("topic") or ""
        if topic in COURSES:
            return topic
        if not getattr(self, "topics", None):
            return None
        return self.topic_in(f"{topic} {data.get('utterance', '')}")

    def handle_explain(self, message):
        self.handle_lesson(message)

    def handle_quick(self, message):
        self.handle_lesson(message)

    def handle_quiz(self, message):
        # music has no quiz for several players: the course
        self.handle_lesson(message)

    def handle_demo(self, message):
        self.handle_styles(message)

    @intent_handler("tune.intent")
    def handle_tune(self, message):
        utterance = message.data.get("query") or message.data.get("utterance", "")
        inst = self.words().instrument(utterance) or self.known_instrument()
        if inst not in ("guitar", "bass"):
            inst = "guitar"
        self.start_tuner(inst)

    @intent_handler("list.intent")
    def handle_list(self, message):
        names = [SG.title(t, self.lang) for t in SG.library()]
        self.speak_dialog("list", {"songs": self.words().join(names)})

    @intent_handler("style.intent")
    def handle_style(self, message):
        text = f"{message.data.get('style', '')} {message.data.get('utterance', '')}"
        style = self.band_words().style(text)
        if not style:
            self.speak_dialog("style_unknown", {"styles": self._style_names()})
            return
        self._run(self.tell_style, style)

    @intent_handler("read.intent")
    def handle_read(self, message):
        """The reading course - played on your own instrument."""
        inst = self.words().instrument(message.data.get("utterance", "")) or self.known_instrument()
        if not inst:
            self._ask_instrument("reading")
            return
        self.course("reading", inst)

    @intent_handler("ear.intent")
    def handle_ear(self, message):
        """Ear training - played back on your own instrument."""
        inst = self.words().instrument(message.data.get("utterance", "")) or self.known_instrument()
        if not inst:
            self._ask_instrument("ear")
            return
        self.course("ear", inst)

    @intent_handler("styles.intent")
    def handle_styles(self, message):
        self.speak_dialog("styles_list", {"styles": self._style_names()})

    @intent_handler("listen.intent")
    def handle_listen(self, message):
        self._run(self.listen_to_music)

    def _style_names(self) -> str:
        return self.words().join([STYLES[s].title(self.lang) for s in SI.styles()])

    # ------------------------------------------------------------ answers: "what is reggae?"
    def answer_question(self, utterance: str):
        """A question about a style or a chord - teacher-core's answer hook, in
        OVOS' common query beside Wikipedia - with a lesson offered after it."""
        w = self.words()
        asked = any(self.asks(utterance, kind) for kind in ("what", "how", "tell")) or w.has(utterance, "counted")
        if not asked:
            return None
        if w.has(utterance, "chord"):
            chord = w.chord(utterance, loose=True)
            return self.chord_answer(chord, utterance) if chord else None
        style = self.band_words().style(utterance)
        return self.style_answer(style) if style in STYLES and style in SI.styles() else None

    def style_answer(self, style: str) -> Answer:
        r = self._teacher().renderer
        st, w = STYLES[style], self.words()
        about = SI.texts(SKILL_ROOT / "locale", self.lang).get(style, {})
        a = Answer(st.title(self.lang).capitalize(), conf=self.QA_CONF_STYLE,
                   drawing={"kind": "svg", "svg": self._picture_svg(self._style_page(style))})
        if about.get("what"):
            a.add(about["what"])
        n = str(st.meter)
        a.add(r.pair("style_count", {"count": w.names["count"][n], "counting": w.names["counting"][n],
                                     "tempo": st.tempo}))
        if about.get("feel"):
            a.add(about["feel"])
        a.offer, a.then = "qa_offer_style", "style"
        a.offer_data = {"style": st.title(self.lang), "style_id": style}
        return a

    def chord_answer(self, chord, utterance: str = "") -> Answer:
        r = self._teacher().renderer
        w = self.words()
        name = w.chord_name(chord)
        notes = chord.notes(60)
        a = Answer(name[:1].upper() + name[1:], conf=self.QA_CONF_MUSIC)
        said = w.join([w.note_spoken(n, chord=chord) for n in notes])
        written = w.join([w.note_written(n, chord=chord) for n in notes])
        a.add((r.line("qa_chord", {"chord": name, "notes": said}),
               r.line("qa_chord", {"chord": name, "notes": written})))
        a.offer, a.then = "qa_offer_chord", "chord"
        a.offer_data = {"chord": name, "chord_text": utterance}
        return a

    @staticmethod
    def _picture_svg(image: str) -> str:
        """An SVG from screen.py's data: URL (the board shows it beside the answer)."""
        import base64
        head, _, body = image.partition(",")
        return base64.b64decode(body).decode("utf-8") if "base64" in head else body

    def then_style(self, data: dict):
        """Yes to "shall I play it for you?" after an answer about a style."""
        style = (data.get("offer_data") or {}).get("style_id")
        if style in STYLES:
            self._run(self.tell_style, style)

    def then_chord(self, data: dict):
        """Yes to "shall I show you on your instrument?" after an answer about a chord."""
        text = (data.get("offer_data") or {}).get("chord_text", "")
        inst = self.known_instrument()
        if not inst:
            self._ask_instrument("chord", text)
            return
        self.route(text)

    # ------------------------------------------------------------ the staff room
    def _course_sizes(self) -> dict:
        sizes = {}
        for course in COURSES:
            try:
                sizes[course] = len(self.course_steps(course))
            except (OSError, ValueError):
                pass
        return sizes

    def section(self, learner) -> dict:
        r = self._teacher().renderer
        return learning.section(
            learner, self._course_sizes(), self._course_name,
            lambda course, n: [self.lesson_label(course, step) for step in self.course_steps(course)[:n]],
            r.line("subject"), r.line)

    def handle_panel_learners(self, message):
        r = self._teacher().renderer
        rows = []
        sizes = self._course_sizes()
        for name in self.progress.names():
            ln = self.progress.learner(name)
            courses = learning.mine(ln).get("courses") or {}
            topics = [f"{self._course_name(c)} {min(int(courses[c].get('done', 0)), sizes[c])}/{sizes[c]}"
                      for c in sizes if c in courses]
            grade = r.line(f'grade_{ln["grade"]}') + (f' · {r.line("calm_mode_name")}' if ln.get("calm") else "")
            rows.append({"name": ln["name"], "grade": grade, "topics": ", ".join(topics), "totals": ""})
        self.bus.emit(message.response({"items": rows}))

    def handle_panel_report(self, message):
        # one PDF with the music teacher's own section - the same the staff room shows
        import base64
        r = self._teacher().renderer
        self.progress.reload()
        name = (message.data or {}).get("name")
        names = [name] if name else self.progress.names()
        learners = [ln for ln in (self.progress.learner(n) for n in names) if ln]
        data = report.staffroom_pdf([{**ln, "sections": {self.teacher_id: self.section(ln)}}
                                     for ln in learners], r)
        file = "-".join(x for x in (r.line("subject"), learners[0]["name"] if name and learners else "") if x)
        self.bus.emit(message.response({"pdf": base64.b64encode(data).decode("ascii"), "file": file or "report"}))

    # ------------------------------------------------------------ calm mode
    def speak_dialog(self, key: str, data: dict | None = None, expect_response: bool = False,
                     wait: bool | int = False, render_callback=None):
        """Calm mode (the learner's, set in the control panel): a calm_<key>
        line where there is one, and always the same words - the first way of
        saying it."""
        renderer = getattr(self, "dialog_renderer", None)
        if renderer is not None and self._calm_now():
            name = f"calm_{key}" if f"calm_{key}" in renderer.templates else key
            if name in renderer.templates:
                text = renderer.render(name, data or {}, index=0)
                return self.speak(text, expect_response=expect_response, wait=wait)
        return super().speak_dialog(key, data, expect_response=expect_response, wait=wait,
                                    render_callback=render_callback)

    def _calm_warn(self, key: str, data: dict | None = None):
        """Calm mode: say what is about to happen before it does."""
        if self._calm_now():
            self.speak_dialog(key, data or {}, wait=True)

    # ------------------------------------------------------------ reading music
    def read_topic(self, inst: str, topic: str):
        """A reading topic: its pages - a picture, what it is, how it sounds - then its quiz."""
        self.stopped.clear()
        w = self.words()
        heading = w.names.get("topics", {}).get(topic, "")
        for page in R.TOPICS.get(topic, []):
            if self.stopped.is_set():
                return
            self.read_page(page, heading)
        if self.stopped.is_set():
            return
        exercises = R.quiz(topic, I.INSTRUMENTS[inst], w)
        if not exercises:
            if not self.step_done():
                self.gui.release()
            return
        self.speak_dialog("read_quiz_notes" if exercises[0].kind == "read_note" else "read_quiz_rhythm", wait=True)
        self.start_exercises(inst, exercises, keep_step=True)

    def _page_picture(self, page: R.Page, now: float | None = None, heading: str = "") -> str:
        w = self.words()
        nbars = len(page.bars)
        st = N.Staff(page.bars, page.meter, page.key[0], page.key[1], clef=page.clef,
                     sp=40 if nbars <= 1 else 32 if nbars <= 2 else 26)
        parts = st.draw(60, 470, 960, now=now, time=page.time,
                        marks={(b, beat): "lit" for b, beat in (page.lit or [])})
        if page.labels:
            notes = [p for bar in page.bars for _, p, _ in sorted(bar)]
            labels = [w.written(N.spell(p, st.f, page.key[0], page.key[1])) for p in notes]
            current = None
            if now is not None:
                starts = [b * page.meter + beat for b, bar in enumerate(page.bars) for beat, _, _ in sorted(bar)]
                current = max((i for i, t in enumerate(starts) if t <= now + 1e-6), default=None)
            parts += S.note_row(labels, y=860, current=current)
        return S.page(parts, w.names.get("reading", ""), heading)

    def read_page(self, page: R.Page, heading: str = ""):
        """Show a page, say it - and play it, the notes lit as they sound."""
        w = self.words()
        data = dict(page.data)
        if "notes" in data:
            f = N.fifths(*page.key)
            data["notes"] = w.join([w.spoken(N.spell(p, f, *page.key)) for bar in page.bars for _, p, _ in sorted(bar)])
        self._show(self._page_picture(page, heading=heading))
        self.speak_dialog(page.say, data, wait=True)
        notes = [(b * page.meter + beat, p, d) for b, bar in enumerate(page.bars) for beat, p, d in bar]
        if not page.play or not notes or self.stopped.is_set() or not self._midi():
            return
        tempo = self.tempo if not page.band else min(STYLES[page.band].tempo, 108)
        spb = 60.0 / tempo
        events = [["program", 0, CHANNEL_EXAMPLE, 0]]
        events += [["note", round(t * spb, 3), CHANNEL_EXAMPLE, p, 92, round(max(0.15, d * spb * 0.92), 3)]
                   for t, p, d in notes]
        total = len(page.bars) * page.meter
        if page.clicks:
            events += [["note", round(b * spb, 3), 9, 76 if b % page.meter == 0 else 77, 90, 0.1]
                       for b in range(total)]
        if page.band:
            drums = STYLES[page.band].drums
            for bar in range(len(page.bars)):
                for beat, key, vel, every in drums:
                    if every is None or every == bar % 2:
                        if beat < page.meter:
                            events.append(["note", round((bar * page.meter + beat) * spb, 3), 9, key, vel, 0.1])
        start = time.time() + (self.midi_latency or 0.3) + 0.1
        self._send("ovos.midi.events", {"source": self.skill_id, "at": start, "events": events})
        for t in sorted({t for t, _, _ in notes}):
            wait = start + t * spb - time.time()
            if wait > 0 and self.stopped.wait(wait):
                return
            self._show(self._page_picture(page, now=t, heading=heading))
        self.stopped.wait(max(0.0, start + total * spb - time.time()) + 0.4)

    # ------------------------------------------------------------ ear training
    def ear_lesson(self, inst: str, step: dict, rng=None):
        rng = rng or random.Random()
        quiz = step["quiz"]
        w = self.words()
        if quiz == "playback":
            self.speak_dialog("ear_intro_sing" if inst == "voice" else "ear_intro_playback",
                              {"count": step.get("notes", 2)}, wait=True)
            self.start_exercises(inst, E.playbacks(I.INSTRUMENTS[inst], w, step.get("notes", 2), rng), keep_step=True)
            return
        if not self._midi():
            self.speak_dialog("no_midi")
            return
        self.speak_dialog(f"ear_intro_{quiz}", wait=True)
        right = 0
        for n in range(E.QUESTIONS):
            if self.stopped.is_set():
                return
            if quiz == "updown":
                a, b, answer = E.updown(rng, close=step.get("close", False))
                notes, words = (a, b), ("higher", "lower", "same")
            else:
                notes, answer = E.majmin(rng)
                words = ("major", "minor")
            self._show(S.page(S.text_lines(["♪ ♪" if quiz == "updown" else "♪♪♪"], y=560, size=140),
                              w.names.get("ear", ""), f"{n + 1}/{E.QUESTIONS}"))
            said = None
            for _ in range(2):                       # once more if nothing (or nothing clear) came back
                events, seconds = E.question_events(quiz, notes)
                self._send("ovos.midi.events", {"source": self.skill_id,
                                                "at": time.time() + (self.midi_latency or 0.3) + 0.1,
                                                "events": events})
                if self.stopped.wait(seconds + (self.midi_latency or 0.3)):
                    return
                reply = self.listen_for_answer(f"ear_ask_{quiz}", num_retries=0) or ""
                said = next((x for x in words if w.has(reply, "s_" + x if quiz == "majmin" else x)), None)
                if said or self.stopped.is_set():
                    break
            if said == answer:
                right += 1
                self.speak_dialog("right", wait=True)
            else:
                self.speak_dialog("ear_wrong", {"answer": w.names[quiz][answer]}, wait=True)
        self.speak_dialog("ear_score", {"right": right, "count": E.QUESTIONS}, wait=True)
        if not self.step_done():
            self.gui.release()

    # ------------------------------------------------------------ the styles
    def _style_page(self, style: str, now: int | None = None, key: Key | None = None,
                    tempo: int | None = None) -> str:
        w = self.words()
        st = STYLES[style]
        beats, steps, rows = SI.rhythm(style)
        labels = w.names.get("rows", {})
        line = f"{beats}/4 · " + w.names.get("beats_a_minute", "{tempo}").format(tempo=tempo or st.tempo)
        if key is not None:
            line = f"{self.band_words().spoken_key(key)} · {line}"
        parts = S.text_lines([line], y=250, size=46) + S.rhythm(beats, steps, rows, labels, now=now, top=400)
        return S.page(parts, "", st.title(self.lang).capitalize())

    def tell_style(self, style: str, key: Key | None = None, tempo: int | None = None, demo: bool = True,
                   talk: bool = True):
        """What `style` is, how it is counted and how it goes - the band plays it - and a jam offered.
        Without `talk`: only the band playing it (the control panel's "hear it")."""
        self.stop_activity()
        self.stopped.clear()
        st = STYLES[style]
        w = self.words()
        if not talk:
            self._show(self._style_page(style, key=key, tempo=tempo))
            self._demo(style, key or st.key, tempo, offer=False)
            return
        about = SI.texts(SKILL_ROOT / "locale", self.lang).get(style, {})
        self._show(self._style_page(style, key=key, tempo=tempo))
        n = str(st.meter)
        if about.get("what"):
            self.speak(about["what"], wait=True)
        if self.stopped.is_set():
            return
        self.speak_dialog("style_count", {"count": w.names["count"][n], "counting": w.names["counting"][n],
                                          "tempo": tempo or st.tempo}, wait=True)
        if about.get("feel"):
            self.speak(about["feel"], wait=True)
        if self.stopped.is_set():
            return
        examples = SI.EXAMPLES.get(style) if self.setting("style_examples") else None
        if examples:
            self.speak_dialog("style_examples", {"examples": w.join(examples)}, wait=True)
        k = key or st.key
        scale = scale_for(style, k, self.known_instrument() or "piano")
        self.speak_dialog("style_scale", {"scale": w.scale_name(scale)}, wait=True)
        if self.stopped.is_set():
            return
        if demo and self._midi():
            self.speak_dialog("style_listen", wait=True)
            self._demo(style, k, tempo, offer=True)
            return
        self.jam_wish = {"style": style, "key": k, "tempo": tempo}
        self._offer_jam("style_jam_ask")

    def about_style(self, style: str):
        """A style in two sentences: what it is, and how it is counted."""
        about = SI.texts(SKILL_ROOT / "locale", self.lang).get(style, {})
        if about.get("what"):
            self.speak(about["what"], wait=True)
        w, n = self.words(), str(STYLES[style].meter)
        self.speak_dialog("style_count", {"count": w.names["count"][n], "counting": w.names["counting"][n],
                                          "tempo": STYLES[style].tempo}, wait=True)

    def _demo(self, style: str, key: Key, tempo: int | None, offer: bool):
        self.demo_offer = offer
        self.band = BandLesson(self._send, self.skill_id, self.midi_latency or 0.3, None, self.words(),
                               on_end=self._band_ended,
                               on_beat=lambda bar, beat: self._show(self._style_page(style, beat, key, tempo)))
        self._calm_warn("calm_band")
        self.band.demo(style, key=key, bars=DEMO_BARS, tempo=tempo)
        if offer:
            self.jam_wish = {"style": style, "key": key, "tempo": tempo}
        self._keep_active()

    demo_offer = False

    def _offer_jam(self, dialog: str, data: dict | None = None):
        """ "Shall we jam in it?" - and a jam with the wish, on the instrument you play."""
        wish = self.jam_wish
        if not wish:
            return
        answer = self.ask_yes_no(dialog, data or {})
        if answer != "yes":
            self.jam_wish = None
            self.gui.release()
            self.step_done()
            return
        inst = self.known_instrument()
        if not inst:
            self._ask_instrument("jam_wish")
            return
        self.start_wished_jam(inst)

    def start_wished_jam(self, inst: str):
        wish, self.jam_wish = self.jam_wish, None
        if wish:
            k = wish["key"]
            self.start_jam(inst, "", style=wish["style"], key=k.name if hasattr(k, "name") else None,
                           tempo=wish.get("tempo"), key_obj=k)

    # ------------------------------------------------------------ listening to music
    def listen_to_music(self):
        """Listen to the music in the room; say what it is; offer to jam along with it."""
        from ovos_skill_jamband.analyse import analyse
        from ovos_skill_jamband.styles import parse_key
        self.stop_activity()
        self.stopped.clear()
        w = self.words()
        self.speak_dialog("listen_music", wait=True)
        self._show(S.page(S.text_lines(["♪ ♫ ♪"], y=560, size=120), "", "", w.names.get("listening", ""), "listen"))
        self.ear = Ear(self.bus)
        heard = self.ear.hear(seconds=LISTEN_SECONDS)
        if self.stopped.is_set():
            return
        a = analyse(*heard.audio) if heard.audio is not None else {"error": "quiet"}
        if a.get("error") or a.get("style") not in STYLES:
            self.gui.release()
            self.speak_dialog("heard_nothing")
            return
        style, key, tempo = a["style"], parse_key(a["key"]), int(a["tempo"])
        meter = str(a.get("beats_per_bar", 4))
        self._show(self._style_page(style, key=key, tempo=tempo))
        self.speak_dialog("heard_music", {"style": STYLES[style].title(self.lang), "key": self.band_words().spoken_key(key),
                                          "tempo": tempo, "count": w.names["count"].get(meter, meter)}, wait=True)
        about = SI.texts(SKILL_ROOT / "locale", self.lang).get(style, {})
        if about.get("what"):
            self.speak(about["what"], wait=True)
        if about.get("feel"):
            self.speak(about["feel"], wait=True)
        scale = scale_for(style, key, self.known_instrument() or "piano")
        self.jam_wish = {"style": style, "key": key, "tempo": tempo}
        self._offer_jam("heard_jam_ask", {"scale": w.scale_name(scale)})

    # ------------------------------------------------------------ what was asked
    def plan(self, query: str, utterance: str = "") -> tuple:
        """What `query` asks for: ("tune", inst) / ("jam", inst, text) /
        ("song", inst, tune, melody) / ("scale", inst, Scale) / ("chord",
        inst, Chord) / ("course", inst) / ("nothing",). `inst` is None when
        it wasn't said and none was used before."""
        w = self.words()
        text = f"{utterance} {query}".strip()
        said = w.instrument(text)
        inst = said or self.known_instrument()
        if w.has(text, "read_word"):
            return ("reading", inst)
        if w.has(text, "ear_word"):
            return ("ear", inst)
        if w.has(text, "tune_word") and not SG.find(text):
            return ("tune", said if said in ("guitar", "bass") else "guitar")
        if w.has(text, "jam"):
            return ("jam", inst, text)
        tune = SG.find(text)
        if tune:
            return ("song", inst, tune, w.has(text, "melody"))
        special = any(w.has(text, f"s_{k}") for k in ("harmonic_minor", "dorian", "mixolydian", "pentatonic",
                                                        "blues"))
        if w.has(text, "scale") or (special and not w.has(text, "chord")):
            scale = w.scale(query)
            if scale:
                return ("scale", inst, scale)
        chord = w.chord(query, loose=w.has(text, "chord"))
        if chord:
            return ("chord", inst, chord)
        style = self.band_words().style(text)
        if style:
            return ("style", style)
        if said:
            return ("course", inst)
        return ("nothing",)

    def route(self, query: str, utterance: str = "") -> bool:
        """Start what `query` asks for. False if it asks for nothing this skill does."""
        plan = self.plan(query, utterance)
        kind = plan[0]
        if kind == "nothing":
            self.speak_dialog("dont_know")
            return False
        if kind == "tune":
            self.start_tuner(plan[1])
            return True
        if kind == "style":
            self._run(self.tell_style, plan[1])
            return True
        if kind in ("reading", "ear"):
            if not plan[1]:
                return self._ask_instrument(kind)
            self.course(kind, plan[1])
            return True
        inst = plan[1]
        if not inst:
            return self._ask_instrument(kind, query if kind in ("scale", "chord") else f"{utterance} {query}")
        said = self.words().instrument(f"{utterance} {query}")
        if said:                                        # remembered for next time
            p = self.progress()
            p["instrument"] = said
            self.save_progress(p)
        w, ins = self.words(), I.INSTRUMENTS[inst]
        if kind == "jam":
            self.start_jam(inst, plan[2])
        elif kind == "song":
            self.start_song(inst, plan[2], melody=plan[3])
        elif kind == "scale":
            self.start_exercises(inst, [ScaleExercise(ins, w, plan[2])])
        elif kind == "chord":
            self.start_exercises(inst, [ChordExercise(ins, w, plan[2])])
        else:
            self.course(inst)
        return True

    def _ask_instrument(self, what: str, text: str = "") -> bool:
        self.asked_instrument = text or what
        self.waiting = True
        self._keep_active()
        self.speak_dialog("which_instrument", expect_response=True)
        return True

    # ------------------------------------------------------------ the course
    def course_steps(self, inst: str) -> list[dict]:
        return json.loads((SKILL_ROOT / "lessons" / f"{inst}.json").read_text(encoding="utf-8"))["steps"]

    def course(self, course: str, inst: str | None = None):
        """The next lesson of `course` (an instrument's, or "reading", played on `inst`)."""
        inst = inst or course
        steps = self.course_steps(course)
        p = self.progress()
        done = int(p.get(f"done_{course}", 0))
        if done >= len(steps):
            self.speak_dialog("course_done", {"instrument": self._course_name(course)})
            p[f"done_{course}"] = 0                     # round again next time
            self.save_progress(p)
            return
        step = steps[done]
        self.do_step(inst, step, course=course)

    def _course_name(self, course: str) -> str:
        if course in I.INSTRUMENTS:
            return self.words().instrument_name(course)
        return self.words().names.get(course, course)

    def do_step(self, inst: str, step: dict, course: str | None = None):
        self.stop_activity()
        self._calm_warn("calm_next", {"what": self.lesson_label(course or inst, step)})
        self.step = {"inst": inst, "course": course or inst, **step}
        w, ins = self.words(), I.INSTRUMENTS[inst]
        kind = step["do"]
        if kind == "scale":
            self.start_exercises(inst, [ScaleExercise(ins, w, Scale(parse_note(step["key"]), step.get("scale", "major")))],
                                 keep_step=True)
        elif kind == "chord":
            chords = step["chord"] if isinstance(step["chord"], list) else [step["chord"]]
            self.start_exercises(inst, [ChordExercise(ins, w, parse_chord(c)) for c in chords], keep_step=True)
        elif kind == "song":
            self.start_song(inst, step["tune"], melody=step.get("melody", False), key=step.get("key"),
                            keep_step=True, notation=step.get("notation", False))
        elif kind == "read":
            self._run(self.read_topic, inst, step["topic"])
        elif kind == "ear":
            self._run(self.ear_lesson, inst, step)
        elif kind == "jam":
            style = step.get("style", "blues")
            self.about_style(style)                 # what it is, before playing it
            self.start_jam(inst, "", style=style, key=step.get("key"), keep_step=True)
        elif kind == "tune":
            self.start_tuner(inst, keep_step=True)

    def step_done(self):
        """The course step being done is done: count it, and say so."""
        step, self.step = self.step, None
        if not step:
            return False
        course = step.get("course", step["inst"])
        p = self.progress()
        p[f"done_{course}"] = int(p.get(f"done_{course}", 0)) + 1
        self.save_progress(p)
        self.speak_dialog("step_done", {"n": p[f"done_{course}"], "instrument": self._course_name(course)})
        return True

    # ------------------------------------------------------------ exercises
    def start_exercises(self, inst: str, exercises: list, keep_step: bool = False, after=None):
        if not keep_step:
            self.stop_activity()
            self.step = None
        self.queue = list(exercises)
        self.after = after
        self.tries = 0
        self.tempo = max(40, min(160, self.setting("example_tempo")))
        self._run(self._next_exercise)

    def _run(self, target, *args):
        self.stopped.clear()
        self.ear = Ear(self.bus)
        self.worker = threading.Thread(target=self._guard, args=(target, *args), daemon=True)
        self.worker.start()

    def _guard(self, target, *args):
        try:
            target(*args)
        except Exception as e:                    # a lesson must never take OVOS down
            self.log.exception(f"music teacher: {e}")

    def _next_exercise(self):
        if self.stopped.is_set():
            return
        if not self.queue:
            self.current = None
            after, self.after = getattr(self, "after", None), None
            if after:
                after()
            elif not self.step_done():
                self.gui.release()
            return
        ex = self.queue.pop(0)
        self.tries = 0
        if self.stopped.is_set():
            return
        self._show(ex.view())               # on the screen before it is the exercise being done
        self.current = ex
        self._teach(ex, shown=True)

    def _teach(self, ex, show_example: bool = True, shown: bool = False):
        """Show it, say it, play it - then listen."""
        if self.stopped.is_set():
            return
        if not shown:
            self._show(ex.view())
        name, data = ex.explain()
        self.speak_dialog(name, data, wait=True)
        if show_example and getattr(ex, "example_first", True):
            self._play_example(ex)
        self._attempt(ex)

    def _play_example(self, ex, tempo: int | None = None):
        if self.midi_latency is None and not self._midi():
            return
        tempo = tempo or self.tempo
        start = time.time() + (self.midi_latency or 0.3) + 0.1
        self._send("ovos.midi.events", {"source": self.skill_id, "at": start, "events": ex.example(tempo)})
        # the picture in time with the sound: each note lit as it is played
        for i, t in enumerate(ex.onset_times(tempo)):
            if self.stopped.wait(max(0.0, start + t - time.time())):
                ex.playing = None
                return
            ex.playing = i
            self._show(ex.view())
        if ex.playing is not None:
            ex.playing = None
            self.stopped.wait(max(0.0, start + ex.example_seconds(tempo) - time.time()))
            self._show(ex.view())
            return
        self.stopped.wait(ex.example_seconds(tempo) + (self.midi_latency or 0.3))

    def _count_in(self, beats: int = 4):
        """A bar of clicks, on the clock - the listening starts on the beat after it."""
        spb = 60.0 / self.tempo
        start = time.time() + (self.midi_latency or 0.3) + 0.1
        self._send("ovos.midi.events", {"source": self.skill_id, "at": start, "events": [
            ["note", round(i * spb, 3), 9, 76 if i == 0 else 77, 100, 0.1] for i in range(beats)]})
        self.stopped.wait(max(0.0, start + beats * spb - time.time()))

    def _attempt(self, ex):
        if self.stopped.is_set():
            return
        n = len(ex.asked())
        if ex.kind == "rhythm":
            ex.tempo = self.tempo
            self.speak_dialog("rhythm_go", wait=True)
            self._show(ex.view(self.words().names["listening"], "listen"))
            if self._midi():
                self._send("ovos.midi.events", {"source": self.skill_id, "at": time.time() + (self.midi_latency or 0.3),
                                                "events": ex.count_in(self.tempo)})
            seconds = ex.count_in_seconds(self.tempo) + ex.length * 60.0 / self.tempo + 2.0
            heard = self.ear.hear(seconds=seconds)
        else:
            self.speak_dialog("your_turn" if ex.sequence else "your_turn_chord", wait=True)
            self._show(ex.view(self.words().names["listening"], "listen"))
            if ex.sequence and self.setting("count_in") and self.midi_latency is not None:
                self._count_in()                  # a bar of clicks: start on the next beat
            seconds = min(25.0, 4.0 + n * 1.3) if ex.sequence else 6.0
            heard = self.ear.hear(seconds=seconds, notes_wanted=n if ex.sequence else 0, chord=not ex.sequence)
        if self.stopped.is_set():
            return
        result = ex.check(heard)
        w = self.words()
        if result.ok:
            self._show(ex.view(w.names["right"], "ok"))
            self.speak_dialog("right", wait=True)
            if self.queue:
                self.speak_dialog("next_one", wait=True)
            self._next_exercise()
            return
        if result.nothing:
            self._show(ex.view())
            self._pause("nothing")
            return
        self.tries += 1
        self._show(ex.view(w.names["wrong"], "bad"))
        self.speak_dialog(result.say, result.data, wait=True)
        if self.tries >= GIVE_UP:
            self._pause("pause")
            return
        if self.tries == TRIES:
            self.speak_dialog("show_again", wait=True)
            self._play_example(ex, int(self.tempo * 0.7))
        else:
            self.speak_dialog("try_again", wait=True)
        self._attempt(ex)

    def _pause(self, dialog: str):
        """Wait for "again", "next", "play it" ... (converse)."""
        self.waiting = True
        self._keep_active()
        self.speak_dialog(dialog, expect_response=True)

    # ------------------------------------------------------------ songs
    def start_song(self, inst: str, tune_id: str, melody: bool = False, key: str | None = None,
                   keep_step: bool = False, notation: bool = False):
        if not keep_step:
            self.stop_activity()
            self.step = None
        song = SG.Song(tune_id, I.INSTRUMENTS[inst], self.words(), melody=melody or notation,
                       key=parse_note(key) if key else None)
        self.song = song
        pieces = song.pieces()
        song.notation = bool(notation or self.setting("notation"))
        if song.notation:
            for ex in pieces:                       # read from the notes
                ex.notation = (song.meter, song.key.tonic, song.key.minor)
        w = self.words()
        if song.mode == "chords":
            names = w.join([w.chord_name(c) for c in song.teacher_chords()])
            self.speak_dialog("song_chords", {"tune": song.title, "chords": names}, wait=True)
        elif song.mode == "line":
            self.speak_dialog("song_line", {"tune": song.title, "count": len(pieces)}, wait=True)
        else:
            self.speak_dialog("song_intro", {"tune": song.title, "count": len(pieces)}, wait=True)
        self.queue = pieces
        self.after = self._song_learnt
        self.tries = 0
        self.tempo = max(40, min(160, self.setting("example_tempo")))
        self._run(self._next_exercise)

    def _song_learnt(self):
        self.waiting = True
        self.asking_band = True
        self._keep_active()
        self.speak_dialog("song_learnt", expect_response=True)

    def play_along(self):
        song = self.song
        if not song:
            return
        if not self._midi():
            self.speak_dialog("no_midi")
            self.step_done()
            return
        self.band = BandLesson(self._send, self.skill_id, self.midi_latency or 0.3, song.inst, self.words(),
                               on_feedback=self._along_feedback, on_screen=self._show, on_end=self._band_ended)
        self.speak_dialog("song_together", wait=True)
        self._calm_warn("calm_band")
        self.band.notation = bool(getattr(song, "notation", False))
        self.band.along(song, rounds=max(1, min(6, self.setting("along_rounds"))),
                        faster=self.setting("along_faster"))
        self._keep_active()

    # ------------------------------------------------------------ jamming
    def start_jam(self, inst: str, text: str, style: str | None = None, key: str | None = None,
                  keep_step: bool = False, tempo: int | None = None, key_obj: Key | None = None):
        if not keep_step:
            self.stop_activity()
            self.step = None
        if not self._midi():
            self.speak_dialog("no_midi")
            return
        bw = self.band_words()
        style = bw.style(text) or style or "blues"
        k = bw.key(text) or key_obj or \
            (Key(parse_note(key.rstrip("m")), key.endswith("m")) if key else STYLES[style].key)
        w = self.words()
        ins = I.INSTRUMENTS[inst]
        self.stopped.clear()
        self.ear = Ear(self.bus)
        self.band = BandLesson(self._send, self.skill_id, self.midi_latency or 0.3, ins, w, ear=self.ear,
                               on_feedback=self._jam_feedback, on_screen=self._show, on_end=self._band_ended)
        scale = scale_for(style, k, inst)
        self.speak_dialog("jam_intro", {"style": STYLES[style].title(self.lang), "key": bw.spoken_key(k),
                                        "scale": w.scale_name(scale)}, wait=True)
        self._calm_warn("calm_band")
        self.band.improvise(style, k, tempo=tempo)
        self._keep_active()

    def _jam_feedback(self, dialog: str, data: dict):
        band = self.band
        if not band:
            return
        self.speak_dialog(dialog, data)
        self._keep_active()
        if len(band.turns) >= max(1, self.setting("jam_turns")):
            self._calm_warn("calm_band_ends")
            band.finish()

    def _along_feedback(self, dialog: str, data: dict):
        if self.band:
            self.speak_dialog(dialog, data)
            self._keep_active()

    def _band_ended(self, band: BandLesson):
        if self.band is not band:
            return
        self.band = None
        if band.mode == "demo":
            if self.demo_offer:
                self._run(self._offer_jam, "style_jam_ask")
            else:
                self.gui.release()
            return
        self.gui.release()
        if band.mode == "along" and band.song:
            self.speak_dialog("song_end", {"tune": band.song.title}, wait=True)
        elif band.mode == "improvise":
            count = sum(t["count"] for t in band.turns)
            inside = sum(t["inside"] for t in band.turns)
            if count:
                self.speak_dialog("jam_end", {"inside": inside, "count": count}, wait=True)
            else:
                self.speak_dialog("jam_end_quiet", wait=True)
        self.step_done()

    # ------------------------------------------------------------ the tuner
    def start_tuner(self, inst: str, keep_step: bool = False):
        if not keep_step:
            self.stop_activity()
            self.step = None
        self.tuning = True
        self._run(self._tune, I.INSTRUMENTS[inst])

    def _tune(self, ins: I.Instrument):
        w = self.words()
        self.speak_dialog("tune_start", {"instrument": w.instrument_name(ins.name)}, wait=True)
        letters = w.string_letters(ins)
        for s in range(len(ins.tuning)):
            if self.stopped.is_set():
                return
            self._show(S.page(S.tuner(letters[s], None), w.instrument_name(ins.name)))
            self.speak_dialog("tune_string", {"string": w.string_name(ins, s)}, wait=True)
            for _ in range(TUNE_TRIES):
                if self.stopped.is_set() or self.skip_string:
                    break
                self._show(S.page(S.tuner(letters[s], None, w.names["listening"]), w.instrument_name(ins.name)))
                heard = self.ear.hear(seconds=4.0)
                if self.stopped.is_set():
                    return
                freq = None
                if heard.audio is not None:
                    freq = H.pitch(*heard.audio, low=ins.tuning[0])
                elif heard.keys:
                    notes = H.notes_from_keys(heard.keys)
                    freq = H.hz(notes[0][2]) if notes else None
                if not freq:
                    self.speak_dialog("tune_didnt_hear", wait=True)
                    continue
                t = H.tune(freq, ins.tuning, s)
                hint = w.names["tune_ok"] if abs(t.cents) <= IN_TUNE else \
                    w.names["tune_low"] if t.cents < 0 else w.names["tune_high"]
                self._show(S.page(S.tuner(letters[s], t.cents, hint), w.instrument_name(ins.name)))
                if abs(t.cents) <= IN_TUNE:
                    self.speak_dialog("tune_ok", wait=True)
                    break
                if t.cents < 0:
                    self.speak_dialog("tune_far_low" if t.cents < -FAR else "tune_low", wait=True)
                else:
                    self.speak_dialog("tune_far_high" if t.cents > FAR else "tune_high", wait=True)
            self.skip_string = False
        if not self.stopped.is_set():
            self.tuning = False
            self.speak_dialog("tune_done", wait=True)
            if not self.step_done():
                self.gui.release()

    skip_string = False

    # ------------------------------------------------------------ while a lesson is on
    @property
    def busy(self) -> bool:
        return bool(self.waiting or self.current or self.band or self.tuning or self.paused)

    def _serious(self, utterances) -> tuple | None:
        """(kind, danger) when something serious is said in the middle of a
        lesson - teacher-core's safety layer, the same in every teacher."""
        s = self.safety()
        for utterance in utterances:
            kind = s.heard(utterance or "")
            if kind:
                return kind, s.danger(utterance)
        return None

    def _break(self, utterance: str) -> bool:
        """ "I need a break" - teacher-core's words for a pause, in every teacher."""
        try:
            return bool(self._teacher().reader.said(utterance or "", "pause", core=True))
        except Exception:  # noqa: BLE001 - not initialized, or no such words
            return False

    def can_converse(self, message=None) -> bool:
        utterances = (message.data.get("utterances") if message else None) or []
        if (self.busy or self.is_asking()) and getattr(self, "topics", None) and self._serious(utterances):
            return True
        if self.answer_wanted(message):              # a question waits for its answer (asking.py)
            return True
        if not self.busy:
            return False
        utterances = (message.data.get("utterances") if message else None) or []
        return not utterances or any(self.understand(u) for u in utterances)

    def understand(self, utterance: str) -> str | None:
        w = self.words()
        if w.has(utterance, "enough"):
            return "enough"
        if self.asked_instrument and w.instrument(utterance):
            return "instrument"
        if self.paused:
            return "resume" if w.has(utterance, "resume") else None
        if (self.band or self.current) and (w.has(utterance, "pause") or self._break(utterance)):
            return "pause"
        if self.band:
            if w.has(utterance, "faster"):
                return "faster"
            if w.has(utterance, "slower"):
                return "slower"
            return None
        if getattr(self, "asking_band", False):
            if w.has(utterance, "yes") or w.has(utterance, "together"):
                return "together"
            if w.has(utterance, "no"):
                return "no"
        if self.tuning:
            return "next" if w.has(utterance, "next") else None
        if not self.waiting:
            return None
        for cmd in ("next", "slower", "faster", "show", "again", "yes"):
            if w.has(utterance, cmd):
                return "again" if cmd == "yes" else cmd
        return None

    def converse(self, message=None):
        if message is None:
            return False
        if (self.busy or self.is_asking()) and getattr(self, "topics", None):
            serious = self._serious(message.data.get("utterances") or [])
            if serious:
                # the music stops at once; the teacher answers like every teacher. Nothing is kept.
                self.stop_activity()
                self.step = None
                self.say_safety(*serious)
                return True
        if self.take_answer(message):
            return True
        for utterance in message.data.get("utterances") or []:
            what = self.understand(utterance)
            if what:
                self.do(what, utterance)
                return True
        return False

    def do(self, what: str, utterance: str = ""):
        w = self.words()
        if what == "enough":
            self.stop_activity()
            self.step = None
            self.speak_dialog("bye")
            self.gui.release()
            return
        if what == "instrument":
            inst = w.instrument(utterance)
            asked, self.asked_instrument = self.asked_instrument, None
            self.waiting = False
            p = self.progress()
            p["instrument"] = inst
            self.save_progress(p)
            if asked == "course":
                self.course(inst)
            elif asked in ("reading", "ear"):
                self.course(asked, inst)
            elif asked == "jam_wish":
                self.start_wished_jam(inst)
            else:
                self.route(f"{asked} {utterance}")
            return
        if what == "pause":
            self.pause()
            return
        if what == "resume":
            self.resume()
            return
        if self.band:
            self.band.faster(1.12 if what == "faster" else 0.89)
            self.speak_dialog("ok")
            return
        if what == "together":
            self.asking_band = False
            self.waiting = False
            threading.Thread(target=self.play_along, daemon=True).start()
            return
        if what == "no":
            self.asking_band = False
            self.waiting = False
            self.step_done() or self.speak_dialog("ok")
            self.gui.release()
            return
        if self.tuning and what == "next":
            self.skip_string = True
            return
        ex = self.current
        self.waiting = False
        if ex is None:
            return
        if what == "next":
            self._run(self._next_exercise)
        elif what in ("slower", "faster"):
            self.tempo = max(50, min(140, int(self.tempo * (0.8 if what == "slower" else 1.2))))
            self.tries = 0
            self._run(self._teach, ex, True)
        elif what == "show":
            self.tries = 0
            self._run(self._teach, ex, True)
        else:
            self.tries = 0
            self._run(self._attempt, ex)

    # ------------------------------------------------------------ pause and continue
    def pause(self):
        """Hold everything where it is - "continue" picks it up again."""
        band = self.band
        if band:
            jam = band.jam
            self.paused = {"band": band.mode, "inst": band.inst.name if band.inst else None,
                           "style": jam.state.style.name if jam else None, "key": jam.state.key if jam else None,
                           "tempo": jam.state.tempo if jam else None}
            self.band = None
            band.stop()
        elif self.current:
            self.paused = {"exercise": self.current, "queue": list(self.queue)}
            self.stopped.set()
            if self.ear:
                self.ear.cancelled.set()
        else:
            return
        self.waiting = False
        self._keep_active()
        self.speak_dialog("paused")

    def resume(self):
        p, self.paused = self.paused, None
        if not p:
            return
        self.stopped.clear()
        if "exercise" in p:
            self.current, self.queue = p["exercise"], p["queue"]
            self.tries = 0
            self.speak_dialog("resumed", wait=True)
            self._run(self._attempt, self.current)
            return
        self.speak_dialog("resumed", wait=True)
        if p["band"] == "along":
            threading.Thread(target=self.play_along, daemon=True).start()
        elif p["band"] == "improvise" and p["inst"]:
            self.start_jam(p["inst"], "", style=p["style"], key_obj=p["key"], tempo=p["tempo"], keep_step=True)
        elif p["band"] == "demo" and p["style"]:
            self._demo(p["style"], p["key"], p["tempo"], offer=True)

    # ------------------------------------------------------------ stopping
    def stop_activity(self):
        S.MIRROR = bool(self.setting("left_handed"))   # the fretboard as a left-handed player sees it
        self.stopped.set()
        self.wake()                                   # a question waiting now ends
        if self.ear:
            self.ear.cancelled.set()
        band, self.band = self.band, None
        if band:
            band.stop()
        self.queue = []
        self.current = None
        self.waiting = False
        self.paused = None
        self.tuning = False
        self.asking_band = False
        self.asked_instrument = None
        self.jam_wish = None
        self.song = None
        self._send("ovos.midi.stop", {"source": self.skill_id})

    asking_band = False
    after = None

    def can_stop(self, message=None) -> bool:
        """ovos-workshop 8 asks before it stops a skill: only while a lesson, a tune or the band is on."""
        return self.busy or self.is_asking()

    def stop(self):
        was = self.busy or self.is_asking()
        self.stop_activity()
        self.step = None
        if was:
            self.gui.release()
        return was
