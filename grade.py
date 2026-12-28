"""Marks one spoken answer, point by point.

The questions, the points and the explanations were written beforehand and checked against
the code. The AI model on this laptop never decides what is true. It gets one small question at
a time: does this answer say this point? And it must copy the words that say so. No words, no credit.

Two graders:
  by words   looks for the ways to say a point. Instant, needs no GPU, misses unusual wording.
  by model   a small language model through Ollama. Understands other wording, sometimes too kind.
eval/run.py lets both take the same exam. The better one marks you.
"""
from __future__ import annotations

import json
import re
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

import hear

HERE = Path(__file__).resolve().parent
NOT = {"not", "dont", "doesnt", "isnt", "arent", "wasnt", "didnt", "no", "never", "without", "instead", "rather", "wont", "cant", "cannot", "nobody", "nothing", "neither", "nor"}
APART = 40                                              # the parts of one point must stand within this many words
FILLERS = ("um", "uh", "basically", "like", "you know", "sort of", "kind of", "i mean", "actually", "literally")


@dataclass
class Mark:
    value: float                                        # 1 said it, 0.5 partly, 0 not
    quote: str = ""
    unsure: bool = False                                # the two graders did not agree


@dataclass
class Result:
    points: list
    traps: list                                         # one Mark per trap: 1 means you fell for it
    by: str
    score: float = 0
    rating: int = 1


# ---------- by words ----------
# Everyday words for the same thing. Wherever a way to say it has the first, the others count too.
ALSO = {"token": "word|words", "tokens": "word|words", "user": "people|person|somebody|someone|everybody|guy|guys|customer", "users": "people|everybody|somebody|persons",
        "key": "k", "keys": "k", "value": "v", "values": "v", "query": "q", "queries": "q", "launch": "start|starts|starting|call|calls", "launches": "starts|starting|calls",
        "idle": "bored|does nothing|nothing to do|sits there|sit there", "wait": "sit there|sits there", "block": "piece|pieces", "blocks": "pieces|little pieces",
        "kernel": "operation|operations|ops", "kernels": "operations|ops", "memory": "vram|ram", "earlier": "came before|everything before", "previous": "came before|everything before",
        "one at a time": "one after another|one after the other", "one by one": "one after another", "leave": "goes out|go out|goes away", "join": "comes in|come in|takes the place|take the place|gets in",
        "count": "counter", "grow": "longer|gets longer", "less": "not forever|doesnt grow forever|flattens", "different": "other", "waste": "for nothing|only a hundred|hardly use",
        "unused": "never use|hardly use|only use", "reserve": "block out|set aside|take the full|keep free", "maximum": "the full|worst case|for safety", "fast": "quick|quicker|speedy"}
_ways = {}


def _find(words, way):
    """Every place where this way of saying it stands. One small word may sit in between."""
    if way not in _ways:
        _ways[way] = [w for w, _, _ in hear.cut(way)]
    want, out = _ways[way], []
    for i, (w, _, _) in enumerate(words):
        if not want or not hear.same(w, want[0]):
            continue
        j, ok = i, True
        for x in want[1:]:
            if j + 1 < len(words) and hear.same(words[j + 1][0], x):
                j += 1
            elif j + 2 < len(words) and hear.same(words[j + 2][0], x):
                j += 2
            else:
                ok = False
                break
        if ok:
            out.append((i, j))
    return out


