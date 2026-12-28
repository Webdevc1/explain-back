"""Comparing dictated words. "cash" for "cache" and "cueda" for "CUDA" have to count."""
from __future__ import annotations

import re

WORD = re.compile(r"[a-z0-9]+(?:\.[0-9]+)?|[\u0900-\u097F]+")
NUMBERS = {w: str(i) for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
NUMBERS |= {w: str(20 + 10 * i) for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
HEARD = {"cash": "cache", "cashed": "cached", "cashing": "caching", "catch": "cache", "cueda": "cuda", "kuda": "cuda", "cooler": "cuda", "coda": "cuda", "rapes": "ropes", "colonel": "kernel",
         "colonels": "kernels", "kernal": "kernel", "wait's": "weights", "waits": "waits", "que": "queue", "cue": "queue", "ques": "queues", "tries": "tries", "tree": "trie", "try": "trie",
         "quarry": "query", "quarries": "queries", "loggets": "logits", "logics": "logits", "lodges": "logits", "soft": "soft", "softmacs": "softmax", "torque": "token", "talkin": "token", "talking": "token"}


def stem(w: str) -> str:
    if len(w) < 4 or not w.isalpha():
        return w
    for end, put in (("ies", "y"), ("sses", "ss"), ("ches", "ch"), ("shes", "sh"), ("xes", "x"), ("ing", ""), ("ed", ""), ("s", "")):
        if w.endswith(end):
            if end == "s" and w[-2] in "su":
                return w
            base = w[: -len(end)] + put
            if end in ("ing", "ed"):
                if len(base) < 3 or not re.search("[aeiouy]", base):
                    return w
                if len(base) > 3 and base[-1] == base[-2] and base[-1] not in "lsz":
                    base = base[:-1]
            return base[:-1] if len(base) > 4 and base.endswith("e") else base
    return w[:-1] if len(w) > 4 and w.endswith("e") else w


def cut(text: str):
    """[(word, where it starts, where it ends)]. Apostrophes go (don't -> dont), "twenty four" becomes 24."""
    low = re.sub(r"(?<=\d),(?=\d{3})", "", text.lower().replace("\u2019", "'"))
    low = re.sub(r"(?<=[a-z])'(?=[a-z])", "\0", low)                            # same length, so places stay right
    out = []
    for m in re.finditer(r"[a-z0-9\0]+(?:\.[0-9]+)?|[\u0900-\u097F]+", low):
        w = m.group().replace("\0", "")
        w = HEARD.get(w, w)
        if w in NUMBERS:
            w = NUMBERS[w]
            if out and out[-1][0] in ("20", "30", "40", "50", "60", "70", "80", "90") and len(w) == 1 and w != "0" and out[-1][3]:
                p = out.pop()
                out.append((str(int(p[0]) + int(w)), p[1], m.end(), False))
                continue
            out.append((w, m.start(), m.end(), True))
            continue
        out.append((stem(w), m.start(), m.end(), False))
    return [(w, a, b) for w, a, b, _ in out]


_SAME = str.maketrans({"v": "w", "f": "w", "c": "k", "q": "k", "g": "k", "z": "s", "j": "s", "x": "k", "d": "t", "b": "p", "y": "i", "n": "m"})


def sound(w: str) -> str:
    w = w.replace("ph", "f").replace("ck", "k").replace("sh", "s").replace("ch", "k").replace("th", "t").translate(_SAME)
    out = ""
    for ch in w:
        if ch in "aeiouh" and out:
            continue
        ch = "a" if ch in "aeiou" else ch
        if not out or out[-1] != ch:
            out += ch
    return out


def _one_off(a, b):
    """Does one letter make the difference? (one more, one less, one other, or two swapped)"""
    if abs(len(a) - len(b)) > 1:
        return False
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    return a[i + 1:] == b[i + 1:] or a[i:] == b[i + 1:] or a[i + 1:] == b[i:] or (a[i:i + 2] == b[i:i + 2][::-1] and a[i + 2:] == b[i + 2:])


def same(heard: str, meant: str) -> bool:
    if heard == meant:
        return True
    if min(len(heard), len(meant)) < 5 or not (heard.isalpha() and meant.isalpha()):
        return False
    return _one_off(heard, meant) and heard[0] == meant[0] and sound(heard) == sound(meant)
