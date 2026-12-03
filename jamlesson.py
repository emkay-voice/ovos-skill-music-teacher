"""Playing with the band: ovos-skill-jamband's jam, with the teacher on top.

Two kinds:

  - along: a song you learnt, played whole with the band (twice round).
    The screen shows what to play in each bar - the chord chart, the
    melody's keys, the bass note - as the bar comes.

  - improvise: learning to jam. The band plays a style in a key; you get
    the scale that fits (the screen lights it on your instrument, the notes
    of the chord the band plays brighter). Then you take turns, four bars
    each: the band (an instrument solos, to give you ideas), then you.
    While it is your turn the band drops back, and the teacher listens:
    how many of your notes were in the scale, and whether you landed on the
    chord's notes - and says a word about it.

Your own instrument never plays in the band.
"""
from __future__ import annotations

import threading
import time

from ovos_skill_jamband.jam import Jam, State
from ovos_skill_jamband.music import Chord as BandChord
from ovos_skill_jamband.music import Key
from ovos_skill_jamband.styles import STYLES

from . import hearing as H
from . import instruments as I
from . import screen as S
from .exercises import ChordExercise
from .theory import Chord, Scale

TURN = 4                        # bars each, the band and you
ROUNDS_ALONG = 3                # a song played whole this many times -
SPEED_UP = 0.1                  # slowly first, then this much faster each time round
#: the scale to jam with, by the style (and the key's mode)
JAM_SCALE = {"blues": "blues", "rock": "minor_pentatonic", "funk": "dorian", "swing": "major_pentatonic",
             "pop": "major_pentatonic", "disco": "dorian", "reggae": "major_pentatonic", "bossa": "major",
             "tango": "harmonic_minor", "waltz": "major", "viennese_waltz": "major", "polka": "major_pentatonic",
             "march": "major", "country": "major_pentatonic", "quadrille": "major", "chacha": "dorian",
             "salsa": "major", "rumba": "harmonic_minor"}
#: a style's own scale (jamband's names), for a style not above
BAND_SCALE = {"major_pent": "major_pentatonic", "minor_pent": "minor_pentatonic", "harmonic": "harmonic_minor"}
#: who plays instead of you, and who solos to give you ideas
SOLOIST = {"piano": "sax", "guitar": "piano", "bass": "piano", "voice": "piano"}
PART = {"piano": "piano", "guitar": "guitar", "bass": "bass", "voice": "lead"}


def scale_for(style: str, key: Key, inst_name: str) -> Scale:
    kind = JAM_SCALE.get(style)
    if not kind:
        own = STYLES[style].scale if style in STYLES else "major_pent"
        kind = BAND_SCALE.get(own, own)
        if kind not in ("major", "minor", "harmonic_minor", "dorian", "mixolydian", "major_pentatonic",
                        "minor_pentatonic", "blues"):
            kind = "major_pentatonic"
    if key.minor and kind in ("major_pentatonic", "major"):
        kind = "minor_pentatonic" if kind == "major_pentatonic" else "minor"
    if not key.minor and kind in ("dorian", "harmonic_minor"):
        kind = "mixolydian" if kind == "dorian" else "major"
    if inst_name == "bass" and kind == "major":
        kind = "major_pentatonic"
    # a blues in a major key is played with the minor blues scale of its tonic: that is the sound
    return Scale(key.tonic, kind)