def by_words(ways, answer, trap=False) -> Mark:
    words = hear.cut(answer)
    more = [g + [x for way in g for x in ALSO.get(way, "").split("|") if x] for g in ways]
    spots = [sorted({s for way in g for s in _find(words, way)}) for g in more]
    hit = [s for s in spots if s]
    if len(hit) < len(ways):
        few = len(hit) / len(ways)
        return Mark(0.5 if not trap and few >= 0.66 else 0, "")
    best = None                                         # the tightest stretch that has one of each
    marks = sorted((a, b, g) for g, s in enumerate(spots) for a, b in s)
    for x, (a, _, _) in enumerate(marks):
        seen, end = set(), a
        for i, j, g in marks[x:]:
            if g not in seen:
                seen.add(g)
                end = max(end, j)
            if len(seen) == len(ways):
                if best is None or end - a < best[1] - best[0]:
                    best = (a, end)
                break
    a, b = best
    if b - a > APART:
        return Mark(0 if trap else 0.5, "")
    if trap:                                            # "it does NOT store the output" is no mistake
        around = {w for w, _, _ in words[max(0, a - 5):b + 1]}
        if around & NOT:
            return Mark(0)
    lo, hi = max(0, a - 3), min(len(words) - 1, b + 3)
    return Mark(1, answer[words[lo][1]:words[hi][2]].strip())


# ---------- by model ----------
SYSTEM = """You mark a spoken exam answer, one point at a time. The answer was dictated, so some words are misheard: "cash" can mean cache, "colonel" can mean kernel.
Judge only what the student said. Do not add what you know yourself. Naming a word without saying what it does is not enough. If the student says the opposite, the verdict is "no".
First copy into "quote" the exact words from the answer that say the point, or "" when nothing says it. Then the verdict: "yes" when those words state the point or clearly mean the same, "partly" when only half of it is there or it is vague, "no" otherwise."""
SHAPE = {"type": "object", "required": ["quote", "verdict"], "properties": {"quote": {"type": "string"}, "verdict": {"type": "string", "enum": ["yes", "partly", "no"]}}}


def settings():
    try:
        return json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def resting():
    """True while a game runs: then the AI model has to stay off the GPU."""
    try:
        s = json.loads((HERE.parent / "keeper" / "state.json").read_text(encoding="utf-8"))
        return time.time() * 1000 - s["at"] < 15000 and not s["ai"]["gpu"]
    except (OSError, ValueError, KeyError, TypeError):
        return False


class Model:
    def __init__(self, url="http://127.0.0.1:11434", name=""):
        self.url, self.name, self.asked = url.rstrip("/"), name, {}

    def _call(self, path, body=None, wait=90):
        req = urllib.request.Request(self.url + path, json.dumps(body).encode() if body is not None else None, {"content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=wait) as r:
            return json.loads(r.read())

    def find(self):
        """The model Alcom and Melvi already use, so no second one has to be loaded."""
        try:
            names = [m["name"] for m in self._call("/api/tags", wait=2).get("models", [])]
        except (OSError, ValueError):
            return ""
        if self.name in names:
            return self.name
        fits = [n for n in names if not re.search(r"cod(e|er)|repopilot|embed|:1b|llava|vision|moondream", n, re.I)]
        self.name = next((n for n in fits if n.startswith("llama3.1")), fits[0] if fits else "")
        return self.name

    def warm(self):
        try:
            self._call("/api/generate", {"model": self.name, "keep_alive": "10m"})
        except (OSError, ValueError):
            pass

    def ask(self, question, answer, point, trap=False):
        key = (self.name, question, answer, point, trap)
        if key not in self.asked:
            self.asked[key] = self._ask(question, answer, point, trap)
        return self.asked[key]

    def _ask(self, question, answer, point, trap):
        what = "Wrong claim (verdict yes only if the student states this as true)" if trap else "Point"
        # the part that stays the same comes first, so the model reads it only once for all points
        told = f'Question: {question}\n\nThe student\'s answer:\n"""\n{answer}\n"""\n\n{what}: {point}'
        r = self._call("/api/chat", {"model": self.name, "stream": False, "keep_alive": "10m", "format": SHAPE,
                                     "options": {"temperature": 0, "seed": 1, "num_predict": 220},
                                     "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": told}]})
        out = json.loads(r["message"]["content"])
        return {"yes": 1.0, "partly": 0.5}.get(out.get("verdict"), 0.0), str(out.get("quote") or "")


