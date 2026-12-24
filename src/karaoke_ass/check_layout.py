#!/usr/bin/env python3
"""
Check an applied karaoke .ass against where libass will put the glyphs.

The template draws a lyric line as one string and positions the sweep from
individual syllable widths. Measure each rendered prefix independently,
including any space reserved for a singer symbol.

  true_right(i)  = pos_x + sum(advance of syllables 0..i)   <- what libass draws
  clip_right(i)  = the \\t(...\\clip(...)) edge in the applied file
                                                            <- what the wipe uses
  drift(i)       = clip_right(i) - true_right(i)

Check each timed part of a reading against its position in the centred run.

Usage:  karaoke-ass check-layout source.ass applied.ass [-v]
"""
import re
import sys
from collections import defaultdict, deque
from pathlib import Path

from .measure import Measurer

TAG_RE = re.compile(r"\{[^}]*\}")
K_RE = re.compile(r"\{[^}]*\\[kK][fo]?(\d+)[^}]*\}")
MARK_RE = re.compile(r"\{part (\d+)\}　")


def parse_style(path):
    styles = {}
    for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
        if line.startswith("Style:"):
            v = line[6:].rstrip("\n").split(",")
            styles[v[0].strip()] = dict(
                font=v[1].strip(), size=float(v[2]), bold=1 if float(v[7]) else 0,
                italic=1 if float(v[8]) else 0, scalex=float(v[11]),
                scaley=float(v[12]), spacing=float(v[13]),
                outline=float(v[16]), shadow=float(v[17]))
    return styles


def syllables(text):
    """One base per sweep edge. A # adds time and possibly another reading."""
    fields = K_RE.split(text)
    syls = []
    for duration, raw in zip(fields[1::2], fields[2::2]):
        run = TAG_RE.sub("", raw).replace("｜", "|")
        base, bar, reading = run.partition("|")
        if base.lstrip().startswith(("#", "＃")):
            if not syls:
                continue
        else:
            if bar:
                base += reading[len(reading.rstrip(" \t")):]
            syls.append(dict(base=base, dur=0, furi=[], split=False))
        s = syls[-1]
        s["dur"] += int(duration) * 10
        if bar:
            reading = reading.rstrip(" \t")
            if reading.startswith(("!", "！", "<", "＜")):
                if not s["furi"]:
                    s["split"] = True
                reading = reading[1:]
            s["furi"].append(reading)
    return syls


def ruby_groups(syls):
    """Yield the base range and ordered readings of each continuous run."""
    first, parts = 0, []
    for i, s in enumerate(syls):
        if parts and (not s["furi"] or s["split"]):
            yield first, i, parts
            parts = []
        if not parts:
            first = i
        parts.extend(s["furi"])
    if parts:
        yield first, len(syls), parts


def source_lines(path):
    out = []
    for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
        if not line.startswith("Dialogue:"):
            continue
        f = line.split(",", 9)
        syls = syllables(f[9])
        if syls:
            out.append(dict(start=f[1], style=f[3], actor=f[4].strip(), syls=syls))
    return out


def applied_events(path):
    ev = []
    for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
        if not line.startswith("Dialogue:"):
            continue
        f = line.split(",", 9)
        text = f[9].rstrip("\n")
        pm = re.search(r"\\pos\((-?\d+),(-?\d+)\)", text)
        if not pm:
            continue
        clip_re = r"\\t\([^)]*\\clip\(-?\d+,-?\d+,(-?\d+),-?\d+\)"
        scale = re.search(r"\\fscx(\d+)", text)
        spacing = re.search(r"\\fsp(-?[\d.]+)", text)
        ev.append(dict(layer=int(f[0].split(":")[1]), start=f[1], end=f[2],
                       actor=f[4].strip(),
                       marks=[int(i) for i in MARK_RE.findall(text)],
                       scale=int(scale[1]) if scale else 100,
                       spacing=float(spacing[1]) if spacing else 0,
                       style=f[3], x=int(pm.group(1)), y=int(pm.group(2)),
                       clips=[int(c) for c in re.findall(clip_re, text)],
                       text=TAG_RE.sub("", MARK_RE.sub("", text))))
    return ev


