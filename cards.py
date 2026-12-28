"""Reads the questions, and checks them against your real code.

    python cards.py             is every question still right about the code?
    python cards.py --accept    I looked at the changed ones, they are fine
"""
from __future__ import annotations

import ast
import hashlib
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
SEAS = HERE.parent
CHECKED = HERE / "questions" / "checked.json"


@dataclass
class Point:
    text: str                                   # what a good answer says
    ways: list                                  # ways to say it: [[a, b], [c]] means (a or b) and c
    must: bool = False                          # counts double
    dig: str = ""                               # the follow-up question when it was missing


@dataclass
class Trap:
    text: str                                   # a common wrong claim
    ways: list
    why: str = ""


@dataclass
class Card:
    key: str
    folder: str
    project: str
    topic: str
    ask: int                                    # how likely an interviewer asks this: 3 is almost certain
    anchor: str                                 # the code it is about
    question: str = ""
    show: tuple = ()                            # (file, a piece of the line, how many lines around it)
    points: list = field(default_factory=list)
    traps: list = field(default_factory=list)
    best: str = ""
    deeper: str = ""
    deeper_points: list = field(default_factory=list)


class Broken(ValueError):
    pass


def _split(text, sign, where):
    a, eq, b = text.partition(f" {sign} ")
    if not eq:
        raise Broken(f"{where}: missing '{sign}'")
    ways = [[w.strip() for w in g.split("|") if w.strip()] for g in b.split(" / ")]
    if not all(ways):
        raise Broken(f"{where}: an empty way to say it")
    return a.strip(), ways


def read(path: Path) -> list[Card]:
    cards, folder, name, last, deep = [], path.stem, path.stem, None, False
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        where, line = f"{path.name}:{n}", line.rstrip()
        if not line or line.startswith("# "):
            continue
        mark, _, rest = line.strip().partition(" ")
        if not cards and mark == "folder:":
            folder = rest.strip()
        elif not cards and mark == "name:":
            name = rest.strip()
        elif mark == "@":
            parts = [p.strip() for p in rest.split("|")]
            if len(parts) != 4 or parts[2] not in "123":
                raise Broken(f"{where}: needs  @ short-name | topic | 1 to 3 | file::symbol")
            cards.append(Card(f"{folder}/{parts[0]}", folder, name, parts[1], int(parts[2]), parts[3]))
            last, deep = None, False
        elif not cards:
            raise Broken(f"{where}: a question starts with @")
        elif mark == "?":
            cards[-1].question = rest
        elif mark == "show:":
            f, needle, around = (p.strip() for p in rest.rsplit("|", 2)) if rest.count("|") >= 2 else (*(p.strip() for p in rest.split("|")), 2)
            cards[-1].show = (f, needle, int(around))
        elif mark in ("*", "**"):
            text, ways = _split(rest, "=", where)
            last = Point(text, ways, mark == "**")
            (cards[-1].deeper_points if deep else cards[-1].points).append(last)
        elif mark == "x":
            text, ways = _split(rest, "=", where)
            last = Trap(text, ways)
            cards[-1].traps.append(last)
        elif mark == ">":
            if isinstance(last, Trap):
                last.why = rest
            elif isinstance(last, Point):
                last.dig = rest
            else:
                raise Broken(f"{where}: '>' belongs under a point")
        elif mark == "!":
            cards[-1].best = rest
        elif mark == "+":
            cards[-1].deeper, deep = rest, True
        else:
            raise Broken(f"{where}: I don't understand this line")
    for c in cards:
        if not (c.question and c.best and c.points and any(p.must for p in c.points)):
            raise Broken(f"{c.key}: needs a question, at least one ** point and a best answer")
        if any(not p.dig for p in c.points) or any(not t.why for t in c.traps) or bool(c.deeper) != bool(c.deeper_points):
            raise Broken(f"{c.key}: a point without a follow-up, a trap without a reason, or half a deeper question")
    return cards


def load(folder=HERE / "questions") -> dict[str, Card]:
    out = {}
    for f in sorted(folder.glob("*.txt")):
        for c in read(f):
            if c.key in out:
                raise Broken(f"{c.key} is there twice")
            out[c.key] = c
    return out


