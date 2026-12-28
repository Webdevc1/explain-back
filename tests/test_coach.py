"""python tests/test_coach.py      everything that can be checked without a window. A few seconds."""
import json
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import cards as C           # noqa: E402
import claude_tools         # noqa: E402
import connect              # noqa: E402
import day                  # noqa: E402
import forget               # noqa: E402
import grade                # noqa: E402
import wait                 # noqa: E402

CARDS = C.load()
KV = CARDS["servellm/kv-why"]
NOON = time.mktime((2027, 1, 10, 12, 0, 0, 0, 0, -1))


class Forgetting(unittest.TestCase):
    def test_same_numbers_as_the_reference(self):
        """(day, rating, stability, difficulty) from the official py-fsrs 6.3.4."""
        m = None
        for d, r, s, h in REFERENCE:
            m = forget.review(m, r, d)
            self.assertAlmostEqual(m.stability, s, 5)
            self.assertAlmostEqual(m.difficulty, h, 5)

    def test_ninety_percent_means_ninety_percent(self):
        m = forget.review(None, 3, 0)
        self.assertAlmostEqual(forget.chance(m, forget.days_until(m, 0.9)), 0.9)
        self.assertAlmostEqual(forget.chance(m, forget.days_until(m, 0.7)), 0.7)


class Questions(unittest.TestCase):
    def test_every_question_can_be_answered_by_its_own_sheet(self):
        for k, c in CARDS.items():
            with self.subTest(k):
                r = grade.grade(c.question, c.points, c.traps, c.best)
                self.assertEqual([p.text for p, m in zip(c.points, r.points) if m.value < 1], [])
                self.assertEqual([t.text for t, m in zip(c.traps, r.traps) if m.value], [])
                for p in c.points + c.deeper_points:
                    self.assertEqual(grade.by_words(p.ways, p.text).value, 1, p.text)
                for t in c.traps:
                    self.assertEqual(grade.by_words(t.ways, t.text, trap=True).value, 1, t.text)

    def test_the_shown_code_does_not_give_the_answer_away(self):
        for k, c in CARDS.items():
            s = C.shown(c)
            if s:
                self.assertFalse([x for x in s[2] if "#" in x and "(comment hidden)" not in x], k)

    def test_a_mistake_in_a_question_file_is_found(self):
        f = Path(tempfile.mkdtemp()) / "x.txt"
        for bad in ("@ a | b | 9 | c\n", "? no card\n", "@ a | t | 1 | f\n? q\n** p = w\n > d\n", "@ a | t | 1 | f\n? q\n** p\n > d\n! b\n", "@ a | t | 1 | f\n? q\n* p = w\n > d\n! w\n"):
            f.write_text(bad)
            self.assertRaises(C.Broken, C.read, f)


class Marking(unittest.TestCase):
    def one(self, answer):
        r = grade.grade(KV.question, KV.points, KV.traps, answer)
        return [m.value for m in r.points], [m.value for m in r.traps], r.score

    def test_misheard_words_count(self):
        p, _, _ = self.one("The cave cash keeps the keys and the values of all the previous torque ins, for each layer.")
        self.assertEqual(p[0], 1)

    def test_saying_it_is_not_so_is_no_mistake(self):
        self.assertEqual(self.one("It does not store the output, it stores the keys and values of the earlier tokens.")[1], [0])
        self.assertEqual(self.one("It stores the output of the model.")[1], [1])

    def test_words_far_apart_are_not_a_point(self):
        far = "Keys. " + "blah " * 60 + "values. " + "blah " * 60 + "earlier."
        self.assertLess(self.one(far)[0][0], 1)

    def test_nothing_said_is_zero(self):
        for a in ("", "I don't know", "um"):
            self.assertEqual(self.one(a)[2], 0)

    def test_made_up_quotes_give_no_credit(self):
        a = "It keeps the keys and values of the previous tokens around."
        self.assertTrue(grade.really_said("keeps the keys and values", a))
        self.assertTrue(grade.really_said("Keeps the keys and the values of previous tokens", a))
        for q in ("avoids recomputing everything", "values keys tokens previous", "keys", ""):
            self.assertFalse(grade.really_said(q, a), q)

    def test_the_two_graders_together(self):
        M = grade.Mark
        self.assertEqual(grade.both(M(0), M(1, "q")).value, 1)             # unusual words, but the model understood
        self.assertEqual(grade.both(M(0), M(0, "", True)).value, 0)        # it said yes and could not show where
        both = grade.both(M(1, "q"), M(0))
        self.assertEqual((both.value, both.unsure), (0.5, True))

    def test_when_ollama_dies_in_the_middle_it_still_marks(self):
        class Dying(grade.Model):
            n = 0

            def _ask(self, *a):
                self.n += 1
                if self.n > 2:
                    raise OSError("gone")
                return 1.0, "keys and values"
        r = grade.grade(KV.question, KV.points, KV.traps, "It stores the keys and values of all earlier tokens.", Dying(name="x"))
        self.assertEqual((r.by, r.points[0].value), ("words", 1))

    def test_score(self):
        self.assertEqual(grade.score(KV.points, [1, 1, 1, 1], [0]), 10)
        self.assertEqual(grade.score(KV.points, [1, 1, 1, 1], [1]), 8)
        self.assertEqual(grade.score(KV.points, [0, 0, 0, 0], [1]), 0)