def main():
    src, app = sys.argv[1], sys.argv[2]
    verbose = "-v" in sys.argv
    styles = parse_style(app) or parse_style(src)
    slines = source_lines(src)
    ev = applied_events(app)

    # Layer 2 has exactly one wipe per line, even with gradient bands. Consume
    # repeats in order and keep simultaneous singers' readings separate.
    wipes = defaultdict(deque)
    readings = defaultdict(deque)
    for e in ev:
        if e["layer"] == 2:
            wipes[e["style"], e["actor"], e["text"]].append(e)
        elif e["layer"] == 4:
            readings[e["style"], e["actor"], e["start"], e["end"]].append(e)

    # one batch for every advance we will need
    jobs, jidx = [], {}

    def want(stylename, text):
        st = styles[stylename]
        key = (stylename, text)
        if key not in jidx:
            jidx[key] = len(jobs)
            # The template overrides furigana spacing with \fsp on every part.
            spacing = 0 if stylename.endswith("-furigana") else st["spacing"]
            jobs.append(dict(font=st["font"], size=st["size"], bold=st["bold"],
                             italic=st["italic"], spacing=spacing,
                             scalex=st["scalex"], scaley=st["scaley"], text=text))

    matched = []
    for L in slines:
        st = L["style"]
        base_text = "".join(s["base"] for s in L["syls"])
        candidates = wipes[st, L["actor"], base_text]
        if not candidates:
            print("missing wipe at %s: %s" % (L["start"], base_text))
            continue
        e = candidates.popleft()
        prefix, edges = "", []
        for i, s in enumerate(L["syls"], 1):
            if i in e["marks"]:
                # A fixed symbol occupies a fullwidth space. The clip jumps
                # across it at the change of singer, before the next wipe.
                prefix += "　"
                s["split"] = True
                if i > 1:
                    edges.append(prefix)
                    want(st, prefix)
            base = s["base"]
            s["left"] = prefix + base[:len(base) - len(base.lstrip(" \t"))]
            prefix += base
            s["right"] = prefix.rstrip(" \t")
            edges.append(s["right"])
            want(st, s["left"])
            want(st, s["right"])
            for part in s["furi"]:
                want(st + "-furigana", part)
        ruby = readings[st + "-furigana", L["actor"], e["start"], e["end"]]
        parts = [p for s in L["syls"] for p in s["furi"]]
        actual = [ruby.popleft() for _ in range(min(len(ruby), len(parts)))]
        if len(e["clips"]) != len(edges) or [r["text"] for r in actual] != parts:
            print("wipe or reading mismatch at %s: %s" % (L["start"], base_text))
            continue
        matched.append((L, e, edges, actual))
    if not matched:
        print("lines checked: 0")
        return 1

    res = Measurer().run(jobs)

    def width_of(stylename, text):
        return res[jidx[(stylename, text)]][0]

    worst_wipe = worst_ruby = worst_tail = 0.0
    for L, e, edges, rubies in matched:
        st = L["style"]
        sc = e["scale"] / styles[st]["scalex"]
        drifts = [c - e["x"] - width_of(st, pre) * sc
                  for c, pre in zip(e["clips"], edges)]
        # The FINAL edge is deliberately overshot so the last glyph's outline
        # and shadow are fully swept; it is reported separately, not as drift.
        if len(drifts) > 1:
            worst_wipe = max(worst_wipe, max(abs(x) for x in drifts[:-1]))
        if drifts:
            worst_tail = max(worst_tail, drifts[-1])

        # Centre the whole run, then check every part. Comparing only the
        # centre of the union would miss two readings drawn on top of each other.
        ri = 0
        for first, end, parts in ruby_groups(L["syls"]):
            left = width_of(st, L["syls"][first]["left"])
            right = width_of(st, L["syls"][end - 1]["right"])
            spacing = rubies[ri]["spacing"]
            style = st + "-furigana"
            ruby_scale = rubies[ri]["scale"] / styles[style]["scalex"]
            widths = [width_of(style, p) + spacing * len(p) for p in parts]
            centre = e["x"] + (left + right) * sc / 2
            x = centre - (sum(widths) - spacing) * ruby_scale / 2
            for part, width in zip(parts, widths):
                off = rubies[ri]["x"] - x
                worst_ruby = max(worst_ruby, abs(off))
                if verbose and abs(off) > 2:
                    print("  ruby %-6s off by %+7.1f px  (line %s)"
                          % (part, off, L["start"]))
                x += width * ruby_scale
                ri += 1
        if verbose and any(abs(x) > 2 for x in drifts[:-1]):
            print("  wipe drift line %s: %s" % (L["start"],
                  " ".join("%+.0f" % x for x in drifts)))

    print("lines checked: %d" % len(matched))
    print("worst wipe-edge drift : %7.1f px" % worst_wipe)
    print("worst ruby centring   : %7.1f px" % worst_ruby)
    print("final-edge overshoot  : %7.1f px  (intentional: outline+shadow+1)"
          % worst_tail)
    return int(len(matched) != len(slines))


if __name__ == "__main__":
    sys.exit(main())