def really_said(quote, answer):
    """Models make up quotes. At least three quarters of the words must stand in the answer, in a row and in order."""
    q, a = [w for w, _, _ in hear.cut(quote)], [w for w, _, _ in hear.cut(answer)]
    if len(q) < 2 or not a:
        return False
    best, at = 0, {}
    for i, w in enumerate(a):
        at.setdefault(w, []).append(i)
    for start in at.get(q[0], []) + at.get(q[1], []):
        i, got = start, 0
        for w in q:
            nxt = next((k for k in at.get(w, []) if i <= k <= i + 3), None)
            if nxt is not None:
                got, i = got + 1, nxt + 1
        best = max(best, got)
    return best >= 0.75 * len(q)


def by_model(model, question, answer, text, ways, trap=False) -> Mark:
    value, quote = model.ask(question, answer, text, trap)
    if value and not really_said(quote, answer):
        return Mark(0, "", True)
    return Mark(value if not trap else float(value == 1), quote if value else "")


def both(words: Mark, model: Mark, trap=False) -> Mark:
    """The model decides. When the words clearly say otherwise it becomes half, and is shown as unsure."""
    if trap:
        return Mark(float(model.value == 1 and not model.unsure), model.quote or words.quote, model.value != words.value)
    if model.unsure:                                    # it said yes but could not point at the words
        return Mark(words.value, words.quote, True)
    if model.value == 0 and words.value == 1:
        return Mark(0.5, words.quote, True)
    return Mark(model.value, model.quote or words.quote, abs(model.value - words.value) == 1)


# ---------- one answer ----------
def score(points, values, traps):
    """0 to 10. Key points count double. Every wrong claim costs two."""
    full = sum(2 if p.must else 1 for p in points)
    got = sum((2 if p.must else 1) * v for p, v in zip(points, values))
    return round(max(0.0, 10 * got / full - 2 * sum(1 for t in traps if t)), 1)


def rating(s):
    """What this means for your memory: under 5 counts as forgotten."""
    return 1 if s < 5 else 2 if s < 7 else 3 if s < 9.5 else 4


def grade(question, points, traps, answer, model=None, way="both", tell=lambda done, n: None) -> Result:
    way = way if model and model.name else "words"
    w = [by_words(p.ways, answer) for p in points]
    t = [by_words(x.ways, answer, trap=True) for x in traps]
    if way != "words" and len(answer.split()) >= 4:
        try:
            jobs = [(p.text, p.ways, False) for p in points] + [(x.text, x.ways, True) for x in traps]
            got = []
            for i, (text, ways, trap) in enumerate(jobs):
                got.append(by_model(model, question, answer, text, ways, trap))
                tell(i + 1, len(jobs))
            pick = (lambda a, b, trap: b) if way == "model" else both
            w = [pick(a, b, False) for a, b in zip(w, got)]
            t = [pick(a, b, True) for a, b in zip(t, got[len(w):])]
        except (OSError, ValueError, KeyError):         # Ollama went away in the middle
            way = "words"
            w, t = [by_words(p.ways, answer) for p in points], [by_words(x.ways, answer, trap=True) for x in traps]
    r = Result(w, t, way)
    r.score = score(points, [m.value for m in w], [m.value for m in t])
    r.rating = rating(r.score)
    return r


def delivery(answer, secs):
    """How it sounded. Not part of the score."""
    n = len(answer.split())
    low = re.sub(r"[^a-z']+", " ", answer.lower())
    fill = {f: len(re.findall(rf"\b{f}\b", low)) for f in FILLERS}
    worst = max(fill, key=fill.get)
    out = []
    if n < 25:
        out.append(f"{n} words. That's a headline, not an answer.")
    elif n > 220:
        out.append(f"{n} words. An interviewer stops listening after about a minute.")
    if sum(fill.values()) >= 4:
        out.append(f"You said “{worst}” {fill[worst]} times.")
    return " ".join(out)