class Days(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        self.log = day.Log(self.dir)

    def say(self, key, value, t, **k):
        c = CARDS[key]
        marks = [value] * len(c.points)
        return self.log.add({"kind": "answer", "card": key, "marks": marks, "given": marks, "traps": [], "t": t, **k})

    def book(self):
        return day.replay(self.log.rows(), CARDS)

    def test_the_first_day(self):
        p = day.pick(CARDS, self.book(), NOON)
        self.assertEqual((len(p), len(set(p)), p[0]), (10, 10, "servellm/what-is-it"))
        self.assertTrue(all(CARDS[a].topic != CARDS[b].topic for a, b in zip(p, p[1:])))

    def test_answered_ones_do_not_come_twice_a_day_and_wrong_ones_come_back_tomorrow(self):
        for i, k in enumerate(day.pick(CARDS, self.book(), NOON)[:4]):
            self.say(k, 0 if i == 0 else 1, NOON + i)
        p = day.pick(CARDS, self.book(), NOON + 60)
        self.assertEqual(len(p), 6)
        self.assertFalse(set(p) & set(self.book().known))
        self.assertIn("servellm/what-is-it", day.pick(CARDS, self.book(), NOON + 86400))

    def test_always_a_few_new_ones(self):
        for i, k in enumerate(list(CARDS)[:40]):
            self.say(k, 0, NOON - 86400 * 3 + i)
        p = day.pick(CARDS, self.book(), NOON)
        self.assertEqual((len(p), sum(k not in self.book().known for k in p)), (10, 3))

    def test_two_in_the_morning_is_still_the_same_day(self):
        self.say("servellm/kv-why", 1, NOON + 10 * 3600)                   # 22:00
        self.assertEqual(len(day.done_today(self.book(), NOON + 14 * 3600)), 1)     # 02:00
        self.assertEqual(len(day.done_today(self.book(), NOON + 17 * 3600)), 0)     # 05:00
        self.assertEqual(day.streak(self.book(), NOON + 17 * 3600), 1)

    def test_code_that_is_gone_is_never_asked(self):
        self.assertNotIn("servellm/what-is-it", day.pick(CARDS, self.book(), NOON, gone={"servellm/what-is-it"}))

    def test_your_correction_counts(self):
        r = self.say("servellm/kv-why", 1, NOON)
        self.log.add({"kind": "fix", "of": r["t"], "what": "point", "n": 0, "to": 0})
        b = self.book()
        self.assertLess(b.known["servellm/kv-why"].score, 10)
        self.assertEqual((day.fairness(b)["fixed"], day.fairness(b)["agree"]), (1, None))

    def test_a_torn_last_line_costs_one_answer(self):
        self.say("servellm/kv-why", 1, NOON)
        with open(self.log.file, "ab") as f:
            f.write(b'{"kind": "answer", "card": "servellm/att')              # the power went out here
        self.say("servellm/attention", 1, NOON + 5)
        self.assertEqual(set(self.book().known), {"servellm/kv-why", "servellm/attention"})

    def test_ready_falls_over_time(self):
        self.say("servellm/kv-why", 1, NOON)
        a, b = (day.ready(CARDS, self.book(), NOON + d * 86400, "servellm") for d in (0, 60))
        self.assertTrue(0 < b < a < 0.05)


class Outside(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)

    def test_claude_gets_the_sheet_only_after_an_answer(self):
        self.assertIn("haven't answered", claude_tools.marking_sheet("servellm/kv-why", " "))
        self.assertIn("keys and values", claude_tools.marking_sheet("servellm/kv-why", "it stores the output"))
        r = claude_tools.answer({"method": "tools/call", "params": {"name": "save_marks", "arguments": {"question_id": "servellm/kv-why", "answer": "x", "points": [1]}}})
        self.assertTrue(r["isError"])

    def test_when_it_may_ask(self):
        old, wait.HERE, good, wait.win.good_moment = wait.HERE, self.dir / "coach", wait.win.good_moment, lambda: True
        self.addCleanup(setattr, wait, "HERE", old)
        self.addCleanup(setattr, wait.win, "good_moment", good)
        (self.dir / "coach" / "data").mkdir(parents=True)
        (self.dir / "keeper").mkdir()
        self.assertTrue(wait.time_to_ask(NOON))
        self.assertFalse(wait.time_to_ask(NOON - 4 * 3600))                 # 8 in the morning
        self.assertTrue(wait.time_to_ask(NOON + 13 * 3600))                 # 1 at night
        (self.dir / "keeper" / "state.json").write_text(json.dumps({"at": NOON * 1000, "mode": "live"}))
        self.assertFalse(wait.time_to_ask(NOON))                            # OBS is open
        self.assertTrue(wait.time_to_ask(NOON + 60))                        # the keeper went quiet
        (self.dir / "coach" / "data" / "nudge.json").write_text(json.dumps({"until": NOON + 7200}))
        self.assertFalse(wait.time_to_ask(NOON + 60))
        self.assertTrue(wait.time_to_ask(NOON + 7300))

    def test_connecting_keeps_other_settings(self):
        f = self.dir / "claude_desktop_config.json"
        f.write_text('{"mcpServers": {"project-memory": {"command": "x"}}, "preferences": {"a": 1}}')
        self.assertEqual(connect.change(f, {"command": "py", "args": ["a"]}), "connected")
        d = json.loads(f.read_text())
        self.assertEqual((sorted(d["mcpServers"]), d["preferences"]), (["explain-back-coach", "project-memory"], {"a": 1}))


class OtherLanguages(unittest.TestCase):
    def test_finds_the_right_lines(self):
        js = "const a = 1;\nexport function join(a, b) {\n  if (a) {\n    return b;\n  }\n  return a;\n}\nconst one = x => x + 1;\nclass C {\n  sync(x) {\n    return x;\n  }\n}\nself.addEventListener('fetch', e => {\n  go(e);\n});\n"
        got = lambda name: C._other_language(Path("x.js"), js, name)
        self.assertEqual(got("join")[1:], (2, "\n".join(js.splitlines()[1:7])))
        self.assertEqual(got("one")[1:], (8, "const one = x => x + 1;"))
        self.assertEqual(got("sync")[1:], (10, "\n".join(js.splitlines()[9:12])))
        self.assertEqual(got("fetch")[1:], (14, "\n".join(js.splitlines()[13:16])))
        self.assertIsNone(got("nothing"))
        self.assertEqual(C._other_language(Path("x.ps1"), "function Read-Command($x) {\n  $x\n}\n", "read-command")[1:], (1, "function Read-Command($x) {\n  $x\n}"))


REFERENCE = ((0, 3, 2.3065, 2.118104), (2, 3, 10.964332, 2.111214), (11, 1, 1.505217, 7.392238), (12, 2, 2.715989, 8.254075), (12, 3, 2.715989, 8.241049),
             (17, 4, 12.30907, 7.638518), (57, 3, 42.556648, 7.626108), (60, 2, 45.019503, 8.409328))


if __name__ == "__main__":
    unittest.main(verbosity=1)