# ---------- the code behind a question ----------
def file_of(card, name, seas=SEAS):
    for p in (seas / card.folder / name, seas / name):
        if p.is_file():
            return p


def code_of(card, seas=SEAS):
    """(file, first line, the code) of the thing the question is about, or None when it is gone."""
    name, _, symbol = card.anchor.partition("::")
    path = file_of(card, name, seas)
    if not path:
        return None
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    if not symbol:
        return path, 1, text
    if path.suffix != ".py":
        return _other_language(path, text, symbol)
    try:
        node = ast.parse(text)
    except SyntaxError:
        return None
    for part in symbol.split("."):
        node = next((x for x in node.body if getattr(x, "name", None) == part or isinstance(x, ast.Assign) and any(getattr(t, "id", None) == part for t in x.targets)), None)
        if node is None:
            return None
    first = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])])
    return path, first, "\n".join(text.splitlines()[first - 1:node.end_lineno])


def _other_language(path, text, name):
    """JavaScript and PowerShell, without a parser: from the line that defines it to the } that stands just as far left."""
    n, lines = re.escape(name), text.splitlines()
    begins = re.compile(rf"^\s*(export\s+)?(default\s+)?(async\s+)?function\*?\s+{n}\b|^\s*(export\s+)?(const|let|var)\s+{n}\s*=|^\s*(async\s+)?{n}\s*\([^)]*\)\s*\{{|addEventListener\('{n}'", re.I if path.suffix == ".ps1" else 0)
    for i, l in enumerate(lines):
        if begins.search(l):
            if l.count("{") <= l.count("}"):
                return path, i + 1, l
            left = len(l) - len(l.lstrip())
            end = next((k for k in range(i + 1, len(lines)) if re.match(rf"\s{{{left}}}[}}\])]", lines[k])), len(lines) - 1)
            return path, i + 1, "\n".join(lines[i:end + 1])


def shown(card, seas=SEAS):
    """The lines to show with the question: (file, first line, lines, which one it is about)."""
    if not card.show:
        return None
    name, needle, around = card.show
    path = file_of(card, name, seas)
    if not path:
        return None
    lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    at = next((i for i, x in enumerate(lines) if needle in x), None)
    if at is None:
        return None
    a, b = max(0, at - around), min(len(lines), at + around + 1)
    return path, a + 1, [_without_comment(x) for x in lines[a:b]], at - a


def _without_comment(line):
    """The comments in the code often say why it is there. That would give the answer away."""
    quote = ""
    for i, ch in enumerate(line):
        if quote:
            quote = "" if ch == quote and line[i - 1] != "\\" else quote
        elif ch in "\"'":
            quote = ch
        elif ch == "#":
            return line[:i].rstrip() if line[:i].strip() else line[:i] + "# (comment hidden)"
    return line


def mark_of(card, seas=SEAS):
    """A fingerprint of the code behind a question. Spaces do not count."""
    code = code_of(card, seas)
    if not code or (card.show and not shown(card, seas)):
        return None
    return hashlib.sha256(re.sub(r"\s+", " ", code[2]).encode()).hexdigest()[:16]


def checked():
    try:
        return json.loads(CHECKED.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def state(card, seen=None, seas=SEAS):
    """ok, changed (the code is different now), or gone (the code is not there any more)"""
    now, was = mark_of(card, seas), (checked() if seen is None else seen).get(card.key)
    return "gone" if now is None else "ok" if was in (None, now) else "changed"


if __name__ == "__main__":
    all_cards = load()
    if "--accept" in sys.argv:
        CHECKED.write_text(json.dumps({k: mark_of(c) for k, c in all_cards.items()}, indent=1), encoding="utf-8")
    seen = checked()
    bad = [(k, state(c, seen), c.anchor) for k, c in all_cards.items() if state(c, seen) != "ok"]
    for k, s, a in bad:
        print(f"{s:8} {k}   {a}")
    print(f"{len(all_cards)} questions, {len(all_cards) - len(bad)} match the code.")
