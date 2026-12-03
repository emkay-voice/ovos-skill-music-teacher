"""Real sheet music on the screen: a staff with a clef, a key signature, a
time signature, notes and rests - engraved as SVG, so every OVOS screen
shows it.

The symbols are glyphs from Steinberg's Bravura font (SIL Open Font License,
see GLYPHS-OFL.txt), in glyphs.json: the clefs, note heads, flags, rests,
accidentals, dots and time-signature digits.

Spacing is by time (a beat is always as wide in a bar), which reads well for
simple music and lets a cursor run along with the band.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .screen import BAD, DIM, FG, LIT, OK, ROOT, _t
from .theory import LETTER_PC

GLYPHS = json.loads((Path(__file__).parent / "glyphs.json").read_text())

#: the lowest line of each clef's staff, as a diatonic step (octave * 7 + letter; C4 = 28)
BOTTOM = {"treble": 4 * 7 + 2, "bass": 2 * 7 + 4}         # E4, G2
#: where each clef sits (a staff position: 0 = the bottom line, 2 = the next line up ...)
CLEF_AT = {"treble": ("gClef", 2), "bass": ("fClef", 6)}
#: the key signature's sharps and flats in order, as staff positions in the treble clef
SHARP_AT = (8, 5, 9, 6, 3, 7, 4)
FLAT_AT = (4, 7, 3, 6, 2, 5, 1)
SHARP_LETTERS = (3, 0, 4, 1, 5, 2, 6)                     # F C G D A E B
FLAT_LETTERS = (6, 2, 5, 1, 4, 0, 3)                      # B E A D G C F
#: the number of sharps (+) or flats (-) of each major key, by its tonic's pitch class
FIFTHS = {0: 0, 7: 1, 2: 2, 9: 3, 4: 4, 11: 5, 6: 6, 5: -1, 10: -2, 3: -3, 8: -4, 1: -5}
#: what a length is written as: (head, flag/beam count, dotted), longest first
VALUES = [(4.0, ("noteheadWhole", 0, False)), (3.0, ("noteheadHalf", 0, True)), (2.0, ("noteheadHalf", 0, False)),
          (1.5, ("noteheadBlack", 0, True)), (1.0, ("noteheadBlack", 0, False)), (0.75, ("noteheadBlack", 1, True)),
          (0.5, ("noteheadBlack", 1, False)), (0.25, ("noteheadBlack", 2, False))]
RESTS = [(4.0, "restWhole"), (2.0, "restHalf"), (1.0, "restQuarter"), (0.5, "rest8th"), (0.25, "rest16th")]
#: the names of the lengths (for the lessons), by beats
VALUE_NAMES = {4.0: "whole", 2.0: "half", 1.0: "quarter", 0.5: "eighth", 0.25: "sixteenth"}


def fifths(tonic: int, minor: bool = False) -> int:
    """Sharps (+) or flats (-) in the key signature."""
    return FIFTHS[(tonic + (3 if minor else 0)) % 12]


def key_letters(f: int) -> dict:
    """{letter: +1 / -1} the key signature changes."""
    if f >= 0:
        return {letter: 1 for letter in SHARP_LETTERS[:f]}
    return {letter: -1 for letter in FLAT_LETTERS[:-f]}


def spell(pitch: int, f: int, tonic: int | None = None, minor: bool = False) -> tuple[int, int]:
    """(letter 0-6 from C, accidental -1/0/+1) for a MIDI pitch in a key with `f` fifths."""
    pc = pitch % 12
    sig = key_letters(f)
    for letter in range(7):                                       # in the key
        if (LETTER_PC[letter] + sig.get(letter, 0)) % 12 == pc:
            return letter, sig.get(letter, 0)
    if minor and tonic is not None and pc == (tonic - 1) % 12:     # a minor key's raised seventh
        tl = next(L for L in range(7) if (LETTER_PC[L] + sig.get(L, 0)) % 12 == tonic % 12)
        letter = (tl - 1) % 7
        return letter, (pc - LETTER_PC[letter] + 6) % 12 - 6
    for letter in range(7):                                       # a natural against the key
        if LETTER_PC[letter] == pc:
            return letter, 0
    if -1 <= f <= 1:                                              # near C: as they are usually written
        return {1: (0, 1), 3: (2, -1), 6: (3, 1), 8: (4, 1), 10: (6, -1)}[pc]
    if f >= 0:                                                    # a sharp: the letter below raised
        return next(L for L in range(7) if (LETTER_PC[L] + 1) % 12 == pc), 1
    return next(L for L in range(7) if (LETTER_PC[L] - 1) % 12 == pc), -1


def diatonic(pitch: int, letter: int, acc: int) -> int:
    natural = pitch - acc
    return (natural // 12 - 1) * 7 + letter


def clef_for(pitches: list[int]) -> str:
    """Treble, unless the music is mostly below middle C."""
    if not pitches:
        return "treble"
    low = sum(1 for p in pitches if p < 60)
    return "bass" if low > len(pitches) / 2 else "treble"


def split(length: float) -> list[tuple[float, tuple]]:
    """A length as written values, tied: 2.5 -> half + eighth."""
    out = []
    left = round(length * 4) / 4
    while left > 1e-6:
        for v, how in VALUES:
            if v <= left + 1e-6:
                out.append((v, how))
                left -= v
                break
        else:
            break
    return out


@dataclass
class Placed:
    """One note or rest as drawn - where it is, to light it."""
    beat: float             # in the bar
    length: float
    x: float
    pos: int | None         # staff position (None: a rest)
    bar: int


class Staff:
    """One line of music: `bars` of (beat in bar, pitch, beats) notes."""

    def __init__(self, bars: list[list], meter: int = 4, tonic: int = 0, minor: bool = False,
                 clef: str | None = None, sp: float = 24.0):
        self.bars = bars
        self.meter = meter
        self.tonic, self.minor = tonic, minor
        self.f = fifths(tonic, minor)
        self.clef = clef or clef_for([p for b in bars for _, p, _ in b])
        self.sp = sp
        self.placed: list[Placed] = []

    # ------------------------------------------------------------ the basics
    def _y(self, pos: float) -> float:
        return self.bottom - pos * self.sp / 2

    def _glyph(self, name: str, x: float, y: float, color: str = FG, size: float = 1.0) -> str:
        k = self.sp / 250 * size
        return f'<path transform="translate({x:.1f},{y:.1f}) scale({k:.4f},{-k:.4f})" d="{GLYPHS[name]["d"]}" fill="{color}"/>'

    def _w(self, name: str) -> float:
        return GLYPHS[name]["adv"] * self.sp / 250

    def header_width(self, time: bool = True) -> float:
        sp = self.sp
        return sp * 3.6 + abs(self.f) * sp * 1.05 + (sp * 2.4 if time else 0)

    # ------------------------------------------------------------ drawing
    def draw(self, left: float, top: float, width: float, now: float | None = None, marks: dict | None = None,
             chords: list | None = None, time: bool = True, color_of=None) -> list[str]:
        """The staff from `left` at `top` (its top line), `width` wide. `now`: the
        beat being played, counted from the first bar (lit, with a cursor);
        `marks`: {(bar, beat): "ok"/"bad"/"root"} to colour notes; `chords`:
        a chord symbol per bar, written above it."""
        sp = self.sp
        self.top = top
        self.bottom = top + 4 * sp
        self.placed = []
        out = []
        for i in range(5):
            y = top + i * sp
            out.append(f'<line x1="{left:.1f}" y1="{y:.1f}" x2="{left + width:.1f}" y2="{y:.1f}" '
                       f'stroke="{DIM}" stroke-width="{max(1.5, sp / 14):.1f}"/>')
        # clef, key, time
        name, at = CLEF_AT[self.clef]
        x = left + sp * 0.6
        out.append(self._glyph(name, x, self._y(at)))
        x += sp * 3.0
        shift = 0 if self.clef == "treble" else -2
        for i in range(abs(self.f)):
            pos = (SHARP_AT if self.f > 0 else FLAT_AT)[i] + shift
            out.append(self._glyph("accidentalSharp" if self.f > 0 else "accidentalFlat", x, self._y(pos)))
            x += sp * 1.05
        if time:
            x += sp * 0.3
            for digit, pos in ((str(self.meter), 6), ("4", 2)):
                out.append(self._glyph(f"timeSig{digit}", x, self._y(pos)))
            x += sp * 2.1
        start = x
        bar_w = (left + width - start) / max(1, len(self.bars))
        self.bar_x = [start + i * bar_w for i in range(len(self.bars))]
        self.bar_w = bar_w
        self.events = [self._events(notes) for notes in self.bars]
        self.layout = [self._space(b, ev) for b, ev in enumerate(self.events)]
        for i in range(1, len(self.bars) + 1):                    # bar lines
            bx = start + i * bar_w
            out.append(f'<line x1="{bx:.1f}" y1="{top:.1f}" x2="{bx:.1f}" y2="{self.bottom:.1f}" '
                       f'stroke="{DIM}" stroke-width="{max(2, sp / 10):.1f}"/>')
        if now is not None:                                       # the cursor
            cx = self.x_of(now)
            out.insert(0, f'<rect x="{cx - sp * 0.4:.1f}" y="{top - sp * 2.5:.1f}" width="{sp * 0.8:.1f}" '
                          f'height="{sp * 9:.1f}" rx="{sp * 0.4:.1f}" fill="{LIT}" opacity="0.18"/>')
        for b in range(len(self.bars)):
            out += self._bar(b, self.events[b], now, marks or {}, color_of)
            if chords and b < len(chords) and chords[b]:
                out.append(_t(self.bar_x[b] + sp * 1.2, top - sp * 1.8, chords[b], int(sp * 1.25), ROOT,
                              "bold", anchor="start"))
        return out

    def x_of(self, beat: float) -> float:
        """Where `beat` (from the first bar) is drawn."""
        b = min(len(self.bars) - 1, max(0, int(beat // self.meter)))
        t = beat - b * self.meter
        pts = self.layout[b]
        for (b0, x0), (b1, x1) in zip(pts, pts[1:]):
            if b0 <= t <= b1:
                return x0 + (x1 - x0) * ((t - b0) / (b1 - b0) if b1 > b0 else 0)
        return pts[-1][1]

    def _events(self, notes: list) -> list:
        """The bar as written: (beat, length, pitch or None for a rest, tied from the one before)."""
        events = []
        t = 0.0
        notes = sorted(notes)
        for i, (beat, pitch, length) in enumerate(notes):
            if beat > t + 0.2:
                events += self._rests(t, beat)
            nxt = notes[i + 1][0] if i + 1 < len(notes) else self.meter
            # a note played a little short (legato) is written to the next one
            length = nxt - beat if 0 <= nxt - beat - length < 0.25 else round(length * 4) / 4
            length = max(0.25, min(length, self.meter - beat))
            at = beat
            for v, _ in split(length):
                events.append((at, v, pitch, at > beat))
                at += v
            t = max(t, beat + length)
        if t < self.meter - 1e-6:
            events += self._rests(t, self.meter, whole=not notes)
        return events

    def _space(self, b: int, events: list) -> list:
        """Where each event of bar `b` goes: longer ones get more room, but not in proportion."""
        sp = self.sp
        x0 = self.bar_x[b] + sp * 1.4
        inner = self.bar_w - sp * 2.2
        starts = sorted({e[0] for e in events})
        if not starts:
            return [(0.0, x0), (float(self.meter), x0 + inner)]
        if len(events) == 1:                         # a bar of one note (or rest): in the middle
            return [(0.0, x0 + inner / 2 - sp * 0.6), (float(self.meter), x0 + inner)]
        bounds = starts + [float(self.meter)]
        weights = [max(0.45, (bounds[i + 1] - bounds[i]) ** 0.5) for i in range(len(starts))]
        total = sum(weights)
        pts, x = [], x0
        for st, w in zip(starts, weights):
            pts.append((st, x))
            x += w / total * inner
        pts.append((float(self.meter), x0 + inner))
        if pts[0][0] > 0:
            pts.insert(0, (0.0, x0))
        return pts

    def _bar(self, b: int, events: list, now, marks: dict, color_of) -> list[str]:
        sp = self.sp
        out = []
        sig = key_letters(self.f)
        altered: dict[int, int] = {}                  # accidentals so far in this bar, by diatonic step
        heads = []
        for beat, length, pitch, tied in events:
            x = self.x_of(b * self.meter + beat)
            lit = now is not None and b * self.meter + beat <= now < b * self.meter + beat + length
            mark = marks.get((b, beat))
            color = {"ok": OK, "bad": BAD, "root": ROOT, "lit": LIT}.get(mark) or (LIT if lit else FG)
            if color_of and pitch is not None:
                color = color_of(b, beat, pitch) or color
            if pitch is None:
                name = "restWhole" if length >= self.meter - 1e-6 else \
                    next((n for v, n in RESTS if abs(v - length) < 1e-6), "restQuarter")
                pos = 6 if name == "restWhole" else 4
                out.append(self._glyph(name, x - self._w(name) / 2, self._y(pos), DIM if not lit else LIT))
                self.placed.append(Placed(beat, length, x, None, b))
                continue
            letter, acc = spell(pitch, self.f, self.tonic, self.minor)
            pos = diatonic(pitch, letter, acc) - BOTTOM[self.clef]
            head, flags, dot = dict(VALUES)[length]
            hw = self._w(head)
            hx = x - hw / 2
            step = diatonic(pitch, letter, acc)
            shown = altered.get(step, sig.get(letter, 0))
            if acc != shown and not tied:
                acc_name = {1: "accidentalSharp", -1: "accidentalFlat", 0: "accidentalNatural"}[acc]
                out.append(self._glyph(acc_name, hx - sp * 1.25, self._y(pos), color))
                altered[step] = acc
            for lp in range(-2, pos - 1, -2) if pos <= -2 else range(10, pos + 1, 2) if pos >= 10 else []:
                ly = self._y(lp)
                out.append(f'<line x1="{hx - sp * 0.4:.1f}" y1="{ly:.1f}" x2="{hx + hw + sp * 0.4:.1f}" '
                           f'y2="{ly:.1f}" stroke="{DIM}" stroke-width="{max(1.5, sp / 14):.1f}"/>')
            out.append(self._glyph(head, hx, self._y(pos), color))
            if dot:
                dy = self._y(pos + (1 if pos % 2 == 0 else 0))
                out.append(self._glyph("augmentationDot", hx + hw + sp * 0.35, dy, color))
            if tied and heads and heads[-1]["pitch"] == pitch:
                prev = heads[-1]
                up = pos >= 4
                y = self._y(pos) + (sp * 0.7 if not up else -sp * 0.7)
                ctrl = y + (sp * 0.9 if not up else -sp * 0.9)
                out.append(f'<path d="M{prev["x"] + prev["w"]:.1f},{y:.1f} Q{(prev["x"] + hx) / 2 + prev["w"] / 2:.1f},'
                           f'{ctrl:.1f} {hx:.1f},{y:.1f}" stroke="{color}" stroke-width="{sp / 9:.1f}" fill="none"/>')
            heads.append({"x": hx, "w": hw, "pos": pos, "flags": flags, "beat": beat, "length": length,
                          "stem": head != "noteheadWhole", "color": color, "pitch": pitch})
            self.placed.append(Placed(beat, length, x, pos, b))
        out += self._stems(heads)
        return out

    def _rests(self, start: float, end: float, whole: bool = False) -> list:
        if whole:
            return [(start, float(self.meter), None, False)]
        out = []
        t = start
        while t < end - 1e-6:
            for v, _ in RESTS:
                if v > end - t + 1e-6 or v >= 4.0:
                    continue
                if abs((t / v) - round(t / v)) < 1e-6 or v <= 0.25:   # a rest starts on its own beat
                    out.append((t, v, None, False))
                    t += v
                    break
            else:
                break
        return out

    def _stems(self, heads: list[dict]) -> list[str]:
        """Stems, flags and beams: short notes in the same beat beamed together."""
        sp = self.sp
        out = []
        groups, cur = [], []
        for h in heads:
            if h["flags"] and cur and int(h["beat"] + 1e-6) == int(cur[-1]["beat"] + 1e-6) and cur[-1]["flags"]:
                cur.append(h)
                continue
            if cur:
                groups.append(cur)
            cur = [h]
        if cur:
            groups.append(cur)
        for g in groups:
            if not g[0]["stem"]:
                continue
            up = sum(h["pos"] for h in g) / len(g) < 4
            if len(g) == 1 or not g[0]["flags"]:
                for h in g:
                    up1 = h["pos"] < 4
                    x = h["x"] + (h["w"] - sp * 0.06 if up1 else sp * 0.06)
                    y0 = self._y(h["pos"])
                    end = min(self._y(4), y0 - sp * 3.5) if up1 else max(self._y(4), y0 + sp * 3.5)
                    out.append(f'<line x1="{x:.1f}" y1="{y0:.1f}" x2="{x:.1f}" y2="{end:.1f}" stroke="{h["color"]}" '
                               f'stroke-width="{sp / 9:.1f}"/>')
                    if h["flags"]:
                        flag = ("flag8th" if h["flags"] == 1 else "flag16th") + ("Up" if up1 else "Down")
                        out.append(self._glyph(flag, x - sp * 0.06, end, h["color"]))
                continue
            ys = [self._y(h["pos"]) for h in g]
            beam_y = (min(ys) - sp * 3.3) if up else (max(ys) + sp * 3.3)
            xs = [h["x"] + (h["w"] - sp * 0.06 if up else sp * 0.06) for h in g]
            for h, x, y in zip(g, xs, ys):
                out.append(f'<line x1="{x:.1f}" y1="{y:.1f}" x2="{x:.1f}" y2="{beam_y:.1f}" stroke="{h["color"]}" '
                           f'stroke-width="{sp / 9:.1f}"/>')
            th = sp * 0.5
            by = beam_y if up else beam_y - th
            out.append(f'<rect x="{xs[0]:.1f}" y="{by:.1f}" width="{xs[-1] - xs[0]:.1f}" height="{th:.1f}" '
                       f'fill="{g[0]["color"]}"/>')
            # the second beam: between sixteenths, a stub for one alone
            y2 = by + (sp * 0.75 if up else -sp * 0.75)
            for i, h in enumerate(g):
                if h["flags"] < 2:
                    continue
                if i + 1 < len(g) and g[i + 1]["flags"] >= 2:
                    x1, x2 = xs[i], xs[i + 1]
                elif i > 0 and g[i - 1]["flags"] >= 2:
                    continue
                elif i > 0:
                    x1, x2 = xs[i] - sp, xs[i]
                else:
                    x1, x2 = xs[i], xs[i] + sp
                out.append(f'<rect x="{x1:.1f}" y="{y2:.1f}" width="{x2 - x1:.1f}" height="{th:.1f}" fill="{h["color"]}"/>')
        return out


# ------------------------------------------------------------------ for the lessons
def single(pitch: int, clef: str, left: float, top: float, width: float, color: str = LIT,
           tonic: int = 0, minor: bool = False, sp: float = 34.0) -> list[str]:
    """One note on a staff - "which note is this?"."""
    st = Staff([[(0.0, pitch, 4.0)]], meter=4, tonic=tonic, minor=minor, clef=clef, sp=sp)
    return st.draw(left, top, width, time=False, color_of=lambda b, beat, p: color)


def staff_position(pitch: int, clef: str, f: int = 0) -> int:
    letter, acc = spell(pitch, f)
    return diatonic(pitch, letter, acc) - BOTTOM[clef]
