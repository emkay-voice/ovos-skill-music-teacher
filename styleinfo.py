"""The music styles: what each one is, how it is counted, how its rhythm
goes - and songs you know it from.

The styles are ovos-skill-jamband's (the band plays each of them). What a
style is and how it feels is said in each language (locale/<lang>/
styles.json: "what" - where it comes from - and "feel" - the rhythm, said so
you can hear it while the band plays). The examples are famous pieces,
named by their titles; the rhythm comes from the style's own drum pattern
and chord hits, so the picture shows exactly what the band plays.
"""
from __future__ import annotations

import json
from pathlib import Path

from ovos_skill_jamband.styles import DRUMS, STYLES

#: famous pieces in each style, by their titles
EXAMPLES = {
    "blues": ["St. Louis Blues", "Sweet Home Chicago", "The Thrill Is Gone"],
    "bossa": ["The Girl from Ipanema", "Desafinado", "Corcovado"],
    "chacha": ["Oye Como Va", "Smooth", "Tea for Two Cha-Cha"],
    "country": ["Jolene", "Ring of Fire", "Take Me Home, Country Roads"],
    "disco": ["Stayin' Alive", "I Will Survive", "Dancing Queen"],
    "funk": ["Superstition", "Play That Funky Music", "Uptown Funk"],
    "march": ["The Stars and Stripes Forever", "Radetzky March", "Colonel Bogey March"],
    "polka": ["Beer Barrel Polka", "Tritsch-Tratsch-Polka", "Pizzicato Polka"],
    "pop": ["Let It Be", "Hey Jude", "Billie Jean"],
    "quadrille": ["Les Lanciers", "Orpheus in the Underworld", "Turkey in the Straw"],
    "reggae": ["No Woman, No Cry", "Three Little Birds", "Red Red Wine"],
    "rock": ["Johnny B. Goode", "Rock Around the Clock", "Smoke on the Water"],
    "rumba": ["Bésame Mucho", "Quizás, Quizás, Quizás", "Historia de un amor"],
    "salsa": ["Quimbara", "Vivir mi vida", "Pedro Navaja"],
    "swing": ["In the Mood", "Sing, Sing, Sing", "Take the A Train"],
    "tango": ["La Cumparsita", "Por una cabeza", "Libertango"],
    "viennese_waltz": ["The Blue Danube", "Tales from the Vienna Woods", "Emperor Waltz"],
    "waltz": ["Moon River", "Que Sera, Sera", "Edelweiss"],
}

#: the rows of the rhythm picture, from the drums the style uses
_NAME_OF = {v: k for k, v in DRUMS.items()}
ROW_OF = {"kick": "kick", "snare": "snare", "rim": "snare", "clap": "snare", "hat": "cymbal", "pedal": "cymbal",
          "open": "cymbal", "ride": "cymbal", "crash": "cymbal", "tambourine": "cymbal", "triangle": "cymbal",
          "clave": "clave", "cowbell": "cowbell", "maracas": "maracas", "guiro": "maracas", "guiro_long": "maracas",
          "conga": "conga", "conga_slap": "conga", "conga_low": "conga", "bongo": "conga", "bongo_low": "conga",
          "timbale": "timbales", "timbale_low": "timbales", "tom": "percussion"}
ROWS = ("cymbal", "maracas", "cowbell", "clave", "timbales", "conga", "percussion", "snare", "kick", "chords")
#: whose chord hits make the "chords" row: the first of these the style has
COMPERS = ("guitar", "piano", "organ", "bandoneon")


def styles() -> list[str]:
    """The styles to tell about: those the band plays, in name order."""
    return sorted(s for s in STYLES if s in EXAMPLES) + sorted(s for s in STYLES if s not in EXAMPLES)


def texts(locale_dir: Path, lang: str) -> dict:
    """{style: {"what", "feel"}} in `lang` (English where a language lacks one)."""
    def load(folder: Path) -> dict:
        try:
            return json.loads((folder / "styles.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
    want = lang.lower()
    folders = [d for d in locale_dir.iterdir() if d.is_dir()]
    mine = next((d for d in folders if d.name.lower() == want), None) or \
        next((d for d in folders if d.name.lower().split("-")[0] == want.split("-")[0]), None)
    out = load(locale_dir / "en-US")
    if mine:
        out.update(load(mine))
    return out


def rhythm(style_name: str) -> tuple[int, int, dict]:
    """The rhythm of one bar: (beats, steps a beat, {row: {step: loudness 0-1}})."""
    style = STYLES[style_name]
    beats = style.meter
    rows: dict[str, dict[float, float]] = {}
    hits = []
    for beat, key, vel, every in style.drums:
        if every == 1:                      # the odd bars of a two-bar pattern: the picture shows the first
            continue
        if beat >= beats:
            continue
        name = _NAME_OF.get(key, "")
        hits.append((ROW_OF.get(name, "percussion"), beat, vel / 127.0))
    comper = next((p for p in COMPERS if p in style.comp), None)
    for beat, _ in (style.comp.get(comper) or []):
        if beat < beats:
            hits.append(("chords", beat, 0.7))
    beats_at = [b for _, b, _ in hits]
    steps = 4 if any(abs(b * 2 - round(b * 2)) > 1e-6 for b in beats_at) else 2
    for row, beat, loud in hits:
        step = int(round(beat * steps))
        rows.setdefault(row, {})
        rows[row][step] = max(loud, rows[row].get(step, 0.0))
    return beats, steps, {r: rows[r] for r in ROWS if r in rows}
