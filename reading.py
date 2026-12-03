"""Reading music: the staff, the clefs, how long notes last, rests, time
signatures, dots and ties, sharps and flats, key signatures - and then
reading songs.

A topic is a few pages - a picture of real sheet music, a sentence or two,
and what it sounds like (the notes lit as they are played) - and then a
quiz: notes to read and play on your instrument, or rhythms to clap or play
after a count-in. Each topic is a step of the reading course
(lessons/reading.json); the songs at the end are read from the notes.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field

import numpy as np

from . import hearing as H
from . import instruments as I
from . import notation as N
from . import screen as S
from .exercises import Exercise, Result

CLICK_CHANNEL = 9              # the drum channel: the count-in and a rhythm's clicks
CLICK_HI, CLICK_LO = 76, 77    # high and low wood block
CLAVE = 75
RHYTHM_PITCH = 71              # a rhythm is written on the middle line (B4)


# ------------------------------------------------------------------ a page of a topic
@dataclass
class Page:
    say: str                                       # the dialog
    bars: list = field(default_factory=list)       # what is shown (and played): bars of (beat, pitch, beats)
    meter: int = 4
    clef: str = "treble"
    key: tuple = (0, False)                        # (tonic, minor): the key signature
    labels: bool = False                           # the note names under the notes
    play: bool = True                              # play the notes, lit one by one
    clicks: bool = False                           # with the beat clicked
    band: str | None = None                        # a band style playing along
    time: bool = True                              # show the time signature
    data: dict = field(default_factory=dict)       # for the dialog: "notes" filled in from the bars when asked
    lit: list | None = None                        # notes lit (indexes) on a page not played


def _notes(*pitches, length: float = 1.0, start: float = 0.0, meter: int = 4) -> list:
    """Pitches one after another, `length` beats each, as bars."""
    out, t = [], start
    for p in pitches:
        out.append((t, p, length))
        t += length
    bars = [[] for _ in range(max(1, int(np.ceil(t / meter))))]
    for b, p, d in out:
        bars[int(b // meter)].append((b % meter, p, d))
    return bars


def _rh(pattern: list, pitch: int = RHYTHM_PITCH, meter: int = 4) -> list:
    """A rhythm: [(beats, note?)] as bars on one pitch (False: a rest)."""
    t = 0.0
    bars = []
    for length, sound in pattern:
        b = int(t // meter)
        while len(bars) <= b:
            bars.append([])
        if sound:
            bars[b].append((t - b * meter, pitch, length))
        t += length
    while len(bars) < int(np.ceil(t / meter)):
        bars.append([])
    return bars


C_MAJOR = (60, 62, 64, 65, 67, 69, 71, 72)
TREBLE_LINES = (64, 67, 71, 74, 77)
TREBLE_SPACES = (65, 69, 72, 76)
BASS_LINES = (43, 47, 50, 53, 57)
BASS_SPACES = (45, 48, 52, 55)

TOPICS: dict[str, list[Page]] = {
    "staff": [
        Page("read_staff_1", bars=[[]], play=False, time=False),
        Page("read_staff_2", bars=_notes(*C_MAJOR), time=False),
        Page("read_staff_3", bars=_notes(*reversed(C_MAJOR)), time=False),
    ],
    "treble": [
        Page("read_treble_1", bars=[[(0, 67, 4)]], play=True, time=False, labels=True),
        Page("read_treble_2", bars=_notes(*TREBLE_LINES, length=2.0), time=False, labels=True, data={"notes": None}),
        Page("read_treble_3", bars=_notes(*TREBLE_SPACES, length=2.0), time=False, labels=True, data={"notes": None}),
        Page("read_treble_4", bars=[[(0, 60, 4)]], time=False, labels=True),
    ],
    "bass": [
        Page("read_bass_1", bars=[[(0, 53, 4)]], clef="bass", time=False, labels=True),
        Page("read_bass_2", bars=_notes(*BASS_LINES, length=2.0), clef="bass", time=False, labels=True,
             data={"notes": None}),
        Page("read_bass_3", bars=_notes(*BASS_SPACES, length=2.0), clef="bass", time=False, labels=True,
             data={"notes": None}),
        Page("read_bass_4", bars=[[(0, 60, 4)]], clef="bass", time=False, labels=True),
    ],
    "values": [
        Page("read_values_whole", bars=[[(0, 72, 4)]], clicks=True),
        Page("read_values_half", bars=[[(0, 72, 2), (2, 72, 2)]], clicks=True),
        Page("read_values_quarter", bars=[[(b, 72, 1) for b in range(4)]], clicks=True),
        Page("read_values_eighth", bars=[[(b / 2, 72, 0.5) for b in range(8)]], clicks=True),
        Page("read_values_all", bars=[[(0, 67, 2), (2, 69, 1), (3, 71, 0.5), (3.5, 72, 0.5)], [(0, 72, 4)]],
             clicks=True),
    ],
    "rests": [
        Page("read_rests_1", bars=[[], [(0, 72, 1)], [(0, 72, 1), (2, 72, 1)], [(0, 72, 1), (1.5, 72, 0.5)]],
             play=False),
        Page("read_rests_2", bars=_rh([(1, 1), (1, 0), (1, 1), (1, 0), (2, 1), (2, 0)], 72), clicks=True),
    ],
    "time": [
        Page("read_time_1", bars=_rh([(1, 1)] * 8, 72), clicks=True),
        Page("read_time_4", bars=_notes(64, 64, 65, 67, 67, 65, 64, 62), band="pop"),
        Page("read_time_3", bars=_notes(67, 64, 64, 67, 64, 64, meter=3), meter=3, band="waltz"),
        Page("read_time_2", bars=_notes(72, 67, 72, 67, 64, 67, 60, 60, meter=2), meter=2, band="polka"),
    ],
    "dots": [
        Page("read_dots_1", bars=[[(0, 67, 3), (3, 67, 1)], [(0, 69, 1.5), (1.5, 71, 0.5), (2, 72, 2)]], clicks=True),
        Page("read_dots_2", bars=[[(0, 72, 2), (2, 71, 2)], [(0, 71, 2), (2, 72, 2)]], clicks=True),
    ],
    "accidentals": [
        Page("read_acc_1", bars=[[(0, 65, 2), (2, 66, 2)]], labels=True, time=False),
        Page("read_acc_2", bars=[[(0, 71, 2), (2, 70, 2)]], labels=True, time=False),
        Page("read_acc_3", bars=[[(0, 66, 1), (1, 67, 1), (2, 65, 1), (3, 66, 1)], [(0, 66, 4)]], labels=True),
    ],
    "keys": [
        Page("read_key_1", bars=[[(0, 67, 1), (1, 69, 1), (2, 71, 1), (3, 72, 1)], [(0, 74, 1), (1, 76, 1), (2, 78, 1),
                                                                                    (3, 79, 1)]],
             key=(7, False), labels=True),
        Page("read_key_2", bars=[[(0, 65, 1), (1, 67, 1), (2, 69, 1), (3, 70, 1)], [(0, 72, 1), (1, 74, 1), (2, 76, 1),
                                                                                    (3, 77, 1)]],
             key=(5, False), labels=True),
    ],
}

#: what each topic's quiz is: ("notes", clef, pitches to draw from, key) or ("rhythm", meter, patterns)
QUIZ = {
    "treble": ("notes", "treble", (60, 62, 64, 65, 67, 69, 71, 72, 74, 76, 77), (0, False)),
    "bass": ("notes", "bass", (43, 45, 47, 48, 50, 52, 53, 55, 57, 59, 60), (0, False)),
    "values": ("rhythm", 4, [[(1, 1), (1, 1), (2, 1)], [(2, 1), (1, 1), (1, 1)], [(1, 1), (0.5, 1), (0.5, 1), (2, 1)]]),
    "rests": ("rhythm", 4, [[(1, 1), (1, 0), (1, 1), (1, 1)], [(1, 1), (1, 1), (1, 0), (1, 1)]]),
    "time": ("rhythm", 3, [[(1, 1), (1, 1), (1, 1), (2, 1), (1, 1)], [(2, 1), (1, 1), (3, 1)]]),
    "dots": ("rhythm", 4, [[(3, 1), (1, 1)], [(1.5, 1), (0.5, 1), (2, 1)]]),
    "accidentals": ("notes", "treble", (66, 70, 61, 63, 68, 73), (0, False)),
    "keys": ("notes", "treble", (67, 71, 74, 66, 78, 69), (7, False)),
}
QUIZ_NOTES = 5


def quiz(topic: str, inst: I.Instrument, words, rng: random.Random | None = None) -> list[Exercise]:
    q = QUIZ.get(topic)
    if not q:
        return []
    rng = rng or random.Random()
    if q[0] == "notes":
        _, clef, pool, (tonic, minor) = q
        picks = rng.sample(list(pool), min(QUIZ_NOTES, len(pool)))
        return [ReadNoteExercise(inst, words, p, clef, tonic, minor) for p in picks]
    _, meter, patterns = q
    return [RhythmExercise(inst, words, p, meter) for p in patterns]


# ------------------------------------------------------------------ reading a note
class ReadNoteExercise(Exercise):
    """One note on the staff: play it."""
    kind = "read_note"

    example_first = False              # it's for reading - the sound would give it away

    def __init__(self, inst, words, pitch: int, clef: str, tonic: int = 0, minor: bool = False):
        super().__init__(inst, words)
        self.pitch = pitch
        self.clef = clef
        self.tonic, self.minor = tonic, minor
        self.shown_name = False

    def asked(self):
        # guitar and bass sound an octave below what is written; the note's name is what counts
        return [self.pitch - (12 if self.inst.fretted else 0)]

    def labels(self):
        return [self.name()]

    def name(self) -> str:
        letter, acc = N.spell(self.pitch, N.fifths(self.tonic, self.minor), self.tonic, self.minor)
        return self.w.written((letter, acc))

    def view(self, status="", status_kind="", title=""):
        color = {"ok": S.OK, "bad": S.BAD}.get(status_kind, S.LIT)
        st = N.Staff([[(0.0, self.pitch, 4.0)]], 4, self.tonic, self.minor, clef=self.clef, sp=40)
        parts = st.draw(300, 470, 480, time=False, color_of=lambda b, beat, p: color)
        heading = self.name() if status_kind in ("ok", "bad") or self.shown_name else "?"
        return S.page(parts, title or self.w.names.get("reading", ""), heading, status, status_kind)

    def explain(self):
        return "read_note", {}

    def check(self, heard) -> Result:
        if heard.empty:
            return Result(False, "nothing", nothing=True)
        if heard.keys:
            played = [n for _, _, n in H.notes_from_keys(heard.keys)]
        else:
            x, sr = heard.audio
            played = [n for _, _, n in H.notes(x, sr, low=self.inst.tuning[0] if self.inst.fretted else 21)]
        if not played:
            return Result(False, "nothing", nothing=True)
        want = self.pitch % 12
        if any(n % 12 == want for n in played[:2]):
            return Result(True, "right", marks=[True])
        self.marks = [False]
        return Result(False, "read_wrong", {"played": self.w.note_spoken(played[0], self.minor)}, [False])


# ------------------------------------------------------------------ reading a rhythm
#: an onset counts as on time within this much of a beat (or this many seconds, whichever is more)
ON_TIME_BEATS = 0.22
ON_TIME_SECONDS = 0.09


class RhythmExercise(Exercise):
    """A bar or two of rhythm: clap it (or play any note) after a bar counted in."""
    kind = "rhythm"

    def __init__(self, inst, words, pattern: list, meter: int = 4):
        super().__init__(inst, words)
        self.pattern = pattern
        self.meter = meter
        self.bars = _rh(pattern, meter=meter)
        self.onsets = []
        t = 0.0
        for length, sound in pattern:
            if sound:
                self.onsets.append(t)
            t += length
        self.length = t
        self.marks = None

    def asked(self):
        return [RHYTHM_PITCH] * len(self.onsets)

    def labels(self):
        return []

    def view(self, status="", status_kind="", title="", now: float | None = None):
        st = N.Staff(self.bars, self.meter, sp=30)
        marks = {}
        if self.playing is not None:                   # the note sounding now
            starts = [(b, beat) for b, bar in enumerate(self.bars) for beat, _, _ in sorted(bar)]
            if self.playing < len(starts):
                marks[starts[self.playing]] = "lit"
        if self.marks:
            i = 0
            for b, bar in enumerate(self.bars):
                for beat, _, _ in sorted(bar):
                    if i < len(self.marks):
                        marks[(b, beat)] = "ok" if self.marks[i] else "bad"
                    i += 1
        parts = st.draw(60, 480, 960, now=now, marks=marks)
        return S.page(parts, title or self.w.names.get("reading", ""), self.w.names.get("rhythm", ""), status,
                      status_kind)

    def explain(self):
        return "read_rhythm", {}

    def count_in(self, tempo: int) -> list:
        """A bar of clicks before you start: the first one higher."""
        beat = 60.0 / tempo
        return [["note", round(i * beat, 3), CLICK_CHANNEL, CLICK_HI if i == 0 else CLICK_LO, 100, 0.1]
                for i in range(self.meter)]

    def count_in_seconds(self, tempo: int) -> float:
        return self.meter * 60.0 / tempo

    def example(self, tempo: int = 84) -> list:
        beat = 60.0 / tempo
        ev = self.count_in(tempo)
        start = self.count_in_seconds(tempo)
        ev += [["note", round(start + t * beat, 3), CLICK_CHANNEL, CLAVE, 110, 0.1] for t in self.onsets]
        return ev

    def example_seconds(self, tempo: int = 84) -> float:
        return self.count_in_seconds(tempo) + self.length * 60.0 / tempo + 0.6

    def onset_times(self, tempo: int = 84) -> list[float]:
        return [self.count_in_seconds(tempo) + o * 60.0 / tempo for o in self.onsets]

    tempo = 84

    def check(self, heard) -> Result:
        if heard.empty:
            return Result(False, "nothing", nothing=True)
        beat = 60.0 / self.tempo
        if heard.keys:
            times = [s for s, _, _ in H.notes_from_keys(heard.keys)]
        else:
            x, sr = heard.audio
            times = onset_times(x, sr)
        played = match(self.onsets, times, beat, self.count_in_seconds(self.tempo), self.meter)
        if played is None:
            return Result(False, "nothing", nothing=True)
        self.marks = [m == "ok" for m in played]
        if all(m == "ok" for m in played):
            return Result(True, "right", marks=self.marks)
        i = next(i for i, m in enumerate(played) if m != "ok")
        say = {"early": "rhythm_early", "late": "rhythm_late", "missing": "rhythm_missing"}[played[i]]
        return Result(False, say, {"n": i + 1}, self.marks)


def onset_times(x, sr: int) -> list[float]:
    """When something was hit (clapped, played), in seconds from the start of the sound."""
    from ovos_skill_jamband import analyse as A
    x = A._mono(np.asarray(x, dtype=float))
    if len(x) < sr // 4:
        return []
    spec = A._spectrogram(x)
    env = A.loudness_onsets(spec)
    if not len(env) or env.max() <= 0:
        return []
    fps = sr / A.HOP
    thr = env.max() * 0.22
    gap = int(0.09 * fps)
    out, last = [], -gap
    for i in range(1, len(env) - 1):
        if env[i] >= thr and env[i] >= env[i - 1] and env[i] >= env[i + 1] and i - last >= gap:
            out.append(i / fps)
            last = i
    return out


def match(expected: list[float], times: list[float], beat: float, count_in: float,
          meter: int = 4) -> list[str] | None:
    """How the hits `times` (seconds) fit the rhythm `expected` (beats from its start):
    each note "ok", "early", "late" or "missing" - None when nothing was heard.

    Where the rhythm starts: a beat after the last click of the count-in, when
    the clicks were heard too (through the microphone); else the first hit is
    taken as the first note."""
    if not times or not expected:
        return None
    tol = max(ON_TIME_BEATS * beat, ON_TIME_SECONDS)
    want = [e * beat for e in expected]
    clicks = _count_in([t for t in times if t <= count_in + 0.8], beat, meter)
    if clicks is not None:
        shift = clicks + beat
        hits = [t for t in times if t > clicks + beat * 0.5]
        if not hits:
            return None
        return _align(want, [t - shift for t in hits], tol)[1]
    best = None
    for first in times[:3]:
        shift = first - want[0]
        score, marks = _align(want, [t - shift for t in times if t >= first - 1e-6], tol)
        if best is None or score > best[0]:
            best = (score, marks)
    return best[1]


def _count_in(times: list[float], beat: float, meter: int) -> float | None:
    """The last click of a count-in heard among `times`: `meter` hits a beat apart."""
    for i in range(len(times) - meter + 1):
        run = times[i:i + meter]
        gaps = np.diff(run)
        if np.all(np.abs(gaps - beat) < beat * 0.12):
            return run[-1]
    return None


def _align(want: list[float], hits: list[float], tol: float) -> tuple[int, list[str]]:
    """The best way to pair the notes with the hits, in order (a hit can be
    left over, a note can be missing): on time scores 2, near 1."""
    n, m = len(want), len(hits)
    NEG = -10 ** 9
    dp = [[NEG] * (m + 1) for _ in range(n + 1)]
    how = [[None] * (m + 1) for _ in range(n + 1)]
    for j in range(m + 1):
        dp[0][j] = 0
    for i in range(1, n + 1):
        for j in range(m + 1):
            best, step = dp[i - 1][j], ("missing", j)               # note i missing
            if j > 0 and dp[i][j - 1] > best:                        # hit j left over
                best, step = dp[i][j - 1], ("skip", j - 1)
            if j > 0:
                d = hits[j - 1] - want[i - 1]
                if abs(d) <= tol * 2.5:
                    v = dp[i - 1][j - 1] + (2 if abs(d) <= tol else 1)
                    if v > best:
                        best, step = v, ("early" if d < -tol else "late" if d > tol else "ok", j - 1)
            dp[i][j], how[i][j] = best, step
    marks, i, j = [], n, m
    while i > 0:
        kind, pj = how[i][j]
        if kind == "skip":
            j = pj
            continue
        marks.append(kind)
        if kind != "missing":
            j = pj
        i -= 1
    return dp[n][m], marks[::-1]
