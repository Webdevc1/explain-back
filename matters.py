"""Which code matters most? That is where an interviewer will poke.

    python matters.py [folder]        the most important functions, and whether a question covers them

Every function that uses another one gives it a vote, and votes from important functions count
more. That is PageRank, the idea behind the first Google, on your own call graph. It is worked
out from the names in the code, without running it, so two functions with the same name share.
"""
from __future__ import annotations

import ast
import math
import sys
from pathlib import Path

import cards as C

SKIP = {"tests", "docs", "benchmarks", "examples", "weights", "node_modules", ".git", "__pycache__", "data", "model", "lib", "eval"}


def functions(folder: Path):
    """{(file, name): (first line, last line, names it uses, how many decisions it takes)}"""
    out = {}
    for f in sorted(folder.rglob("*.py")):
        rel = f.relative_to(folder)
        if set(rel.parts[:-1]) & SKIP or rel.name.startswith(("bench", "check_", "test_")):
            continue
        try:
            tree = ast.parse(f.read_text(encoding="utf-8-sig", errors="replace"))
        except SyntaxError:
            continue

        def walk(body, inside=""):
            for x in body:
                if isinstance(x, ast.ClassDef):
                    walk(x.body, x.name + ".")
                elif isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    uses = {n.attr if isinstance(n, ast.Attribute) else n.id for n in ast.walk(x) if isinstance(n, (ast.Attribute, ast.Name))}
                    turns = sum(isinstance(n, (ast.If, ast.For, ast.While, ast.IfExp, ast.BoolOp, ast.ExceptHandler, ast.comprehension)) for n in ast.walk(x))
                    out[rel.as_posix(), inside + x.name] = (x.lineno, x.end_lineno, uses, turns)
        walk(tree.body)
    return out


def rank(fs, damping=0.85, rounds=60):
    called = {}
    for f, name in fs:
        short = name.split(".")
        called.setdefault(short[-1] if short[-1] not in ("__init__", "forward", "__call__") else short[0], []).append((f, name))
    votes = {k: [t for u in uses for t in called.get(u, []) if t != k and len(called[u]) <= 3] for k, (_, _, uses, _) in fs.items()}
    n = len(fs)
    r = dict.fromkeys(fs, 1 / n)
    for _ in range(rounds):
        lost = sum(r[k] for k in fs if not votes[k])                # functions that call nobody share their vote with all
        new = dict.fromkeys(fs, (1 - damping) / n + damping * lost / n)
        for k, to in votes.items():
            for t in to:
                new[t] += damping * r[k] / len(to)
        r = new
    # a one-liner everybody uses is not what you get asked about: how many decisions it takes counts too
    s = {k: r[k] * math.log2(1 + turns) * math.log2(2 + b - a) for k, (a, b, _, turns) in fs.items()}
    top = max(s.values())
    return {k: v / top for k, v in s.items()}


def covered(folder, fs, all_cards):
    out = {}
    for c in all_cards.values():
        if c.folder != folder.name:
            continue
        name, _, symbol = c.anchor.partition("::")
        spots = []
        for (f, fn), (a, b, _, _) in fs.items():
            if f == name and symbol and (fn == symbol or fn.startswith(symbol + ".") or symbol.startswith(fn + ".")):
                out.setdefault((f, fn), []).append(c.key)
        s = C.shown(c)
        if s:
            line = s[1] + s[3]
            for (f, fn), (a, b, _, _) in fs.items():
                if s[0] == folder / f and a <= line <= b:
                    out.setdefault((f, fn), []).append(c.key)
    return out


if __name__ == "__main__":
    folder = C.SEAS / (sys.argv[1] if len(sys.argv) > 1 else "servellm")
    fs = functions(folder)
    r, cov = rank(fs), covered(folder, fs, C.load())
    top = sorted(fs, key=lambda k: -r[k])[:30]
    for k in top:
        print(f"{r[k]:5.2f}  {k[0] + ' ' + k[1]:62} {', '.join(sorted(set(x.split('/')[1] for x in cov.get(k, [])))) or '-- no question'}")
    print(f"\n{sum(1 for k in top if k in cov)} of the 30 most important functions have a question.")
