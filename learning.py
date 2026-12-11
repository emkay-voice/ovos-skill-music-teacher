# Copyright 2026 emkay-voice
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Where you are in the music teacher's courses, kept in ovos-teacher-core's
shared learners file - the same learners as every other teacher.

Under the learner's ``teachers.music``::

    {"instrument": "guitar",
     "courses": {"guitar": {"done": 3, "last_seen": 1765000000},
                 "reading": {"done": 1, "last_seen": 1765000000}}}

The rest of the skill sees it the way it always has, as one flat record -
``{"instrument": "guitar", "done_guitar": 3, "done_reading": 1}`` (``flat`` /
``unflat``).

Before the teacher family, the record was one ``progress.json`` for the whole
device, with no learners. It goes on being used while nobody is learning on
the device ("it's Sofie's turn"). The first time someone is, it is moved into
their part of the learners file (``migrate``) - merged with what is already
there, the furthest any course has come winning - and the old file is kept
beside it as ``progress.json.moved``, so nothing is lost.
"""
import json
import time
from pathlib import Path
from typing import List, Optional, Tuple

from ovos_teacher_core.progress import Progress

TEACHER_ID = "music"
WEEK = 7 * 24 * 3600


class MusicProgress(Progress):
    """The shared learners file, with the music teacher's part in its own
    shape. Other teachers' parts (school time asks what is due for each) are
    read the usual way."""

    def state(self, learner: dict, teacher: str, engine: str) -> dict:
        if teacher != TEACHER_ID:
            return super().state(learner, teacher, engine)
        return mine(learner, create=True).setdefault("courses", {}).setdefault(engine, {"done": 0})

    def due(self, learner, teacher, now: Optional[float] = None) -> List[Tuple[str, str]]:
        if teacher != TEACHER_ID:
            return super().due(learner, teacher, now)
        return []                       # a course goes on from where you are; nothing comes due

    def tried(self, learner, teacher, engine) -> int:
        if teacher != TEACHER_ID:
            return super().tried(learner, teacher, engine)
        return int(((mine(learner).get("courses") or {}).get(engine) or {}).get("done", 0))


def mine(learner: Optional[dict], create: bool = False) -> dict:
    if learner is None:
        return {}
    if create:
        return learner.setdefault("teachers", {}).setdefault(TEACHER_ID, {})
    return ((learner.get("teachers") or {}).get(TEACHER_ID)) or {}


def flat(record: dict) -> dict:
    """The learner's part as the flat record the skill has always used."""
    out = {}
    if record.get("instrument"):
        out["instrument"] = record["instrument"]
    for course, st in (record.get("courses") or {}).items():
        out[f"done_{course}"] = int(st.get("done", 0))
    for key, value in (record.get("other") or {}).items():
        out.setdefault(key, value)
    return out


def unflat(data: dict, record: dict, now: Optional[float] = None) -> dict:
    """The flat record put back into the learner's part; a course whose step
    changed is seen now."""
    now = int(now or time.time())
    record["instrument"] = data.get("instrument") or record.get("instrument")
    if not record["instrument"]:
        record.pop("instrument")
    courses = record.setdefault("courses", {})
    other = {}
    for key, value in data.items():
        if key.startswith("done_"):
            course = key[len("done_"):]
            st = courses.setdefault(course, {"done": 0})
            if int(value) != int(st.get("done", 0)):
                st["last_seen"] = now
            # the furthest it has come, also after the course is begun again
            st["best"] = max(int(st.get("best", 0)), int(st.get("done", 0)), int(value))
            st["done"] = int(value)
        elif key != "instrument":
            other[key] = value
    if other:
        record["other"] = other
    else:
        record.pop("other", None)
    return record


def merged(theirs: dict, old: dict) -> dict:
    """Two flat records as one: the furthest each course has come, and the
    learner's own instrument before the old file's."""
    out = dict(old)
    out.update(theirs)
    for key in set(old) | set(theirs):
        if key.startswith("done_"):
            out[key] = max(int(old.get(key, 0)), int(theirs.get(key, 0)))
    if theirs.get("instrument"):
        out["instrument"] = theirs["instrument"]
    return out


def read_old(path: Path) -> Optional[dict]:
    try:
        data = json.loads(path.read_text())
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def migrate(learner: dict, path: Path, now: Optional[float] = None) -> bool:
    """Move the device's old progress.json into ``learner``'s part (merged),
    and keep the old file as progress.json.moved. True if anything moved."""
    old = read_old(path)
    if old is None:
        return False
    record = mine(learner, create=True)
    unflat(merged(flat(record), old), record, now)
    try:
        path.replace(path.with_name(path.name + ".moved"))
    except OSError:
        pass
    return True


def section(learner: dict, courses: dict, course_name, lesson_labels, title: str, line=None,
            now: Optional[float] = None) -> dict:
    """The staff room's section (ovos-teacher-core docs/staffroom.md): each
    course with how far the learner has come, and the lessons done - the
    scales, chords and songs - by name.

    A topic's bar is where the learner is in the course now; a course gone
    all the way through (``best``) is "good at" even when it is begun again.

    ``courses``: {course: number of lessons}; ``course_name(course)``;
    ``lesson_labels(course, n)``: the names of the first n lessons; ``line``:
    the teacher's renderer's line(), for the boxes, the columns and each
    course's note ("next: the G major scale")."""
    now = now or time.time()
    record = mine(learner)
    topics, strong, week, covered = [], [], [], []
    for course, total in courses.items():
        st = (record.get("courses") or {}).get(course) or {}
        done = min(int(st.get("done", 0)), total)
        best = min(max(int(st.get("best", 0)), done), total)
        if not best:
            continue
        name = course_name(course)
        topic = {"title": name, "step": done, "steps": total, "tried": best, "pct": None,
                 "due": False, "full": best >= total, "last_seen": st.get("last_seen")}
        if line and done < total:
            topic["note"] = line("staff_next", {"what": lesson_labels(course, done + 1)[-1]})
        topics.append(topic)
        if best >= total:
            strong.append(name)
        if st.get("last_seen") and now - st["last_seen"] < WEEK:
            week.append(name)
        covered += [f"{name}: {label}" for label in lesson_labels(course, best)]
    out = {"teacher": TEACHER_ID, "title": title, "made": int(now), "grade": learner.get("grade"),
           "mastered": len(strong), "tried": sum(t["tried"] for t in topics), "pct": None,
           "strong": strong, "this_week": week, "covered": covered, "topics": topics}
    if line:
        out.update({"boxes": [{"value": len(strong), "label": line("staff_box_courses")},
                              {"value": out["tried"], "label": line("staff_box_lessons")}],
                    "step_label": line("staff_step"), "tried_label": line("staff_tried")})
    return out
