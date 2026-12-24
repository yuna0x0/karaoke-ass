# karaoke-ass

A two-row karaoke subtitle template for ASS. Time furigana separately, colour
each singer's part and show two lines at once. The sweep wipes fill, outline
and shadow together.

![The template in use: two rows, the sung line in red with a white outline, furigana above each kanji, the next line already faded in](assets/preview.webp)

## Requirements

[Aegisub](https://aegisub.org/). Its
[Karaoke Templater](https://aegisub.org/docs/latest/automation/karaoke_templater/)
is bundled and enabled by default.

Optional command line tools merge timed lyrics, apply the template without
opening Aegisub, and check the result by rendering it. None of the steps below
need them: see [docs/advanced.md](docs/advanced.md).

## Download

Download the template archive from the
[latest release](https://github.com/yuna0x0/karaoke-ass/releases/latest) and
unzip it. For singer colours and split readings, use version 1.1.0 or later.
You can also download the [current template](template/two-row-karaoke.ass)
directly from the repository.

Clone the repository instead if you also want the command line tools.

## Quick start

1. Open `template/two-row-karaoke.ass` from the unzipped folder (File, Open
   Subtitles). Leave the `Comment:` lines alone, they are the template.
2. Bring in syllable-timed lyrics, meaning a `\k` tag per syllable. Either
   route below works.
3. Set the font: Subtitle, Styles Manager, edit the `Kara` style.
4. Run Automation, Apply karaoke template. Save.
5. Import the `.ass` into your editor, or burn it in:

   ```sh
   ffmpeg -i video.mp4 -vf "ass=song.ass" -c:a copy out.mp4
   ```

   That filter needs an ffmpeg built with libass, which several prebuilt
   packages, Homebrew's included, are not. `ffmpeg -filters | grep " ass "`
   says whether yours is.

### Route A: time the lyrics in Aegisub

Type the lines into the grid, open the audio, and time each line against the
waveform. Then switch the audio panel to karaoke mode to split a line into
syllables and time each one, as described in the
[karaoke timing tutorial](https://aegisub.org/docs/latest/karaoke_timing_tutorial/).

For Japanese, Timing, Kanji Timer copies timing from a romaji or kana line onto
the kanji line.

### Route B: time them elsewhere and paste them in

[amll-ttml-tool](https://github.com/amll-dev/amll-ttml-tool) times lyrics word by
word and exports ASS. Any tool emitting `\k`, `\kf` or `\ko` works, as does a
word-timed LRC or TTML converted to ASS.

Open the export in Aegisub, copy the lines from the grid, then use Edit, Paste
Lines to put them into the template.

Either way, set the lyric lines to the `Kara` style and leave out translation
and romanisation tracks. The optional command line tools can do this merge for
you instead, dropping the extra tracks automatically: see
[docs/advanced.md](docs/advanced.md).

## Writing lyrics

### Furigana

Aegisub's syntax: a `|` after the syllable, then the reading.

```
{\kf60}星|ほし{\kf30}の{\kf60}光|ひかり{\kf30}を
```

`星|ほし` is one syllable, so it wipes as a unit and its reading wipes with it.
Readings are drawn at half size on their own row. Consecutive readings are
grouped and centred over the group.

To time parts of a reading separately, put `#|` after each new timing tag.

```
{\kf15}光|ひ{\kf15}#|か{\kf30}#|り
```

Here `光` wipes once over 600 ms. Above it, `ひ` and `か` each take 150 ms
and `り` takes 300 ms. No spaces are needed between the parts.

Use `!` or `<` after the pipe to start a separate group, as in the
[furigana tutorial](https://aegisub.org/docs/latest/furigana_karaoke/).
Both prefixes centre the reading in this template. A wide reading can extend
past its base. Beside another group it narrows to fit.

### Lead-in

Give a line a syllable before its first sung one and the sweep runs through it
during the intro, so the singer sees when to come in:

```
{\kf200}＿{\kf60}星|ほし{\kf30}の
```

`＿`, a fullwidth underscore, is the default here. The sweep is continuous, so
the bar fills as a progress bar and reads correctly in any meter.

Dots are the other convention. A single `…` looks like a countdown but does not
step, and three dots cannot mark four beats, so the fill drifts against the
rhythm. For a countdown that behaves like a karaoke machine, write one dot per
beat as its own syllable and time them to the intro:

```
{\kf50}・{\kf50}・{\kf50}・{\kf50}・
```

### Reserved characters

A pipe, `|` (U+007C), starts a furigana reading, so a pipe with nothing before
it annotates nothing and is not rendered. A hash, `#` (U+0023), extends the
previous syllable. Use `#` alone to add time or `#|` to add a timed reading.
A syllable like `#tag` loses its text. The fullwidth forms `｜` (U+FF5C) and
`＃` (U+FF03) behave the same.

Where the character belongs to the lyric, substitute a lookalike karaskel
ignores: `│` (U+2502) for the pipe, `♯` (U+266F) for the hash. `karaoke-ass
import` flags both cases and ignores correct furigana.

### Rows

Lines alternate between the two rows, so the next line fades in during the
current one. Put `top` or `bot` in a line's Actor field to pin it. When
the next row is still in use, an unpinned line takes the first available row.

### Duets and groups

![A duet line with a red heart, blue spade and purple star marking a handoff to unison](assets/duet.webp)

Set the **Actor** field in Aegisub to show who sings each line. The lyrics
and furigana start in a light tint and wipe to the corresponding solid colour.
Leave Actor blank for the usual white-to-red sweep.

| Actor | Part | Colour | Optional symbol |
|---|---|---|---|
| `A` | First singer | Pink to red | ♥ |
| `B` | Second singer | Light blue to blue | ♠ |
| `All` | Unison | Lavender to purple | ★ |

If the singers have different lyrics at the same time, give each a timed
line. Keep the lines in start time order. The template has room for two
simultaneous lines. For back-to-back duets, set `postwipe = 0` so the old
lines clear as soon as they finish.

For a handoff within one line, add `\-` and the part name to the timing tag.
The choice lasts until the next switch or the end of the line.

```
{\kf80\-A}君|きみ{\kf40}と{\kf80\-B}僕|ぼく{\kf40}は{\kf80\-All}歌|うた{\kf80}う
```

Set `partmarks = 1` to show a fixed symbol at the start of each part.
The symbols take no time from the wipe. See [the duet example](examples/ja-duet.ass).

The `parts` config line maps exact Actor names to unsung and sung colours
in `RRGGBB` and an optional symbol. Add entries inside the table for more
singers, for example `["Haru"] = {"BEF2D1","128052","♣"}`. Unlisted names
use the default colours. When importing timed lyrics, pass `--keep-names`.

## Fonts

Install the font in the operating system before applying the template. A font
that is only embedded in the `.ass`, or sitting in a folder beside it, is
invisible to Aegisub, both when it measures text and when it previews. If the
font is missing, the template applies no correction and says so in the
automation log.

Embed fonts afterwards, for distribution: Subtitle, Attachments, or Subtitle,
Fonts Collector. [docs/how-it-works.md](docs/how-it-works.md) explains why the
order matters.

The examples use Source Han Serif JP Heavy, free under the SIL Open Font License
from [adobe-fonts/source-han-serif](https://github.com/adobe-fonts/source-han-serif/releases)
(the `SourceHanSerifJP` package).

## Tuning

The config lines below the styles hold lead in and hold times, fade lengths,
ruby gap, row spacing and colours, each documented in the file's own header.

`layoutmode` picks one of three:

1. upper row at the left margin, lower row right-aligned
2. centred block, rows nudged apart
3. screen split in half, each row centred in its half

A line wider than the frame is compressed horizontally to fit, down to the
`minscale` percentage, 50 by default. A line that hits that floor should be
split in two.

`examples/` covers all three layout modes, both lead-in forms, split furigana,
and a duet with overlapping lines.

## Documentation

- [Advanced usage](docs/advanced.md): merging lyrics, applying and checking
  without a GUI, build requirements
- [How it works](docs/how-it-works.md): the font sizing mismatch, why embedded
  fonts do not help, the sweep, the timing model

## License

MIT, see [LICENSE](LICENSE).
