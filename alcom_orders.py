"""What Alcom can ask the coach. He sends one JSON line and reads one back."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cards as C       # noqa: E402
import day              # noqa: E402


def order(tool):
    cards, now = C.load(), time.time()
    book = day.replay(day.Log().rows(), cards)
    left = len(day.pick(cards, book, now))
    if tool == "quiz_me":
        pyw = Path(sys.executable).with_name("pythonw.exe")
        subprocess.Popen([str(pyw if pyw.exists() else sys.executable), str(HERE / "coach.pyw")], cwd=str(HERE), close_fds=True, **({"creationflags": 0x8 | 0x200} if os.name == "nt" else {}))
        return f"{left} questions for today. Here they are." if left else "You're done for today, but here it is."
    done, days, bad = len({a["card"] for a in day.done_today(book, now)}), day.streak(book, now), day.weak(cards, book, now, 1)
    if not book.answers:
        return "You haven't answered any yet. Say quiz me."
    return f"{done} done today, {left} left." + (f" {days} days in a row." if days > 1 else "") + (f" Your weakest topic is {bad[0][2]}." if bad and bad[0][0] < 7 else "")


if __name__ == "__main__":
    m = json.loads(sys.stdin.readline())
    try:
        ok, say = True, order(m["tool"])
    except Exception as e:
        ok, say = False, f"The coach had a problem: {e}"
    print(json.dumps({"ok": ok, "say": say, "result": say, "proof": "yes" if ok else "no"}))