class BandLesson:
    def __init__(self, send, source: str, latency: float, inst: I.Instrument | None, words, ear=None,
                 on_feedback=None, on_screen=None, on_end=None, on_beat=None):
        self.send = send
        self.source = source
        self.latency = latency
        self.inst = inst
        self.w = words
        self.ear = ear
        self.on_feedback = on_feedback          # (dialog, data): a word from the teacher
        self.on_screen = on_screen              # (svg data url)
        self.on_end = on_end
        self.on_beat = on_beat                  # (bar, beat): a demo's beat, as it comes
        self.notation = False                   # a song along: shown as sheet music, a cursor on the beat
        self.jam: Jam | None = None
        self.mode = ""
        self.scale: Scale | None = None
        self.song = None
        self.rounds_bars = 0
        self.round_bars = 1
        self.rounds = ROUNDS_ALONG
        self.speed_up = SPEED_UP
        self.base_tempo = 84
        self.keys_seen = False                  # a MIDI keyboard played: the band needn't drop back
        self.listening = False
        self.turns: list[dict] = []             # how each of your turns went
        self._lock = threading.Lock()

    # ------------------------------------------------------------ starting
    def _band_parts(self, style) -> list[str]:
        mine = PART[self.inst.name] if self.inst else ""
        parts = [p for p in style.band if p != mine]
        if "drums" not in parts:
            parts.insert(0, "drums")
        return parts

    def along(self, song, tempo: int | None = None, rounds: int = ROUNDS_ALONG, faster: bool = True):
        """The song with the band, three times round (`rounds`), a little faster each time."""
        self.mode, self.song = "along", song
        style = STYLES.get(song.style, STYLES["pop"])
        parts = self._band_parts(style)
        lead = "strings" if self.inst.name == "piano" else "piano"
        # the melody is played by someone else too: something to follow
        self.base_tempo = tempo or max(66, style.tempo - 24)
        st = State(style=style, key=song.key, tempo=self.base_tempo, parts=parts,
                   chords=list(song.chords), key_chosen=True, tempo_chosen=True, melody=song.mel, lead=lead)
        self.round_bars = max(len(song.chords), song.mel.bars)
        self.rounds = max(1, rounds)
        self.speed_up = SPEED_UP if faster else 0.0
        self.rounds_bars = self.rounds * self.round_bars
        self._start(st)

    def demo(self, style_name: str, key: Key | None = None, bars: int = 8, tempo: int | None = None):
        """The whole band playing a style for a few bars - to hear what it is."""
        self.mode = "demo"
        style = STYLES[style_name]
        self.rounds_bars = bars
        st = State(style=style, key=key or style.key, tempo=tempo or style.tempo, parts=list(style.band),
                   key_chosen=True, tempo_chosen=True)
        self._start(st)

    def improvise(self, style_name: str, key: Key, tempo: int | None = None):
        self.mode = "improvise"
        style = STYLES.get(style_name, STYLES["blues"])
        self.scale = scale_for(style.name, key, self.inst.name)
        st = State(style=style, key=key, tempo=tempo or max(72, style.tempo - 12),
                   parts=self._band_parts(style), key_chosen=True, tempo_chosen=True)
        self._start(st)

    def _start(self, st: State):
        self.jam = Jam(self.send, self.source, self.latency, on_bar=self._on_bar, state=st,
                       on_end=self._ended)
        self.jam.start()

    def stop(self):
        jam, self.jam = self.jam, None
        if self.ear:
            self.ear.cancelled.set()
        if jam:
            jam.stop()

    def faster(self, factor: float):
        """"Faster" / "slower" while playing: from now on, and the rounds to come too."""
        jam = self.jam
        if jam:
            self.base_tempo = max(50, round(self.base_tempo * factor))
            jam.change(tempo=max(50, min(220, round(jam.state.tempo * factor))))

    def finish(self):
        if self.jam:
            self.jam.finish()

    @property
    def running(self) -> bool:
        return bool(self.jam and self.jam.running)

    def _ended(self):
        self.jam = None
        if self.on_end:
            self.on_end(self)

    # ------------------------------------------------------------ each bar
    def your_turn(self, bar: int) -> bool:
        return self.mode == "improvise" and (bar // TURN) % 2 == 1

    def _on_bar(self, bar, chord, next_chord):
        jam = self.jam
        if not jam:
            return
        if self.mode == "demo":
            if bar >= self.rounds_bars:
                jam.finish()
            elif self.on_beat:
                threading.Thread(target=self._beats, args=(bar, jam), daemon=True).start()
            return
        if self.mode == "along":
            if bar >= self.rounds_bars:
                jam.finish()
            elif self.speed_up and bar % self.round_bars == self.round_bars - 1 and bar + 1 < self.rounds_bars:
                # the last bar of a round: the next goes a little faster
                jam.change(tempo=round(self.base_tempo * (1 + self.speed_up * ((bar + 1) // self.round_bars))))
                if self.on_feedback:
                    self.on_feedback("along_faster", {"round": (bar + 1) // self.round_bars + 1})
            self._show_along(bar, chord, next_chord)
            return
        # improvise: the bar before a turn changes what the band plays in it
        # (with a microphone only the drums stay, so it hears you and not them)
        if (bar + 1) % TURN == 0:
            if self.your_turn(bar + 1):
                if not self.keys_seen:
                    jam.change(parts=["drums"])
            else:
                jam.change(parts=self._band_parts(jam.state.style))
                if bar + 1 >= TURN * 2:            # the band's turn: someone solos
                    jam.solo_for(SOLOIST[self.inst.name], TURN)
        if bar % TURN == 0 and self.your_turn(bar) and not self.listening and self.ear:
            threading.Thread(target=self._listen_turn, args=(bar, jam.bar_seconds * TURN, jam), daemon=True).start()
        self._show_improvise(bar, chord, next_chord)

    def _sheet_beats(self, bar, jam):
        """The song as sheet music, two bars at a time, the cursor moving a beat at a time."""
        from . import notation as N
        song = self.song
        meter = song.mel.meter
        first = bar - bar % 2
        up = 12 if self.inst.fretted else 0
        bars = [[(b, p + song.shift + up, d) for b, p, d in song.mel.in_bar(first + i)] for i in range(2)]
        chords = [chord_label(c, self.w) if c else "" for c in (self.state_chord(first + i) for i in range(2))]
        title = f"{song.title} · {min(self.rounds, bar // self.round_bars + 1)}/{self.rounds}"
        step = jam.bar_seconds / meter
        t0 = time.time()
        for beat in range(meter):
            if self.jam is not jam:
                return
            st = N.Staff(bars, meter, song.key.tonic, song.key.minor, sp=30)
            parts = st.draw(50, 470, 980, now=(bar - first) * meter + beat, chords=chords)
            self.on_screen(S.page(parts, title, ""))
            time.sleep(max(0.0, t0 + (beat + 1) * step - time.time()))

    def state_chord(self, bar: int):
        chords = self.jam.state.chords if self.jam else []
        return chords[bar % len(chords)] if chords else None

    def _beats(self, bar, jam):
        meter = jam.state.style.meter
        step = jam.bar_seconds / meter
        t0 = time.time()
        for beat in range(meter):
            if self.jam is not jam:
                return
            self.on_beat(bar, beat)
            time.sleep(max(0.0, t0 + (beat + 1) * step - time.time()))

    # ------------------------------------------------------------ your turn
    def _listen_turn(self, bar, seconds, jam):
        self.listening = True
        try:
            heard = self.ear.hear(seconds=seconds - 0.3)
        finally:
            self.listening = False
        if self.jam is not jam:
            return
        if heard.keys:
            self.keys_seen = True
            played = [n for _, _, n in H.notes_from_keys(heard.keys)]
        elif heard.audio is not None:
            x, sr = heard.audio
            played = [n for _, _, n in H.notes(x, sr, low=self.inst.tuning[0] if self.inst.fretted else 21)]
        else:
            played = []
        prog = jam.state.progression()
        chords = [prog[jam.position(b)] for b in range(bar, bar + TURN)]
        turn = judge_turn(played, self.scale, chords)
        self.turns.append(turn)
        if self.on_feedback:
            self.on_feedback(*turn_words(turn, self.w, self.scale))

    # ------------------------------------------------------------ the screen
    def _show_improvise(self, bar, chord: BandChord, next_chord):
        if not self.on_screen:
            return
        tones = set(chord.tones())
        yours = self.your_turn(bar)
        title = f"{self.jam.state.style.name.title()} · {chord.name} → {next_chord.name}" if self.jam else ""
        status = self.w.names["your_turn"] if yours else self.w.names["band_turn"]
        sc = self.scale
        if self.inst.fretted:
            box = I.scale_box(sc, self.inst)
            dots = [(s, f, self.w.note_written(p, sc.minor), "root" if p % 12 in tones else "note")
                    for s, f, g, p in box]
            frets = [f for _, f, _, _ in box]
            first = 0 if min(frets) <= 1 else min(frets) - 1
            parts = S.fretboard(dots, self.w.string_letters(self.inst), first=first,
                                frets=max(5, max(frets) - first + 1))
        else:
            notes = sc.notes(60)[:-1] + [n + 12 for n in sc.notes(60)]
            keys = {n: (self.w.note_written(n, sc.minor), None, "root" if n % 12 in tones else "note")
                    for n in notes}
            parts = S.keyboard(keys)
        parts += S.text_lines([self.w.scale_heading(sc)], y=880, size=52)
        self.on_screen(S.page(parts, title, chord_label(chord, self.w), status, "listen" if yours else ""))

    def _show_along(self, bar, chord: BandChord, next_chord):
        if not self.on_screen or not self.song:
            return
        song = self.song
        if self.notation and song.mode != "chords" and self.jam:
            threading.Thread(target=self._sheet_beats, args=(bar, self.jam), daemon=True).start()
            return
        title = f"{song.title} · {min(self.rounds, bar // self.round_bars + 1)}/{self.rounds}"
        t = Chord(chord.root, chord.quality)
        if song.mode == "chords":
            ex = ChordExercise(self.inst, self.w, t)
            nxt = chord_label(next_chord, self.w)
            self.on_screen(ex.view(f"→ {nxt}", "", title))
            return
        if song.mode == "line":
            root = I.BASS.tuning[0] + (chord.root - I.BASS.tuning[0]) % 12
            s, f, g = I.fret_notes([root], I.BASS)[0]
            parts = S.fretboard([(s, f, str(g) if g else self.w.note_written(root), "root")],
                                self.w.string_letters(self.inst), first=0, frets=6)
            self.on_screen(S.page(parts, title, chord_label(chord, self.w), f"→ {chord_label(next_chord, self.w)}"))
            return
        notes = [(beat, p + song.shift, d) for beat, p, d in song.mel.in_bar(bar)]
        labels = [self.w.note_written(p, song.key.minor) for _, p, _ in notes]
        if self.inst.fretted:
            places = I.melody_places([p for _, p, _ in notes], self.inst) if notes else []
            dots = [(s, f, str(g) if g else labels[i], "note") for i, (s, f, g) in enumerate(places)]
            parts = S.fretboard(dots, self.w.string_letters(self.inst), first=0, frets=6)
        else:
            keys = {p: (labels[i], None, "note") for i, (_, p, _) in enumerate(notes)}
            parts = S.keyboard(keys, low=min([p for _, p, _ in notes] or [60]) - 2)
        parts += S.note_row(labels)
        self.on_screen(S.page(parts, title, chord_label(chord, self.w)))


def chord_label(chord: BandChord, words) -> str:
    from .theory import chord_symbol
    return chord_symbol(Chord(chord.root, chord.quality), words.lang)


def judge_turn(played: list[int], scale: Scale, chords: list) -> dict:
    """How a turn of improvising went: how many notes, how many in the scale,
    whether the last one was a note of the chord under it."""
    pcs = set(scale.pcs)
    inside = sum(1 for n in played if n % 12 in pcs)
    last_chord = chords[-1] if chords else None
    landed = bool(played and last_chord and played[-1] % 12 in last_chord.tones())
    return {"count": len(played), "inside": inside, "share": inside / len(played) if played else 0.0,
            "landed": landed, "root": scale.tonic}


def turn_words(turn: dict, words, scale: Scale) -> tuple[str, dict]:
    """A word from the teacher after your turn: (dialog, data)."""
    root = words.spoken(scale.spelled[0])
    if turn["count"] == 0:
        return "jam_quiet", {}
    if turn["share"] < 0.7:
        return "jam_outside", {"inside": turn["inside"], "count": turn["count"]}
    if turn["count"] < 3:
        return "jam_more", {}
    if not turn["landed"]:
        return "jam_land", {"root": root}
    return "jam_good", {"count": turn["count"]}

