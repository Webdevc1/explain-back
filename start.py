"""Starts the coach without a black window. run.bat calls this.
--sign-in     also remind me once a day, from now on
--no-sign-in  stop reminding me"""
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
AT_SIGN_IN = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Startup/ExplainBack.cmd"
pyw = Path(sys.executable).with_name("pythonw.exe")
pyw = pyw if pyw.exists() else Path(sys.executable)


def go(name):
    subprocess.Popen([str(pyw), str(HERE / name)], cwd=str(HERE), creationflags=0x8 | 0x200, close_fds=True)


if "--no-sign-in" in sys.argv:
    AT_SIGN_IN.unlink(missing_ok=True)
    print("No more reminders. run.bat still opens the coach.")
elif "--sign-in" in sys.argv:
    AT_SIGN_IN.parent.mkdir(parents=True, exist_ok=True)
    AT_SIGN_IN.write_text(f'@start "" "{pyw}" "{HERE / "wait.py"}"\n', encoding="utf-8")
    go("wait.py")
    print("From now on a small card asks you once a day, never during a game or a recording.")
else:
    go("coach.pyw")
    print("The coach is open.")
