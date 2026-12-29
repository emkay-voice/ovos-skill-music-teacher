# <img src='https://raw.githubusercontent.com/emkay-voice/ovos-skill-music-teacher/main/icon.png' card_color='#ffcc33' width='50' height='50' style='vertical-align:bottom'/> Music Teacher

> **Not reviewed by professionals** – none of the texts have been read through
> by teachers or other professionals yet. Corrections are very welcome as an issue.

Piano, guitar and bass lessons from your voice assistant. It shows you on
the screen what to play, with which fingers, plays it for you - and then it
listens to you play it, and tells you what was right, or the first thing
that wasn't.

![A scale with a wrong note, a chord where one string didn't ring, the screen while jamming, and the tuner](https://raw.githubusercontent.com/emkay-voice/ovos-skill-music-teacher/main/docs/screens.png)

```
"teach me the C major scale on piano"   the keys and the fingers, played for you -
                                        "Now you. I'm listening." - "Almost. Note 7
                                        should be F sharp - I heard F."
"how do I play A minor on guitar"       the chord chart, finger by finger; strum it,
                                        and it says which string didn't ring
"teach me Ode to Joy on piano"          a song, two bars at a time - then the whole
                                        song with the band
"teach me to jam a blues in A on guitar"  the scale to jam with, on your instrument;
                                        the band plays four bars, you play four,
                                        and it says how it went
"what is reggae music?"                 what it is, how it is counted, how the
                                        rhythm goes - on the screen, beat by beat,
                                        while the band plays it - and a jam in it
"what key is this song in?"             put music on: it says the style, the key
                                        and the tempo - and you can jam along
"teach me to read music"                real sheet music: the staff, clefs, note
                                        lengths, time and key signatures - and songs
                                        read from the notes while the band plays
"train my ear"                          higher or lower, major or minor, and short
                                        tunes to play back by ear
"teach me to sing"                      singing: matching notes, scales, singing
                                        back, songs - any octave counts
"tune my guitar"                        string by string, with a needle
"music lesson" / "next lesson"          the course for your instrument, a lesson at a
                                        time - it remembers where you are
"what can you teach me?"

"lær mig c-dur-skalaen på klaver"       (Danish)
"hvordan tager jeg a-mol på guitar", "stem min bas", "næste lektion",
"hvad er vals for en musik?", "hvilken toneart er den her sang i?",
"hvilke stilarter kender du?", "lær mig at læse noder", "træn mit gehør",
"lær mig at synge"
```

While a lesson is on: "again" (or "ready"), "play it", "slower", "next",
"pause" and "continue", "enough". When it plays an example, the keys, frets
or notes light up one by one as they sound; and before your turn it counts
a bar in with clicks, so you start on the beat (a setting).

It was made for [Emkay](https://github.com/emkay-voice/emkay), and works on
any OpenVoiceOS with a screen (or without one: everything is also said).

[![Build](https://github.com/emkay-voice/ovos-skill-music-teacher/actions/workflows/publish.yml/badge.svg)](https://github.com/emkay-voice/ovos-skill-music-teacher/actions/workflows/publish.yml)
[![PyPI version](https://img.shields.io/pypi/v/ovos-skill-music-teacher.svg)](https://pypi.org/project/ovos-skill-music-teacher/)

## What it teaches

**Scales** - major, minor, harmonic minor, dorian, mixolydian, major and minor
pentatonic, blues - in every key, spelled the way a teacher writes them (F
major has a B flat, not an A sharp). On the piano with the usual right-hand
fingering, on guitar and bass in one position, one finger per fret, with open
strings low on the neck.

**Chords** - major, minor, 7, maj7, m7, dim, sus2, sus4, 6. On the guitar the
open chords from every chord chart, and barre chords (E and A shapes) for the
rest, said finger by finger: "ring finger on the A string, fret 3, middle
finger on the D string, fret 2 and index finger on the B string, fret 1.
Don't play the low E string." On the piano with the fingers (1-3-5), on the
bass as an arpeggio, a note at a time.

**Songs** - the tunes that come with
[ovos-skill-jamband](https://github.com/emkay-voice/ovos-skill-jamband):
folk songs, nursery rhymes and old classics, all free to use (Ode to Joy,
Frère Jacques, When the Saints, Twinkle Twinkle, Für Elise ...), found by
their name in any language. Some are in three - Amazing Grace, Silent Night,
Greensleeves, Scarborough Fair, Happy Birthday - and are taught and played as
waltzes.

- piano: the melody, two bars at a time;
- guitar: the chords the song uses, one by one, then you strum along with the
  band (the course moves the songs to G or D, where the chords are easy);
  "the melody" gets you the tune instead;
- bass: the bass line - the root of each bar's chord.

When you have every piece, you play the whole song with the band, three
times round - slowly first, a little faster each time ("once more, a little
faster") - the screen showing what comes in each bar.

**Jamming** - the band (ovos-skill-jamband's) plays a style in a key: blues,
rock, pop, funk, swing, disco, reggae, bossa, tango, waltz, Viennese waltz,
polka, march, country, cha-cha, salsa, rumba or quadrille. You get the scale that
fits, lit on your instrument, with the notes of the chord being played
brighter: the notes that always sound good. Then you take turns - four bars
the band (someone takes a solo, to give you ideas), four bars you. After your
turn the teacher says a word: how many of your notes were in the scale, and
whether you landed on a note of the chord. That is how you learn to jam on
piano, guitar and bass - and learn the scales on the way.

**Music styles** - "what is a waltz?", "tell me about salsa": where the style
comes from, how it is counted ("in three: one, two, three, about 90 beats a
minute"), how its rhythm goes, famous songs in it, and the scale to jam with.
Then the band plays it, and the screen shows the rhythm, a beat at a time:
which drum plays where, and when the chords come. Then: "shall we jam in it?"
"Which styles do you know?" lists them all. When the course comes to a jam in
a new style, it says first what the style is.

![The rhythm of a waltz, a salsa and a reggae, as the screen shows it](https://raw.githubusercontent.com/emkay-voice/ovos-skill-music-teacher/main/docs/styles.png)

**What music is this?** - "what key is this song in?", "which scale fits this
song?": put some music on, and the
teacher listens for ten seconds and tells you what it hears - the style, the
key, the tempo, whether it is counted in three or four - and what that style
is. Then it offers to jam along, in that style and key, with the scale that
fits lit on your instrument. It is a guess from the sound (worked out with
ovos-skill-jamband's listening), and is said as one.

**Reading music** - "teach me to read music": a course of its own, played
on your instrument. Real sheet music on the screen - a staff, clefs, notes,
rests, beams, sharps and flats - each topic shown, explained and played,
the notes lit as they sound: the staff, the treble clef, how long notes
last, rests, time signatures (the band playing in four, in three as a
waltz, in two as a polka), dots and ties, the bass clef, sharps and flats,
key signatures. After each, a quiz: a note on the staff - play it (nothing
is played first; it's for reading); or a rhythm - clap it, or play it on
any note, after a bar counted in, and it says which note came early or
late. In between, songs read from the notes: a piece at a time, then the
whole song with the band, the cursor moving along the bars on the beat.
Any song can be shown as sheet music (a setting).

![The treble clef, a note to read, and Happy Birthday read with the band](https://raw.githubusercontent.com/emkay-voice/ovos-skill-music-teacher/main/docs/reading.png)

**Ear training** - "train my ear": two notes - higher, lower or the same?
A chord - major or minor? (answered by voice), and short tunes played to
you to play back on your instrument, with nothing on the screen to give
them away.

**Singing** - "teach me to sing": your voice as the instrument. Match a
note, sing a scale, sing back two, three, four notes, then songs a piece at a
time and with the band. It listens for the note's name, so any octave counts -
it suits every voice.

**Tuning** - guitar or bass, string by string from the lowest: "A bit low -
tighten it a little." The screen has a needle, in cents.

**The course** - for each instrument, about twenty lessons that build on each
other: a scale, the chords you need, a song with those chords, a jam with the
scale... "music lesson" starts the next one; it remembers how far you got.
The courses are in `lessons/`, as plain JSON - easy to add to.

## How it hears you

Through the microphone, as ovos-skill-jamband hears a hummed melody: the
listener's recording mode (`recognizer_loop:state.set` "recording", as
ovos-dinkum-listener has it; Emkay does the same). Then:

- **notes one after another** (a scale, a piece of a song, a bass line): the
  pitch is followed (YIN, down to a bass's low E) and cut into notes, and
  compared with what you were asked to play. Noise before or after doesn't
  count against you; a microphone can't always tell octaves apart, so the
  note names are compared.
- **a chord**: how strong each of the twelve notes sounds while it rings
  (with the overtones of a string turned down). Every note of the chord must
  be there, and no wrong one. On the guitar a missing note is traced back to
  its string: "I didn't hear the C - check the B string, fret 1."
- **a string, for tuning**: its steady pitch, in cents from where it should be.

With a **MIDI keyboard** plugged in, the keys pressed come from
[ovos-phal-plugin-midi](https://github.com/emkay-voice/ovos-phal-plugin-midi)
(`ovos.midi.input`, also Web MIDI in Emkay) and count exactly - every key,
every octave. The plugin also plays the examples and the band.

Hearing a real instrument in a real room is never perfect. What it listens
for is kept simple on purpose (the notes asked for, the notes of the chord),
and the thresholds are in `hearing.py`. Reports from real pianos and guitars
are very welcome.

## Languages

English, Danish, German, Spanish, French, Italian, Dutch, Portuguese
(Portugal and Brazil), Catalan, Basque and Galician - every language Emkay
speaks. Notes are named the way each language does: C D E (English, Dutch),
H and B in Danish and German ("cis", "es"), do re mi in the Romance languages
and Basque - on the screen, when it speaks and when you ask ("a-mol", "la
menor", "B flat seven"). Corrections from native speakers - and from music
teachers - are very welcome.

## Time to think

The questions are answered without the
wake word (`answer_seconds`, 30 seconds) – the listener's hybrid mode, through [ovos-patient-listening](https://github.com/emkay-voice/ovos-patient-listening) – but never while the music plays; then the wake word is the way in.

## Install

```bash
pip install ovos-skill-music-teacher
```

It brings ovos-skill-jamband (the band, the songs) and ovos-phal-plugin-midi
(the sound). The plugin runs in OVOS' PHAL service, so restart OpenVoiceOS
once after installing; Emkay starts it by itself. Without it everything still
works - except you hear no examples, and there is no band.

## In the control panel

The skill brings its own page for [ovos-control-panel](https://github.com/OpenVoiceOS/ovos-control-panel)
(`controlpanel.json`, under *Music*): what to say to start, the instrument you
practise, whether there is a MIDI instrument to play the examples, each
course with how many lessons are done and what comes next (with a button to
start a course again), every lesson of every course with a button that starts
it on the device, every music style with what it is, how it is counted
and famous songs in it - with a button to hear the band play it - and a stop
button. In all of Emkay's languages.

The settings are in the table below.

On the bus:

| Message | Data | Answer |
|---|---|---|
| `ovos.music_teacher.courses` | | each course: `done`, `total`, `next` |
| `ovos.music_teacher.course.reset` | `id` ("piano") | the courses |
| `ovos.music_teacher.lessons` | | every lesson: `id` ("piano:4"), `name`, `course`, `done`, `next` |
| `ovos.music_teacher.lesson.start` | `id` | `ok` - the lesson starts on the device, and the course goes on from it |
| `ovos.music_teacher.styles` | | each style: `name`, `text` (what it is), `meter`, `tempo`, `examples` |
| `ovos.music_teacher.style.play` | `id` ("waltz") | `ok` - the band plays it, its rhythm on the screen |
| `ovos.music_teacher.stop` | | `ok` |
| `ovos.music_teacher.learners`, `.report`, `.staffroom`, `.calm` | | teacher-core's shared learners list (below) |

The page is built from `controlpanel.teacher.json` with `python -m ovos_teacher_core.controlpanel .`,
which adds teacher-core's learners list (a PDF per learner, all teachers as PDF, calm mode) and
"answer questions".

## Without the control panel

The settings are in `~/.config/mycroft/skills/ovos-skill-music-teacher.emkay-voice/settings.json`:

| Setting | Default | What it does |
|---|---|---|
| `answer_questions` | `true` | Answer questions about music when they're asked of the assistant, before Wikipedia, and offer to play or show it |
| `instrument` | `"ask"` | Your instrument: `"piano"`, `"guitar"`, `"bass"` or `"voice"` (singing). `"ask"`: it asks |
| `example_tempo` | `84` | The tempo of the examples, in beats a minute, 40–160 |
| `along_rounds` | `3` | Times round when you play a song with the band, 1–6 |
| `along_faster` | `true` | A little faster each time round |
| `jam_turns` | `6` | Your turns when jamming, 2–12 |
| `style_examples` | `true` | Name famous songs when telling about a style |
| `notation` | `false` | Show songs as sheet music |
| `left_handed` | `false` | The fretboard drawn the other way, for the left-handed |
| `answer_seconds` | `30` | How long it waits for an answer before a kind reminder, 10–300 seconds |
| `count_in` | `true` | A bar of clicks before your turn, so you start on the beat |
| `break_seconds` | `600` | After "I need a break": how long it listens for "ready" before it wants the wake word |
| `calm` | not set | `true` gives half as long again to answer. Not set, it follows the learner in [ovos-teacher-core](https://github.com/emkay-voice/ovos-teacher-core), if you have it |

For example, for a left-handed guitar player who reads music:

```json
{
  "instrument": "guitar",
  "left_handed": true,
  "notation": true
}
```

OpenVoiceOS makes the file the first time the skill runs: add your lines inside its `{ }` and keep
the rest. Changes work from the next lesson.

## One of the teacher family

The music teacher is one of Emkay's teachers on
[ovos-teacher-core](https://github.com/emkay-voice/ovos-teacher-core), and shares with them what isn't
about music. It still teaches its own way – listening to your instrument and playing with the band – so
there are no exercises from engines and no "I show you, we do it together, you try".

- **The same learners as the other teachers.** When someone is learning on the device ("it's Sofie's
  turn"), where they are in each course and the instrument they play are kept in the shared learners
  file, so two children on one device each have their own course. With nobody learning, the device
  keeps one record as it always did. **Nothing is lost:** the first time someone learns on the device,
  that record is moved into their part – merged with what is there, the furthest each course has come
  winning – and the old `progress.json` is kept beside it as `progress.json.moved`.
- **The staff room.** That is the music teacher's section in the shared overview and the "all teachers"
  PDF. It shows each course with the lesson the learner is at and the lesson that comes next, the
  courses gone all the way through, and every lesson done by name – the scales, chords and songs.
- **The safety layer.** If a child says something serious in the middle of a lesson, the music stops at
  once and the teacher answers the calm way every teacher does. The lesson isn't counted, and nothing is
  kept. "I need a break" pauses, as in every teacher.
- **Calm mode**, turned on per learner in the control panel, with no label or reason:
  - the same words every time
  - it says what the next lesson is before it starts
  - it warns before the band starts and before its last time round
- **The teacher pipeline and the catalogue.** "Teach me guitar", "teach me to read music", "school
  time" – the pipeline knows the courses (`subject.voc`, `topic_<course>.voc`), so Emkay can point to
  the music teacher, offer to fetch it, and only load it when someone asks for it. That matters most for
  this teacher, with numpy, MIDI and the band.
- **Answers.** "What is reggae?", "how is a waltz counted?" and "what is an A minor chord?" are answered
  before Wikipedia. Afterwards it offers to play the style so you can jam along, or to show you the
  chord on your instrument.

## Credits

The music symbols (clefs, notes, rests, accidentals) are glyphs from
Steinberg's Bravura font, under the SIL Open Font License - see
[GLYPHS-OFL.txt](https://github.com/emkay-voice/ovos-skill-music-teacher/blob/main/GLYPHS-OFL.txt).

## Development

See [DEVELOPMENT.md](https://github.com/emkay-voice/ovos-skill-music-teacher/blob/main/DEVELOPMENT.md).
`learning.py` keeps where a learner is in the courses in teacher-core's learners file, and moves the
old `progress.json` there.

## Category
**Education**

## Tags
#music #learning #piano #guitar #bass #tuner #scales #chords #jam #midi #rhythm #musicstyles #sheetmusic #eartraining #singing

## Questions and ideas

Ask, share an idea or show what you made in [Teachers](https://github.com/orgs/emkay-voice/discussions/categories/teachers) in Emkay's discussions – reading needs no account. Something that doesn't work goes in this repo's [issues](https://github.com/emkay-voice/ovos-skill-music-teacher/issues).

## License

Apache-2.0. Made by [emkay-voice](https://github.com/emkay-voice), maintained by Andreas Lorensen.
