"""Ear training: is the second note higher or lower, is a chord major or
minor - answered by voice - and short tunes played back on your instrument,
with nothing on the screen to give them away."""
from __future__ import annotations

import random

from . import screen as S
from .exercises import CHANNEL, PhraseExercise

QUESTIONS = 6            # a quiz answered by voice: this many questions
PLAYBACKS = 4            # tunes to play back in one lesson
SCALE = (0, 2, 4, 5, 7, 9, 11, 12)


def updown(rng: random.Random, close: bool = False) -> tuple[int, int, str]:
    """Two notes, and the answer: "higher", "lower" or "same"."""
    a = rng.randint(55, 72)
    if rng.random() < 0.15:
        return a, a, "same"
    step = rng.randint(1, 2 if close else 7) * rng.choice((1, -1))
    return a, a + step, "higher" if step > 0 else "lower"


def majmin(rng: random.Random) -> tuple[list[int], str]:
    root = rng.randint(55, 64)
    minor = rng.random() < 0.5
    return [root, root + (3 if minor else 4), root + 7], "minor" if minor else "major"


def question_events(kind: str, notes, beat: float = 0.7) -> tuple[list, float]:
    """What to play for a question, and how long it takes."""
    ev = [["program", 0, CHANNEL, 0]]
    if kind == "updown":
        a, b = notes
        ev += [["note", 0.0, CHANNEL, a, 95, beat * 0.9], ["note", beat, CHANNEL, b, 95, beat * 0.9]]
        return ev, 2 * beat + 0.5
    # a chord: struck together, then broken, then together again
    t = 0.0
    ev += [["note", t, CHANNEL, n, 85, 1.2] for n in notes]
    t += 1.4
    for i, n in enumerate(notes):
        ev.append(["note", t + i * 0.4, CHANNEL, n, 85, 0.4])
    t += len(notes) * 0.4 + 0.2
    ev += [["note", t, CHANNEL, n, 85, 1.2] for n in notes]
    return ev, t + 1.5


class PlaybackExercise(PhraseExercise):
    """A few notes played to you - play them back. The screen doesn't show
    them until you've got them (or asked to see them)."""
    kind = "playback"

    def __init__(self, inst, words, notes: list[int]):
        tune = [(i * 1.0, p, 1.0) for i, p in enumerate(notes)]
        super().__init__(inst, words, tune, False, words.names.get("ear", ""), 1, 1, notes[0] % 12)
        self.revealed = False

    def view(self, status="", status_kind="", title=""):
        if self.revealed or status_kind == "ok":
            return super().view(status, status_kind, title)
        labels = ["?"] * len(self.notes)
        parts = S.text_lines(["♪ " * len(self.notes)], y=560, size=120) + S.note_row(labels, self.marks)
        return S.page(parts, title or self.title, "?", status, status_kind)

    def explain(self):
        return "ear_playback", {"count": len(self.notes)}


def playbacks(inst, words, n: int, rng: random.Random) -> list[PlaybackExercise]:
    """Tunes of `n` notes from a major scale, in steps or small jumps, in the instrument's range."""
    base = 60 if not inst.fretted else (48 if inst.name == "guitar" else 36)
    out = []
    for _ in range(PLAYBACKS):
        i = rng.randint(0, 4)
        idx = [i]
        for _ in range(n - 1):
            i = max(0, min(len(SCALE) - 1, i + rng.choice((-2, -1, 1, 2))))
            idx.append(i)
        out.append(PlaybackExercise(inst, words, [base + SCALE[k] for k in idx]))
    return out
