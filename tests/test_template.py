"""Exercise the installed Aegisub templater and the same files shipped to users."""
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from karaoke_ass.check_layout import applied_events, syllables
from karaoke_ass.import_lyrics import reserved_problems

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (ROOT / "template/two-row-karaoke.ass").read_text(encoding="utf-8")
SPLIT = r"{\kf20}星|ほ{\kf40}#|し{\kf30}の{\kf25}光|ひ{\kf30}＃｜か{\kf55}#|り"


def lyric(actor, text, start=2, end=4):
    return (f"Dialogue: 0,0:00:{start:02}.00,0:00:{end:02}.00,"
            f"Kara,{actor},0,0,0,,{text}\n")


def timings(text):
    return re.findall(r"\\t\((\d+),(\d+),", text)


class TemplateTests(unittest.TestCase):
    def test_example_templates_match(self):
        for path in (ROOT / "examples").glob("*.ass"):
            with self.subTest(example=path.name):
                header = path.read_text(encoding="utf-8").split("Dialogue:", 1)[0]
                # Examples vary only in font size, layout and singer symbols.
                header = re.sub(r"(Style: Kara,[^,]+,)\d+,", r"\g<1>100,", header)
                header = re.sub(r"layoutmode = [123];", "layoutmode = 1;", header)
                header = header.replace("partmarks = 1;", "partmarks = 0;")
                self.assertEqual(header, TEMPLATE)

    def cli(self, *args):
        result = subprocess.run(
            [sys.executable, "-m", "karaoke_ass.cli", *args],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def apply(self, lyrics, template=TEMPLATE):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.source = Path(tmp.name) / "source.ass"
        self.output = Path(tmp.name) / "applied.ass"
        self.source.write_text(template + lyrics, encoding="utf-8")
        self.cli("apply", self.source, self.output)
        events = self.output.read_text(encoding="utf-8").splitlines()
        return [s.split(",", 9)[9] for s in events if s.startswith("Dialogue:")]

    def test_continuations(self):
        self.assertEqual(reserved_problems(SPLIT + r"{\k20}#{\k10}＃|い"), [])
        for bad in ("#tag", "＃tag|かな", "|ほし", "｜ほし"):
            self.assertTrue(reserved_problems(bad))
        bases = syllables(SPLIT)
        self.assertEqual([s["base"] for s in bases], ["星", "の", "光"])
        self.assertEqual([s["dur"] for s in bases], [600, 300, 1100])

    def test_import_duet(self):
        duet = ROOT / "examples/ja-duet.ass"
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "import.ass"
            self.cli("import", duet, "-t", duet, "-o", out, "--keep-names")
            self.assertEqual(out.read_text(encoding="utf-8"),
                             duet.read_text(encoding="utf-8"))

    def test_split_reading(self):
        lines = self.apply(lyric("", SPLIT))
        events = applied_events(self.output)
        self.assertEqual([e["text"] for e in events if e["layer"] == 2], ["星の光"])
        self.assertFalse(any(e["layer"] == 6 for e in events))
        for layer in (4, 5):
            ruby = [e for e in events if e["layer"] == layer]
            self.assertEqual([e["text"] for e in ruby], list("ほしひかり"))
            self.assertTrue(all(a["x"] < b["x"] for a, b in zip(ruby, ruby[1:])))
        wipes = [timings(line) for line in lines if timings(line)]
        self.assertIn([("2000", "2600"), ("2600", "2900"), ("2900", "4000")], wipes)
        times = ["2000", "2200", "2600", "2900", "3150", "3450", "4000"]
        for i in (0, 1, 3, 4, 5):
            self.assertIn([(times[i], times[i + 1])], wipes)

    def test_simultaneous_parts_and_forced_break(self):
        text = (r"{\kf20}中|ちゅ{\kf20}#|う{\kf20}国|ご{\kf20}#|く"
                r"{\kf30}魂|＜た{\kf30}#|ま{\kf30}#|し{\kf30}#|い")
        self.apply(lyric("A", text) + lyric("B", text))
        events = applied_events(self.output)
        rows = [e["y"] for e in events if e["layer"] == 2]
        self.assertEqual(len(set(rows)), 2)
        self.assertFalse(any(e["layer"] == 6 for e in events))
        report = self.cli("check-layout", self.source, self.output)
        self.assertIn("lines checked: 2", report)
        errors = re.findall(r"worst .*?:\s+([\d.]+) px", report)
        self.assertEqual(len(errors), 2)
        self.assertLess(max(map(float, errors)), 2, report)

    def test_part_changes(self):
        text = r"{\kf50}君|きみ{\kf50\-B}僕|ぼく{\kf50\-All}歌|うた{\kf50}う"
        marked = TEMPLATE.replace("partmarks = 0", "partmarks = 1")
        lines = self.apply(lyric("A", text), marked)
        events = applied_events(self.output)
        marks = [e for e in events if e["layer"] == 6]
        self.assertEqual([e["text"] for e in marks], ["♥", "♠", "★"])
        self.assertFalse(any(e["clips"] for e in marks))
        wipe = next(line for line in lines if line.endswith("う") and r"\1c" in line
                    and r"\t(" in line)
        self.assertEqual(timings(wipe), [
            ("2000", "2500"), ("2500", "2500"), ("2500", "3000"),
            ("3000", "3000"), ("3000", "3500"), ("3500", "4000"),
        ])
        colours = re.findall(r"\\1c(&H\w+&)", wipe)
        self.assertEqual(len(set(colours)), 3)
        for part, colour in zip(("きみ", "ぼく", "うた"), colours):
            self.assertTrue(any(s.endswith(part) and colour in s for s in lines))

    def test_busy_row(self):
        self.apply(lyric("A", r"{\kf600}あ", end=8)
                   + lyric("B", r"{\kf200}い")
                   + lyric("B", r"{\kf200}う", start=5, end=7))
        rows = [e["y"] for e in applied_events(self.output) if e["layer"] == 2]
        self.assertNotEqual(rows[0], rows[1])
        self.assertEqual(rows[1], rows[2])
