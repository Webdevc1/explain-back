"""Which ten questions today, and how ready are you?

Everything you answer is one line in data/answers.jsonl, and lines are only ever added. All
the rest (what you know, what comes next, how fair the grader is) is worked out from that file
each time. So nothing can get out of step, and a crash costs at most the last answer.
"""
from __future__ import annotations

import json
import random
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import forget
import grade

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
DAY = 86400


@dataclass
class Known:
    memory: forget.Memory
    score: float
    times: int = 1
    last: float = 0


@dataclass
class Book:
    """Everything that follows from the log."""
    known: dict = field(default_factory=dict)       # question -> Known
    answers: list = field(default_factory=list)     # with the corrections worked in
    guesses: list = field(default_factory=list)     # (chance you'd still know it, did you) for every repeat


class Log:
    def __init__(self, folder=DATA):
        self.file = Path(folder) / "answers.jsonl"

    def add(self, row: dict) -> dict:
        self.file.parent.mkdir(parents=True, exist_ok=True)
        row.setdefault("t", round(time.time(), 3))
        line = json.dumps(row, ensure_ascii=False)
        with open(self.file, "a+b") as f:
            f.seek(0, 2)
            if f.tell():                            # an unfinished line from a crash: do not write behind it
                f.seek(-1, 2)
                if f.read(1) != b"\n":
                    f.write(b"\n")
            f.write(line.encode("utf-8") + b"\n")
            f.flush()
        return row

    def rows(self):
        try:
            raw = self.file.read_bytes().decode("utf-8", "replace")
        except OSError:
            return []
        out = []
        for line in raw.split("\n"):
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and "kind" in row and "t" in row:
                out.append(row)
        return out


def replay(rows, cards) -> Book:
    fixes = {}
    for r in rows:
        if r["kind"] == "fix":
            fixes.setdefault(r["of"], {})[(r.get("what", "point"), r["n"])] = r["to"]
    book = Book()
    for r in sorted((r for r in rows if r["kind"] == "answer"), key=lambda r: r["t"]):
        c = cards.get(r["card"])
        if not c or len(r["marks"]) != len(c.points):
            continue                                # the question was rewritten since
        marks, traps = list(r["marks"]), list(r.get("traps", []))
        for (what, n), to in fixes.get(r["t"], {}).items():
            row = marks if what == "point" else traps
            if n < len(row):
                row[n] = to
        s = grade.score(c.points, marks, traps)
        rate, now, old = grade.rating(s), r["t"] / DAY, book.known.get(c.key)
        if old and now - old.memory.last >= 1:
            book.guesses.append((forget.chance(old.memory, now), rate > 1))
        m = forget.review(old.memory if old else None, rate, now)
        book.known[c.key] = Known(m, s, old.times + 1 if old else 1, r["t"])
        book.answers.append({**r, "marks": marks, "traps": traps, "score": s, "fixed": bool(fixes.get(r["t"]))})
    return book


def chance(book, key, now):
    k = book.known.get(key)
    return forget.chance(k.memory, now / DAY) if k else 0.0


def today(book, now):
    """When this day began. Your day ends at 4 in the morning, not at midnight."""
    d = datetime.fromtimestamp(now - 4 * 3600)
    return d.replace(hour=0, minute=0, second=0, microsecond=0).timestamp() + 4 * 3600


def done_today(book, now):
    start = today(book, now)
    return [a for a in book.answers if a["t"] >= start and not a.get("again")]


def pick(cards, book, now, most=10, main="servellm", wanted=0.9, new_at_least=3, gone=()):
    """First what you are about to forget, the most asked first. At least three new ones, as long as there are any."""
    seen = {a["card"] for a in done_today(book, now)}
    left = max(0, most - len(seen))
    soon = now + 12 * 3600                          # what drops under 90% before tomorrow's round belongs in today's
    due = [k for k in book.known if k in cards and k not in seen and k not in gone and chance(book, k, soon) < wanted]
    due.sort(key=lambda k: (-(1 - chance(book, k, now)) * cards[k].ask, k))
    fresh = [k for k in cards if k not in book.known and k not in gone]
    order = {k: i for i, k in enumerate(cards)}
    first = sorted((k for k in fresh if cards[k].folder == main), key=lambda k: (-cards[k].ask, order[k]))
    other = sorted((k for k in fresh if cards[k].folder != main), key=lambda k: (-cards[k].ask, order[k]))
    fresh = []
    while first or other:                           # one from another project after every four
        fresh += first[:4] + other[:1]
        first, other = first[4:], other[1:]
    new_today = sum(1 for a in done_today(book, now) if book.known[a["card"]].times == 1)
    room = min(len(fresh), max(left - len(due), min(new_at_least - new_today, left)))
    out = due[:left - max(0, room)] + fresh[:max(0, room)]
    # the very first round goes from the big picture down, after that the order changes every day
    return _mix(out, cards, random.Random(int(today(book, now))) if book.known else None)


def _mix(keys, cards, rnd):
    """Not two from the same topic in a row: recalling is harder when the topic jumps, and sticks better."""
    keys, out = list(keys), []
    if rnd:
        rnd.shuffle(keys)
    while keys:
        last = cards[out[-1]].topic if out else None
        k = next((k for k in keys if cards[k].topic != last), keys[0])
        keys.remove(k)
        out.append(k)
    return out


def ready(cards, book, now, folder=None):
    """The score you'd get if you were asked right now: chance that you still know it, times how well you said it.
    What you were never asked counts as zero. Questions that are asked more often count more."""
    mine = [c for c in cards.values() if folder in (None, c.folder)]
    full = sum(c.ask for c in mine)
    return sum(c.ask * chance(book, c.key, now) * book.known[c.key].score / 10 for c in mine if c.key in book.known) / full if full else 0


def weak(cards, book, now, most=3):
    """Topics where you lose the most, of those you have been asked about."""
    t = {}
    for k, v in book.known.items():
        if k in cards:
            t.setdefault((cards[k].project, cards[k].topic), []).append(v.score)
    return sorted(((sum(v) / len(v), p, name) for (p, name), v in t.items()), key=lambda x: x[0])[:most]


def streak(book, now):
    days, d = {today(book, a["t"]) for a in book.answers}, today(book, now)
    n = 0
    if d not in days:
        d = today(book, d - 3600)
    while d in days:
        n, d = n + 1, today(book, d - 3600)
    return n


# ---------- can you trust it? ----------
def fairness(book):
    """How often the grader gave the same mark as you, on answers you marked yourself BEFORE seeing its marks.
    Marks you corrected afterwards are counted apart: once you have seen a mark, you tend to agree with it."""
    from eval.run import kappa
    pairs = [(m, g) for a in book.answers if a.get("mine") and not a.get("again") for m, g in zip(a["mine"], a["given"])]
    given = sum(len(a["marks"]) for a in book.answers)
    fixed = sum(1 for a in book.answers for x, y in zip(a["marks"], a.get("given", a["marks"])) if x != y)
    return {"blind": sum(1 for a in book.answers if a.get("mine")), "pairs": len(pairs), "agree": sum(a == b for a, b in pairs) / len(pairs) if pairs else None,
            "kappa": kappa(pairs) if len(pairs) > 9 else None, "fixed": fixed, "given": given}


def calibration(book):
    """Is the forgetting model right about you? What it expected against what happened."""
    g = book.guesses
    return {"repeats": len(g), "expected": sum(p for p, _ in g) / len(g), "real": sum(ok for _, ok in g) / len(g)} if g else None
