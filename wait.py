"""Sits quietly in the background and brings up the small reminder once a day.
Uses about as much memory as an empty Python, and nothing of the processor."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import win

HERE = Path(__file__).resolve().parent
AT_SIGN_IN = Path(os.environ.get("APPDATA", HERE)) / "Microsoft/Windows/Start Menu/Programs/Startup/ExplainBack.cmd"


def read(name, default):
    try:
        return json.loads((HERE / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def time_to_ask(now=None):
    now = now or time.time()
    if now < read("data/nudge.json", {}).get("until", 0):
        return False
    hour, minute = (int(x) for x in str(read("config.json", {}).get("ask_after", "11:00")).split(":"))
    t = time.localtime(now)
    if not ((t.tm_hour, t.tm_min) >= (hour, minute) or t.tm_hour < 4):                 # up at 2 in the morning is still the same day
        return False
    k = read("../keeper/state.json", {})
    if now * 1000 - k.get("at", 0) < 15000 and k.get("mode") != "normal":              # a game, or OBS is open
        return False
    return win.good_moment()


def main():
    if not win.first_copy("ExplainBack.Wait"):
        return
    time.sleep(60)                                      # let signing in finish first
    while AT_SIGN_IN.exists():                          # stop-at-sign-in.bat removes it, and then this ends too
        if time_to_ask():
            subprocess.run([sys.executable, str(HERE / "coach.pyw"), "--nudge"], cwd=str(HERE))
        win.rest()
        time.sleep(180)


if __name__ == "__main__":
    main()
