"""The few things asked from Windows. On anything else they do nothing."""
import ctypes
import os
import subprocess
import sys
from pathlib import Path

ON = sys.platform == "win32"
_events = {}
if ON:
    from ctypes import wintypes as W
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    u32 = ctypes.WinDLL("user32", use_last_error=True)
    k32.CreateEventW.restype = k32.CreateToolhelp32Snapshot.restype = W.HANDLE
    k32.CreateEventW.argtypes = [ctypes.c_void_p, W.BOOL, W.BOOL, W.LPCWSTR]
    k32.SetEvent.argtypes = k32.CloseHandle.argtypes = [W.HANDLE]
    k32.WaitForSingleObject.argtypes = [W.HANDLE, W.DWORD]
    k32.CreateToolhelp32Snapshot.argtypes = [W.DWORD, W.DWORD]
    u32.GetParent.argtypes, u32.GetParent.restype = [W.HWND], W.HWND

    class _Entry(ctypes.Structure):
        _fields_ = [("size", W.DWORD), ("usage", W.DWORD), ("pid", W.DWORD), ("heap", ctypes.c_size_t), ("module", W.DWORD), ("threads", W.DWORD),
                    ("parent", W.DWORD), ("base", ctypes.c_long), ("flags", W.DWORD), ("name", W.WCHAR * 260)]
    k32.Process32FirstW.argtypes = k32.Process32NextW.argtypes = [W.HANDLE, ctypes.POINTER(_Entry)]


def first_copy(name) -> bool:
    """False when it is already running. Then the running one is told to show itself."""
    if not ON:
        return True
    e = _events[name] = k32.CreateEventW(None, False, False, "The5Seas." + name)
    if ctypes.get_last_error() == 183:
        k32.SetEvent(e)
        return False
    return True


def called(name) -> bool:
    e = _events.get(name)
    return bool(e) and k32.WaitForSingleObject(e, 0) == 0


def looks():
    if ON:
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("The5Seas.ExplainBack")
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (OSError, AttributeError):
            pass


def dark_title(root):
    if ON:
        try:
            yes = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(W.HWND(u32.GetParent(root.winfo_id())), 20, ctypes.byref(yes), 4)
        except (OSError, AttributeError):
            pass


def running(names) -> bool:
    if not ON:
        return False
    snap = k32.CreateToolhelp32Snapshot(2, 0)
    e = _Entry(size=ctypes.sizeof(_Entry))
    ok, found = k32.Process32FirstW(snap, ctypes.byref(e)), False
    while ok and not found:
        found = e.name.lower() in names
        ok = k32.Process32NextW(snap, ctypes.byref(e))
    k32.CloseHandle(snap)
    return found


def good_moment() -> bool:
    """Not while something fills the screen (a game, a film, a presentation), not while you record, not when you're away."""
    if not ON:
        return True
    try:
        state = ctypes.c_int(5)
        ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state))
        if state.value not in (5, 6):                   # 5: free for notifications, 6: quiet time, the first hour after setup
            return False
        class Last(ctypes.Structure):
            _fields_ = [("size", W.UINT), ("at", W.DWORD)]
        last = Last(size=8)
        u32.GetLastInputInfo(ctypes.byref(last))
        away = ((k32.GetTickCount() - last.at) & 0xFFFFFFFF) / 1000
        return away < 120 and not running({"obs64.exe", "obs32.exe", "streamlabs obs.exe"})
    except (OSError, AttributeError):
        return True


def rest():
    if ON:
        k32.GetCurrentProcess.restype = W.HANDLE
        k32.SetProcessWorkingSetSize.argtypes = [W.HANDLE, ctypes.c_size_t, ctypes.c_size_t]
        k32.SetProcessWorkingSetSize(k32.GetCurrentProcess(), ctypes.c_size_t(-1), ctypes.c_size_t(-1))


def show_file(path: Path, line=1):
    """Opens it to read, in VS Code or Notepad."""
    if not ON or not path.is_file():
        return
    for base in ("LOCALAPPDATA", "ProgramFiles"):
        for tail in ("Programs/Microsoft VS Code/Code.exe", "Microsoft VS Code/Code.exe"):
            code = Path(os.environ.get(base, "")) / tail
            if os.environ.get(base) and code.is_file():
                subprocess.Popen([str(code), "-g", f"{path}:{max(1, line)}"], close_fds=True)
                return
    subprocess.Popen(["notepad.exe", str(path)], close_fds=True)
