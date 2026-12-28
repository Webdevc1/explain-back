"""The grader's exam: answers whose marks were decided beforehand.

    python eval/run.py            the 24 fresh ones, by words and (if Ollama runs) by model
    python eval/run.py --old      the 70 that the word rules were built on
    python eval/run.py --save     also remember which grader is better, for the coach
"""
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import cards            # noqa: E402
import grade            # noqa: E402

VALUE = {"y": 1.0, "p": 0.5, "n": 0.0}


def answers(old=False):
    out = []
    first, fresh = (HERE / "answers.txt").read_text(encoding="utf-8").split("# ---- fresh ----")
    for block in (first if old else fresh).split("\n@ ")[1:]:
        head, _, text = block.partition("\n")
        key, points, traps = (x.strip() for x in head.split("|"))
        out.append((key, [VALUE[c] for c in points], [c == "y" for c in traps], text.strip()))
    return out


def kappa(pairs):
    """Agreement beyond luck: 0 is guessing, 1 is perfect. Two people marking essays reach about 0.6 to 0.8."""
    n = len(pairs)
    if not n:
        return 0.0
    same = sum(a == b for a, b in pairs) / n
    luck = sum((sum(a == v for a, _ in pairs) / n) * (sum(b == v for _, b in pairs) / n) for v in {x for p in pairs for x in p})
    return (same - luck) / (1 - luck) if luck < 1 else 1.0


def exam(all_cards, rows, model=None, way="words", show=False, tell=lambda i, n: None):
    pairs, off, slow, harsh = [], [], [], 0
    for i, (key, want, traps, text) in enumerate(rows):
        c = all_cards[key]
        assert len(want) == len(c.points), f"{key}: {len(c.points)} points, {len(want)} marks"
        t = time.time()
        r = grade.grade(c.question, c.points, c.traps, text, model, way)
        slow.append(time.time() - t)
        got, fell = [m.value for m in r.points], [bool(m.value) for m in r.traps]
        fell += [False] * (len(traps) - len(fell))
        pairs += list(zip(want, got)) + list(zip(traps[:len(c.traps)], fell[:len(c.traps)]))
        true = grade.score(c.points, want, traps[:len(c.traps)])
        off.append(r.score - true)
        if show and (got != want or fell[:len(c.traps)] != traps[:len(c.traps)]):
            print(f"  {key}   score {r.score}, should be {true}\n    {text[:150]}")
            for p, w, m in zip(c.points, want, r.points):
                if w != m.value:
                    print(f"      gave {m.value}, should be {w}: {p.text[:95]}")
            for tr, w, m in zip(c.traps, traps, fell):
                if w != m:
                    print(f"      trap: said {m}, should be {w}: {tr.text[:80]}")
        tell(i + 1, len(rows))
    same = sum(a == b for a, b in pairs) / len(pairs)
    return {"agree": round(same, 3), "kappa": round(kappa(pairs), 3), "score_off": round(sum(map(abs, off)) / len(off), 2), "too_kind": round(sum(off) / len(off), 2),
            "secs": round(sum(slow) / len(slow), 2), "points": len(pairs)}


def line(name, r):
    return (f"{name:16} {r['agree'] * 100:3.0f}% of {r['points']} marks right   kappa {r['kappa']:.2f}   score off by {r['score_off']:.1f} on average"
            f" ({'too kind' if r['too_kind'] > 0 else 'too harsh'} by {abs(r['too_kind']):.1f})   {r['secs']:.1f} s each")


if __name__ == "__main__":
    all_cards, rows, show = cards.load(), answers("--old" in sys.argv), "--show" in sys.argv
    out = {"words": exam(all_cards, rows, show=show)}
    print(line("by words", out["words"]))
    m = grade.Model(name=grade.settings().get("model", ""))
    if m.find():
        print(f"asking {m.name}, a few minutes…")
        for way, name in (("model", "by model"), ("both", "both together")):
            out[way] = exam(all_cards, rows, m, way, show)
            print(line(name, out[way]))
        if "--save" in sys.argv:
            best = max(out, key=lambda k: out[k]["kappa"])
            (HERE.parent / "data").mkdir(exist_ok=True)
            (HERE.parent / "data" / "grader.json").write_text(json.dumps({"way": best, "model": m.name, "at": time.time(), "exam": out}, indent=1), encoding="utf-8")
            print("From now on it marks you:", {"words": "by words", "model": "by model", "both": "with both"}[best])
    else:
        print("Ollama is not running, so only the word grader took the exam.")
