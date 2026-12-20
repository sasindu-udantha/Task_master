#!/usr/bin/env python3
"""
Task Master - ultra-light desktop To-Do + Screen Time widget for Windows.
https://github.com/sasindu-udantha/Task_master

* tkinter + ctypes + sqlite3 (Pillow optional, for the Google profile photo).
* Google Calendar two-way sync, auto-update from GitHub Releases.
* Sits ON the desktop (behind your apps, visible on Win+D), or bottom / on top.
* To-do tasks with start + end time, up to months ahead, calendar view.
* NVIDIA-style slide-in notifications 5 min before, at start, at end.
* Confetti + chime when you finish a task on time.
* Screen time: real active time (keyboard/mouse input from Windows itself),
  per app, per website (from the browser tab title), per hour, last 7 days.
* Runs at below-normal priority, samples once every 2 s, ~0% CPU, 0 GPU.
"""
import os, sys, re, json, math, time, random, wave, array, sqlite3, calendar, subprocess, traceback
import glob, shutil, tempfile, pathlib, threading, queue, secrets, hashlib, base64, webbrowser
import urllib.request, urllib.error
from urllib.parse import urlparse, urlencode, parse_qs, quote
from http.server import BaseHTTPRequestHandler, HTTPServer
import datetime as dt
import tkinter as tk
import tkinter.font as tkfont
import ctypes

IS_WIN = sys.platform == "win32"
try:
    import winsound
except ImportError:
    winsound = None

APP_NAME = "Task Master"
APP_VERSION = "2.3.5"
GITHUB_REPO = "sasindu-udantha/Task_master"
MUTEX_NAME = "TaskMaster_SingleInstance"
OLD_TITLES = ("FocusDesk",)                       # windows of older versions to take over

FROZEN = getattr(sys, "frozen", False)            # running as the installed .exe
SCRIPT = os.path.abspath(sys.executable if FROZEN else __file__)
APP_DIR = os.path.dirname(SCRIPT)
RES_DIR = getattr(sys, "_MEIPASS", APP_DIR)        # bundled files (icons)
if not os.path.isdir(os.path.join(RES_DIR, "assets")):
    RES_DIR = os.path.dirname(APP_DIR)            # running from the repo: src/.. holds assets/
if os.environ.get("TASKMASTER_DATA"):
    BASE = os.environ["TASKMASTER_DATA"]
elif IS_WIN:
    BASE = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), APP_NAME)
else:
    BASE = os.path.join(os.path.expanduser("~"), ".taskmaster")
os.makedirs(BASE, exist_ok=True)                  # your data lives here, apart from the program
DB_PATH = os.path.join(BASE, "taskmaster.db")
CFG_PATH = os.path.join(BASE, "config.json")
LOG_PATH = os.path.join(BASE, "taskmaster.log")
SND_DIR = os.path.join(BASE, "sounds")
TOKEN_PATH = os.path.join(BASE, "google_token.bin")


def asset(name):
    return os.path.join(RES_DIR, "assets", name)


def log(msg):
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(f"[{dt.datetime.now():%Y-%m-%d %H:%M:%S}] {msg}\n")
    except Exception:
        pass


# ----------------------------------------------------------------------------
# Win32 helpers (ctypes only, no extra packages)
# ----------------------------------------------------------------------------
if IS_WIN:
    from ctypes import wintypes as wt
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    try:
        dwmapi = ctypes.WinDLL("dwmapi")
    except OSError:
        dwmapi = None

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", wt.UINT), ("dwTime", wt.DWORD)]

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT),
                    ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]

    class POWER_THROTTLING(ctypes.Structure):
        _fields_ = [("Version", wt.ULONG), ("ControlMask", wt.ULONG), ("StateMask", wt.ULONG)]

    user32.GetForegroundWindow.restype = wt.HWND
    user32.GetWindowTextLengthW.argtypes = [wt.HWND]
    user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
    user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
    user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
    user32.GetWindowThreadProcessId.restype = wt.DWORD
    user32.GetLastInputInfo.argtypes = [ctypes.POINTER(LASTINPUTINFO)]
    user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
    user32.MonitorFromWindow.argtypes = [wt.HWND, wt.DWORD]
    user32.MonitorFromWindow.restype = wt.HANDLE
    user32.GetMonitorInfoW.argtypes = [wt.HANDLE, ctypes.POINTER(MONITORINFO)]
    user32.GetParent.argtypes = [wt.HWND]
    user32.GetParent.restype = wt.HWND
    user32.SetParent.argtypes = [wt.HWND, wt.HWND]
    user32.SetParent.restype = wt.HWND
    user32.FindWindowW.argtypes = [wt.LPCWSTR, wt.LPCWSTR]
    user32.FindWindowW.restype = wt.HWND
    user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int,
                                    ctypes.c_int, ctypes.c_int, wt.UINT]
    user32.IsWindow.argtypes = [wt.HWND]
    user32.SystemParametersInfoW.argtypes = [wt.UINT, wt.UINT, ctypes.c_void_p, wt.UINT]
    kernel32.GetTickCount.restype = wt.DWORD
    kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
    kernel32.OpenProcess.restype = wt.HANDLE
    kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR,
                                                    ctypes.POINTER(wt.DWORD)]
    kernel32.CloseHandle.argtypes = [wt.HANDLE]
    kernel32.GetCurrentProcess.restype = wt.HANDLE
    kernel32.SetPriorityClass.argtypes = [wt.HANDLE, wt.DWORD]
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.LPCWSTR]
    kernel32.CreateMutexW.restype = wt.HANDLE
    kernel32.OpenMutexW.argtypes = [wt.DWORD, wt.BOOL, wt.LPCWSTR]
    kernel32.OpenMutexW.restype = wt.HANDLE
    WINEVENTPROC = ctypes.WINFUNCTYPE(None, wt.HANDLE, wt.DWORD, wt.HWND, wt.LONG, wt.LONG,
                                      wt.DWORD, wt.DWORD)
    user32.SetWinEventHook.argtypes = [wt.DWORD, wt.DWORD, wt.HMODULE, WINEVENTPROC, wt.DWORD,
                                       wt.DWORD, wt.DWORD]
    user32.SetWinEventHook.restype = wt.HANDLE
    user32.UnhookWinEvent.argtypes = [wt.HANDLE]
    ENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    user32.EnumWindows.argtypes = [ENUMPROC, wt.LPARAM]
    user32.IsWindowVisible.argtypes = [wt.HWND]
    user32.GetWindow.argtypes = [wt.HWND, wt.UINT]
    user32.GetWindow.restype = wt.HWND
    user32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
    user32.SetWindowLongW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_long]
    user32.SetWindowLongW.restype = ctypes.c_long
    user32.AttachThreadInput.argtypes = [wt.DWORD, wt.DWORD, wt.BOOL]
    user32.BringWindowToTop.argtypes = [wt.HWND]
    user32.SetFocus.argtypes = [wt.HWND]
    user32.SetFocus.restype = wt.HWND
    kernel32.GetCurrentThreadId.restype = wt.DWORD
    user32.GetWindowLongW.restype = ctypes.c_long


def no_taskbar(hwnd):
    """Keep a window out of the taskbar and Alt-Tab (WS_EX_TOOLWINDOW)."""
    if not IS_WIN or not hwnd:
        return
    try:
        GWL_EXSTYLE = -20
        ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        new = (ex | 0x80) & ~0x40000           # + WS_EX_TOOLWINDOW, - WS_EX_APPWINDOW
        if new != ex:
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, new)
    except Exception:
        log("no_taskbar: " + traceback.format_exc())


def idle_seconds():
    """Seconds since the last keyboard/mouse input (straight from Windows)."""
    if not IS_WIN:
        return 0.0
    lii = LASTINPUTINFO()
    lii.cbSize = ctypes.sizeof(lii)
    if not user32.GetLastInputInfo(ctypes.byref(lii)):
        return 0.0
    return ((kernel32.GetTickCount() - lii.dwTime) & 0xFFFFFFFF) / 1000.0


def force_foreground(hwnd):
    """Make a borderless (overrideredirect) window the active window so it receives keyboard input.
    Plain SetForegroundWindow is refused by Windows unless we briefly attach to the foreground
    thread's input queue — the documented way to take focus reliably."""
    if not IS_WIN or not hwnd:
        return
    try:
        hwnd = wt.HWND(hwnd)
        fg = user32.GetForegroundWindow()
        my_tid = kernel32.GetCurrentThreadId()
        fg_tid = user32.GetWindowThreadProcessId(fg, None) if fg else 0
        if fg_tid and fg_tid != my_tid:
            user32.AttachThreadInput(my_tid, fg_tid, True)
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)
            user32.SetFocus(hwnd)
            user32.AttachThreadInput(my_tid, fg_tid, False)
        else:
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)
            user32.SetFocus(hwnd)
    except Exception:
        log("force_foreground: " + traceback.format_exc())


_pid_cache = {}


def exe_of(pid):
    if pid in _pid_cache:
        return _pid_cache[pid]
    name = ""
    h = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if h:
        size = wt.DWORD(1024)
        buf = ctypes.create_unicode_buffer(1024)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            name = os.path.basename(buf.value).lower()
        kernel32.CloseHandle(h)
    if len(_pid_cache) > 400:
        _pid_cache.clear()
    _pid_cache[pid] = name
    return name


def foreground():
    """(hwnd, exe, title, pid) of the window you are looking at."""
    if not IS_WIN:
        return 0, "", "", 0
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return 0, "", "", 0
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return hwnd, exe_of(pid.value), buf.value, pid.value


def class_name(hwnd):
    buf = ctypes.create_unicode_buffer(128)
    user32.GetClassNameW(hwnd, buf, 128)
    return buf.value


def is_fullscreen(hwnd):
    """True when a game / video covers the whole monitor (taskbar hidden)."""
    if not IS_WIN or not hwnd:
        return False
    if class_name(hwnd) in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
        return False
    r = wt.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(r)):
        return False
    mon = user32.MonitorFromWindow(hwnd, 2)
    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(mi)
    if not user32.GetMonitorInfoW(mon, ctypes.byref(mi)):
        return False
    m = mi.rcMonitor
    return r.left <= m.left and r.top <= m.top and r.right >= m.right and r.bottom >= m.bottom


def work_area(root):
    if IS_WIN:
        r = wt.RECT()
        if user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0):
            return r.left, r.top, r.right, r.bottom
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight() - 40


def dark_titlebar(win):
    """Dark title bar. Tk re-creates a window's frame when some settings change (e.g. resizable),
    which drops the dark mode - so Dialog windows call this again right before they appear."""
    if not (IS_WIN and dwmapi):
        return
    try:
        win.update_idletasks()
        hwnd = user32.GetParent(win.winfo_id())
        val = ctypes.c_int(1)
        for attr in (20, 19):
            if dwmapi.DwmSetWindowAttribute(wt.HWND(hwnd), attr, ctypes.byref(val), ctypes.sizeof(val)) == 0:
                break
        # SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED: repaint the title bar
        user32.SetWindowPos(wt.HWND(hwnd), None, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020)
    except Exception:
        pass


class Dialog(tk.Toplevel):
    """A Task Master window (Settings, Calendar, dialogs) that opens cleanly: it stays invisible
    until its content is laid out and it is in its final place, then appears in one go - no white
    flash, no jump from the default spot, no light title bar turning dark."""
    def __init__(self, master, **kw):
        super().__init__(master, **kw)
        try:
            self.attributes("-alpha", 0.0)
        except tk.TclError:
            return
        self.after(15, lambda: self.after_idle(self._reveal))   # after Tk has drawn the content

    def _reveal(self):
        try:
            if not self.winfo_exists():
                return
            center_window(self)
            dark_titlebar(self)
            self.attributes("-alpha", 1.0)
        except tk.TclError:
            pass


def monitor_work_area(x, y, win=None):
    """(left, top, right, bottom) of the work area (screen minus taskbar) of the monitor at x, y."""
    if IS_WIN:
        try:
            pt = wt.POINT(int(x), int(y))
            user32.MonitorFromPoint.argtypes = [wt.POINT, wt.DWORD]
            user32.MonitorFromPoint.restype = wt.HANDLE
            mon = user32.MonitorFromPoint(pt, 2)               # MONITOR_DEFAULTTONEAREST
            mi = MONITORINFO()
            mi.cbSize = ctypes.sizeof(mi)
            if mon and user32.GetMonitorInfoW(mon, ctypes.byref(mi)):
                r = mi.rcWork
                return r.left, r.top, r.right, r.bottom
        except Exception:
            pass
    sw, sh = (win.winfo_screenwidth(), win.winfo_screenheight()) if win else (1920, 1080)
    return 0, 0, sw, sh - 40


def center_window(win):
    """Put a window in the middle of the screen you're using (the one with the mouse pointer),
    a little above centre, and keep it fully on that screen."""
    try:
        win.update_idletasks()
        px, py = win.winfo_pointerxy()
        l, t, r, b = monitor_work_area(px, py, win)
        w = win.winfo_width() if win.winfo_width() > 1 else win.winfo_reqwidth()
        h = win.winfo_height() if win.winfo_height() > 1 else win.winfo_reqheight()
        fit_w, fit_h = min(w, r - l - 20), min(h, b - t - 20)
        x = l + (r - l - fit_w) // 2
        y = t + max(10, (b - t - fit_h) // 2 - (b - t) // 20)
        if (fit_w, fit_h) != (w, h):
            win.geometry(f"{fit_w}x{fit_h}+{x}+{y}")        # too big for this screen: shrink to fit
        else:
            win.geometry(f"+{x}+{y}")                      # only move: the window keeps sizing itself
    except tk.TclError:
        pass


def set_capture_hidden(win, hidden):
    """Windows 10 (2004+) / 11: exclude a window from OBS, Game Bar, screenshots, screen share."""
    if not IS_WIN:
        return
    try:
        hwnd = user32.GetParent(win.winfo_id()) or win.winfo_id()
        user32.SetWindowDisplayAffinity.argtypes = [wt.HWND, wt.DWORD]
        if not user32.SetWindowDisplayAffinity(hwnd, 0x11 if hidden else 0):
            if hidden:
                user32.SetWindowDisplayAffinity(hwnd, 0x01)   # older Windows: shows as black
    except Exception:
        pass


WIN11 = IS_WIN and sys.getwindowsversion().build >= 22000


def win10_radius(win, small=False):
    """Corner radius in pixels for Windows 10 (scaled with the display)."""
    try:
        sc = max(1.0, win.winfo_fpixels("1i") / 96.0)
    except tk.TclError:
        sc = 1.0
    return int(round((5 if small else 9) * sc))


def _win10_round(win, small=False):
    """Windows 10 has no system rounded corners: give a borderless window a rounded shape (window
    region). Follows the window's size; only for Task Master's own borderless windows."""
    try:
        gdi32 = ctypes.WinDLL("gdi32")
        gdi32.CreateRoundRectRgn.restype = wt.HANDLE
        gdi32.DeleteObject.argtypes = [wt.HANDLE]
        user32.SetWindowRgn.argtypes = [wt.HWND, wt.HANDLE, wt.BOOL]

        def apply(w, h):
            if w < 4 or h < 4 or getattr(win, "_rgn_size", None) == (w, h):
                return
            win._rgn_size = (w, h)
            hwnd = wt.HWND(user32.GetParent(win.winfo_id()) or win.winfo_id())
            d = 2 * win10_radius(win, small)
            rgn = gdi32.CreateRoundRectRgn(0, 0, w + 1, h + 1, d, d)
            if rgn and not user32.SetWindowRgn(hwnd, rgn, True):   # Windows owns it on success
                gdi32.DeleteObject(rgn)
        win.update_idletasks()
        apply(win.winfo_width(), win.winfo_height())
        if not getattr(win, "_rgn_bound", False):
            win._rgn_bound = True
            win.bind("<Configure>", lambda e: e.widget is win and apply(e.width, e.height), add="+")
    except Exception:
        log("win10 corners: " + traceback.format_exc())


def round_corners(win, small=False):
    """Rounded corners: Windows 11 draws them itself (smooth, with a thin border); on Windows 10
    the window gets a rounded shape instead."""
    if not IS_WIN:
        return
    if not WIN11:
        _win10_round(win, small)
        return
    if not dwmapi:
        return
    try:
        hwnd = wt.HWND(user32.GetParent(win.winfo_id()) or win.winfo_id())
        pref = ctypes.c_int(3 if small else 2)                       # DWMWCP_ROUNDSMALL / ROUND
        dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(pref), 4)
        r, g, b = _rgb(BORDER)
        col = ctypes.c_uint(r | (g << 8) | (b << 16))
        dwmapi.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(col), 4)  # border colour
    except Exception:
        pass


def set_low_priority():
    if not IS_WIN:
        return
    try:
        hp = kernel32.GetCurrentProcess()
        kernel32.SetPriorityClass(hp, 0x00004000)  # BELOW_NORMAL
        st = POWER_THROTTLING(1, 1, 1)             # EcoQoS / power throttling
        kernel32.SetProcessInformation(hp, 4, ctypes.byref(st), ctypes.sizeof(st))
    except Exception:
        pass


# ----------------------------------------------------------------------------
# Start with Windows: the standard per-user "Run" registry value (no scripts, no admin)
# ----------------------------------------------------------------------------
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def pythonw_exe():
    exe = sys.executable
    d, n = os.path.split(exe)
    if n.lower() == "python.exe" and os.path.exists(os.path.join(d, "pythonw.exe")):
        return os.path.join(d, "pythonw.exe")
    return exe


def startup_command():
    if FROZEN:
        return f'"{SCRIPT}" --startup'
    return f'"{pythonw_exe()}" "{SCRIPT}" --startup'


def startup_enabled():
    if not IS_WIN:
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, APP_NAME)
            return True
    except OSError:
        return False


def set_startup(enable):
    if not IS_WIN:
        return
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if enable:
                winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, startup_command())
            else:
                try:
                    winreg.DeleteValue(k, APP_NAME)
                except FileNotFoundError:
                    pass
    except OSError as e:
        log(f"startup setting failed: {e}")


# ---- PIN lock ---------------------------------------------------------------
def pin_hash(pin):
    salt = secrets.token_hex(8)
    h = hashlib.pbkdf2_hmac("sha256", pin.encode(), salt.encode(), 120000).hex()
    return f"{salt}${h}"


def pin_verify(pin, stored):
    try:
        salt, h = stored.split("$", 1)
        calc = hashlib.pbkdf2_hmac("sha256", pin.encode(), salt.encode(), 120000).hex()
        return secrets.compare_digest(calc, h)
    except Exception:
        return False


# ---- Developer mode (owner's QA tool) --------------------------------------
# F9 opens the developer options only when a file named developer.md sits in the program folder
# (e.g. %LOCALAPPDATA%\Programs\Task Master) and contains the developer key. The installer never
# ships that file. Only a hash of the key is in this (public) source code, never the key itself.
DEV_KEY_SHA256 = "5a539549d0d3d9a375c24f10c7c224de8e37a32a783dee640709e972f97c12ef"
PIN_RESET_WAIT = 3600                                # "Forgot your PIN?" -> wait one hour


def developer_mode():
    for d in dict.fromkeys((APP_DIR, os.path.dirname(APP_DIR))):
        try:
            with open(os.path.join(d, "developer.md"), encoding="utf-8", errors="ignore") as f:
                text = f.read(8192)
        except OSError:
            continue
        for tok in re.findall(r"[A-Za-z0-9]{4}(?:-[A-Za-z0-9]{4}){3}", text):
            h = hashlib.sha256(re.sub(r"[^A-Z0-9]", "", tok.upper()).encode()).hexdigest()
            if secrets.compare_digest(h, DEV_KEY_SHA256):
                return True
    return False


# ---- Focus lock / guardian --------------------------------------------------
# A second, openly named process ("Task Master Guardian") that restarts Task Master if it is
# closed while Focus lock is on. The user turns this on themselves and agrees to it first. It is
# NOT disguised or hidden from the system, and it has no start-up entry of its own: while Focus
# lock is on, the normal "Start with Windows" setting stays on, and Task Master starts the guardian.
# A plain recovery hatch (a file named DISABLE_GUARDIAN.txt in the data folder) always makes the
# guardian stand down.
GUARD_MUTEX = "TaskMaster_Guardian"
GUARD_RUN_NAME = APP_NAME + " Guardian"            # start-up entry used by 2.2.x (removed now)
GUARD_OFF = os.path.join(BASE, "guardian_off")       # app is exiting on purpose -> don't restart
GUARD_PANIC = os.path.join(BASE, "DISABLE_GUARDIAN.txt")   # recovery hatch
GUARD_PAUSE = os.path.join(BASE, "guardian_pause")   # restart / update in progress -> wait a moment


def guardian_pause():
    """Tell the guardian not to re-open Task Master for a short while (restart or update)."""
    try:
        with open(GUARD_PAUSE, "w") as f:
            f.write(str(time.time()))
    except OSError:
        pass


def _guardian_paused():
    try:
        return time.time() - os.path.getmtime(GUARD_PAUSE) < 180
    except OSError:
        return False


def remove_old_guardian_startup():
    """2.2.x gave the guardian its own start-up entry. It isn't needed any more: remove it."""
    if not IS_WIN:
        return
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            try:
                winreg.DeleteValue(k, GUARD_RUN_NAME)
            except FileNotFoundError:
                pass
    except OSError as e:
        log(f"guardian startup cleanup failed: {e}")


def mutex_alive(name):
    if not IS_WIN:
        return False
    h = kernel32.OpenMutexW(0x00100000, False, name)   # SYNCHRONIZE
    if h:
        kernel32.CloseHandle(h)
        return True
    return False


def _launch(args):
    try:
        subprocess.Popen(args, close_fds=True, cwd=APP_DIR,
                         creationflags=(0x00000008 | 0x00000200) if IS_WIN else 0)
    except Exception:
        log("launch failed: " + traceback.format_exc())


def spawn_main():
    _launch([SCRIPT] if FROZEN else [pythonw_exe(), SCRIPT])


def spawn_guardian():
    _launch([SCRIPT, "--guardian"] if FROZEN else [pythonw_exe(), SCRIPT, "--guardian"])


def run_guardian():
    """Watchdog, no window: bring Task Master back if it is closed while Focus lock is on."""
    if IS_WIN:
        kernel32.CreateMutexW(None, False, GUARD_MUTEX)
        if ctypes.get_last_error() == 183:            # another guardian already runs
            return
    time.sleep(3)
    n = 0
    while True:
        try:
            if os.path.exists(GUARD_PANIC):
                break                                 # recovery hatch -> stand down
            if os.path.exists(GUARD_OFF):
                try:
                    os.remove(GUARD_OFF)
                except OSError:
                    pass
                break                                 # the app was closed on purpose
            n += 1
            if n % 5 == 0 and not load_cfg().get("hard_close"):
                break                                 # Focus lock is off -> nothing to guard
            if not mutex_alive(MUTEX_NAME) and not _guardian_paused():
                time.sleep(1)
                if os.path.exists(GUARD_OFF) or os.path.exists(GUARD_PANIC) or _guardian_paused():
                    continue
                if not mutex_alive(MUTEX_NAME):
                    spawn_main()
                    time.sleep(6)
        except Exception:
            log("guardian: " + traceback.format_exc())
        time.sleep(2)


def migrate_old_install():
    """Bring tasks + screen time from the old FocusDesk folder, and remove its old shortcuts."""
    if os.path.exists(DB_PATH):
        return
    home = os.path.expanduser("~")
    for old in (os.path.join(home, "Downloads", "to do"), APP_DIR):
        src = os.path.join(old, "focusdesk.db")
        if not os.path.exists(src):
            continue
        try:
            a = sqlite3.connect(src)
            b = sqlite3.connect(DB_PATH)
            a.backup(b)                                   # consistent copy, even with a -wal file
            a.close()
            b.close()
            if os.path.exists(os.path.join(old, "config.json")):
                shutil.copy2(os.path.join(old, "config.json"), CFG_PATH)
            if os.path.isdir(os.path.join(old, "data")):
                shutil.copytree(os.path.join(old, "data"), os.path.join(BASE, "data"), dirs_exist_ok=True)
            log(f"migrated data from {old}")
        except Exception:
            log(traceback.format_exc())
        break
    if IS_WIN:
        for p in (os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup",
                               "FocusDesk.lnk"),
                  os.path.join(os.path.expanduser("~"), "Desktop", "FocusDesk.lnk")):
            try:
                if os.path.exists(p):
                    os.remove(p)
            except OSError:
                pass


# ----------------------------------------------------------------------------
# Sounds (generated once, played async by Windows - no CPU while silent)
# ----------------------------------------------------------------------------
def synth(path, notes, step, dur, vol=0.35):
    sr = 22050
    total = int(sr * (step * (len(notes) - 1) + dur)) + 2
    buf = [0.0] * total
    for k, f in enumerate(notes):
        off = int(sr * step * k)
        w = 2 * math.pi * f
        for n in range(int(sr * dur)):
            t = n / sr
            env = math.exp(-t * 5.5) * min(1.0, t * 400)
            buf[off + n] += env * (math.sin(w * t) + 0.22 * math.sin(2 * w * t))
    peak = max(abs(v) for v in buf) or 1.0
    data = array.array("h", (int(v / peak * vol * 32767) for v in buf))
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(data.tobytes())


def ensure_sounds():
    os.makedirs(SND_DIR, exist_ok=True)
    specs = {
        "chime": ([1046.5, 1318.5, 1568.0, 2093.0], 0.085, 0.9, 0.42),   # C-E-G-C  (dopamine)
        "notify": ([880.0, 1318.5], 0.12, 0.6, 0.32),                     # soft two-tone
        "ping": ([1318.5], 0.1, 0.45, 0.25),
    }
    for name, (notes, step, dur, vol) in specs.items():
        p = os.path.join(SND_DIR, name + ".wav")
        if not os.path.exists(p):
            try:
                synth(p, notes, step, dur, vol)
            except Exception as e:
                log(f"sound gen failed {name}: {e}")


# ----------------------------------------------------------------------------
# Config
# ----------------------------------------------------------------------------
DEFAULT_CFG = {
    "x": None, "y": None, "w": 340, "h": 560,
    "alpha": 0.94,
    "idle_threshold": 90,        # seconds without input = away
    "fullscreen_active": True,   # games/videos in fullscreen count as active
    "screen_motion": True,       # sound playing (a video / call) counts as active, even windowed
    "hold_in_fullscreen": True,  # don't pop windows over a fullscreen game
    "sound": True,
    "pin_mode": "desktop",       # desktop | bottom | top
    "pre_notify_min": 5,
    "view": "tasks",
    "startup": False,            # opt-in, asked on first start
    "policy_accepted": 0,        # version of the privacy notice the user accepted
    "auto_update": True,
    "start_minimized": False,
    "show_screen_card": True,
    "skip_version": "",
    "hide_capture": False,       # hide every Task Master window from screen recorders / screenshots
    "toast_pos": "br",           # tl tc tr bl bc br
    "cal_view": "week",          # day week month schedule
    "pin": "",                   # PIN lock (stored as a salted hash, never the digits)
    "lock_idle": True,           # re-lock after ~1 minute with no activity
    "menu_exit": False,          # show "Exit Task Master" in the ⋯ menu
    "hard_close": False,         # Focus lock: very hard to close + a guardian restarts it
    "startup_before_focus": None,  # "Start with Windows" as it was before Focus lock turned it on
    "pin_reset_at": 0,           # "Forgot your PIN?": when the reset was asked for (0 = none)
    "pin_reset_email": "",       # the Google account to sign in with again ("" = not signed in then)
    "pin_reset_stage": "",       # "" while waiting | "signin" = waiting for that Google account
}


def load_cfg():
    cfg = dict(DEFAULT_CFG)
    try:
        with open(CFG_PATH, "r", encoding="utf-8") as f:
            cfg.update(json.load(f))
    except Exception:
        pass
    return cfg


def save_cfg(cfg):
    try:
        tmp = CFG_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
        os.replace(tmp, CFG_PATH)
    except Exception as e:
        log(f"save cfg failed: {e}")


# ----------------------------------------------------------------------------
# Storage
# ----------------------------------------------------------------------------
class Store:
    def __init__(self):
        self.db = sqlite3.connect(DB_PATH)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS tasks(
            id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,
            start_ts REAL NOT NULL, end_ts REAL NOT NULL,
            done INTEGER DEFAULT 0, done_ts REAL,
            n_pre INTEGER DEFAULT 0, n_start INTEGER DEFAULT 0, n_end INTEGER DEFAULT 0,
            created REAL);
        CREATE INDEX IF NOT EXISTS ix_tasks_start ON tasks(start_ts);
        CREATE TABLE IF NOT EXISTS usage(
            day TEXT, hour INTEGER, app TEXT, site TEXT, secs REAL,
            PRIMARY KEY(day, hour, app, site));
        CREATE TABLE IF NOT EXISTS daily(
            day TEXT PRIMARY KEY, on_secs REAL DEFAULT 0, active_secs REAL DEFAULT 0,
            first_ts REAL, last_ts REAL);
        CREATE TABLE IF NOT EXISTS recurring(
            id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,
            start_min INTEGER NOT NULL, dur_min INTEGER NOT NULL,
            kind TEXT NOT NULL, mask INTEGER DEFAULT 0, mday INTEGER DEFAULT 1,
            start_date TEXT NOT NULL, until_date TEXT, created REAL);
        CREATE TABLE IF NOT EXISTS rec_skip(rec_id INTEGER, occ_date TEXT, PRIMARY KEY(rec_id, occ_date));
        CREATE TABLE IF NOT EXISTS sessions(
            id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT, app TEXT, site TEXT, title TEXT,
            start_ts REAL, end_ts REAL);
        CREATE INDEX IF NOT EXISTS ix_sess_day ON sessions(day, app);
        CREATE TABLE IF NOT EXISTS app_runs(
            id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT, app TEXT,
            open_ts REAL, close_ts REAL, last_seen REAL);
        CREATE INDEX IF NOT EXISTS ix_runs_day ON app_runs(day, app);
        """)
        for old, new in RENAMES.items():
            self.db.execute("UPDATE usage SET secs=secs+COALESCE((SELECT u2.secs FROM usage u2 WHERE "
                            "u2.day=usage.day AND u2.hour=usage.hour AND u2.app=? AND u2.site=usage.site),0) "
                            "WHERE app=?", (old, new))
            self.db.execute("DELETE FROM usage WHERE app=? AND EXISTS(SELECT 1 FROM usage u2 WHERE "
                            "u2.day=usage.day AND u2.hour=usage.hour AND u2.app=? AND u2.site=usage.site)",
                            (old, new))
            self.db.execute("UPDATE usage SET app=? WHERE app=?", (new, old))
            self.db.execute("UPDATE sessions SET app=? WHERE app=?", (new, old))
            self.db.execute("UPDATE app_runs SET app=? WHERE app=?", (new, old))
        # runs left open by a crash / shutdown: close them at the last time we saw them
        self.db.execute("UPDATE app_runs SET close_ts=last_seen WHERE close_ts IS NULL")
        cols = {r[1] for r in self.db.execute("PRAGMA table_info(tasks)")}
        if "rec_id" not in cols:
            self.db.execute("ALTER TABLE tasks ADD COLUMN rec_id INTEGER")
            self.db.execute("ALTER TABLE tasks ADD COLUMN occ_date TEXT")
        if "all_day" not in cols:
            self.db.execute("ALTER TABLE tasks ADD COLUMN all_day INTEGER DEFAULT 0")
        cols = {r[1] for r in self.db.execute("PRAGMA table_info(tasks)")}
        for col, ddl in (("gid", "TEXT"), ("gupdated", "TEXT"), ("dirty", "INTEGER DEFAULT 1"),
                         ("lupdated", "REAL")):
            if col not in cols:
                self.db.execute(f"ALTER TABLE tasks ADD COLUMN {col} {ddl}")
        self.db.execute("CREATE TABLE IF NOT EXISTS gdeleted(gid TEXT PRIMARY KEY)")
        if "gcal" not in {r[1] for r in self.db.execute("PRAGMA table_info(tasks)")}:
            self.db.execute("ALTER TABLE tasks ADD COLUMN gcal TEXT")      # NULL = Task Master calendar
        if "gcal" not in {r[1] for r in self.db.execute("PRAGMA table_info(gdeleted)")}:
            self.db.execute("ALTER TABLE gdeleted ADD COLUMN gcal TEXT")
        self.db.execute("CREATE INDEX IF NOT EXISTS ix_tasks_gid ON tasks(gid)")
        self.changed_at = time.time()
        scols = {r[1] for r in self.db.execute("PRAGMA table_info(sessions)")}
        if "url" not in scols:
            self.db.execute("ALTER TABLE sessions ADD COLUMN url TEXT")
        rcols = {r[1] for r in self.db.execute("PRAGMA table_info(recurring)")}
        if "all_day" not in rcols:
            self.db.execute("ALTER TABLE recurring ADD COLUMN all_day INTEGER DEFAULT 0")
        self.db.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_occ ON tasks(rec_id, occ_date) "
                        "WHERE rec_id IS NOT NULL")
        # activity states (2.4): of the screen time, how much was "watching" (no keyboard/mouse), and how
        # long the PC worked by itself while you were away (downloads, rendering - never screen time)
        dcols = {r[1] for r in self.db.execute("PRAGMA table_info(daily)")}
        for col in ("media_secs", "busy_secs"):
            if col not in dcols:
                self.db.execute(f"ALTER TABLE daily ADD COLUMN {col} REAL DEFAULT 0")
        # 2.3.4 and older cleared every task's Google link when you signed out, so main-calendar events
        # came back as second copies after signing in again: drop the unlinked copies (Google has them)
        self.db.execute("DELETE FROM tasks WHERE gcal='primary' AND gid IS NULL")
        self.db.execute("CREATE TABLE IF NOT EXISTS hour_state(day TEXT, hour INTEGER, media REAL DEFAULT 0, "
                        "busy REAL DEFAULT 0, PRIMARY KEY(day, hour))")
        self.db.commit()

    # tasks
    # every local change marks the task "dirty" so Google sync pushes it
    def _touch(self):
        self.changed_at = time.time()

    def _tombstone(self, where, args):
        self.db.execute(f"INSERT OR IGNORE INTO gdeleted(gid, gcal) SELECT gid, gcal FROM tasks "
                        f"WHERE gid IS NOT NULL AND {where}", args)

    def add_task(self, title, s, e, all_day=0):
        self.db.execute("INSERT INTO tasks(title,start_ts,end_ts,created,all_day,dirty,lupdated) "
                        "VALUES(?,?,?,?,?,1,?)", (title, s, e, time.time(), 1 if all_day else 0, time.time()))
        self.db.commit()
        self._touch()

    def update_task(self, tid, title, s, e, all_day=0):
        self.db.execute("UPDATE tasks SET title=?, start_ts=?, end_ts=?, all_day=?, n_pre=0, n_start=0, n_end=0, "
                        "dirty=1, lupdated=? WHERE id=?", (title, s, e, 1 if all_day else 0, time.time(), tid))
        self.db.commit()
        self._touch()

    def delete_task(self, tid):
        self._tombstone("id=?", (tid,))
        self.db.execute("DELETE FROM tasks WHERE id=?", (tid,))
        self.db.commit()
        self._touch()

    def set_done(self, tid, done):
        self.db.execute("UPDATE tasks SET done=?, done_ts=?, dirty=1, lupdated=? WHERE id=?",
                        (1 if done else 0, time.time() if done else None, time.time(), tid))
        self.db.commit()
        self._touch()

    def mark(self, tid, **flags):
        sets = ", ".join(f"{k}=?" for k in flags)
        self.db.execute(f"UPDATE tasks SET {sets} WHERE id=?", (*flags.values(), tid))
        self.db.commit()

    def get_task(self, tid):
        r = self.db.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
        return dict(r) if r else None

    def tasks_range(self, a, b):
        return [dict(r) for r in self.db.execute(
            "SELECT * FROM tasks WHERE start_ts>=? AND start_ts<? ORDER BY start_ts, id", (a, b))]

    def tasks_to_notify(self, until):
        return [dict(r) for r in self.db.execute(
            "SELECT * FROM tasks WHERE done=0 AND (n_pre=0 OR n_start=0 OR n_end=0) AND start_ts<=? "
            "AND COALESCE(all_day,0)=0",
            (until,))]

    def detach(self, tid):
        self.db.execute("UPDATE tasks SET rec_id=NULL, occ_date=NULL WHERE id=?", (tid,))
        self.db.commit()

    # repeating tasks
    def add_rule(self, title, start_min, dur_min, kind, mask, mday, start_date, all_day=0):
        cur = self.db.execute(
            "INSERT INTO recurring(title,start_min,dur_min,kind,mask,mday,start_date,created,all_day) "
            "VALUES(?,?,?,?,?,?,?,?,?)", (title, start_min, dur_min, kind, mask, mday, start_date, time.time(),
                                          1 if all_day else 0))
        self.db.commit()
        return cur.lastrowid

    def update_rule(self, rid, **f):
        sets = ", ".join(f"{k}=?" for k in f)
        self.db.execute(f"UPDATE recurring SET {sets} WHERE id=?", (*f.values(), rid))
        self.db.commit()

    def get_rule(self, rid):
        r = self.db.execute("SELECT * FROM recurring WHERE id=?", (rid,)).fetchone()
        return dict(r) if r else None

    def rules(self):
        return [dict(r) for r in self.db.execute("SELECT * FROM recurring")]

    def delete_rule(self, rid):
        self.db.execute("DELETE FROM recurring WHERE id=?", (rid,))
        self.db.execute("DELETE FROM rec_skip WHERE rec_id=?", (rid,))
        self.db.commit()

    def delete_future_occ(self, rid, from_date, keep_id=None):
        args = (rid, from_date, keep_id or -1)
        self._tombstone("rec_id=? AND occ_date>=? AND done=0 AND id!=?", args)
        self.db.execute("DELETE FROM tasks WHERE rec_id=? AND occ_date>=? AND done=0 AND id!=?", args)
        self.db.commit()
        self._touch()

    def add_skip(self, rid, d):
        self.db.execute("INSERT OR IGNORE INTO rec_skip VALUES(?,?)", (rid, d))
        self.db.commit()

    def clear_skips(self, rid, from_date):
        self.db.execute("DELETE FROM rec_skip WHERE rec_id=? AND occ_date>=?", (rid, from_date))
        self.db.commit()

    def generate(self, days=45):
        """Create the real task rows for repeating tasks, from today up to `days` ahead."""
        today = dt.date.today()
        last = today + dt.timedelta(days=days)
        skips = {(r[0], r[1]) for r in self.db.execute("SELECT rec_id, occ_date FROM rec_skip")}
        rows = []
        for r in self.rules():
            d = max(dt.date.fromisoformat(r["start_date"]), today)
            until = dt.date.fromisoformat(r["until_date"]) if r["until_date"] else None
            while d <= last:
                if until and d > until:
                    break
                hit = (d.day == r["mday"]) if r["kind"] == "monthly" else bool(r["mask"] >> d.weekday() & 1)
                if hit and (r["id"], d.isoformat()) not in skips:
                    st = dt.datetime(d.year, d.month, d.day) + dt.timedelta(minutes=r["start_min"])
                    en = st + dt.timedelta(minutes=max(1, r["dur_min"]))
                    rows.append((r["title"], st.timestamp(), en.timestamp(), time.time(), r["id"], d.isoformat(),
                                 r.get("all_day") or 0))
                d += dt.timedelta(days=1)
        if rows:
            cur = self.db.executemany("INSERT OR IGNORE INTO tasks(title,start_ts,end_ts,created,rec_id,occ_date,"
                                      "all_day) VALUES(?,?,?,?,?,?,?)", rows)
            self.db.commit()
            if cur.rowcount:
                self._touch()

    # usage
    def flush(self, usage, daily, hstate=None):
        if hstate:
            self.db.executemany(
                "INSERT INTO hour_state(day,hour,media,busy) VALUES(?,?,?,?) ON CONFLICT(day,hour) DO UPDATE "
                "SET media=media+excluded.media, busy=busy+excluded.busy",
                [(k[0], k[1], v[0], v[1]) for k, v in hstate.items()])
        if usage:
            self.db.executemany(
                "INSERT INTO usage(day,hour,app,site,secs) VALUES(?,?,?,?,?) "
                "ON CONFLICT(day,hour,app,site) DO UPDATE SET secs=secs+excluded.secs",
                [(k[0], k[1], k[2], k[3], v) for k, v in usage.items()])
        if daily:
            self.db.executemany(
                "INSERT INTO daily(day,on_secs,active_secs,first_ts,last_ts,media_secs,busy_secs) "
                "VALUES(?,?,?,?,?,?,?) "
                "ON CONFLICT(day) DO UPDATE SET on_secs=on_secs+excluded.on_secs, "
                "active_secs=active_secs+excluded.active_secs, "
                "media_secs=media_secs+excluded.media_secs, busy_secs=busy_secs+excluded.busy_secs, "
                "first_ts=CASE WHEN first_ts IS NULL THEN excluded.first_ts "
                "WHEN excluded.first_ts IS NULL THEN first_ts ELSE MIN(first_ts, excluded.first_ts) END, "
                "last_ts=CASE WHEN last_ts IS NULL THEN excluded.last_ts "
                "WHEN excluded.last_ts IS NULL THEN last_ts ELSE MAX(last_ts, excluded.last_ts) END",
                [(d, v[0], v[1], v[2], v[3], v[4], v[5]) for d, v in daily.items()])
        self.db.commit()

    def day_row(self, day):
        r = self.db.execute("SELECT * FROM daily WHERE day=?", (day,)).fetchone()
        d = dict(r) if r else {"on_secs": 0, "active_secs": 0, "first_ts": None, "last_ts": None}
        d["media_secs"] = max(0.0, d.get("media_secs") or 0.0)
        d["busy_secs"] = max(0.0, d.get("busy_secs") or 0.0)
        return d

    def hour_states(self, day):
        """Per hour: (watching seconds, PC-busy seconds)."""
        media, busy = [0.0] * 24, [0.0] * 24
        for r in self.db.execute("SELECT hour, media, busy FROM hour_state WHERE day=?", (day,)):
            media[r["hour"]], busy[r["hour"]] = max(0.0, r["media"]), max(0.0, r["busy"])
        return media, busy

    def hourly(self, day):
        out = [0.0] * 24
        for r in self.db.execute("SELECT hour, SUM(secs) s FROM usage WHERE day=? GROUP BY hour", (day,)):
            out[r["hour"]] = max(0.0, r["s"])
        return out

    def top_apps(self, day, n=500):
        return [(r["app"], r["s"]) for r in self.db.execute(
            "SELECT app, SUM(secs) s FROM usage WHERE day=? GROUP BY app HAVING s>=3 "
            "ORDER BY s DESC LIMIT ?", (day, n))]

    def top_sites(self, day, n=500):
        return [(r["site"], r["s"]) for r in self.db.execute(
            "SELECT site, SUM(secs) s FROM usage WHERE day=? AND site!='' GROUP BY site HAVING s>=3 "
            "ORDER BY s DESC LIMIT ?", (day, n))]

    def site_browsers(self, day, site):
        return [(r["app"], r["s"]) for r in self.db.execute(
            "SELECT app, SUM(secs) s FROM usage WHERE day=? AND site=? GROUP BY app ORDER BY s DESC",
            (day, site))]

    def sites_in_app(self, day, app):
        return [(r["site"], r["s"]) for r in self.db.execute(
            "SELECT site, SUM(secs) s FROM usage WHERE day=? AND app=? AND site!='' GROUP BY site "
            "HAVING s>=3 ORDER BY s DESC", (day, app))]

    def app_secs(self, day, app=None, site=None):
        if site is not None:
            r = self.db.execute("SELECT SUM(secs) FROM usage WHERE day=? AND site=?", (day, site)).fetchone()
        else:
            r = self.db.execute("SELECT SUM(secs) FROM usage WHERE day=? AND app=?", (day, app)).fetchone()
        return max(0.0, r[0] or 0.0)

    # sessions (when you actually used an app) and runs (when its window was open)
    def add_session(self, app, site, title, s, e, url=None):
        self.db.execute("INSERT INTO sessions(day,app,site,title,start_ts,end_ts,url) VALUES(?,?,?,?,?,?,?)",
                        (dt.datetime.fromtimestamp(s).strftime("%Y-%m-%d"), app, site, title, s, e, url))
        self.db.commit()

    def sessions(self, day, app=None, site=None):
        q, args = "SELECT * FROM sessions WHERE day=?", [day]
        if app is not None:
            q += " AND app=?"
            args.append(app)
        if site is not None:
            q += " AND site=?"
            args.append(site)
        return [dict(r) for r in self.db.execute(q + " ORDER BY start_ts", args)]

    def sessions_days(self, d0, d1, apps):
        q = ",".join("?" * len(apps))
        return [dict(r) for r in self.db.execute(
            f"SELECT * FROM sessions WHERE day>=? AND day<=? AND app IN ({q}) ORDER BY start_ts", (d0, d1, *apps))]

    def app_hourly(self, day, app):
        out = [0.0] * 24
        for r in self.db.execute("SELECT hour, SUM(secs) s FROM usage WHERE day=? AND app=? GROUP BY hour",
                                 (day, app)):
            out[r["hour"]] = max(0.0, r["s"])
        return out

    def app_week(self, days, app):
        res = {r["day"]: r["s"] for r in self.db.execute(
            "SELECT day, SUM(secs) s FROM usage WHERE app=? AND day>=? GROUP BY day", (app, days[0]))}
        return [max(0.0, res.get(d, 0.0)) for d in days]

    def open_run(self, app, ts):
        cur = self.db.execute("INSERT INTO app_runs(day,app,open_ts,last_seen) VALUES(?,?,?,?)",
                              (dt.datetime.fromtimestamp(ts).strftime("%Y-%m-%d"), app, ts, ts))
        self.db.commit()
        return cur.lastrowid

    def close_run(self, rid, ts):
        self.db.execute("UPDATE app_runs SET close_ts=?, last_seen=? WHERE id=?", (ts, ts, rid))
        self.db.commit()

    def touch_runs(self, ids, ts):
        if ids:
            self.db.executemany("UPDATE app_runs SET last_seen=? WHERE id=?", [(ts, i) for i in ids])

    def runs(self, day, app=None):
        """Runs that touch `day` (opened that day, or still open from before)."""
        a = date_ts(dt.date.fromisoformat(day))
        q = "SELECT * FROM app_runs WHERE open_ts<? AND (close_ts IS NULL OR close_ts>=?)"
        args = [a + 86400, a]
        if app is not None:
            q += " AND app=?"
            args.append(app)
        return [dict(r) for r in self.db.execute(q + " ORDER BY open_ts", args)]

    def week(self, days):
        res = {r["day"]: r["active_secs"] for r in self.db.execute(
            "SELECT day, active_secs FROM daily WHERE day>=?", (days[0],))}
        return [max(0.0, res.get(d, 0.0)) for d in days]

    def week_states(self, days):
        """Per day: (screen time, of which watching)."""
        res = {r["day"]: (max(0.0, r["active_secs"] or 0.0), max(0.0, r["media_secs"] or 0.0))
               for r in self.db.execute("SELECT day, active_secs, media_secs FROM daily WHERE day>=? AND day<=?",
                                        (days[0], days[-1]))}
        return [res.get(d, (0.0, 0.0)) for d in days]


# ----------------------------------------------------------------------------
# App / website naming
# ----------------------------------------------------------------------------
BROWSERS = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe",
            "opera_gx.exe", "vivaldi.exe", "arc.exe", "zen.exe"}
APP_NAMES = {
    "chrome.exe": "Chrome", "msedge.exe": "Edge", "firefox.exe": "Firefox", "brave.exe": "Brave",
    "opera.exe": "Opera", "opera_gx.exe": "Opera GX", "arc.exe": "Arc", "zen.exe": "Zen", "vivaldi.exe": "Vivaldi", "code.exe": "VS Code", "explorer.exe": "File Explorer",
    "rdr2.exe": "Red Dead Redemption 2", "capcut.exe": "CapCut", "discord.exe": "Discord",
    "telegram.exe": "Telegram", "whatsapp.exe": "WhatsApp", "spotify.exe": "Spotify", "vlc.exe": "VLC",
    "notepad.exe": "Notepad", "winword.exe": "Word", "excel.exe": "Excel", "powerpnt.exe": "PowerPoint",
    "obs64.exe": "OBS", "steam.exe": "Steam", "epicgameslauncher.exe": "Epic Games",
    "windowsterminal.exe": "Terminal", "cmd.exe": "Command Prompt", "powershell.exe": "PowerShell",
    "claude.exe": "Claude", "antigravity.exe": "Antigravity", "python.exe": "Python",
    "pythonw.exe": "Python", "taskmgr.exe": "Task Manager", "photoshop.exe": "Photoshop",
    "steamwebhelper.exe": "Steam", "winstore.app.exe": "Microsoft Store", "nvidia app.exe": "NVIDIA App",
    "systemsettings.exe": "Settings", "mspaint.exe": "Paint", "helakuru.exe": "Helakuru",
    "audacity.exe": "Audacity", "netmod.exe": "NetMod", "obs32.exe": "OBS", "effectcraft.exe": "EffectCraft",
    "adobe desktop service.exe": "Adobe Creative Cloud", "creative cloud.exe": "Adobe Creative Cloud",
    "searchhost.exe": "Windows Search", "startmenuexperiencehost.exe": "Start menu",
    "msedgewebview2.exe": "Edge WebView", "atlas.exe": "Atlas",
    "shellexperiencehost.exe": "Windows (Start / notifications)", "lightshot.exe": "Lightshot",
}
# names recorded by older versions -> proper names
RENAMES = {"Steamwebhelper": "Steam", "Winstore.App": "Microsoft Store",
           "Shellexperiencehost": "Windows (Start / notifications)", "Searchhost": "Windows Search",
           "Startmenuexperiencehost": "Start menu", "Nvidia App": "NVIDIA App", "Mspaint": "Paint"}
LOCK_EXES = {"lockapp.exe", "logonui.exe"}
BROWSER_NAMES = {APP_NAMES[b] for b in BROWSERS if b in APP_NAMES} | {"Opera GX", "Arc", "Zen"}
# windows that are part of Windows itself, not "apps you opened"
SHELL_EXES = {"textinputhost.exe", "shellexperiencehost.exe", "searchhost.exe", "startmenuexperiencehost.exe",
              "nvidia overlay.exe", "lockapp.exe", "logonui.exe", "shellhost.exe", "widgets.exe",
              "systemsettingsbroker.exe", "gamebar.exe", "gamebarftserver.exe"}
SHELL_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Windows.UI.Core.CoreWindow"}


def visible_apps():
    """Names of the apps that currently have a real window open (taskbar-style list)."""
    if not IS_WIN:
        return set()
    out = set()
    my = os.getpid()

    def cb(hwnd, lp):
        try:
            if not user32.IsWindowVisible(hwnd) or user32.GetWindow(hwnd, 4):     # hidden / owned popup
                return True
            if user32.GetWindowLongW(hwnd, -20) & 0x80:                           # WS_EX_TOOLWINDOW
                return True
            n = user32.GetWindowTextLengthW(hwnd)
            if not n or class_name(hwnd) in SHELL_CLASSES:
                return True
            if dwmapi:
                cl = ctypes.c_int(0)
                if dwmapi.DwmGetWindowAttribute(wt.HWND(hwnd), 14, ctypes.byref(cl), 4) == 0 and cl.value:
                    return True                                                    # cloaked (suspended UWP)
            pid = wt.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == my:
                return True
            exe = exe_of(pid.value)
            if not exe or exe in SHELL_EXES:
                return True
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            out.add(classify(exe, buf.value, pid.value)[0])
        except Exception:
            pass
        return True
    user32.EnumWindows(ENUMPROC(cb), 0)
    return out


KNOWN_SITES = {k.lower(): k for k in (
    "YouTube", "YouTube Music", "Gmail", "Google Calendar", "Google Drive", "Google Docs", "Google Sheets",
    "Google Slides", "Google Search", "Google Maps", "Google Photos", "Gemini", "Facebook", "Messenger",
    "Instagram", "WhatsApp", "ChatGPT", "Claude", "GitHub", "Netflix", "Reddit", "X", "Twitter", "LinkedIn",
    "Stack Overflow", "Wikipedia", "Amazon", "TikTok", "Discord", "Spotify", "Notion", "Canva", "Twitch",
    "Telegram", "Telegram Web", "Outlook", "Microsoft Teams", "Daraz", "Hiru News", "Ada Derana", "Fiverr",
    "Upwork", "Coursera", "Udemy", "Kaggle", "Hugging Face", "Google AI Studio", "Google Flow", "Pinterest")}


def page_title(title, exe=""):
    """Window title without the browser name / profile / '(3)' counters = the page's own title."""
    t = re.sub(r"\s+[-\u2014\u2013]\s+(Google Chrome|Mozilla Firefox|Microsoft\W*Edge|Brave|Opera|Vivaldi)\s*$",
               "", title or "")
    t = re.sub(r"\s+[-\u2014\u2013]\s+(Personal|Work|Profile \d+|InPrivate)\s*$", "", t)
    t = re.sub(r"\s+and \d+ more pages?\s*$", "", t)
    return re.sub(r"^\(\d+\+?\)\s*", "", t).strip()


def _norm_title(t):
    return re.sub(r"^\(\d+\+?\)\s*", "", (t or "")).strip().lower()


class UrlBook:
    """Finds the web address of a page from its title, using the history file of the browser you are
    using, on this PC. Opened read-only in place (never copied, never changed), at most every few
    minutes, and only for the browser the page is open in. No extension needed."""
    CHROMIUM = {"Chrome": r"Google\Chrome\User Data", "Edge": r"Microsoft\Edge\User Data",
                "Brave": r"BraveSoftware\Brave-Browser\User Data", "Vivaldi": r"Vivaldi\User Data",
                "Chromium": r"Chromium\User Data"}
    OPERA = {"Opera": r"Opera Software\Opera Stable", "Opera GX": r"Opera Software\Opera GX Stable"}

    def __init__(self):
        self.maps = {}         # browser name -> {normalised title: url}
        self.last = {}         # browser name -> last read time

    def _query(self, path, sql, args):
        # immutable=1: read the file as it is, without taking the browser's lock (the browser keeps
        # it open while running). If it can't be read right now we simply try again later.
        try:
            uri = pathlib.Path(path).as_uri() + "?mode=ro&immutable=1"
            con = sqlite3.connect(uri, uri=True, timeout=1)
            try:
                return con.execute(sql, args).fetchall()
            finally:
                con.close()
        except Exception:
            return []

    def _paths(self, browser):
        local = os.environ.get("LOCALAPPDATA", "")
        roam = os.environ.get("APPDATA", "")
        if browser in self.CHROMIUM:
            return "chromium", glob.glob(os.path.join(local, *self.CHROMIUM[browser].split("\\"), "*", "History"))
        if browser in self.OPERA:
            root = os.path.join(roam, *self.OPERA[browser].split("\\"))
            return "chromium", glob.glob(os.path.join(root, "History")) + glob.glob(os.path.join(root, "*", "History"))
        if browser in ("Firefox", "Zen"):
            base = "Mozilla\\Firefox" if browser == "Firefox" else "zen"
            return "firefox", glob.glob(os.path.join(roam, *base.split("\\"), "Profiles", "*", "places.sqlite"))
        return "", []

    def refresh(self, browser, min_gap=300):
        if time.time() - self.last.get(browser, 0.0) < min_gap:
            return
        self.last[browser] = time.time()
        kind, paths = self._paths(browser)
        found = []
        if kind == "chromium":
            since = int((time.time() - 3 * 86400 + 11644473600) * 1e6)
            for pth in paths:
                for url, title, lv in self._query(
                        pth, "SELECT url, title, last_visit_time FROM urls WHERE last_visit_time>? "
                             "ORDER BY last_visit_time DESC LIMIT 4000", (since,)):
                    found.append((lv / 1e6 - 11644473600, title, url))
        elif kind == "firefox":
            since = int((time.time() - 3 * 86400) * 1e6)
            for pth in paths:
                for url, title, lv in self._query(
                        pth, "SELECT url, title, last_visit_date FROM moz_places WHERE last_visit_date>? "
                             "ORDER BY last_visit_date DESC LIMIT 4000", (since,)):
                    found.append(((lv or 0) / 1e6, title, url))
        found.sort()                                  # newest wins
        m = {}
        for ts, title, url in found:
            k = _norm_title(title)
            if k and k not in ("new tab", "untitled"):
                m[k] = url
        if m:
            self.maps[browser] = m

    def lookup(self, page, browser):
        k = _norm_title(page)
        if not k:
            return None
        url = self.maps.get(browser, {}).get(k)
        if url is None and k not in ("new tab", "untitled", "new private tab"):
            self.refresh(browser, min_gap=180)       # unknown page: re-read history, at most every 3 min
            url = self.maps.get(browser, {}).get(k)
        return url


SLD = {"co", "com", "ac", "gov", "org", "net", "edu", "ltd", "sch", "nic", "or", "ne", "go"}


def url_parts(url):
    """-> (domain, host). e.g. https://calendar.google.com/x -> ('google.com', 'calendar.google.com')"""
    try:
        p = urlparse(url)
    except Exception:
        return None, None
    if p.scheme in ("chrome", "edge", "about", "brave", "vivaldi", "opera", "chrome-extension", "moz-extension"):
        return "Browser pages", f"{p.scheme}://{p.netloc}"
    if p.scheme == "file":
        return "Files on this PC", "file"
    host = (p.hostname or "").lower()
    if not host:
        return None, None
    if re.match(r"^\d+\.\d+\.\d+\.\d+$", host) or host == "localhost":
        return host, host
    lab = host.split(".")
    if len(lab) >= 3 and lab[-2] in SLD and len(lab[-1]) == 2:
        dom = ".".join(lab[-3:])
    else:
        dom = ".".join(lab[-2:])
    return dom, host


def site_from_title(title, exe=""):
    t = re.sub(r"\s+[-\u2014\u2013]\s+(Google Chrome|Mozilla Firefox|Microsoft\W*Edge|Brave|Opera|Vivaldi)\s*$",
               "", title or "")
    if exe == "msedge.exe":
        t = re.sub(r"\s+[-\u2014\u2013]\s+(Personal|Work|Profile \d+|InPrivate)\s*$", "", t)
    t = re.sub(r"\s+and \d+ more pages?\s*$", "", t)
    t = re.sub(r"^\(\d+\+?\)\s*", "", t).strip()
    if not t or t.lower() in ("new tab", "start page", "untitled", "new private tab"):
        return "New tab"
    parts = [p.strip() for p in re.split(r"\s+[-\u2014\u2013|\u00b7]\s+", t) if p.strip()]
    known = [p for p in parts if p.lower() in KNOWN_SITES]
    if known:
        return KNOWN_SITES[known[-1].lower()]
    site = (parts[-1] if parts else t).strip()
    return site[:40] + "\u2026" if len(site) > 40 else site


def classify(exe, title, pid):
    if pid == os.getpid():
        return APP_NAME, ""
    if exe == "applicationframehost.exe":  # UWP apps (Settings, Photos, ...)
        name = (title or "").split(" - ")[-1].strip() or "Windows app"
        return name[:40], ""
    name = APP_NAMES.get(exe)
    if not name:
        stem = exe[:-4] if exe.endswith(".exe") else (exe or "Unknown")
        name = stem.replace("_", " ").replace("-", " ").title() or "Unknown"
    site = site_from_title(title, exe) if exe in BROWSERS else ""
    return name, site


# ----------------------------------------------------------------------------
# "Is sound playing?" - the Windows volume meter (the same level the volume mixer shows).
# Used only while you're idle, to tell "watching a video / in a call" from "away". It reads one
# number (the current output level); it never records or captures any audio or picture.
# ----------------------------------------------------------------------------
class SoundMeter:
    CLSID_ENUM = "BCDE0395-E52F-467C-8E3D-C4579291692E"     # MMDeviceEnumerator
    IID_ENUM = "A95664D2-9614-4F35-A746-DE8DB63617E6"       # IMMDeviceEnumerator
    IID_METER = "C02216F6-8C67-4B5B-9D00-D008E73E0064"      # IAudioMeterInformation

    def __init__(self):
        self.meter = None
        self.made = 0.0
        self.fails = 0
        self.ok = IS_WIN
        if not IS_WIN:
            return
        try:
            import uuid

            class GUID(ctypes.Structure):
                _fields_ = [("b", ctypes.c_ubyte * 16)]
            self._g = {k: GUID.from_buffer_copy(uuid.UUID(v).bytes_le)
                       for k, v in (("clsid", self.CLSID_ENUM), ("enum", self.IID_ENUM), ("meter", self.IID_METER))}
            self.GUID = GUID
            self.ole32 = ctypes.WinDLL("ole32")
            self.ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, wt.DWORD]
            self.ole32.CoInitializeEx.restype = ctypes.c_long
            self.ole32.CoCreateInstance.argtypes = [ctypes.POINTER(GUID), ctypes.c_void_p, wt.DWORD,
                                                    ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)]
            self.ole32.CoCreateInstance.restype = ctypes.c_long
            self.ole32.CoInitializeEx(None, 0x2)     # apartment-threaded; fine if Tk already did it
        except Exception:
            log("sound meter: " + traceback.format_exc())
            self.ok = False

    @staticmethod
    def _call(ptr, index, argtypes, *args):
        """Call method number `index` of a COM interface pointer."""
        vtbl = ctypes.cast(ctypes.c_void_p(ptr), ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
        fn = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *argtypes)(vtbl[index])
        return fn(ptr, *args)

    def _release(self, ptr):
        if ptr:
            try:
                self._call(ptr, 2, [])                # IUnknown::Release
            except Exception:
                pass

    def _make(self):
        self._release(self.meter)
        self.meter = None
        self.made = time.monotonic()
        enum, dev, meter = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
        try:
            if self.ole32.CoCreateInstance(ctypes.byref(self._g["clsid"]), None, 0x1,       # in-process
                                           ctypes.byref(self._g["enum"]), ctypes.byref(enum)) < 0 or not enum:
                return
            # IMMDeviceEnumerator::GetDefaultAudioEndpoint(eRender, eMultimedia, &device)
            if self._call(enum.value, 4, [ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)],
                          0, 1, ctypes.byref(dev)) < 0 or not dev:
                return                                # no speakers / headphones right now
            # IMMDevice::Activate(IID_IAudioMeterInformation, CLSCTX_ALL, NULL, &meter)
            if self._call(dev.value, 3, [ctypes.POINTER(self.GUID), wt.DWORD, ctypes.c_void_p,
                                         ctypes.POINTER(ctypes.c_void_p)],
                          ctypes.byref(self._g["meter"]), 0x17, None, ctypes.byref(meter)) >= 0 and meter:
                self.meter = meter.value
        finally:
            self._release(dev.value)
            self._release(enum.value)

    def level(self):
        """Current output level 0.0 - 1.0 of the default speakers/headphones (0 when silent)."""
        if not self.ok:
            return 0.0
        try:
            # re-open now and then, so a switch to headphones / another output is followed
            if self.meter is None or time.monotonic() - self.made > 60:
                self._make()
            if self.meter is None:
                return 0.0
            peak = ctypes.c_float()
            if self._call(self.meter, 3, [ctypes.POINTER(ctypes.c_float)], ctypes.byref(peak)) < 0:
                self.meter = None                     # output device went away: re-open next time
                return 0.0
            self.fails = 0
            return float(peak.value)
        except Exception:
            self.fails += 1
            if self.fails >= 5:                       # keeps failing on this PC: stop trying
                self.ok = False
                log("sound meter disabled: " + traceback.format_exc())
            self.meter = None
            return 0.0


# Apps where "sound is playing" doesn't mean you're watching (background music, the desktop).
NOT_WATCHING_EXES = {"explorer.exe", "spotify.exe", "music.ui.exe", "applemusic.exe", "itunes.exe",
                     "foobar2000.exe", "aimp.exe", "musicbee.exe"}
# The same music apps as they name themselves in Windows media sessions (app ids).
MUSIC_APP_IDS = ("spotify", "zunemusic", "applemusic", "itunes", "foobar2000", "aimp", "musicbee")


# ----------------------------------------------------------------------------
# Windows media sessions - the media controls Windows shows in the volume / quick settings flyout.
# Browsers (YouTube etc.), Windows Media Player, Netflix and most players report "Playing" /
# "Paused" there, also while muted. Event-driven: Windows tells us when playback starts or stops,
# so nothing is polled. Only the play state and the app id are read (not titles).
# Optional: needs the "winrt" packages. Without them this stays off and the sound level is used.
# ----------------------------------------------------------------------------
class MediaWatcher:
    PLAYING = 4                          # GlobalSystemMediaTransportControlsSessionPlaybackStatus.PLAYING

    def __init__(self):
        self.ok = False
        self._lock = threading.Lock()
        self._state = {}                 # app id -> playing?
        self._subs = []                  # (session, event token)
        self._mgr = None
        self._idle = threading.Event()   # never set: keeps the helper thread parked (0 CPU)
        if IS_WIN:
            threading.Thread(target=self._run, name="media-sessions", daemon=True).start()

    def _run(self):
        try:
            import winrt.runtime as wrt
            from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Mgr
        except Exception:
            log("media sessions: winrt not installed - using the sound level only")
            return
        try:
            try:
                wrt.init_apartment(wrt.MTA)          # this helper thread only; Tk keeps its own
            except Exception:
                pass
            self._mgr = Mgr.request_async().get()
            self._mgr.add_sessions_changed(self._on_sessions)
            self._resubscribe()
            self.ok = True
            log("media sessions: on")
        except Exception:
            log("media sessions: " + traceback.format_exc())
            return
        self._idle.wait()                  # stay alive (holds the subscriptions), no work at all

    @staticmethod
    def _playing(session):
        try:
            info = session.get_playback_info()
            return info is not None and int(info.playback_status) == MediaWatcher.PLAYING
        except Exception:
            return False

    @staticmethod
    def _app_id(session):
        try:
            return (session.source_app_user_model_id or "").lower()
        except Exception:
            return ""

    def _resubscribe(self):
        """(Re)listen to every media session. Called at start and when sessions come or go."""
        with self._lock:
            old, self._subs = self._subs, []
        for sess, tok in old:
            try:
                sess.remove_playback_info_changed(tok)
            except Exception:
                pass
        subs, state = [], {}
        for sess in self._mgr.get_sessions():
            try:
                subs.append((sess, sess.add_playback_info_changed(self._on_playback)))
                aid = self._app_id(sess)
                state[aid] = state.get(aid, False) or self._playing(sess)
            except Exception:
                pass
        with self._lock:
            self._subs, self._state = subs, state

    # Windows calls these on its own threads: only update the small state table.
    def _on_sessions(self, mgr, args):
        try:
            self._resubscribe()
        except Exception:
            log("media sessions: " + traceback.format_exc())

    def _on_playback(self, session, args):
        aid = self._app_id(session)
        playing = self._playing(session)
        with self._lock:
            self._state[aid] = playing

    def playing(self):
        """True if a video / player (not a music app) is playing right now. Just reads a table."""
        if not self.ok:
            return False
        with self._lock:
            return any(on and not any(m in aid for m in MUSIC_APP_IDS) for aid, on in self._state.items())


# ----------------------------------------------------------------------------
# "Is the PC working by itself?" - only checked while you're away, at most every 8 s.
# CPU busy (rendering, compiling, updates) or lots of network packets (a download). This is the
# computer's activity, not yours: it is shown separately and never counted as screen time.
# ----------------------------------------------------------------------------
class BusyMeter:
    CPU_BUSY = 0.25          # 25 % of the whole CPU, or more
    NET_BUSY = 300           # packets per second (roughly 300 KB/s and up)

    def __init__(self):
        self.ok = IS_WIN
        self.prev = None     # (monotonic time, idle, kernel, user, [packet counters])
        self.busy = False
        if not IS_WIN:
            return
        try:
            self.iphlp = ctypes.WinDLL("iphlpapi")
            self.iphlp.GetTcpStatisticsEx.argtypes = [ctypes.c_void_p, wt.ULONG]
            self.iphlp.GetUdpStatisticsEx.argtypes = [ctypes.c_void_p, wt.ULONG]
            kernel32.GetSystemTimes.argtypes = [ctypes.POINTER(wt.FILETIME)] * 3
        except Exception:
            log("busy meter: " + traceback.format_exc())
            self.ok = False

    def _read(self):
        i, k, u = wt.FILETIME(), wt.FILETIME(), wt.FILETIME()
        if not kernel32.GetSystemTimes(ctypes.byref(i), ctypes.byref(k), ctypes.byref(u)):
            return None
        ft = lambda x: (x.dwHighDateTime << 32) | x.dwLowDateTime
        pk = []
        for fam in (2, 23):                                    # IPv4, IPv6
            tcp = (wt.DWORD * 15)()                            # MIB_TCPSTATS
            if self.iphlp.GetTcpStatisticsEx(tcp, fam) == 0:
                pk += [tcp[9], tcp[10]]                        # segments in / out
            udp = (wt.DWORD * 5)()                             # MIB_UDPSTATS
            if self.iphlp.GetUdpStatisticsEx(udp, fam) == 0:
                pk += [udp[0], udp[3]]                         # datagrams in / out (QUIC downloads)
        return time.monotonic(), ft(i), ft(k), ft(u), pk

    def sample(self):
        """True if the PC is busy by itself right now. Cheap: a few counters, every 8 s at most."""
        if not self.ok:
            return False
        now = time.monotonic()
        if self.prev and now - self.prev[0] < 8:
            return self.busy
        try:
            cur = self._read()
        except Exception:
            log("busy meter: " + traceback.format_exc())
            self.ok = False
            return False
        prev, self.prev = self.prev, cur
        if not cur or not prev or now - prev[0] > 30 or len(cur[4]) != len(prev[4]):
            self.busy = False                                  # first look after a while: no verdict yet
            return False
        secs = now - prev[0]
        total = (cur[2] - prev[2]) + (cur[3] - prev[3])        # kernel time includes idle time
        cpu = 1.0 - (cur[1] - prev[1]) / total if total > 0 else 0.0
        pps = sum((a - b) % (1 << 32) for a, b in zip(cur[4], prev[4])) / secs
        self.busy = cpu >= self.CPU_BUSY or pps >= self.NET_BUSY
        return self.busy


# ----------------------------------------------------------------------------
# Tracker - one cheap sample every 2 s
# ----------------------------------------------------------------------------
class Tracker:
    def __init__(self, app):
        self.app = app
        self.usage = {}
        self.daily = {}
        self.pending = []      # time during a "maybe away" stretch
        self.last = time.monotonic()
        self.fullscreen = False
        self.cur = None        # current usage session [app, site, title, start, last]
        self.runs = {}         # app name -> app_runs id (window currently open)
        self.n = 0
        self.sound = SoundMeter()
        self.media = MediaWatcher()
        self.pcbusy = BusyMeter()
        self.hstate = {}       # (day, hour) -> [watching secs, PC busy secs]
        self.state = "away"    # active | media | busy | away  (what you're doing right now)
        self.heard = 0.0       # last time a video / sound was playing (monotonic)

    def _u(self, key, v):
        self.usage[key] = self.usage.get(key, 0.0) + v

    def _d(self, day, on=0.0, act=0.0, ts=None, media=0.0, busy=0.0):
        d = self.daily.setdefault(day, [0.0, 0.0, None, None, 0.0, 0.0])
        d[0] += on
        d[1] += act
        d[4] += media
        d[5] += busy
        if ts:
            d[2] = ts if d[2] is None else min(d[2], ts)
            d[3] = ts if d[3] is None else max(d[3], ts)

    def _discard_pending(self):
        # You walked away: the seconds between your last input and now were not real use.
        for key, v in self.pending:
            self._u(key, -v)
            self._d(key[0], act=-v)
        self.pending.clear()

    def _end_session(self, end):
        c = self.cur
        self.cur = None
        if not c:
            return
        e = max(c[3], min(c[4], end))
        if e - c[3] >= 2:
            try:
                url = None
                if c[0] in BROWSER_NAMES:
                    url = self.app.urlbook.lookup(page_title(c[2]), c[0])
                self.app.store.add_session(c[0], c[1], c[2], c[3], e, url)
            except Exception as ex:
                log(f"session save failed: {ex}")

    def _session(self, name, site, title, now_ts, delta):
        c = self.cur
        same_page = name not in BROWSER_NAMES or page_title(c[2] if c else "") == page_title(title or "")
        if c and c[0] == name and c[1] == site and same_page and now_ts - c[4] <= 10:
            c[4] = now_ts
            if title:
                c[2] = title[:200]
            return
        if c:
            self._end_session(c[4])
        self.cur = [name, site, (title or "")[:200], now_ts - delta, now_ts]

    def scan_runs(self):
        """Which apps have a window open right now -> log opened / closed times."""
        now_ts = time.time()
        try:
            names = visible_apps()
        except Exception:
            log(traceback.format_exc())
            return
        st = self.app.store
        for name in names - set(self.runs):
            self.runs[name] = st.open_run(name, now_ts)
        for name in set(self.runs) - names:
            st.close_run(self.runs.pop(name), now_ts)

    def close_all(self):
        self._end_session(time.time())
        now_ts = time.time()
        for name, rid in list(self.runs.items()):
            self.app.store.close_run(rid, now_ts)
        self.runs.clear()

    def _media_playing(self, exe, pid):
        """True if you're watching or listening, not away: a media session says "Playing" (works
        even when muted), or sound is playing. Only asked while you're idle and not over a fullscreen
        game. Keyboard / mouse input is still the main signal; this only adds to it."""
        if pid == os.getpid() or exe in NOT_WATCHING_EXES:
            return False
        now = time.monotonic()
        if self.media.playing():               # free: Windows already told us (event)
            self.heard = now
        elif self.sound.level() > 0.0005:      # players that don't report a media session
            self.heard = now
        return now - self.heard < 12          # a quiet / buffering moment doesn't count as "away"

    def tick(self):
        now = time.monotonic()
        delta, self.last = now - self.last, now
        self.n += 1
        if self.n % 5 == 1:                    # every 10 s: open/closed apps
            self.scan_runs()
        if delta <= 0 or delta > 15:          # sleep / hibernate gap -> ignore
            self._end_session(time.time() - delta)
            return
        hwnd, exe, title, pid = foreground()
        idle = idle_seconds()
        fs = is_fullscreen(hwnd)
        self.fullscreen = fs
        now_ts = time.time()
        d = dt.datetime.now()
        day = d.strftime("%Y-%m-%d")
        self._d(day, on=delta)
        if not hwnd or exe in LOCK_EXES:
            self._away(day, d.hour, delta, now_ts - idle)
            return
        cfg = self.app.cfg
        fs_media = fs and cfg.get("fullscreen_active", True)
        playing = False
        if idle > 5 and not fs_media and cfg.get("screen_motion", True):
            playing = self._media_playing(exe, pid)    # a video (even muted) / call
        if idle >= cfg.get("idle_threshold", 90) and not fs_media and not playing:
            self._away(day, d.hour, delta, now_ts - idle)   # no input, nothing playing: you're away
            return
        # ACTIVE = keyboard / mouse;  MEDIA_ACTIVE = watching / playing with no keyboard or mouse
        watching = idle > 5 and (fs_media or playing)
        name, site = classify(exe, title, pid)
        key = (day, d.hour, name, site)
        self._u(key, delta)
        self._d(day, act=delta, ts=now_ts, media=delta if watching else 0.0)
        if watching:
            self.hstate.setdefault((day, d.hour), [0.0, 0.0])[0] += delta
        self._session(name, site, title, now_ts, delta)
        self.state = "media" if watching else "active"
        if idle > 5 and not watching:
            self.pending.append((key, delta))     # maybe you walked away: decided at the threshold
        else:
            self.pending.clear()                   # input, or a video / game = real use

    def _away(self, day, hour, delta, end):
        """You're not using the PC. Is it working by itself (BACKGROUND_BUSY), or just idle?"""
        self._discard_pending()
        self._end_session(end)                     # the session really ended at your last input
        if self.pcbusy.sample():
            self.state = "busy"
            self._d(day, busy=delta)
            self.hstate.setdefault((day, hour), [0.0, 0.0])[1] += delta
        else:
            self.state = "away"

    def flush(self):
        try:
            self.app.store.touch_runs(list(self.runs.values()), time.time())
        except Exception:
            pass
        if not self.usage and not self.daily and not self.hstate:
            self.app.store.db.commit()
            return
        try:
            self.app.store.flush(self.usage, self.daily, self.hstate)
            self.usage, self.daily, self.hstate = {}, {}, {}
        except Exception as e:
            log(f"flush failed: {e}")

    def unflushed_active(self, day):
        return self.daily.get(day, [0, 0])[1]


# ----------------------------------------------------------------------------
# Theme
# ----------------------------------------------------------------------------
KEY = "#010203"
BG = "#121418"
SURF = "#1b1e24"
SURF2 = "#242830"
HOVER = "#2b303a"
BORDER = "#2c313a"
TXT = "#eceff4"
SUB = "#8e97a6"
DIM = "#5c6371"
GREEN = "#22c55e"
BLUE = "#4f8cff"
RED = "#f05252"
AMBER = "#f5a524"
NV = "#76b900"
PURPLE = "#8b5cf6"


# ----------------------------------------------------------------------------
# Graphics mode (opt-in): glass (acrylic blur) background + colours taken from your wallpaper.
# Off = full performance mode: flat dark theme, no GPU work at all.
# Decided once at start (changing it restarts Task Master), so it costs nothing while running.
# ----------------------------------------------------------------------------
def _hex(c):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(round(v)))) for v in c)


def _mix(a, b, t):
    a = tuple(int(a[i:i + 2], 16) for i in (1, 3, 5))
    b = tuple(int(b[i:i + 2], 16) for i in (1, 3, 5))
    return _hex([a[i] + (b[i] - a[i]) * t for i in range(3)])


def graphics_enabled():
    cfg = load_cfg()
    if "graphics" in cfg:
        return bool(cfg["graphics"])
    if IS_WIN:                                     # chosen in the installer
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Task Master") as k:
                return bool(winreg.QueryValueEx(k, "GraphicsMode")[0])
        except OSError:
            pass
    return False


def wallpaper_average():
    """The overall colour of the desktop wallpaper (only used as a faint tint in the glass)."""
    paths = []
    if IS_WIN:
        buf = ctypes.create_unicode_buffer(520)
        if user32.SystemParametersInfoW(0x0073, 520, buf, 0) and buf.value:
            paths.append(buf.value)
        paths.append(os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Themes\TranscodedWallpaper"))
    for pth in paths:
        try:
            from PIL import Image
            im = Image.open(pth).convert("RGB")
            im.thumbnail((32, 32))
            px = list(im.getdata())
            return _hex([sum(p[i] for p in px) / len(px) for i in range(3)])
        except Exception:
            continue
    return None


def wallpaper_accent():
    """The most colourful tone of the desktop wallpaper (e.g. pink for a pink sunset)."""
    import colorsys
    paths = []
    if IS_WIN:
        buf = ctypes.create_unicode_buffer(520)
        if user32.SystemParametersInfoW(0x0073, 520, buf, 0) and buf.value:   # SPI_GETDESKWALLPAPER
            paths.append(buf.value)
        paths.append(os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Themes\TranscodedWallpaper"))
    for pth in paths:
        try:
            from PIL import Image
            im = Image.open(pth).convert("RGB")
            im.thumbnail((48, 48))
            hx = hy = wsum = 0.0
            vs, ss = [], []
            for r, g, b in im.getdata():
                h, s_, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
                w = s_ * s_ * v
                if w < 0.02:
                    continue
                hx += math.cos(h * 2 * math.pi) * w
                hy += math.sin(h * 2 * math.pi) * w
                wsum += w
                vs.append(v)
                ss.append(s_)
            if wsum <= 0:
                continue
            h = (math.atan2(hy, hx) / (2 * math.pi)) % 1.0
            s_ = min(0.75, max(0.5, sorted(ss)[len(ss) // 2] + 0.2))
            r, g, b = colorsys.hsv_to_rgb(h, s_, 0.95)
            lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
            if lum > 0.62:                         # keep white text readable on it
                r, g, b = colorsys.hsv_to_rgb(h, s_, 0.95 * 0.62 / lum)
            return _hex((r * 255, g * 255, b * 255))
        except Exception:
            continue
    return None


GRAPHICS = False
GLASS_TINT = None
try:
    GRAPHICS = IS_WIN and graphics_enabled()
except Exception:
    GRAPHICS = False
GLASS_EDGE = None
SIDE = "#0f1115"                               # settings sidebar
if GRAPHICS:
    # "Liquid glass": every background is see-through, so the frosted (blurred) desktop shows behind
    # the whole UI. The wallpaper's own colour is blended into the glass just a little.
    _avg = wallpaper_average() or "#30323a"
    GLASS_TINT = _mix("#14161c", _avg, 0.28)
    # The see-through key colour is (almost) the colour the frosted glass ends up as. Antialiased
    # text and round shapes are blended against it, so their edges melt into the glass instead of
    # leaving dark fringes. Channels are nudged to odd values so no real UI colour can match it.
    _g = _mix(_avg, GLASS_TINT, 0x8C / 255)
    KEY = "#%02x%02x%02x" % tuple((int(_g[i:i + 2], 16) | 1) for i in (1, 3, 5))
    BG = KEY
    SURF = KEY
    SURF2 = _mix("#2b2f38", _avg, 0.12)        # buttons / chips stay solid so they read as controls
    HOVER = _mix("#3a3f4b", _avg, 0.12)
    BORDER = "#4a505c"
    GLASS_EDGE = "#565d6b"                     # thin light edge around glass panels
    SIDE = KEY
    SUB = "#b9c0cc"                            # lighter secondary text: readable on glass
    DIM = "#8f98a8"
PALETTE = [BLUE, PURPLE, GREEN, AMBER, "#ec4899", "#14b8a6", "#f97316"]


def set_acrylic(win, tint, alpha=0x8C, moving=False):
    """Windows 10/11 acrylic blur behind a window (only used in Graphics mode)."""
    if not IS_WIN:
        return False
    try:
        class ACCENT(ctypes.Structure):
            _fields_ = [("AccentState", ctypes.c_int), ("AccentFlags", ctypes.c_int),
                        ("GradientColor", ctypes.c_uint), ("AnimationId", ctypes.c_int)]

        class WCA(ctypes.Structure):
            _fields_ = [("Attribute", ctypes.c_int), ("Data", ctypes.c_void_p), ("SizeOfData", ctypes.c_size_t)]
        r, g, b = (int(tint[i:i + 2], 16) for i in (1, 3, 5))
        hwnd = wt.HWND(user32.GetParent(win.winfo_id()) or win.winfo_id())
        user32.SetWindowCompositionAttribute.argtypes = [wt.HWND, ctypes.c_void_p]
        if moving:
            alpha = 0xE6                           # tinted glass, no blur: moving stays smooth
        for state in ((2,) if moving else (4, 3)):  # acrylic, then plain blur as a fallback
            acc = ACCENT(state, 2, (alpha << 24) | (b << 16) | (g << 8) | r, 0)
            data = WCA(19, ctypes.cast(ctypes.pointer(acc), ctypes.c_void_p), ctypes.sizeof(acc))
            if user32.SetWindowCompositionAttribute(hwnd, ctypes.byref(data)):
                return True
    except Exception:
        log("acrylic: " + traceback.format_exc())
    return False

class GlassBack:
    """Graphics mode helper for one glass window:
    - an almost invisible window sits right behind it, so clicks on the see-through glass are not
      lost to the desktop/app behind (you can drag the window from anywhere);
    - while the window moves the cheaper blur is used (acrylic lags when moved), then acrylic again."""

    def __init__(self, win, on_press=None, on_drag=None, on_release=None, on_menu=None, on_enter=None):
        self.win = win
        self.t = t = tk.Toplevel(win)
        t.overrideredirect(True)
        t.configure(bg="#000000")
        t.attributes("-alpha", 0.01)          # not 0: a 0-alpha window would let clicks through
        t.title("")
        self.pos = None
        self.moving = None
        self.dragging = False
        self.light = False
        self.dx = self.dy = 0
        self._to = None
        self._hw = (None, None)
        t.bind("<ButtonPress-1>", on_press or self.press)
        t.bind("<B1-Motion>", on_drag or self.drag)
        t.bind("<ButtonRelease-1>", on_release or self.release)
        if on_menu:
            t.bind("<Button-3>", lambda e: on_menu())
        if on_enter:
            t.bind("<Enter>", on_enter)
        win.bind("<Configure>", self.follow, add="+")
        win.bind("<Map>", lambda e: e.widget is win and self.show(), add="+")
        win.bind("<Unmap>", lambda e: e.widget is win and self.t.withdraw(), add="+")
        win.bind("<FocusIn>", lambda e: self.z(), add="+")
        win.bind("<Destroy>", lambda e: e.widget is win and self.close(), add="+")
        self.show()

    def hwnds(self):
        """Window handles, cached. z() is also called from the Windows foreground hook, where any
        Tk call would re-enter Tk and crash/close the app, so the hook only ever uses the cache."""
        return self._hw

    def _cache(self):
        if IS_WIN and self._hw == (None, None):
            try:
                self._hw = (user32.GetParent(self.win.winfo_id()) or self.win.winfo_id(),
                            user32.GetParent(self.t.winfo_id()) or self.t.winfo_id())
            except tk.TclError:
                pass

    def show(self):
        try:
            if not self.win.winfo_ismapped():
                return
            self.place()
            self.t.deiconify()
            self.t.update_idletasks()
            self._cache()
            if self._hw[1]:
                no_taskbar(self._hw[1])
            try:
                round_corners(self.t)
            except Exception:
                pass
            self.t.after(30, self.z)
        except tk.TclError:
            pass

    def close(self):
        self._hw = (None, None)
        try:
            self.t.destroy()
        except tk.TclError:
            pass

    def place(self):
        w = self.win
        g = (w.winfo_rootx(), w.winfo_rooty(), w.winfo_width(), w.winfo_height())
        if g != self.pos and g[2] > 1:
            self.pos = g
            self.t.geometry("%dx%d+%d+%d" % (g[2], g[3], g[0], g[1]))
        return g

    def z(self):
        """Keep the catcher directly below its window (same topmost band)."""
        if not IS_WIN:
            return
        h, c = self.hwnds()
        if not h or not c:
            return
        user32.GetWindow.argtypes = [wt.HWND, wt.UINT]
        user32.GetWindow.restype = wt.HWND
        flags = 0x0013 | 0x0200 | 0x0400            # NOSIZE|NOMOVE|NOACTIVATE|NOOWNERZORDER|NOSENDCHANGING
        top = bool(user32.GetWindowLongW(h, -20) & 0x8)
        if top != bool(user32.GetWindowLongW(c, -20) & 0x8):
            user32.SetWindowPos(c, wt.HWND(-1 if top else -2), 0, 0, 0, 0, flags)
        if user32.GetWindow(h, 2) != c:             # GW_HWNDNEXT = the window just below
            user32.SetWindowPos(c, wt.HWND(h), 0, 0, 0, 0, flags)

    def follow(self, e):
        if e.widget is not self.win:
            return
        try:
            old = self.pos
            g = self.place()
        except tk.TclError:
            return
        if old and (old[0], old[1]) != (g[0], g[1]) and not self.dragging:
            # moved by its title bar: light glass while it moves, blur again when it stops
            self.lighten()
            if self.moving is not None:
                self.win.after_cancel(self.moving)
            self.moving = self.win.after(450, self.settle)
        self.z()

    def lighten(self):
        if not self.light:
            self.light = True
            set_acrylic(self.win, GLASS_TINT, moving=True)

    def settle(self):
        self.moving = None
        if self.light and not self.dragging:
            self.light = False
            set_acrylic(self.win, GLASS_TINT)
        self.z()

    def begin(self):
        """A drag starts: switch to the light glass once (not on every mouse move)."""
        self.dragging = True
        if self.moving is not None:
            self.win.after_cancel(self.moving)
            self.moving = None
        self.lighten()

    def end(self):
        self.dragging = False
        try:
            self.place()
            self.win.after(60, self.settle)
        except tk.TclError:
            pass

    def move_to(self, x, y):
        """Moves are coalesced: at most one window move per ~frame, however fast the mouse is."""
        self._target = (x, y)
        if self._to is None:
            self._to = self.win.after(8, self._apply)

    def _apply(self):
        self._to = None
        try:
            self.win.geometry("+%d+%d" % self._target)
        except tk.TclError:
            pass

    # default: clicking the glass focuses the window and drags it
    def press(self, e):
        try:
            self.win.focus_force()
            self.dx, self.dy = e.x_root - self.win.winfo_x(), e.y_root - self.win.winfo_y()
        except tk.TclError:
            pass

    def drag(self, e):
        if not self.dragging:
            self.begin()
        self.move_to(e.x_root - self.dx, e.y_root - self.dy)

    def release(self, e):
        if self.dragging:
            self.end()


F = {}
ICON_FONT = None
GLYPH = {"add": "\uE710", "cal": "\uE787", "clock": "\uE916", "list": "\uE8FD", "more": "\uE712",
         "settings": "\uE713", "delete": "\uE74D", "check": "\uE73E", "left": "\uE76B",
         "right": "\uE76C", "close": "\uE8BB", "ring": "\uEA8F", "play": "\uE768", "edit": "\uE70F",
         "repeat": "\uE8EE", "folder": "\uE838", "refresh": "\uE72C", "power": "\uE7E8", "hide": "\uE921",
         "update": "\uE896", "user": "\uE77B"}
FALLBACK = {"add": "+", "cal": "\u25a6", "clock": "\u25f7", "list": "\u2261", "more": "\u22ef",
            "settings": "\u2699", "delete": "\u2715", "check": "\u2713", "left": "\u2039",
            "right": "\u203a", "close": "\u2715", "ring": "\u25cf", "play": "\u25b6", "edit": "\u270e",
            "repeat": "\u21bb", "folder": "\u25a4", "refresh": "\u21bb", "power": "\u23fb", "hide": "\u2013",
            "update": "\u2193", "user": "\u263a"}


def G(name):
    return GLYPH[name] if ICON_FONT else FALLBACK[name]


def init_fonts(root):
    global ICON_FONT
    fams = set(tkfont.families(root))
    ui = "Segoe UI" if "Segoe UI" in fams else "TkDefaultFont"
    semi = "Segoe UI Semibold" if "Segoe UI Semibold" in fams else ui
    for cand in ("Segoe Fluent Icons", "Segoe MDL2 Assets"):
        if cand in fams:
            ICON_FONT = cand
            break
    icon = ICON_FONT or ui
    F.update({
        "h1": (semi, 15), "big": (semi, 26), "body": (ui, 10), "semi": (semi, 10),
        "small": (ui, 9), "small_b": (semi, 9), "tiny": (ui, 8), "tiny_b": (semi, 8),
        "strike": (ui, 10, "overstrike"), "input": (ui, 11),
        "icon": (icon, 11), "icon_s": (icon, 9), "icon_l": (icon, 16), "toast": (semi, 13),
    })


# ----------------------------------------------------------------------------
# Small helpers
# ----------------------------------------------------------------------------
def fmt_dur(s):
    s = int(max(0, s))
    h, m = divmod(s // 60, 60)
    if h:
        return f"{h}h {m}m"
    if m:
        return f"{m}m"
    return f"{s}s" if s else "0m"


def fmt_left(s):
    m = int(max(0, s) // 60)
    if m < 60:
        return f"{max(m, 1)}m"
    if m < 1440:
        h, mm = divmod(m, 60)
        return f"{h}h {mm}m" if mm else f"{h}h"
    return f"{m // 1440}d"


def fmt_time(ts):
    return dt.datetime.fromtimestamp(ts).strftime("%I:%M %p").lstrip("0")


def fmt_time_s(ts):
    return dt.datetime.fromtimestamp(ts).strftime("%I:%M:%S %p").lstrip("0")


def fmt_dur_s(s):
    s = int(max(0, s))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    if h:
        return f"{h}h {m}m"
    if m:
        return f"{m}m {sec}s" if sec else f"{m}m"
    return f"{sec}s"


def iso(ts):
    return dt.datetime.fromtimestamp(ts).isoformat(timespec="seconds") if ts else None


def date_ts(d):
    return dt.datetime(d.year, d.month, d.day).timestamp()


def parse_time(s):
    s = (s or "").strip().lower().replace(" ", "")
    m = re.match(r"^(\d{1,2})(?:[:.](\d{2}))?(am|pm|a|p)?$", s)
    if not m:
        return None
    h, mi, ap = int(m.group(1)), int(m.group(2) or 0), m.group(3)
    if ap:
        if not 1 <= h <= 12:
            return None
        h = h % 12 + (12 if ap.startswith("p") else 0)
    if not (0 <= h <= 23 and 0 <= mi <= 59):
        return None
    return h, mi


DAYN = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def describe_rule(kind, mask, mday, short=False):
    if kind == "monthly":
        return "Monthly" if short else f"every month on the {ordinal(mday)}"
    if mask == 127:
        return "Daily" if short else "every day"
    if mask == 31:
        return "Weekdays" if short else "every weekday (Mon \u2013 Fri)"
    if mask == 96:
        return "Weekends" if short else "every Saturday and Sunday"
    days = [DAYN[i] for i in range(7) if mask >> i & 1]
    if short:
        return f"Every {days[0]}" if len(days) == 1 else " ".join(x[:2] for x in days)
    return "every " + ", ".join(days)


def round_rect(c, x1, y1, x2, y2, r, **kw):
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
           x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return c.create_polygon(pts, smooth=True, **kw)


# ---------------------------------------------------------------------------
# Smooth (antialiased) shapes. Tk on Windows draws circles/rounded corners with jagged
# edges, so round things are rendered once into small images and cached.
# Only the curved edge pixels are calculated -> a few ms the first time, free after that.
# ---------------------------------------------------------------------------
_AA = {}


def _rgb(c):
    c = c.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def _seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy or 1)))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def aa_shape(w, h, r, fill, bg, ring=None, ring_w=0.0, check=False, knob=None):
    """Antialiased rounded rectangle (r = h/2 gives a pill, w = h and r = w/2 a circle).
    fill: colour or None, ring: outline colour, check: white tick inside, knob: (cx, radius, colour)."""
    w, h = max(1, int(w)), max(1, int(h))
    r = max(0.0, min(float(r), w / 2, h / 2))
    key = (w, h, round(r, 1), fill, bg, ring, ring_w, check, knob)
    img = _AA.get(key)
    if img is not None:
        return img
    B = _rgb(bg)
    Fc = _rgb(fill) if fill else B
    Rc = _rgb(ring) if ring else None
    K = (_rgb(knob[2]), knob[0], knob[1]) if knob else None
    hexs = "#%02x%02x%02x"
    inner = hexs % Fc
    hw, hh = w / 2, h / 2
    seg = [(0.28 * w, 0.53 * h), (0.44 * w, 0.68 * h), (0.73 * w, 0.37 * h)] if check else None
    cw = max(1.6, w * 0.1)
    full = check or knob is not None
    lo_x, hi_x = r + 1, w - r - 1
    lo_y, hi_y = ring_w + 1.5, h - ring_w - 1.5
    rows = []
    for y in range(h):
        py = y + 0.5
        row = []
        mid_y = lo_y <= py <= hi_y
        for x in range(w):
            px = x + 0.5
            if not full and mid_y and lo_x <= px <= hi_x:
                row.append(inner)
                continue
            qx = abs(px - hw) - (hw - r)
            qy = abs(py - hh) - (hh - r)
            d = math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - r
            c0, c1, c2 = B
            cov = min(1.0, max(0.0, 0.5 - d))
            if fill and cov > 0:
                c0, c1, c2 = c0 + (Fc[0] - c0) * cov, c1 + (Fc[1] - c1) * cov, c2 + (Fc[2] - c2) * cov
            if Rc and ring_w:
                cr = cov - min(1.0, max(0.0, 0.5 - (d + ring_w)))
                if cr > 0:
                    c0, c1, c2 = c0 + (Rc[0] - c0) * cr, c1 + (Rc[1] - c1) * cr, c2 + (Rc[2] - c2) * cr
            if seg:
                dd = min(_seg_dist(px, py, *seg[0], *seg[1]), _seg_dist(px, py, *seg[1], *seg[2]))
                cc = min(1.0, max(0.0, cw / 2 + 0.5 - dd)) * cov
                if cc > 0:
                    c0, c1, c2 = c0 + (255 - c0) * cc, c1 + (255 - c1) * cc, c2 + (255 - c2) * cc
            if K:
                kc = min(1.0, max(0.0, K[2] + 0.5 - math.hypot(px - K[1], py - hh)))
                if kc > 0:
                    c0, c1, c2 = c0 + (K[0][0] - c0) * kc, c1 + (K[0][1] - c1) * kc, c2 + (K[0][2] - c2) * kc
            row.append(hexs % (int(c0 + 0.5), int(c1 + 0.5), int(c2 + 0.5)))
        rows.append("{" + " ".join(row) + "}")
    img = tk.PhotoImage(width=w, height=h)
    img.put(" ".join(rows))
    _AA[key] = img
    return img


def pillify(lbl, fill, hover, fg_hover=None, radius=None, stretch=False):
    """Turn a flat Label button into a smooth rounded button with a hover state."""
    font = tkfont.Font(font=lbl["font"])
    text = lbl["text"]
    padx, pady = int(float(str(lbl["padx"]))), int(float(str(lbl["pady"])))
    w = font.measure(text) + 2 * padx
    h = font.metrics("linespace") + 2 * pady
    bgp = lbl.master["bg"]
    rad = h / 2 if radius is None else radius
    fg0 = lbl["fg"]
    st = {"w": w, "hot": False}

    def img():
        return aa_shape(st["w"], h, rad, hover if st["hot"] else fill, bgp)
    lbl.config(image=img(), compound="center", bg=bgp, activebackground=bgp, padx=0, pady=0, bd=0,
               highlightthickness=0)

    def on(e):
        st["hot"] = True
        lbl.config(image=img(), **({"fg": fg_hover} if fg_hover else {}))

    def off(e):
        st["hot"] = False
        lbl.config(image=img(), fg=getattr(lbl, "base_fg", fg0))
    lbl.bind("<Enter>", on)
    lbl.bind("<Leave>", off)
    if stretch:
        def conf(e):
            if abs(e.width - st["w"]) > 1:
                st["w"] = e.width
                lbl.config(image=img(), width=1)
        lbl.bind("<Configure>", conf)
    lbl._pill = (st, img)
    return lbl


def rounded_entry(parent, app, width_px, bg, **kw):
    """Text box with smooth rounded corners: an Entry sitting on a rounded image."""
    S = app.S
    font = tkfont.Font(font=kw.get("font", F["input"]))
    h = font.metrics("linespace") + S(16)
    holder = tk.Label(parent, image=aa_shape(width_px, h, S(8), SURF2, bg), bg=bg, bd=0)
    e = tk.Entry(holder, bg=SURF2, fg=TXT, insertbackground=TXT, relief="flat", bd=0, highlightthickness=0, **kw)
    e.place(x=S(10), y=S(8), width=width_px - S(20), height=h - S(16))
    holder.bind("<Button-1>", lambda ev: e.focus_set())
    return holder, e


def hover_label(lbl, bg, hover, fg=None, fg_hover=None):
    def on(e):
        lbl.config(bg=hover, **({"fg": fg_hover} if fg_hover else {}))

    def off(e):
        lbl.config(bg=bg, **({"fg": fg} if fg else {}))
    lbl.bind("<Enter>", on)
    lbl.bind("<Leave>", off)


class ScrollArea(tk.Frame):
    """Scrollable area: keyboard Up / Down / Page Up / Page Down."""

    def __init__(self, parent, bg, step=20):
        super().__init__(parent, bg=bg)
        self.c = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0, yscrollincrement=step)
        self.c.pack(fill="both", expand=True)
        self.inner = tk.Frame(self.c, bg=bg)
        self.win = self.c.create_window(0, 0, anchor="nw", window=self.inner)
        self.inner.bind("<Configure>", lambda e: self.c.configure(scrollregion=self.c.bbox("all")))
        self.c.bind("<Configure>", lambda e: self.c.itemconfigure(self.win, width=e.width))
        self.c._scrollarea = self
        self.inner._scrollarea = self
        self._ensure_global_wheel()

    def _ensure_global_wheel(self):
        root = self.winfo_toplevel()._root()
        if getattr(root, "_wheel_bound", False):
            return
        root._wheel_bound = True

        def on_wheel(e):
            # scroll whatever scroll area is under the mouse (not just the focused widget)
            try:
                w = root.winfo_containing(e.x_root, e.y_root)
            except (KeyError, tk.TclError):
                w = None
            w = w or e.widget
            while w is not None:
                sa = getattr(w, "_scrollarea", None)
                if sa is not None:
                    sa._wheel(e)
                    return "break"
                w = getattr(w, "master", None)
        root.bind_all("<MouseWheel>", on_wheel)

        def on_key(e):
            if isinstance(e.widget, tk.Entry):
                return None                                   # typing in a text box
            try:
                w = root.winfo_containing(*root.winfo_pointerxy())
            except (KeyError, tk.TclError):
                w = None
            # no list under the mouse -> scroll the main list of the focused window
            if w is None or not _find_sa(w):
                w = _first_sa(e.widget.winfo_toplevel())
            sa = _find_sa(w) if w is not None else None
            if sa is not None:
                sa.key_scroll(e.keysym)
                return "break"
        for k in ("<Up>", "<Down>", "<Prior>", "<Next>"):
            root.bind_all(k, on_key)
        root.bind_all("<Button-4>", lambda e: on_wheel(_FakeWheel(e, 120)))   # Linux
        root.bind_all("<Button-5>", lambda e: on_wheel(_FakeWheel(e, -120)))

    def key_scroll(self, what):
        if self.inner.winfo_reqheight() <= self.c.winfo_height():
            return
        if what in ("Up", "Down"):
            self.c.yview_scroll(-2 if what == "Up" else 2, "units")
        elif what in ("Prior", "Next"):
            self.c.yview_scroll(-1 if what == "Prior" else 1, "pages")

    def _wheel(self, e):
        if self.inner.winfo_reqheight() > self.c.winfo_height():
            step = -1 if e.delta > 0 else 1
            self.c.yview_scroll(step * max(1, abs(int(e.delta / 120))) * 2, "units")

    def bind_tree(self, w=None):
        pass   # wheel is handled globally now

    def clear(self):
        """Start building new content in a hidden frame; the old one stays on screen until commit()
        swaps them in one step (no blink, scroll position kept)."""
        if getattr(self, "_old", None) is not None:          # an unfinished build: drop it
            self.inner.destroy()
            self.inner = self._old
        self._old = self.inner
        self._y = self.c.yview()[0]
        self.inner = tk.Frame(self.c, bg=self.c["bg"])
        self.inner._scrollarea = self

    def commit(self):
        old = getattr(self, "_old", None)
        if old is None:
            return
        self._old = None
        new = self.inner
        new.update_idletasks()
        self.c.itemconfigure(self.win, window=new)
        new.bind("<Configure>", lambda e: self.c.configure(scrollregion=self.c.bbox("all")))
        old.destroy()
        self.c.configure(scrollregion=(0, 0, self.c.winfo_width(), new.winfo_reqheight()))
        self.c.yview_moveto(self._y)


def _find_sa(w):
    while w is not None:
        sa = getattr(w, "_scrollarea", None)
        if sa is not None:
            return sa
        w = getattr(w, "master", None)
    return None


def _first_sa(top):
    stack = [top]
    while stack:
        w = stack.pop(0)
        if getattr(w, "_scrollarea", None) is not None and isinstance(w, tk.Canvas) and w.winfo_ismapped():
            return w
        stack.extend(w.winfo_children())
    return None


class CanvasScroll:
    """Lets the keyboard / wheel scroll a plain canvas (used by the calendar's hour grid)."""

    def __init__(self, c):
        self.c = c
        c._scrollarea = self

    def key_scroll(self, what):
        if what in ("Up", "Down"):
            self.c.yview_scroll(-2 if what == "Up" else 2, "units")
        elif what in ("Prior", "Next"):
            self.c.yview_scroll(-1 if what == "Prior" else 1, "pages")

    def _wheel(self, e):
        self.c.yview_scroll((-1 if e.delta > 0 else 1) * 2, "units")


class _FakeWheel:
    def __init__(self, e, delta):
        self.widget, self.x_root, self.y_root, self.delta = e.widget, e.x_root, e.y_root, delta


class Toggle(tk.Canvas):
    def __init__(self, parent, app, value, command, bg):
        self.app = app
        self.w, self.h = app.S(38), app.S(20)
        super().__init__(parent, width=self.w, height=self.h, bg=bg, highlightthickness=0, cursor="hand2")
        self.v, self.cmd = bool(value), command
        self.draw()
        self.bind("<Button-1>", self.flip)

    def draw(self):
        self.delete("all")
        w, h = self.w, self.h
        r = h / 2
        col = GREEN if self.v else "#3a3f4a"
        x = w - r if self.v else r
        im = aa_shape(w, h, r, col, self["bg"], knob=(x, r - self.app.S(3), "#ffffff"))
        self.create_image(0, 0, image=im, anchor="nw")

    def flip(self, e=None):
        self.v = not self.v
        self.draw()
        if self.cmd(self.v) is False:          # the change was refused: show the real state again
            self.v = not self.v
            self.draw()


def chips(parent, app, options, current, on_pick, bg):
    """options: list of (value, label). Returns frame."""
    f = tk.Frame(parent, bg=bg)
    labels = {}
    font = tkfont.Font(font=F["small_b"])
    h = font.metrics("linespace") + 2 * app.S(5)
    padx = app.S(11)
    state = {"sel": current}

    def img(v, hot):
        w = font.measure(labels[v]._text) + 2 * padx
        sel = v == state["sel"]
        return aa_shape(w, h, h / 2, BLUE if sel else (HOVER if hot else SURF2), bg)

    def paint(sel):
        state["sel"] = sel
        for v, l in labels.items():
            l.config(image=img(v, False), fg="white" if v == sel else TXT)

    def pick(v):
        paint(v)
        on_pick(v)
    for v, text in options:
        l = tk.Label(f, text=text, font=F["small_b"], compound="center", bg=bg, bd=0, padx=0, pady=0,
                     cursor="hand2", highlightthickness=0)
        l._text = text
        l.pack(side="left", padx=(0, app.S(4)))
        l.bind("<Button-1>", lambda e, v=v: pick(v))
        l.bind("<Enter>", lambda e, v=v: labels[v].config(image=img(v, True)))
        l.bind("<Leave>", lambda e, v=v: labels[v].config(image=img(v, False)))
        labels[v] = l
    paint(current)
    f.paint = paint
    return f


# ----------------------------------------------------------------------------
# Notifications (NVIDIA-style slide-in, bottom right)
# ----------------------------------------------------------------------------
class Notifier:
    """NVIDIA-style pop-up. header = small coloured line, title = task name (big), msg = details."""

    def __init__(self, app):
        self.app = app
        self.queue = []
        self.slots = []

    def notify(self, header, title, msg="", color=NV, icon="ring", sound=True):
        if self.app.locked and header != "PIN lock":
            title, msg = header, "Unlock Task Master to see the details."    # nothing private while locked
        if sound:
            self.app.play("notify")
        if self.app.tracker.fullscreen and self.app.cfg.get("hold_in_fullscreen", True):
            self.queue.append((header, title, msg, color, icon))   # don't kick you out of a game
            return
        self._show(header, title, msg, color, icon)

    def pump(self):
        if self.queue and not self.app.tracker.fullscreen:
            items, self.queue = self.queue[:3], self.queue[3:]
            for it in items:
                self._show(*it)

    def _show(self, header, title, msg, color, icon):
        app, S = self.app, self.app.S
        t = tk.Toplevel(app.root)
        t.overrideredirect(True)
        t.attributes("-topmost", True)
        try:
            t.attributes("-alpha", 0.0)
        except tk.TclError:
            pass
        W = S(380)
        bgc = "#1a1c20"
        outer = tk.Frame(t, bg=bgc if WIN11 else BORDER)
        outer.pack(fill="both", expand=True)
        f = tk.Frame(outer, bg=bgc)
        f.pack(fill="both", expand=True, padx=1, pady=1)
        tk.Frame(f, bg=color, width=S(4)).pack(side="left", fill="y", pady=S(10) if WIN11 else 0)
        tk.Label(f, text=G(icon), font=F["icon_l"], fg=color, bg=bgc).pack(side="left", anchor="n",
                                                                          padx=(S(14), S(10)), pady=S(16))
        box = tk.Frame(f, bg=bgc)
        box.pack(side="left", fill="both", expand=True, pady=(S(10), S(12)))
        tk.Label(box, text=header.upper(), font=F["tiny_b"], fg=color, bg=bgc, anchor="w").pack(fill="x")
        tk.Label(box, text=title, font=F["toast"], fg=TXT, bg=bgc, anchor="w", justify="left",
                 wraplength=W - S(100)).pack(fill="x", pady=(S(1), S(1)))
        if msg:
            tk.Label(box, text=msg, font=F["small"], fg=SUB, bg=bgc, anchor="w", justify="left",
                     wraplength=W - S(100)).pack(fill="x")
        tk.Label(f, text=G("close"), font=F["icon_s"], fg=DIM, bg=bgc, cursor="hand2").pack(
            side="right", anchor="n", padx=S(10), pady=S(8))
        t.update_idletasks()
        H = max(S(80), t.winfo_reqheight())

        pos = app.cfg.get("toast_pos", "br")
        l, tp, r, b = work_area(app.root)
        slot = 0
        while slot in self.slots:
            slot += 1
        self.slots.append(slot)
        m = S(16)
        step = (H + S(10)) * slot
        y = (tp + m + step) if pos[0] == "t" else (b - m - H - step)
        if pos[1] == "l":
            x1, x0, y0 = l + m, l - W, y
        elif pos[1] == "r":
            x1, x0, y0 = r - W - m, r, y
        else:                                   # centre: slide in vertically
            x1 = x0 = l + (r - l - W) // 2
            y0 = y - S(30) if pos[0] == "t" else y + S(30)
        t.geometry(f"{W}x{H}+{x0}+{y0}")
        set_capture_hidden(t, app.cfg.get("hide_capture"))
        t.update_idletasks()
        round_corners(t)
        state = {"closing": False}

        def ease(p):
            return 1 - (1 - p) ** 3

        def anim(i, n, fr, to, a0, a1, done=None):
            p = ease(i / n)
            try:
                t.geometry(f"+{int(fr[0] + (to[0] - fr[0]) * p)}+{int(fr[1] + (to[1] - fr[1]) * p)}")
                t.attributes("-alpha", a0 + (a1 - a0) * p)
            except tk.TclError:
                return
            if i < n:
                t.after(15, lambda: anim(i + 1, n, fr, to, a0, a1, done))
            elif done:
                done()

        def destroy():
            if slot in self.slots:
                self.slots.remove(slot)
            try:
                t.destroy()
            except tk.TclError:
                pass

        def close(e=None):
            if state["closing"]:
                return
            state["closing"] = True
            anim(0, 12, (x1, y), (x0, y0), 0.97, 0.0, destroy)

        def bind_all(w):
            w.bind("<Button-1>", close)
            for ch in w.winfo_children():
                bind_all(ch)
        bind_all(t)
        anim(0, 14, (x0, y0), (x1, y), 0.0, 0.97)
        t.after(8000, close)


# ----------------------------------------------------------------------------
# Confetti (only animates ~1 s, then gone)
# ----------------------------------------------------------------------------
def confetti(app, cx, cy):
    S, sc = app.S, app.sc
    size = S(520)
    t = tk.Toplevel(app.root)
    t.overrideredirect(True)
    t.attributes("-topmost", True)
    t.configure(bg=KEY)
    try:
        t.attributes("-transparentcolor", KEY)
    except tk.TclError:
        pass
    t.geometry(f"{size}x{size}+{int(cx - size / 2)}+{int(cy - size / 2)}")
    c = tk.Canvas(t, width=size, height=size, bg=KEY, highlightthickness=0)
    c.pack()
    set_capture_hidden(t, app.cfg.get("hide_capture"))
    cols = [GREEN, BLUE, AMBER, "#ec4899", PURPLE, "#facc15", "#22d3ee", "#ffffff"]
    mid = size / 2
    ps = []
    for _ in range(90):
        ang = random.uniform(0, 2 * math.pi)
        sp = random.uniform(3, 11) * sc
        ps.append({"x": mid, "y": mid, "vx": math.cos(ang) * sp, "vy": math.sin(ang) * sp - 5 * sc,
                   "a": random.uniform(0, 6.28), "va": random.uniform(-0.35, 0.35),
                   "w": random.uniform(3, 6) * sc, "h": random.uniform(6, 12) * sc,
                   "id": c.create_polygon(0, 0, 0, 0, 0, 0, fill=random.choice(cols), outline="")})
    ring = c.create_oval(mid, mid, mid, mid, outline=GREEN, width=S(3))
    pw, ph = S(150), S(36)
    pill = round_rect(c, mid - pw / 2, mid - ph / 2, mid + pw / 2, mid + ph / 2, S(18), fill=GREEN, outline="")
    txt = c.create_text(mid, mid, text="\u2713  On time!  +1", fill="white", font=F["semi"])

    def step(i):
        if i >= 72:
            t.destroy()
            return
        g = 0.36 * sc
        for p in ps:
            p["vy"] += g
            p["vx"] *= 0.985
            p["x"] += p["vx"]
            p["y"] += p["vy"]
            p["a"] += p["va"]
            ca, sa = math.cos(p["a"]), math.sin(p["a"])
            hw = p["w"] / 2
            hh = p["h"] * abs(math.cos(p["a"] * 1.7)) / 2 + 1
            pts = []
            for dx, dy in ((-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)):
                pts += [p["x"] + dx * ca - dy * sa, p["y"] + dx * sa + dy * ca]
            c.coords(p["id"], *pts)
        r = min(i * S(7), S(110))
        c.coords(ring, mid - r, mid - r, mid + r, mid + r)
        if i > 16:
            c.itemconfigure(ring, state="hidden")
        lift = -min(i, 30) * sc * 1.6
        c.coords(pill, *[v + (lift if k % 2 else 0) for k, v in enumerate(
            [mid - pw / 2 + S(18), mid - ph / 2, mid + pw / 2 - S(18), mid - ph / 2, mid + pw / 2, mid - ph / 2,
             mid + pw / 2, mid - ph / 2 + S(18), mid + pw / 2, mid + ph / 2 - S(18), mid + pw / 2, mid + ph / 2,
             mid + pw / 2 - S(18), mid + ph / 2, mid - pw / 2 + S(18), mid + ph / 2, mid - pw / 2, mid + ph / 2,
             mid - pw / 2, mid + ph / 2 - S(18), mid - pw / 2, mid - ph / 2 + S(18), mid - pw / 2, mid - ph / 2])])
        c.coords(txt, mid, mid + lift)
        if i > 58:
            c.itemconfigure(pill, state="hidden")
            c.itemconfigure(txt, state="hidden")
        t.after(16, lambda: step(i + 1))
    step(0)


# ----------------------------------------------------------------------------
# Month grid (used by Calendar + Add task dialog)
# ----------------------------------------------------------------------------
class MonthGrid(tk.Frame):
    def __init__(self, parent, app, cell, on_pick, selected=None, bg=BG):
        super().__init__(parent, bg=bg)
        self.app, self.cell, self.on_pick, self.bgc = app, cell, on_pick, bg
        self.sel = selected or dt.date.today()
        self.month = self.sel.replace(day=1)
        nav = tk.Frame(self, bg=bg)
        nav.pack(fill="x", pady=(0, app.S(6)))
        pv = tk.Label(nav, text=G("left"), font=F["icon_s"], fg=SUB, bg=bg, cursor="hand2", padx=app.S(6))
        pv.pack(side="left")
        pv.bind("<Button-1>", lambda e: self.shift(-1))
        self.lbl = tk.Label(nav, text="", font=F["semi"], fg=TXT, bg=bg)
        self.lbl.pack(side="left", expand=True)
        nx = tk.Label(nav, text=G("right"), font=F["icon_s"], fg=SUB, bg=bg, cursor="hand2", padx=app.S(6))
        nx.pack(side="right")
        nx.bind("<Button-1>", lambda e: self.shift(1))
        self.gf = tk.Frame(self, bg=bg)
        self.gf.pack()
        self.render()

    def shift(self, n):
        m = self.month.month - 1 + n
        self.month = dt.date(self.month.year + m // 12, m % 12 + 1, 1)
        self.render()

    def select(self, d):
        self.sel = d
        if (d.year, d.month) != (self.month.year, self.month.month):
            self.month = d.replace(day=1)
        self.render()

    def render(self):
        """Cells are created once; afterwards only their text / colours change (fast, no flicker)."""
        S, bg = self.app.S, self.bgc
        z = self.cell
        if not getattr(self, "_cells", None):
            for i, n in enumerate("MTWTFSS"):
                tk.Label(self.gf, text=n, font=F["tiny_b"], fg=DIM, bg=bg).grid(row=0, column=i, pady=(0, S(2)))
            self._cells = []
            for k in range(42):
                c = tk.Label(self.gf, text="", compound="center", bg=bg, bd=0, cursor="hand2", font=F["small"])
                c.grid(row=k // 7 + 1, column=k % 7, padx=1, pady=1)
                dl = tk.Label(c, text="", font=("Segoe UI", 5), bd=0)
                c.bind("<Button-1>", lambda e, k=k: self._pick(self._days[k]))
                dl.bind("<Button-1>", lambda e, k=k: self._pick(self._days[k]))
                c.bind("<Enter>", lambda e, k=k: self._hover(k, True))
                c.bind("<Leave>", lambda e, k=k: self._hover(k, False))
                self._cells.append((c, dl))
        self.lbl.config(text=f"{self.month:%B %Y}")
        days = list(calendar.Calendar(0).itermonthdates(self.month.year, self.month.month))
        real = len(days)
        for k, (c, dl) in enumerate(self._cells):
            if k < real:
                c.grid()
            else:
                c.grid_remove()
        while len(days) < 42:
            days.append(days[-1] + dt.timedelta(days=1))
        self._days = days
        counts = {}
        for t in self.app.store.tasks_range(date_ts(days[0]), date_ts(days[-1]) + 86400):
            d = dt.date.fromtimestamp(t["start_ts"])
            n, done = counts.get(d, (0, 0))
            counts[d] = (n + 1, done + (1 if t["done"] else 0))
        today = dt.date.today()
        self._fills = []
        for k, d in enumerate(days):
            c, dl = self._cells[k]
            inm = d.month == self.month.month
            sel = d == self.sel
            fill = BLUE if sel else (SURF2 if inm else None)
            self._fills.append(fill)
            fg = "white" if sel else (GREEN if d == today else (TXT if inm else DIM))
            c.config(text=str(d.day), fg=fg, image=aa_shape(z, z, S(7), fill, bg),
                     font=F["small_b"] if d == today or sel else F["small"])
            if d in counts:
                n, done = counts[d]
                dc = "white" if sel else (GREEN if done == n else AMBER)
                dl.config(text="\u25cf" * min(n, 3), fg=dc, bg=fill or bg)
                dl.place(relx=0.5, rely=0.8, anchor="center")
            else:
                dl.place_forget()

    def _hover(self, k, on):
        if self._days[k] == self.sel:
            return
        c, dl = self._cells[k]
        fill = HOVER if on else self._fills[k]
        c.config(image=aa_shape(self.cell, self.cell, self.app.S(7), fill, self.bgc))
        if dl.winfo_ismapped():
            dl.config(bg=fill or self.bgc)

    def _pick(self, d):
        self.select(d)
        self.on_pick(d)


# ----------------------------------------------------------------------------
# Alarm-style day picker  ( M  T  W  T  F  S  S )
# ----------------------------------------------------------------------------
class DayPicker(tk.Frame):
    def __init__(self, parent, app, mask, on_change, bg):
        super().__init__(parent, bg=bg)
        self.app, self.mask, self.on_change, self.bgc = app, mask, on_change, bg
        self.sz = app.S(34)
        self.cvs = []
        for i, letter in enumerate("MTWTFSS"):
            c = tk.Label(self, text=letter, font=F["small_b"], compound="center", bg=bg, bd=0, cursor="hand2")
            c.pack(side="left", padx=(0, app.S(5)))
            c.bind("<Button-1>", lambda e, i=i: self.flip(i))
            self.cvs.append((c, letter))
        self.draw()

    def draw(self):
        z = self.sz
        for i, (c, letter) in enumerate(self.cvs):
            on = bool(self.mask >> i & 1)
            im = aa_shape(z, z, z / 2, BLUE if on else SURF2, self.bgc, ring=None if on else "#3a3f4a", ring_w=1.2)
            c.config(image=im, fg="white" if on else SUB)

    def set(self, mask):
        self.mask = mask
        self.draw()

    def flip(self, i):
        self.mask ^= 1 << i
        self.draw()
        self.on_change(self.mask)


# ----------------------------------------------------------------------------
# Add / edit task dialog
# ----------------------------------------------------------------------------
class TaskDialog:
    def __init__(self, app, date=None, task=None, start=None, all_day=False):
        self.app, self.task = app, task
        S = app.S
        self.rule = app.store.get_rule(task["rec_id"]) if task and task.get("rec_id") else None
        t = self.t = Dialog(app.root)
        t.title("Edit task" if task else "New task")
        t.configure(bg=BG)
        t.resizable(False, False)
        dark_titlebar(t)
        pad = self.pad = S(18)
        now = dt.datetime.now()
        if task:
            sd = dt.datetime.fromtimestamp(task["start_ts"])
            ed = dt.datetime.fromtimestamp(task["end_ts"])
            self.date = sd.date()
        elif start is not None:
            sd = start
            ed = sd + dt.timedelta(hours=1)
            self.date = sd.date()
        else:
            self.date = date or now.date()
            if self.date == now.date():
                base = now.replace(second=0, microsecond=0)
                sd = base + dt.timedelta(minutes=30 - base.minute % 30)
                if sd.date() != self.date:
                    sd = base
            else:
                sd = dt.datetime.combine(self.date, dt.time(9, 0))
            ed = sd + dt.timedelta(hours=1)

        tk.Label(t, text="Edit task" if task else "New task", font=F["h1"], fg=TXT, bg=BG).pack(
            anchor="w", padx=pad, pady=(pad, S(8)))

        # which occurrences an edit applies to (only for repeating tasks)
        self.scope = "one"
        if self.rule:
            sf = tk.Frame(t, bg=SURF)
            sf.pack(fill="x", padx=pad, pady=(0, S(10)))
            tk.Label(sf, text=G("repeat") + "  This task repeats. Change:", font=F["small"], fg=SUB, bg=SURF
                     ).pack(anchor="w", padx=S(10), pady=(S(8), S(4)))
            chips(sf, app, [("one", "Only this one"), ("future", "This & all future")], "one",
                  self.set_scope, SURF).pack(anchor="w", padx=S(10), pady=(0, S(8)))

        tk.Label(t, text="What do you need to do?", font=F["small"], fg=SUB, bg=BG).pack(anchor="w", padx=pad)
        ef, self.title_e = rounded_entry(t, app, S(380), BG, font=F["input"])
        ef.pack(anchor="w", padx=pad, pady=(S(4), S(12)))
        if task:
            self.title_e.insert(0, task["title"])

        # date
        tk.Label(t, text="Date", font=F["small"], fg=SUB, bg=BG).pack(anchor="w", padx=pad)
        crow = tk.Frame(t, bg=BG)
        crow.pack(fill="x", padx=pad, pady=(S(4), S(6)))
        self.qchips = chips(crow, app, [("t", "Today"), ("m", "Tomorrow"), ("p", "Pick date")],
                            self._qval(), self.quick, BG)
        self.qchips.pack(side="left")
        self.date_lbl = tk.Label(crow, text="", font=F["small_b"], fg=TXT, bg=BG)
        self.date_lbl.pack(side="right")
        self.grid_holder = tk.Frame(t, bg=BG)
        self.grid_holder.pack(fill="x", padx=pad)
        self.grid = MonthGrid(self.grid_holder, app, S(34), self.set_date, self.date, bg=BG)
        self.grid_open = False
        if self._qval() == "p":
            self.toggle_grid(True)

        # time  (a specific time, or anytime that day)
        tk.Label(t, text="When", font=F["small"], fg=SUB, bg=BG).pack(anchor="w", padx=pad, pady=(S(6), 0))
        self.all_day = bool(task and task.get("all_day")) or (task is None and all_day)
        wrow = tk.Frame(t, bg=BG)
        wrow.pack(fill="x", padx=pad, pady=(S(4), S(4)))
        chips(wrow, app, [("time", "At a time"), ("any", "Anytime that day")],
              "any" if self.all_day else "time", self.set_when, BG).pack(side="left")
        self.time_holder = tk.Frame(t, bg=BG)
        self.time_holder.pack(fill="x")
        self.time_box = tk.Frame(self.time_holder, bg=BG)
        self.any_note = tk.Label(self.time_holder, text="No fixed time \u2014 just get it done before the day ends.",
                                 font=F["small"], fg=DIM, bg=BG, anchor="w")
        if self.all_day and task:
            sd = dt.datetime.combine(self.date, dt.time(9, 0))
            ed = sd + dt.timedelta(hours=1)
        tk.Label(self.time_box, text="Time  (e.g. 2:30 pm or 14:30)", font=F["small"], fg=SUB, bg=BG).pack(
            anchor="w", padx=pad, pady=(S(2), 0))
        trow = tk.Frame(self.time_box, bg=BG)
        trow.pack(fill="x", padx=pad, pady=(S(4), S(6)))
        self.start_e = self._time_entry(trow, fmt_time(sd.timestamp()))
        tk.Label(trow, text="  \u2192  ", font=F["semi"], fg=SUB, bg=BG).pack(side="left")
        self.end_e = self._time_entry(trow, fmt_time(ed.timestamp()))
        self.start_e.bind("<KeyRelease>", lambda e: self.update_hint())
        drow = tk.Frame(self.time_box, bg=BG)
        drow.pack(fill="x", padx=pad, pady=(0, S(6)))
        chips(drow, app, [(15, "15m"), (30, "30m"), (60, "1h"), (120, "2h"), (180, "3h")], None, self.dur,
              BG).pack(side="left")
        self.set_when("any" if self.all_day else "time")

        # repeat
        if self.rule:
            self.rkind = self.rule["kind"]
            self.rmask = self.rule["mask"] or (1 << self.date.weekday())
        else:
            self.rkind, self.rmask = "none", 1 << self.date.weekday()
        self.rep_holder = tk.Frame(t, bg=BG)
        self.rep_holder.pack(fill="x", padx=pad)
        self.rep = tk.Frame(self.rep_holder, bg=BG)
        tk.Label(self.rep, text="Repeat", font=F["small"], fg=SUB, bg=BG).pack(anchor="w", pady=(S(6), 0))
        self.rchips = chips(self.rep, app, [("none", "Never"), ("daily", "Daily"), ("weekdays", "Weekdays"),
                                            ("custom", "Custom days"), ("monthly", "Monthly")],
                            self._rmode(), self.pick_repeat, BG)
        self.rchips.pack(anchor="w", pady=(S(4), S(6)))
        self.days_holder = tk.Frame(self.rep, bg=BG)
        self.days_holder.pack(fill="x")
        self.days = DayPicker(self.days_holder, app, self.rmask, self.flip_day, BG)
        self.hint = tk.Label(self.rep, text="", font=F["small_b"], fg=GREEN, bg=BG, anchor="w", justify="left")
        self.hint.pack(fill="x", pady=(S(4), 0))
        self.one_note = tk.Label(self.rep_holder, text="Pick \u201cThis & all future\u201d to change the repeat.",
                                 font=F["small"], fg=DIM, bg=BG, anchor="w")

        self.err = tk.Label(t, text="", font=F["small"], fg=RED, bg=BG)
        self.err.pack(anchor="w", padx=pad, pady=(S(4), 0))
        brow = tk.Frame(t, bg=BG)
        brow.pack(fill="x", padx=pad, pady=(S(6), pad))
        save = tk.Label(brow, text="Save", font=F["semi"], bg=GREEN, fg="#06210f", padx=S(22), pady=S(7),
                        cursor="hand2")
        save.pack(side="right")
        save.bind("<Button-1>", lambda e: self.save())
        pillify(save, GREEN, "#34d872", radius=S(8))
        cancel = tk.Label(brow, text="Cancel", font=F["semi"], bg=SURF2, fg=TXT, padx=S(16), pady=S(7),
                          cursor="hand2")
        cancel.pack(side="right", padx=S(8))
        cancel.bind("<Button-1>", lambda e: t.destroy())
        pillify(cancel, SURF2, HOVER, radius=S(8))
        if task:
            dl = tk.Label(brow, text="Delete", font=F["small_b"], bg=BG, fg=RED, cursor="hand2")
            dl.pack(side="left")
            dl.bind("<Button-1>", lambda e: self.delete())

        t.bind("<Return>", lambda e: self.save())
        t.bind("<Escape>", lambda e: t.destroy())
        self.set_date(self.date)
        self.refresh_repeat()
        self.set_scope("one" if self.rule else "future")
        t.update_idletasks()
        w, h = t.winfo_reqwidth(), t.winfo_reqheight()
        l, tp, r, b = work_area(app.root)
        t.geometry(f"+{l + max(0, (r - l - w) // 2)}+{tp + max(10, (b - tp - h) // 2)}")
        t.attributes("-topmost", True)
        t.lift()
        t.focus_force()
        self.title_e.focus_set()
        t.after(400, lambda: app.front_after_popup(t))

    # ---- date
    def _qval(self):
        today = dt.date.today()
        if self.date == today:
            return "t"
        if self.date == today + dt.timedelta(days=1):
            return "m"
        return "p"

    def quick(self, v):
        today = dt.date.today()
        if v == "p":
            self.toggle_grid(not self.grid_open)
            self.qchips.paint("p" if self.grid_open else self._qval())
            return
        d = today if v == "t" else today + dt.timedelta(days=1)
        self.grid.select(d)
        self.set_date(d)

    def toggle_grid(self, show):
        self.grid_open = show
        if show:
            self.grid.pack(pady=(S_(self.app, 4), S_(self.app, 6)))
        else:
            self.grid.pack_forget()

    def set_date(self, d):
        old = self.date
        self.date = d
        self.date_lbl.config(text=f"{d:%a}, {d:%b} {d.day}")
        self.qchips.paint("p" if self.grid_open else self._qval())
        # custom repeat that was only "the day I picked" follows the new date
        if getattr(self, "rkind", None) == "days" and self.rmask == (1 << old.weekday()) and old != d:
            self.rmask = 1 << d.weekday()
            self.days.set(self.rmask)
        if hasattr(self, "hint"):
            self.update_hint()

    def _time_entry(self, parent, val):
        f, e = rounded_entry(parent, self.app, self.app.S(110), BG, font=F["input"], justify="center")
        f.pack(side="left")
        e.insert(0, val)
        return e

    def dur(self, v):
        st = parse_time(self.start_e.get())
        if not st:
            return
        e = dt.datetime.combine(self.date, dt.time(*st)) + dt.timedelta(minutes=v)
        self.end_e.delete(0, "end")
        self.end_e.insert(0, fmt_time(e.timestamp()))

    def set_when(self, v):
        self.all_day = v == "any"
        if self.all_day:
            self.time_box.pack_forget()
            self.any_note.pack(anchor="w", padx=self.pad, pady=(S_(self.app, 2), S_(self.app, 8)))
        else:
            self.any_note.pack_forget()
            self.time_box.pack(fill="x")
        if hasattr(self, "hint"):
            self.update_hint()

    # ---- repeat
    def _rmode(self):
        if self.rkind == "none":
            return "none"
        if self.rkind == "monthly":
            return "monthly"
        return {127: "daily", 31: "weekdays"}.get(self.rmask, "custom")

    def pick_repeat(self, v):
        if v == "none":
            self.rkind = "none"
        elif v == "monthly":
            self.rkind = "monthly"
        else:
            self.rkind = "days"
            if v == "daily":
                self.rmask = 127
            elif v == "weekdays":
                self.rmask = 31
            elif self.rmask in (0, 127, 31):
                self.rmask = 1 << self.date.weekday()
            self.days.set(self.rmask)
        self.refresh_repeat()

    def flip_day(self, mask):
        self.rmask = mask
        self.rkind = "days" if mask else "none"
        if not mask:
            self.rmask = 1 << self.date.weekday()
            self.days.set(self.rmask)
        self.refresh_repeat()

    def refresh_repeat(self):
        self.rchips.paint(self._rmode())
        if self.rkind == "days":
            self.days.pack(anchor="w", pady=(0, S_(self.app, 2)))
        else:
            self.days.pack_forget()
        self.update_hint()

    def update_hint(self):
        if self.rkind == "none":
            self.hint.config(text="")
            return
        st = parse_time(self.start_e.get())
        at = f" at {fmt_time(dt.datetime.combine(self.date, dt.time(*st)).timestamp())}" if st else ""
        if self.all_day:
            at = " (anytime that day)"
        desc = describe_rule(self.rkind, self.rmask, self.date.day)
        extra = "  (months without that day are skipped)" if self.rkind == "monthly" and self.date.day > 28 else ""
        self.hint.config(text=f"{G('repeat')}  Repeats {desc}{at}{extra}")

    def set_scope(self, v):
        self.scope = v
        if v == "one" and self.rule:
            self.rep.pack_forget()
            self.one_note.pack(anchor="w", pady=(S_(self.app, 6), 0))
        else:
            self.one_note.pack_forget()
            self.rep.pack(fill="x")

    # ---- save / delete
    def save(self):
        st_ = self.app.store
        title = self.title_e.get().strip()
        if not title:
            self.err.config(text="Type a task name first.")
            return
        ad = self.all_day
        st, en = parse_time(self.start_e.get()), parse_time(self.end_e.get())
        if ad:
            st, en = (0, 0), (23, 59)
        if not st or not en:
            self.err.config(text="Time format: 2:30 pm  or  14:30")
            return
        s = dt.datetime.combine(self.date, dt.time(*st))
        e = dt.datetime.combine(self.date, dt.time(*en))
        if ad:
            e = s + dt.timedelta(seconds=86399)      # whole day
        elif e <= s:
            e += dt.timedelta(days=1)     # e.g. 11 pm -> 1 am
        start_min = st[0] * 60 + st[1]
        dur_min = int((e - s).total_seconds() // 60)
        kind, mask, mday = self.rkind, self.rmask, self.date.day
        task, rule = self.task, self.rule

        if rule and self.scope == "one":
            st_.update_task(task["id"], title, s.timestamp(), e.timestamp(), ad)
        elif rule:  # this & all future
            occ = task["occ_date"]
            if kind != "none":
                st_.update_rule(rule["id"], title=title, start_min=start_min, dur_min=dur_min, kind=kind,
                                all_day=1 if ad else 0,
                                mask=mask, mday=mday, start_date=min(occ, self.date.isoformat()),
                                until_date=None)
                st_.delete_future_occ(rule["id"], occ)
                st_.clear_skips(rule["id"], occ)
                st_.generate()
            else:   # stop repeating from here; keep this one as a normal task
                self.app.end_rule(rule["id"], occ, keep_id=task["id"])
                st_.detach(task["id"])
                st_.update_task(task["id"], title, s.timestamp(), e.timestamp(), ad)
        elif kind != "none":  # new repeating task (or a normal task turned into one)
            start_date = self.date
            if self.date == dt.date.today() and e < dt.datetime.now():
                start_date += dt.timedelta(days=1)   # today's slot already passed
            st_.add_rule(title, start_min, dur_min, kind, mask, mday, start_date.isoformat(), ad)
            if task:
                st_.delete_task(task["id"])
            st_.generate()
        elif task:
            st_.update_task(task["id"], title, s.timestamp(), e.timestamp(), ad)
        else:
            st_.add_task(title, s.timestamp(), e.timestamp(), ad)
        self.t.destroy()
        self.app.refresh_all()

    def delete(self):
        if self.rule:
            m = self.app.make_menu()
            m.add_command(label="  Delete only this one",
                          command=lambda: (self.app.delete_task(self.task["id"], "one"), self.t.destroy()))
            m.add_command(label="  Delete this & all future",
                          command=lambda: (self.app.delete_task(self.task["id"], "future"), self.t.destroy()))
            x, y = self.t.winfo_pointerxy()
            m.tk_popup(x, y)
            return
        self.app.delete_task(self.task["id"])
        self.t.destroy()


# ----------------------------------------------------------------------------
# Calendar window  (Google-Calendar style: Day / Week / Month / Schedule)
# ----------------------------------------------------------------------------
def task_colors(t, now):
    """(fill, text) for a task block."""
    if t["done"]:
        return "#1e6b41", "#d7f5e3"
    if now > t["end_ts"]:
        return "#8f3434", "#ffe1e1"
    if t["start_ts"] <= now <= t["end_ts"] and not t.get("all_day"):
        return "#3d7bf2", "#ffffff"
    return "#2c4f9e", "#e6edff"


_FONT_CACHE = {}


def fit(text, font, maxw):
    """Cut text with \u2026 so it fits in maxw pixels (one line)."""
    f = _FONT_CACHE.get(font)
    if f is None:
        f = _FONT_CACHE[font] = tkfont.Font(font=font)
    if maxw <= 8:
        return ""
    if f.measure(text) <= maxw:
        return text
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if f.measure(text[:mid] + "\u2026") <= maxw:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo] + "\u2026" if lo else ""


def week_start(d):
    return d - dt.timedelta(days=d.weekday())          # Monday


class CalendarWin:
    VIEWS = [("day", "Day", "D"), ("week", "Week", "W"), ("month", "Month", "M"), ("schedule", "Schedule", "A")]

    def __init__(self, app, date=None):
        self.app = app
        S = app.S
        t = self.t = Dialog(app.root)
        t.title("Task Master \u00b7 Calendar")
        t.configure(bg=BG)
        dark_titlebar(t)
        sw, sh = t.winfo_screenwidth(), t.winfo_screenheight()
        W, H = min(S(1080), sw - S(60)), min(S(700), sh - S(110))
        t.geometry(f"{W}x{H}+{max(0, (sw - W) // 2)}+{max(0, (sh - H) // 2 - S(30))}")
        t.minsize(S(760), S(480))
        self.view = app.cfg.get("cal_view", "week")
        self.anchor = date or dt.date.today()
        self.hour_h = S(46)
        self.gutter = S(58)
        self._job = None
        self._scrolled_for = None

        # ---- toolbar
        tb = tk.Frame(t, bg=BG)
        tb.pack(fill="x", padx=S(14), pady=(S(12), S(8)))
        cr = tk.Label(tb, text="+  Create", font=F["semi"], bg=BLUE, fg="white", padx=S(16), pady=S(7),
                      cursor="hand2")
        cr.pack(side="left")
        cr.bind("<Button-1>", lambda e: TaskDialog(app, self.anchor))
        pillify(cr, BLUE, "#6a9dff", radius=S(9))
        td = tk.Label(tb, text="Today", font=F["semi"], bg=SURF2, fg=TXT, padx=S(14), pady=S(7), cursor="hand2")
        td.pack(side="left", padx=(S(14), S(8)))
        td.bind("<Button-1>", lambda e: self.goto(dt.date.today()))
        pillify(td, SURF2, HOVER, radius=S(9))
        for g, d in (("left", -1), ("right", 1)):
            b = tk.Label(tb, text=G(g), font=F["icon"], bg=BG, fg=SUB, padx=S(8), pady=S(6), cursor="hand2")
            b.pack(side="left")
            b.bind("<Button-1>", lambda e, d=d: self.move(d))
            pillify(b, BG, SURF2, fg_hover=TXT)
        self.title_lbl = tk.Label(tb, text="", font=F["h1"], fg=TXT, bg=BG)
        self.title_lbl.pack(side="left", padx=S(12))
        self.vchips = chips(tb, app, [(v, f"{n}") for v, n, k in self.VIEWS], self.view, self.set_view, BG)
        self.vchips.pack(side="right")

        # ---- body
        body = tk.Frame(t, bg=BG)
        body.pack(fill="both", expand=True, padx=S(14), pady=(0, S(14)))
        left = tk.Frame(body, bg=BG)
        left.pack(side="left", fill="y", padx=(0, S(14)))
        self.mini = MonthGrid(left, app, S(30), self.goto, self.anchor, bg=BG)
        self.mini.pack(anchor="n")
        self.main = tk.Frame(body, bg=SURF)
        self.main.pack(side="left", fill="both", expand=True)

        for key, v in (("d", "day"), ("w", "week"), ("m", "month"), ("a", "schedule")):
            t.bind(f"<KeyPress-{key}>", lambda e, v=v: self.set_view(v))
        t.bind("<KeyPress-t>", lambda e: self.goto(dt.date.today()))
        t.bind("<Left>", lambda e: self.move(-1))
        t.bind("<Right>", lambda e: self.move(1))
        t.protocol("WM_DELETE_WINDOW", self.close)
        self.render()
        t.lift()
        t.focus_force()

    # ---- navigation
    def close(self):
        if self._job:
            try:
                self.t.after_cancel(self._job)
            except tk.TclError:
                pass
        if self in self.app.cal_wins:
            self.app.cal_wins.remove(self)
        self.t.destroy()

    def set_view(self, v):
        self.view = v
        self.app.set_cfg("cal_view", v)
        self.vchips.paint(v)
        self._scrolled_for = None
        self.render()

    def goto(self, d):
        self.anchor = d
        self._scrolled_for = None
        self.render()

    def move(self, n):
        a = self.anchor
        if self.view == "day":
            a += dt.timedelta(days=n)
        elif self.view == "week":
            a += dt.timedelta(days=7 * n)
        elif self.view == "month":
            m = a.month - 1 + n
            a = dt.date(a.year + m // 12, m % 12 + 1, 1)
        else:
            a += dt.timedelta(days=14 * n)
        self.goto(a)

    def refresh(self):
        self.render()

    def tasks_between(self, d0, d1):
        """tasks whose day is in [d0, d1] (dates). Makes sure repeating ones exist that far out."""
        need = (d1 - dt.date.today()).days
        if need > 45:
            self.app.store.generate(min(need + 1, 400))
        return self.app.store.tasks_range(date_ts(d0), date_ts(d1) + 86400)

    def render(self):
        if self._job:
            try:
                self.t.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None
        for ch in self.main.winfo_children():
            ch.destroy()
        a = self.anchor
        if self.mini.sel != a:
            self.mini.select(a)
        else:
            self.mini.render()
        if self.view == "day":
            self.title_lbl.config(text=f"{a:%A}, {a:%B} {a.day}, {a.year}")
            self.render_grid([a])
        elif self.view == "week":
            w0 = week_start(a)
            w1 = w0 + dt.timedelta(days=6)
            if w0.month == w1.month:
                txt = f"{w0:%B} {w0.day} \u2013 {w1.day}, {w1.year}"
            else:
                txt = f"{w0:%b} {w0.day} \u2013 {w1:%b} {w1.day}, {w1.year}"
            self.title_lbl.config(text=txt)
            self.render_grid([w0 + dt.timedelta(days=i) for i in range(7)])
        elif self.view == "month":
            self.title_lbl.config(text=f"{a:%B %Y}")
            self.render_month()
        else:
            self.title_lbl.config(text=f"Schedule from {a:%b} {a.day}")
            self.render_schedule()

    # ---- Day / Week: hour grid
    def render_grid(self, days):
        S = self.app.S
        self.days = days
        self.ttasks = self.tasks_between(days[0], days[-1])
        self.head = tk.Canvas(self.main, height=S(62), bg=SURF, highlightthickness=0)
        self.head.pack(fill="x")
        self.alld = tk.Canvas(self.main, height=S(26), bg=SURF, highlightthickness=0)
        self.alld.pack(fill="x")
        tk.Frame(self.main, bg=BORDER, height=1).pack(fill="x")
        self.gc = tk.Canvas(self.main, bg=SURF, highlightthickness=0, yscrollincrement=S(24))
        self.gc.pack(fill="both", expand=True)
        CanvasScroll(self.gc)
        self.gc.bind("<Configure>", lambda e: self.draw_grid())
        self.gc.bind("<Button-1>", self.grid_click)
        self.alld.bind("<Button-1>", self.allday_click)
        self._hit = False

    def col_x(self, i):
        w = max(1, self.gc.winfo_width())
        colw = (w - self.gutter) / len(self.days)
        return self.gutter + i * colw, colw

    def draw_grid(self):
        S, gc, hh = self.app.S, self.gc, self.hour_h
        now = time.time()
        today = dt.date.today()
        w = gc.winfo_width()
        n = len(self.days)
        _, colw = self.col_x(0)
        total = 24 * hh
        gc.delete("all")
        gc.configure(scrollregion=(0, 0, w, total))
        # header
        h = self.head
        h.delete("all")
        for i, d in enumerate(self.days):
            x0, _ = self.col_x(i)
            cx = x0 + colw / 2
            is_t = d == today
            h.create_text(cx, S(14), text=f"{d:%a}".upper(), fill=BLUE if is_t else SUB, font=F["tiny_b"])
            if is_t:
                h.create_image(cx, S(41), image=aa_shape(S(36), S(36), S(18), BLUE, SURF))
            tag = f"hd{i}"
            h.create_text(cx, S(41), text=str(d.day), fill="white" if is_t else TXT, font=F["h1"], tags=tag)
            h.tag_bind(tag, "<Button-1>", lambda e, d=d: (setattr(self, "view", "day"), self.vchips.paint("day"),
                                                         self.app.set_cfg("cal_view", "day"), self.goto(d)))
        z = time.strftime("%z")
        h.create_text(self.gutter - S(8), S(48), text=f"{z[:3]}:{z[3:]}" if len(z) == 5 else "",
                      fill=DIM, font=F["tiny"], anchor="e")
        # all-day row
        ad = self.alld
        ad.delete("all")
        per = {}
        for t in self.ttasks:
            if t.get("all_day"):
                per.setdefault(dt.date.fromtimestamp(t["start_ts"]), []).append(t)
        rows = max([len(v) for v in per.values()] + [1])
        ad.config(height=S(6) + rows * S(22))
        ad.create_text(self.gutter - S(8), S(14), text="anytime", fill=DIM, font=F["tiny"], anchor="e")
        for i, d in enumerate(self.days):
            x0, _ = self.col_x(i)
            for k, t in enumerate(per.get(d, [])):
                fill, fg = task_colors(t, now)
                tag = f"a{t['id']}"
                y0 = S(3) + k * S(22)
                ad.create_image(x0 + S(3), y0, anchor="nw", tags=tag,
                                image=aa_shape(colw - S(7), S(19), S(6), fill, SURF))
                fnt = F["strike"] if t["done"] else F["small_b"]
                ad.create_text(x0 + S(9), y0 + S(10), text=fit(t["title"], fnt, colw - S(16)), fill=fg, anchor="w",
                               font=fnt, tags=tag)
                ad.tag_bind(tag, "<Button-1>", lambda e, tid=t["id"]: self.open_task(tid))
        # grid lines + today tint
        for i, d in enumerate(self.days):
            x0, _ = self.col_x(i)
            if d == today:
                gc.create_rectangle(x0, 0, x0 + colw, total, fill="#1d2230", outline="")
            gc.create_line(x0, 0, x0, total, fill="#262a33")
        for hr in range(24):
            y = hr * hh
            gc.create_line(self.gutter - S(6), y, w, y, fill="#262a33")
            if hr:
                lab = dt.time(hr).strftime("%I %p").lstrip("0")
                gc.create_text(self.gutter - S(10), y, text=lab, fill=DIM, font=F["tiny"], anchor="e")
        # timed tasks (side by side when they overlap)
        for i, d in enumerate(self.days):
            x0, _ = self.col_x(i)
            d0 = date_ts(d)
            items = [t for t in self.ttasks if not t.get("all_day") and dt.date.fromtimestamp(t["start_ts"]) == d]
            items.sort(key=lambda t: (t["start_ts"], -t["end_ts"]))
            cols_end, place, cluster = [], {}, []
            groups = []
            for t in items:
                if cluster and t["start_ts"] >= max(x["end_ts"] for x in cluster):
                    groups.append(cluster)
                    cluster, cols_end = [], []
                for ci, ce in enumerate(cols_end):
                    if ce <= t["start_ts"]:
                        cols_end[ci] = t["end_ts"]
                        place[t["id"]] = ci
                        break
                else:
                    place[t["id"]] = len(cols_end)
                    cols_end.append(t["end_ts"])
                cluster.append(t)
            if cluster:
                groups.append(cluster)
            for grp in groups:
                ncol = max(place[t["id"]] for t in grp) + 1
                for t in grp:
                    top = (t["start_ts"] - d0) / 3600 * hh
                    bot = min(total, max(top + S(20), (t["end_ts"] - d0) / 3600 * hh))
                    cw = (colw - S(8)) / ncol
                    bx0 = x0 + S(3) + place[t["id"]] * cw
                    bx1 = bx0 + cw - S(2)
                    fill, fg = task_colors(t, now)
                    tag = f"t{t['id']}"
                    colbg = "#1d2230" if d == today else SURF
                    gc.create_image(bx0, top + 1, anchor="nw", tags=tag,
                                    image=aa_shape(bx1 - bx0, max(4, bot - top - 2), S(7), fill, colbg))
                    fnt = F["strike"] if t["done"] else F["small_b"]
                    tw = bx1 - bx0 - S(12)
                    when = f"{fmt_time(t['start_ts'])} \u2013 {fmt_time(t['end_ts'])}"
                    if bot - top >= S(38):
                        gc.create_text(bx0 + S(7), top + S(5), text=fit(t["title"], fnt, tw), fill=fg,
                                       anchor="nw", font=fnt, tags=tag)
                        gc.create_text(bx0 + S(7), top + S(23), anchor="nw", fill=fg, font=F["tiny"], tags=tag,
                                       text=fit(when, F["tiny"], tw))
                    else:
                        gc.create_text(bx0 + S(7), (top + bot) / 2, anchor="w", fill=fg, font=F["tiny"], tags=tag,
                                       text=fit(f"{t['title']}, {fmt_time(t['start_ts'])}", F["tiny"], tw))
                    gc.tag_bind(tag, "<Button-1>", lambda e, tid=t["id"]: self.open_task(tid))
                    gc.tag_bind(tag, "<Enter>", lambda e: gc.config(cursor="hand2"))
                    gc.tag_bind(tag, "<Leave>", lambda e: gc.config(cursor=""))
        self.draw_now()
        key = (self.view, self.days[0])
        if self._scrolled_for != key:
            self._scrolled_for = key
            hr = dt.datetime.now().hour if today in self.days else 8
            gc.yview_moveto(max(0, hr - 2) * hh / total)

    def draw_now(self):
        S, gc = self.app.S, self.gc
        try:
            gc.delete("now")
        except tk.TclError:
            return
        today = dt.date.today()
        if today in self.days:
            i = self.days.index(today)
            x0, colw = self.col_x(i)
            n = dt.datetime.now()
            y = (n.hour + n.minute / 60) * self.hour_h
            gc.create_line(x0, y, x0 + colw, y, fill="#ea4335", width=max(2, S(2)), tags="now")
            gc.create_image(x0, y, tags="now", image=aa_shape(S(12), S(12), S(6), "#ea4335", "#1d2230"))
        self._job = self.t.after(60000, self.draw_now)     # only while the calendar is open

    def open_task(self, tid):
        self._hit = True
        t = self.app.store.get_task(tid)
        if t:
            TaskDialog(self.app, task=t)

    def grid_click(self, e):
        if self._hit:
            self._hit = False
            return
        x0, colw = self.col_x(0)
        if e.x < self.gutter:
            return
        i = min(len(self.days) - 1, int((e.x - self.gutter) // colw))
        y = self.gc.canvasy(e.y)
        mins = int(y / self.hour_h * 60) // 30 * 30
        start = dt.datetime.combine(self.days[i], dt.time(0)) + dt.timedelta(minutes=min(mins, 23 * 60 + 30))
        TaskDialog(self.app, start=start)

    def allday_click(self, e):
        if self._hit:
            self._hit = False
            return
        if e.x < self.gutter:
            return
        _, colw = self.col_x(0)
        i = min(len(self.days) - 1, int((e.x - self.gutter) // colw))
        TaskDialog(self.app, self.days[i], all_day=True)

    # ---- Month
    def render_month(self):
        self.mc = tk.Canvas(self.main, bg=SURF, highlightthickness=0)
        self.mc.pack(fill="both", expand=True)
        a = self.anchor
        self.mdays = list(calendar.Calendar(0).itermonthdates(a.year, a.month))
        self.mtasks = self.tasks_between(self.mdays[0], self.mdays[-1])
        self.mc.bind("<Configure>", lambda e: self.draw_month())
        self.mc.bind("<Button-1>", self.month_click)
        self._hit = False

    def draw_month(self):
        S, c = self.app.S, self.mc
        now = time.time()
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        top = S(28)
        rows = len(self.mdays) // 7
        cw, ch = w / 7, (h - top) / rows
        self.mgeom = (top, cw, ch)
        for i, n in enumerate(("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")):
            c.create_text(i * cw + cw / 2, S(15), text=n, fill=SUB, font=F["tiny_b"])
        per = {}
        for t in self.mtasks:
            per.setdefault(dt.date.fromtimestamp(t["start_ts"]), []).append(t)
        for v in per.values():
            v.sort(key=lambda t: (0 if t.get("all_day") else 1, t["start_ts"]))
        today = dt.date.today()
        for k, d in enumerate(self.mdays):
            r_, c_ = divmod(k, 7)
            x0, y0 = c_ * cw, top + r_ * ch
            c.create_rectangle(x0, y0, x0 + cw, y0 + ch, outline="#262a33",
                               fill="#1d2230" if d == today else SURF)
            inm = d.month == self.anchor.month
            tag = f"md{k}"
            if d == today:
                c.create_image(x0 + cw / 2, y0 + S(15), tags=tag, image=aa_shape(S(26), S(26), S(13), BLUE, "#1d2230"))
            c.create_text(x0 + cw / 2, y0 + S(15), text=str(d.day) if d.day != 1 else f"{d:%b} 1",
                          fill="white" if d == today else (TXT if inm else DIM), font=F["small_b"], tags=tag)
            c.tag_bind(tag, "<Button-1>", lambda e, d=d: self.open_day(d))
            lst = per.get(d, [])
            nfit = max(0, int((ch - S(32)) // S(19)))
            show = lst if len(lst) <= nfit else lst[:max(0, nfit - 1)]
            for j, t in enumerate(show):
                yy = y0 + S(30) + j * S(19)
                fill, fg = task_colors(t, now)
                ttag = f"m{t['id']}"
                cellbg = "#1d2230" if d == today else SURF
                if t.get("all_day"):
                    c.create_image(x0 + S(4), yy, anchor="nw", tags=ttag,
                                   image=aa_shape(cw - S(8), S(17), S(5), fill, cellbg))
                    fnt = F["strike"] if t["done"] else F["tiny_b"]
                    c.create_text(x0 + S(9), yy + S(9), text=fit(t["title"], fnt, cw - S(16)), anchor="w",
                                  fill=fg, tags=ttag, font=fnt)
                else:
                    c.create_image(x0 + S(7), yy + S(5), anchor="nw", tags=ttag,
                                   image=aa_shape(S(8), S(8), S(4), fill, cellbg))
                    tm = dt.datetime.fromtimestamp(t["start_ts"]).strftime("%I:%M%p").lstrip("0").lower()
                    fnt = F["strike"] if t["done"] else F["tiny"]
                    c.create_text(x0 + S(19), yy + S(9), text=fit(f"{tm} {t['title']}", fnt, cw - S(24)),
                                  anchor="w", tags=ttag, fill=TXT if inm else DIM, font=fnt)
                c.tag_bind(ttag, "<Button-1>", lambda e, tid=t["id"]: self.open_task(tid))
            if len(show) < len(lst):
                mtag = f"more{k}"
                c.create_text(x0 + S(9), y0 + S(30) + len(show) * S(19) + S(8), anchor="w", fill=SUB,
                              text=f"+{len(lst) - len(show)} more", font=F["tiny_b"], tags=mtag)
                c.tag_bind(mtag, "<Button-1>", lambda e, d=d: self.open_day(d))

    def open_day(self, d):
        self._hit = True
        self.view = "day"
        self.vchips.paint("day")
        self.app.set_cfg("cal_view", "day")
        self.goto(d)

    def month_click(self, e):
        if self._hit:
            self._hit = False
            return
        top, cw, ch = self.mgeom
        if e.y < top:
            return
        k = int((e.y - top) // ch) * 7 + int(e.x // cw)
        if 0 <= k < len(self.mdays):
            TaskDialog(self.app, self.mdays[k])

    # ---- Schedule (agenda list)
    def render_schedule(self):
        S, app = self.app.S, self.app
        sa = ScrollArea(self.main, SURF, step=S(24))
        sa.pack(fill="both", expand=True, padx=S(8), pady=S(8))
        a = self.anchor
        tasks = self.tasks_between(a, a + dt.timedelta(days=60))
        if not tasks:
            tk.Label(sa.inner, text="Nothing scheduled in the next 60 days.", font=F["body"], fg=DIM,
                     bg=SURF).pack(anchor="w", padx=S(12), pady=S(12))
        now = time.time()
        last = None
        for t in tasks:
            d = dt.date.fromtimestamp(t["start_ts"])
            if d != last:
                last = d
                hd = tk.Frame(sa.inner, bg=SURF)
                hd.pack(fill="x", padx=S(6), pady=(S(12), S(2)))
                isd = d == dt.date.today()
                tk.Label(hd, text=str(d.day), font=F["h1"], fg="white" if isd else TXT,
                         bg=BLUE if isd else SURF, padx=S(8)).pack(side="left")
                tk.Label(hd, text=f"{d:%b, %a}".upper(), font=F["tiny_b"], fg=BLUE if isd else SUB,
                         bg=SURF).pack(side="left", padx=S(8))
            app.task_row(sa.inner, t, now, bg=SURF2, on_bg=SURF)


def S_(app, v):
    return app.S(v)


# ----------------------------------------------------------------------------
# Websites: domain -> subdomain -> page, built from browser sessions
# ----------------------------------------------------------------------------
def web_sessions(app, d0, d1=None):
    """Browser sessions for day(s) [d0..d1] (ISO strings), each with 'dom', 'host', 'page', 'secs'."""
    d1 = d1 or d0
    out = app.store.sessions_days(d0, d1, sorted(BROWSER_NAMES))
    cur = app.tracker.cur
    today = dt.date.today().isoformat()
    if cur and cur[0] in BROWSER_NAMES and d0 <= today <= d1:
        out.append({"app": cur[0], "site": cur[1], "title": cur[2], "start_ts": cur[3], "end_ts": cur[4],
                    "url": None, "live": True})
    for x in out:
        page = page_title(x["title"]) or x["site"] or "Untitled"
        url = x.get("url") or app.urlbook.lookup(page, x["app"])
        dom, host = url_parts(url) if url else (None, None)
        if not dom:                                     # address unknown: group by the site name
            dom = host = x["site"] or "Unknown"
            if dom == "New tab":
                dom, host = "Browser pages", "New tab"
        x["dom"], x["host"], x["page"], x["url"] = dom, host, page, url
        x["secs"] = max(0.0, x["end_ts"] - x["start_ts"])
    return out


def web_tree(sess):
    tree = {}
    for x in sess:
        d = tree.setdefault(x["dom"], {"secs": 0.0, "hosts": {}})
        d["secs"] += x["secs"]
        h = d["hosts"].setdefault(x["host"], {"secs": 0.0, "pages": {}})
        h["secs"] += x["secs"]
        h["pages"][x["page"]] = h["pages"].get(x["page"], 0.0) + x["secs"]
    return sorted(tree.items(), key=lambda kv: -kv[1]["secs"])


def split_by_hour(intervals):
    """[(start, end)] -> 24 values of seconds per local hour (for the day of each interval)."""
    out = [0.0] * 24
    for s0, e0 in intervals:
        t = s0
        while t < e0:
            d = dt.datetime.fromtimestamp(t)
            nxt = (d.replace(minute=0, second=0, microsecond=0) + dt.timedelta(hours=1)).timestamp()
            seg = min(e0, nxt) - t
            out[d.hour] += seg
            t += seg if seg > 0 else 1
    return out


# ---- small charts (drawn once, plain canvas)
def chart_hours(parent, app, hours, color, bg):
    S = app.S
    w, h = S(430), S(84)
    c = tk.Canvas(parent, width=w, height=h, bg=bg, highlightthickness=0)
    mx = max(max(hours), 300)
    base = h - S(16)
    bw = w / 24
    cur = dt.datetime.now().hour
    peak = max(range(24), key=lambda i: hours[i]) if max(hours) > 0 else None
    for i, v in enumerate(hours):
        bh = v / mx * (base - S(12))
        x0 = i * bw + 1
        c.create_rectangle(x0, base - max(bh, 1.5 if v else 0), x0 + bw - 2, base,
                           fill=color if i == peak else "#3a4352", outline="")
        if i == peak and v >= 60:
            c.create_text(x0 + bw / 2, base - bh - S(7), text=fmt_dur(v), fill=SUB, font=F["tiny"])
    c.create_line(0, base, w, base, fill=SURF2)
    for i, lab in ((0, "12a"), (3, "3a"), (6, "6a"), (9, "9a"), (12, "12p"), (15, "3p"), (18, "6p"), (21, "9p")):
        c.create_text(i * bw + 1, h - S(6), text=lab, fill=DIM, font=F["tiny"], anchor="w")
    c.create_line(cur * bw + bw / 2, base + 2, cur * bw + bw / 2, base + S(5), fill=BLUE, width=2)
    return c


def chart_timeline(parent, app, runs, sess, color, bg, day):
    """One strip for the day: faint = window open, bright = actively used."""
    S = app.S
    w, h = S(430), S(58)
    c = tk.Canvas(parent, width=w, height=h, bg=bg, highlightthickness=0)
    a = date_ts(dt.date.fromisoformat(day))
    pts = [r["open_ts"] for r in runs] + [x["start_ts"] for x in sess]
    ends = [(r["close_ts"] or time.time()) for r in runs] + [x["end_ts"] for x in sess]
    if not pts:
        c.create_text(w / 2, h / 2, text="No activity", fill=DIM, font=F["small"])
        return c
    lo = max(a, math.floor((min(pts) - a) / 3600) * 3600 + a)
    hi = min(a + 86400, math.ceil((max(ends) - a) / 3600) * 3600 + a)
    if hi - lo < 3600:
        hi = lo + 3600
    sx = lambda t: (max(lo, min(hi, t)) - lo) / (hi - lo) * w
    y0, y1 = S(6), S(30)
    c.create_rectangle(0, y0, w, y1, fill=SURF2, outline="")
    for r in runs:
        c.create_rectangle(sx(r["open_ts"]), y0, sx(r["close_ts"] or time.time()), y1, fill="#33405a", outline="")
    for x in sess:
        x0, x1 = sx(x["start_ts"]), sx(x["end_ts"])
        c.create_rectangle(x0, y0 + S(4), max(x0 + 2, x1), y1 - S(4), fill=color, outline="")
    hours = int((hi - lo) // 3600)
    stepH = 1 if hours <= 6 else (2 if hours <= 12 else 3)
    for k in range(0, hours + 1, stepH):
        t = lo + k * 3600
        x = sx(t)
        c.create_line(x, y1, x, y1 + S(4), fill=DIM)
        lab = dt.datetime.fromtimestamp(t).strftime("%I%p").lstrip("0").lower()
        anc = "w" if x < S(16) else ("e" if x > w - S(16) else "center")
        c.create_text(x, y1 + S(13), text=lab, fill=DIM, font=F["tiny"], anchor=anc)
    if lo <= time.time() <= hi:
        x = sx(time.time())
        c.create_line(x, y0 - S(3), x, y1 + S(3), fill="#ea4335", width=2)
    return c


def chart_week(parent, app, days, vals, color, bg):
    S = app.S
    w, h = S(430), S(88)
    c = tk.Canvas(parent, width=w, height=h, bg=bg, highlightthickness=0)
    mx = max(max(vals), 600)
    slot = w / len(days)
    top, bh_max = S(14), S(52)
    for i, (d, v) in enumerate(zip(days, vals)):
        x0, x1 = i * slot + slot * 0.22, i * slot + slot * 0.78
        bh = v / mx * bh_max
        last = i == len(days) - 1
        c.create_rectangle(x0, top + bh_max - max(bh, 1.5 if v else 0), x1, top + bh_max,
                           fill=color if last else "#3a4352", outline="")
        if v >= 60:
            c.create_text((x0 + x1) / 2, top + bh_max - bh - S(7), text=fmt_dur(v), fill=SUB, font=F["tiny"])
        c.create_text((x0 + x1) / 2, top + bh_max + S(12), text=f"{d:%a}"[:2], fill=TXT if last else DIM,
                      font=F["tiny_b"] if last else F["tiny"])
    return c


# ----------------------------------------------------------------------------
# App / website detail window: opened & closed times, every usage session
# ----------------------------------------------------------------------------
class DetailWin:
    """kind: 'app' (e.g. Chrome), 'domain' (google.com), 'host' (calendar.google.com), 'site' (old name based)."""
    KIND_LABEL = {"app": "app", "domain": "website", "host": "website", "site": "website"}

    def __init__(self, app, kind, name, day):
        self.app, self.kind, self.name = app, kind, name
        self.day = dt.date.fromisoformat(day)
        self.show_all = set()
        S = app.S
        t = self.t = Dialog(app.root)
        t.title(f"Task Master \u00b7 {name}")
        t.configure(bg=BG)
        dark_titlebar(t)
        sh = t.winfo_screenheight()
        t.geometry(f"{S(500)}x{min(S(720), sh - S(100))}")
        t.minsize(S(460), S(400))
        hd = tk.Frame(t, bg=BG)
        hd.pack(fill="x", padx=S(18), pady=(S(16), S(6)))
        tk.Label(hd, text=name if len(name) <= 38 else name[:37] + "\u2026", font=F["h1"], fg=TXT,
                 bg=BG).pack(anchor="w")
        nav = tk.Frame(hd, bg=BG)
        nav.pack(fill="x", pady=(S(4), 0))
        for txt, d in ((G("left"), -1), (G("right"), 1)):
            b = tk.Label(nav, text=txt, font=F["icon_s"], fg=SUB, bg=SURF2, padx=S(8), pady=S(3), cursor="hand2")
            b.pack(side="left", padx=(0, S(4)))
            b.bind("<Button-1>", lambda e, d=d: self.shift(d))
            pillify(b, SURF2, HOVER, radius=S(6))
        self.day_lbl = tk.Label(nav, text="", font=F["small_b"], fg=TXT, bg=BG)
        self.day_lbl.pack(side="left", padx=S(8))
        tk.Label(nav, text=self.KIND_LABEL.get(kind, ""), font=F["tiny"], fg=DIM, bg=BG).pack(side="right")
        self.scroll = ScrollArea(t, BG, step=S(24))
        self.scroll.pack(fill="both", expand=True, padx=S(8), pady=(0, S(10)))
        self._job = None
        t.protocol("WM_DELETE_WINDOW", self.close)
        self.render()
        t.lift()
        t.focus_force()

    def close(self):
        if self._job:
            try:
                self.t.after_cancel(self._job)
            except tk.TclError:
                pass
        self.t.destroy()

    def shift(self, d):
        nd = self.day + dt.timedelta(days=d)
        if nd <= dt.date.today():
            self.day = nd
            self.render()

    # data for this app / website on one day
    def collect(self, day):
        st, app = self.app.store, self.app
        if self.kind == "app":
            sess = st.sessions(day, app=self.name)
            cur = app.tracker.cur
            if cur and cur[0] == self.name and day == dt.date.today().isoformat():
                sess = sess + [{"app": cur[0], "site": cur[1], "title": cur[2], "start_ts": cur[3],
                                "end_ts": cur[4], "live": True}]
            return sess, st.runs(day, self.name), st.app_secs(day, app=self.name)
        if self.kind == "site":
            sess = st.sessions(day, site=self.name)
            return sess, [], st.app_secs(day, site=self.name)
        key = "dom" if self.kind == "domain" else "host"
        sess = [x for x in web_sessions(app, day) if x[key] == self.name]
        return sess, [], sum(x["secs"] for x in sess)

    def render(self):
        S, app = self.app.S, self.app
        app.tracker.flush()
        day = self.day.isoformat()
        d = self.day
        self.day_lbl.config(text="Today" if d == dt.date.today() else f"{d:%a}, {d:%b} {d.day}")
        self.scroll.clear()
        inner = self.scroll.inner
        st = app.store
        sess, runs, total = self.collect(day)
        color = BLUE if self.kind == "app" else "#14b8a6"

        # ---- summary cards
        cards = tk.Frame(inner, bg=BG)
        cards.pack(fill="x", padx=S(6), pady=(S(4), S(6)))
        first = min([r["open_ts"] for r in runs] + [x["start_ts"] for x in sess], default=None)
        last_close = max([r["close_ts"] for r in runs if r["close_ts"]] + [x["end_ts"] for x in sess
                         if not x.get("live")], default=None)
        still_open = any(r["close_ts"] is None for r in runs) or any(x.get("live") for x in sess)
        stats = [("Used", fmt_dur_s(total) if total < 3600 else fmt_dur(total)), ("Sessions", str(len(sess)))]
        if self.kind == "app":
            stats.append(("Opened", f"{len(runs)}\u00d7"))
        stats += [("First", fmt_time(first) if first else "\u2013"),
                  ("Last", "Open now" if still_open else (fmt_time(last_close) if last_close else "\u2013"))]
        for label, val in stats:
            fr = tk.Frame(cards, bg=SURF)
            fr.pack(side="left", fill="x", expand=True, padx=S(2))
            tk.Label(fr, text=val, font=F["semi"], fg=GREEN if val == "Open now" else TXT, bg=SURF).pack(
                anchor="w", padx=S(8), pady=(S(7), 0))
            tk.Label(fr, text=label, font=F["tiny"], fg=SUB, bg=SURF).pack(anchor="w", padx=S(8), pady=(0, S(7)))

        def card(title):
            app.section(inner, title)
            fr = tk.Frame(inner, bg=SURF)
            fr.pack(fill="x", padx=S(8), pady=(0, S(2)))
            return fr

        # ---- charts
        if self.kind == "app":
            hours = st.app_hourly(day, self.name)
        else:
            hours = split_by_hour([(x["start_ts"], x["end_ts"]) for x in sess])
        fr = card("When during the day  (minutes per hour)")
        chart_hours(fr, app, hours, color, SURF).pack(padx=S(10), pady=S(8))

        fr = card("Timeline" + ("  \u00b7  light = window open, bright = you using it" if self.kind == "app"
                                else "  \u00b7  when you were on it"))
        chart_timeline(fr, app, runs, sess, color, SURF, day).pack(padx=S(10), pady=S(8))

        days = [d - dt.timedelta(days=6 - i) for i in range(7)]
        if self.kind == "app":
            vals = st.app_week([x.isoformat() for x in days], self.name)
        elif self.kind == "site":
            vals = [st.app_secs(x.isoformat(), site=self.name) for x in days]
        else:
            key = "dom" if self.kind == "domain" else "host"
            ws = web_sessions(app, days[0].isoformat(), days[-1].isoformat())
            vals = [sum(x["secs"] for x in ws if x[key] == self.name and
                        dt.date.fromtimestamp(x["start_ts"]) == dd) for dd in days]
        fr = card("Last 7 days")
        chart_week(fr, app, days, vals, color, SURF).pack(padx=S(10), pady=S(8))

        def row(left, right, sub=None, color=TXT, cmd=None):
            fr = tk.Frame(inner, bg=SURF, cursor="hand2" if cmd else "")
            fr.pack(fill="x", padx=S(8), pady=S(2))
            top = tk.Frame(fr, bg=SURF)
            top.pack(fill="x", padx=S(10), pady=(S(6), S(6) if not sub else 0))
            l1 = tk.Label(top, text=left, font=F["body"], fg=color, bg=SURF)
            l1.pack(side="left")
            l2 = tk.Label(top, text=right, font=F["small_b"], fg=SUB, bg=SURF)
            l2.pack(side="right")
            ws = [fr, top, l1, l2]
            if sub:
                l3 = tk.Label(fr, text=sub, font=F["tiny"], fg=DIM, bg=SURF, anchor="w", justify="left",
                              wraplength=S(420))
                l3.pack(fill="x", padx=S(10), pady=(S(1), S(6)))
                ws.append(l3)
            if cmd:
                for w in ws:
                    w.bind("<Button-1>", lambda e: cmd())

        def more(key, n, limit):
            if n > limit and key not in self.show_all:
                b = tk.Label(inner, text=f"Show all {n}  \u25be", font=F["small_b"], fg=BLUE, bg=BG, cursor="hand2")
                b.pack(anchor="w", padx=S(12), pady=(S(2), S(4)))
                b.bind("<Button-1>", lambda e: (self.show_all.add(key), self.render()))

        # ---- breakdowns
        if self.kind == "app" and self.name in BROWSER_NAMES:
            tree = web_tree([x for x in web_sessions(app, day) if x["app"] == self.name])
            if tree:
                app.section(inner, f"Websites in {self.name}")
                for dom, info in tree[:30]:
                    row(dom, fmt_dur_s(info["secs"]), sub=f"{len(info['hosts'])} part(s) \u00b7 "
                        + ", ".join(list(info["hosts"])[:3]),
                        cmd=lambda dom=dom: DetailWin(self.app, "domain", dom, day))
        if self.kind == "domain":
            tree = web_tree(sess)
            hosts = tree[0][1]["hosts"] if tree else {}
            if hosts:
                app.section(inner, "Parts of this site (subdomains)")
                for host, info in sorted(hosts.items(), key=lambda kv: -kv[1]["secs"]):
                    row(host, fmt_dur_s(info["secs"]), sub=f"{len(info['pages'])} page(s)",
                        cmd=lambda host=host: DetailWin(self.app, "host", host, day))
        if self.kind in ("domain", "host"):
            pages = {}
            for x in sess:
                pages[x["page"]] = pages.get(x["page"], 0.0) + x["secs"]
            if pages:
                app.section(inner, "Pages you looked at")
                items = sorted(pages.items(), key=lambda kv: -kv[1])
                lim = 15 if "pages" not in self.show_all else len(items)
                for pg, secs in items[:lim]:
                    row(pg if len(pg) <= 52 else pg[:51] + "\u2026", fmt_dur_s(secs))
                more("pages", len(items), 15)

        if self.kind == "app":
            app.section(inner, "Opened  \u2192  closed  (window open on screen)")
            if not runs:
                tk.Label(inner, text="No open/close record for this day.", font=F["small"], fg=DIM,
                         bg=BG).pack(anchor="w", padx=S(10))
            rr = list(reversed(runs))
            lim = 8 if "runs" not in self.show_all else len(rr)
            for r in rr[:lim]:
                end = r["close_ts"]
                if end is None:
                    row(f"{fmt_time_s(r['open_ts'])}  \u2192  still open",
                        fmt_dur_s(time.time() - r["open_ts"]), color=GREEN)
                else:
                    row(f"{fmt_time_s(r['open_ts'])}  \u2192  {fmt_time_s(end)}", fmt_dur_s(end - r["open_ts"]))
            more("runs", len(rr), 8)

        app.section(inner, "Usage sessions  (you were actively using it)")
        if not sess:
            tk.Label(inner, text="No usage recorded for this day.", font=F["small"], fg=DIM, bg=BG).pack(
                anchor="w", padx=S(10))
        ss = list(reversed(sess))
        lim = 10 if "sess" not in self.show_all else len(ss)
        for x in ss[:lim]:
            span = f"{fmt_time_s(x['start_ts'])}  \u2013  {'now' if x.get('live') else fmt_time_s(x['end_ts'])}"
            info = x.get("page") or page_title(x["title"] or "") or ""
            if self.kind == "app" and x.get("site"):
                info = f"{x['site']}  \u00b7  {info}" if info and info != x["site"] else x["site"]
            row(span, fmt_dur_s(x["end_ts"] - x["start_ts"]), sub=info[:140] or None,
                color=GREEN if x.get("live") else TXT)
        more("sess", len(ss), 10)
        tk.Frame(inner, bg=BG, height=S(10)).pack()
        self.scroll.commit()
        if self._job:
            self.t.after_cancel(self._job)
        self._job = self.t.after(60000, self.render) if d == dt.date.today() else None


# ----------------------------------------------------------------------------
# JSON export: one readable file per day in the  data\  folder
# ----------------------------------------------------------------------------
def export_day_json(app, day):
    st = app.store
    row = st.day_row(day)
    active = max(0, row["active_secs"])
    on = max(0, row["on_secs"])
    sess = st.sessions(day)
    runs = st.runs(day)
    apps = []
    for name, secs in st.top_apps(day):
        a_sess = [x for x in sess if x["app"] == name]
        a_runs = [r for r in runs if r["app"] == name]
        apps.append({
            "app": name, "seconds": round(secs), "time": fmt_dur(secs),
            "sessions_count": len(a_sess), "opened_count": len(a_runs),
            "opened_closed": [{"opened": iso(r["open_ts"]), "closed": iso(r["close_ts"]),
                               "seconds": round((r["close_ts"] or time.time()) - r["open_ts"])} for r in a_runs],
        })
    sites = [{"site": n, "seconds": round(v), "time": fmt_dur(v),
              "browsers": {b: round(x) for b, x in st.site_browsers(day, n)}} for n, v in st.top_sites(day)]
    wsess = web_sessions(app, day)
    web = [{"domain": dom, "seconds": round(info["secs"]), "time": fmt_dur(info["secs"]),
            "subdomains": [{"host": h, "seconds": round(hi["secs"]),
                            "pages": [{"title": pg, "seconds": round(sc)} for pg, sc in
                                      sorted(hi["pages"].items(), key=lambda kv: -kv[1])]}
                           for h, hi in sorted(info["hosts"].items(), key=lambda kv: -kv[1]["secs"])]}
           for dom, info in web_tree(wsess)]
    a = date_ts(dt.date.fromisoformat(day))
    tasks = []
    for t in st.tasks_range(a, a + 86400):
        r = app.rules.get(t.get("rec_id")) if t.get("rec_id") else None
        tasks.append({"title": t["title"], "anytime_that_day": bool(t.get("all_day")),
                      "start": None if t.get("all_day") else iso(t["start_ts"]),
                      "end": None if t.get("all_day") else iso(t["end_ts"]),
                      "done": bool(t["done"]), "done_at": iso(t["done_ts"]),
                      "on_time": bool(t["done"] and t["done_ts"] and t["done_ts"] <= t["end_ts"]),
                      "repeat": describe_rule(r["kind"], r["mask"], r["mday"]) if r else None})
    data = {
        "date": day, "saved_at": iso(time.time()),
        "pc_on_seconds": round(on), "active_seconds": round(active),
        "idle_seconds": round(max(0, on - active - row["busy_secs"])),
        "pc_on": fmt_dur(on), "active": fmt_dur(active), "idle": fmt_dur(max(0, on - active - row["busy_secs"])),
        # active = using (keyboard / mouse) + watching (video, call or game with no keyboard / mouse)
        "using_seconds": round(max(0, active - row["media_secs"])), "watching_seconds": round(row["media_secs"]),
        # the PC working by itself while you were away (downloads, rendering) - not screen time
        "pc_busy_alone_seconds": round(row["busy_secs"]),
        "first_use": iso(row["first_ts"]), "last_use": iso(row["last_ts"]),
        "hourly_active_seconds": [round(v) for v in st.hourly(day)],
        "apps": apps,
        "websites": web,
        "websites_by_tab_name": sites,
        "usage_sessions": [{"app": x["app"], "site": x["site"] or None, "window_title": x["title"],
                            "url": x.get("url"),
                            "start": iso(x["start_ts"]), "end": iso(x["end_ts"]),
                            "seconds": round(x["end_ts"] - x["start_ts"])} for x in sess],
        "tasks": tasks,
    }
    folder = os.path.join(BASE, "data")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"{day}.json")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


# ----------------------------------------------------------------------------
# Smooth slider (replaces tk.Scale)
# ----------------------------------------------------------------------------
class Slider(tk.Canvas):
    def __init__(self, parent, app, lo, hi, val, command, res=1, width=None, bg=SURF):
        S = app.S
        self.app, self.lo, self.hi, self.res, self.cmd = app, lo, hi, res, command
        self.w = width or S(240)
        self.h = S(22)
        super().__init__(parent, width=self.w, height=self.h, bg=bg, highlightthickness=0, cursor="hand2")
        self.bgc = bg
        self.val = val
        self.knob = S(16)
        self.draw()
        self.bind("<Button-1>", self._drag)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", lambda e: self.cmd(self.val))
        for k, d in (("<Left>", -1), ("<Right>", 1)):
            self.bind(k, lambda e, d=d: self._step(d))

    def _x(self, v):
        r = self.knob / 2
        return r + (v - self.lo) / (self.hi - self.lo) * (self.w - 2 * r)

    def draw(self):
        S = self.app.S
        self.delete("all")
        th = S(6)
        y0 = (self.h - th) // 2
        self.create_image(0, y0, anchor="nw", image=aa_shape(self.w, th, th / 2, SURF2, self.bgc))
        x = self._x(self.val)
        if x > th:
            self.create_image(0, y0, anchor="nw", image=aa_shape(int(x), th, th / 2, BLUE, self.bgc))
        k = self.knob
        self.create_image(x, self.h / 2, image=aa_shape(k, k, k / 2, "#ffffff", self.bgc))

    def _drag(self, e):
        r = self.knob / 2
        f = min(1.0, max(0.0, (e.x - r) / max(1, self.w - 2 * r)))
        v = self.lo + f * (self.hi - self.lo)
        v = int(round(v / self.res) * self.res)
        if v != self.val:
            self.val = v
            self.draw()
            if hasattr(self, "on_change"):
                self.on_change(v)

    def _step(self, d):
        self.val = min(self.hi, max(self.lo, self.val + d * self.res))
        self.draw()
        self.cmd(self.val)


# ----------------------------------------------------------------------------
# Dark rounded drop-down menu (replaces the plain Windows menu)
# ----------------------------------------------------------------------------
class PopupMenu:
    """items: (icon, label, command[, colour]) or None for a separator."""
    current = None

    def __init__(self, app, items, x, y):
        if PopupMenu.current:
            PopupMenu.current.close()
        PopupMenu.current = self
        self.app = app
        S = app.S
        t = self.t = tk.Toplevel(app.root)
        t.overrideredirect(True)
        t.attributes("-topmost", True)
        try:
            t.attributes("-alpha", 1.0)              # never inherit any see-through look
        except tk.TclError:
            pass
        t._glass = True                              # keep the glassifier from touching the menu
        bgc = "#20242d" if GRAPHICS else "#1c1f26"
        t.configure(bg=bgc)
        W = S(224)
        rh = S(34)
        fr = tk.Frame(t, bg=bgc)
        fr.pack(fill="both", expand=True, padx=S(6), pady=S(6))
        for it in items:
            if it is None:
                tk.Frame(fr, bg=BORDER, height=1).pack(fill="x", padx=S(10), pady=S(4))
                continue
            icon, label, cmd = it[:3]
            col = it[3] if len(it) > 3 else TXT
            c = tk.Canvas(fr, width=W - S(12), height=rh, bg=bgc, highlightthickness=0, cursor="hand2")
            c.pack()
            bgid = c.create_image(0, 0, anchor="nw", image=aa_shape(W - S(12), rh, S(8), bgc, bgc))
            c.create_text(S(18), rh / 2, text=G(icon) if icon else "", font=F["icon_s"], fill=SUB if col == TXT else col)
            c.create_text(S(42), rh / 2, text=label, anchor="w", font=F["body"], fill=col)
            c.bind("<Enter>", lambda e, c=c, i=bgid: c.itemconfig(i, image=aa_shape(W - S(12), rh, S(8), HOVER, bgc)))
            c.bind("<Leave>", lambda e, c=c, i=bgid: c.itemconfig(i, image=aa_shape(W - S(12), rh, S(8), bgc, bgc)))
            c.bind("<ButtonRelease-1>", lambda e, cmd=cmd: self.run(cmd))
        t.update_idletasks()
        H = t.winfo_reqheight()
        l, tp, r, b = work_area(app.root)
        x = min(max(l + S(4), x), r - W - S(4))
        y = y if y + H < b else y - H
        t.geometry(f"{W}x{H}+{x}+{max(tp, y)}")
        round_corners(t)
        set_capture_hidden(t, app.cfg.get("hide_capture"))
        t.bind("<FocusOut>", lambda e: t.after(120, self._maybe_close))
        t.bind("<Escape>", lambda e: self.close())
        t.focus_force()
        t.after(80, lambda: app.root.bind_all("<Button-1>", self._outside, add="+"))

    def _outside(self, e):
        try:
            if e.widget.winfo_toplevel() is not self.t:
                self.close()
        except Exception:
            self.close()

    def _maybe_close(self):
        try:
            if self.t.focus_get() is None:
                self.close()
        except Exception:
            self.close()

    def run(self, cmd):
        self.close()
        self.app.root.after(10, cmd)

    def close(self):
        if PopupMenu.current is self:
            PopupMenu.current = None
        try:
            self.app.root.unbind_all("<Button-1>")
            self.t.destroy()
        except tk.TclError:
            pass


# ----------------------------------------------------------------------------
# Settings window: a sidebar with pages, one topic at a time
# ----------------------------------------------------------------------------
class SettingsWin:
    PAGES = [("account", "cal", "Google Calendar"), ("look", "edit", "Appearance"),
             ("remind", "ring", "Reminders"), ("screen", "clock", "Screen time"),
             ("privacy", "settings", "Privacy"), ("about", "check", "Updates & system")]

    def __init__(self, app, page="account"):
        self.app = app
        S = app.S
        top = self.t = Dialog(app.root)
        top.title("Task Master \u00b7 Settings")
        top.configure(bg=BG)
        dark_titlebar(top)
        W, H = min(S(900), top.winfo_screenwidth() - S(40)), min(S(600), top.winfo_screenheight() - S(100))
        top.geometry(f"{W}x{H}+{(top.winfo_screenwidth() - W) // 2}+{max(10, (top.winfo_screenheight() - H) // 2 - S(30))}")
        top.minsize(S(820), S(440))
        app.settings_win = self
        top.protocol("WM_DELETE_WINDOW", self.close)

        side = tk.Frame(top, bg=SIDE, width=S(200))
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        hd = tk.Frame(side, bg=SIDE)
        hd.pack(fill="x", padx=S(16), pady=(S(18), S(16)))
        self.logo = app.logo_img(28)
        if self.logo:
            tk.Label(hd, image=self.logo, bg=SIDE).pack(side="left", padx=(0, S(8)))
        tk.Label(hd, text="Settings", font=F["h1"], fg=TXT, bg=SIDE).pack(side="left")
        self.navs = {}
        for key, icon, label in self.PAGES:
            c = tk.Canvas(side, width=S(176), height=S(38), bg=SIDE, highlightthickness=0, cursor="hand2")
            c.pack(padx=S(12), pady=S(1))
            c._bg = c.create_image(0, 0, anchor="nw", image=aa_shape(S(176), S(38), S(9), SIDE, SIDE))
            c._ic = c.create_text(S(18), S(19), text=G(icon), font=F["icon_s"], fill=SUB)
            c._tx = c.create_text(S(40), S(19), text=label, anchor="w", font=F["body"], fill=SUB)
            c.bind("<Button-1>", lambda e, k=key: self.show(k))
            c.bind("<Enter>", lambda e, k=key: self._hover(k, True))
            c.bind("<Leave>", lambda e, k=key: self._hover(k, False))
            self.navs[key] = c
        tk.Label(side, text=f"{APP_NAME} {APP_VERSION}", font=F["tiny"], fg=DIM, bg=SIDE).pack(
            side="bottom", anchor="w", padx=S(18), pady=S(14))

        self.body = ScrollArea(top, BG, step=S(24))
        self.body.pack(side="left", fill="both", expand=True)
        self.page = None
        self.show(page)
        top.lift()
        top.focus_force()

    # ---- navigation
    def _paint_nav(self, key, state):
        S = self.app.S
        c = self.navs[key]
        fill = {"on": SURF2, "hot": "#171a20", "off": SIDE}[state]
        c.itemconfig(c._bg, image=aa_shape(S(176), S(38), S(9), fill, SIDE))
        c.itemconfig(c._tx, fill=TXT if state == "on" else SUB)
        c.itemconfig(c._ic, fill=BLUE if state == "on" else SUB)

    def _hover(self, key, on):
        if key != self.page:
            self._paint_nav(key, "hot" if on else "off")

    def show(self, key):
        self.page = key
        for k in self.navs:
            self._paint_nav(k, "on" if k == key else "off")
        sa = self.body
        sa.clear()
        self.inner = sa.inner
        getattr(self, "page_" + key)()
        tk.Frame(self.inner, bg=BG, height=self.app.S(16)).pack()
        sa.commit()
        sa.c.yview_moveto(0)

    def close(self):
        if self.app.settings_win is self:
            self.app.settings_win = None
        self.t.destroy()

    # ---- building blocks
    def title(self, text, sub=None):
        S = self.app.S
        tk.Label(self.inner, text=text, font=F["h1"], fg=TXT, bg=BG).pack(anchor="w", padx=S(24), pady=(S(20), 0))
        if sub:
            tk.Label(self.inner, text=sub, font=F["small"], fg=SUB, bg=BG, wraplength=S(480), justify="left").pack(
                anchor="w", padx=S(24), pady=(S(2), S(6)))

    def card(self):
        S = self.app.S
        f = tk.Frame(self.inner, bg=SURF)
        if GLASS_EDGE:
            f.config(highlightthickness=1, highlightbackground=GLASS_EDGE, highlightcolor=GLASS_EDGE)
        f.pack(fill="x", padx=S(24), pady=(S(10), 0))
        return f

    def row(self, card, label, desc=None, first=False, badge=None):
        """A line inside a card: text on the left, returns the frame for the control on the right."""
        S = self.app.S
        if not first:
            tk.Frame(card, bg=BORDER, height=1).pack(fill="x", padx=S(14))
        r = tk.Frame(card, bg=SURF)
        r.pack(fill="x", padx=S(16), pady=S(11))
        left = tk.Frame(r, bg=SURF)
        left.pack(side="left", fill="x", expand=True)
        if badge:
            lh = tk.Frame(left, bg=SURF)
            lh.pack(fill="x")
            tk.Label(lh, text=label, font=F["body"], fg=TXT, bg=SURF, anchor="w").pack(side="left")
            bd = tk.Label(lh, text=badge, font=F["tiny_b"], fg="#2a1a00", bg=AMBER, padx=S(6), pady=S(1))
            bd.pack(side="left", padx=(S(8), 0))
            pillify(bd, AMBER, AMBER, radius=S(6))
        else:
            tk.Label(left, text=label, font=F["body"], fg=TXT, bg=SURF, anchor="w").pack(fill="x")
        if desc:
            tk.Label(left, text=desc, font=F["tiny"], fg=SUB, bg=SURF, anchor="w", justify="left",
                     wraplength=S(300)).pack(fill="x", pady=(S(1), 0))
        right = tk.Frame(r, bg=SURF)
        right.pack(side="right", padx=(S(12), 0))
        return right

    def toggle(self, card, label, key, desc=None, cmd=None, first=False):
        right = self.row(card, label, desc, first)

        def on(v):
            self.app.set_cfg(key, v)
            if cmd:
                return cmd(v)
        Toggle(right, self.app, self.app.cfg.get(key), on, SURF).pack()

    def slider(self, card, label, lo, hi, val, cmd, res=1, fmt=str, desc=None, first=False):
        right = self.row(card, label, desc, first)
        vl = tk.Label(right, text=fmt(val), font=F["small_b"], fg=SUB, bg=SURF, width=7, anchor="e")
        sl = Slider(right, self.app, lo, hi, val, cmd, res=res, width=self.app.S(200), bg=SURF)
        sl.on_change = lambda v: (vl.config(text=fmt(v)), cmd(v) if label == "Transparency" else None)
        sl.pack(side="left")
        vl.pack(side="left", padx=(self.app.S(8), 0))

    def button(self, parent, text, cmd, fill=SURF2, hover=HOVER, fg=TXT, side="left"):
        S = self.app.S
        b = tk.Label(parent, text=text, font=F["small_b"], bg=fill, fg=fg, padx=S(14), pady=S(6), cursor="hand2")
        b.pack(side=side, padx=(0, S(6)))
        b.bind("<Button-1>", lambda e: cmd())
        pillify(b, fill, hover)
        return b

    # ---- pages
    def page_account(self):
        self.title("Google Calendar", "Your tasks are kept in a calendar called \u201cTask Master\u201d in your Google "
                   "account, so you see them on your phone and on the web. Changes made there come back here.")
        self.gbox = self.card()
        self.render_google()
        self.focus_lock_card("account")

    def render_google(self):
        app, S = self.app, self.app.S
        g = app.gsync
        if not getattr(self, "gbox", None) or not self.gbox.winfo_exists():
            return
        for ch in self.gbox.winfo_children():
            ch.destroy()
        box = tk.Frame(self.gbox, bg=SURF)
        box.pack(fill="x", padx=S(18), pady=S(16))
        if g.signed_in:
            top = tk.Frame(box, bg=SURF)
            top.pack(fill="x")
            av = tk.Label(top, bg=SURF, bd=0)
            avatar_label(av, app, g.photo, S(52), SURF, g.state.get("name") or g.state.get("email", ""))
            av.pack(side="left", padx=(0, S(14)))
            info = tk.Frame(top, bg=SURF)
            info.pack(side="left", fill="x", expand=True)
            tk.Label(info, text=g.state.get("name") or "Google account", font=F["semi"], fg=TXT, bg=SURF,
                     anchor="w").pack(fill="x")
            tk.Label(info, text=g.state.get("email", ""), font=F["small"], fg=SUB, bg=SURF, anchor="w").pack(fill="x")
            st = tk.Frame(box, bg=SURF2)
            st.pack(fill="x", pady=(S(14), S(12)))
            self.gstatus = tk.Label(st, text="", font=F["small"], bg=SURF2, anchor="w", justify="left",
                                    wraplength=S(440))
            self.gstatus.pack(fill="x", padx=S(12), pady=S(9))
            self.light_update()
            btns = tk.Frame(box, bg=SURF)
            btns.pack(fill="x")
            self.button(btns, "Sync now", lambda: (setattr(g, "next_try", 0), g.sync()), BLUE, "#6a9dff", "white")
            if g.fix_url:
                self.button(btns, "Fix this in Google Cloud", lambda: webbrowser.open(g.fix_url))
            if g.need_relogin:
                self.button(btns, "Sign in again", lambda: (g.login(), self.render_google()), BLUE, "#6a9dff",
                            "white")
            self.button(btns, "Open Google Calendar", lambda: webbrowser.open("https://calendar.google.com"))
            self.button(btns, "Sign out", g.logout, fg=RED, side="right")
        else:
            tk.Label(box, text="Not signed in", font=F["semi"], fg=TXT, bg=SURF, anchor="w").pack(fill="x")
            tk.Label(box, text="Sign in once; Task Master keeps you signed in (stored encrypted on this PC).",
                     font=F["small"], fg=SUB, bg=SURF, anchor="w").pack(fill="x", pady=(S(2), S(14)))
            row = tk.Frame(box, bg=SURF)
            row.pack(fill="x")
            if g.login_busy:
                tk.Label(row, text="Finish signing in in your browser\u2026", font=F["small_b"], fg=AMBER,
                         bg=SURF).pack(side="left")
                self.button(row, "Cancel", g.cancel_login, side="right")
            else:
                gb = tk.Label(row, text="  G    Sign in with Google  ", font=F["semi"], bg="#ffffff", fg="#1f1f1f",
                              padx=S(16), pady=S(8), cursor="hand2")
                gb.pack(side="left")
                gb.bind("<Button-1>", lambda e: (g.login(), self.render_google()))
                pillify(gb, "#ffffff", "#e8eaed")
            if g.status and not g.login_busy:
                tk.Label(box, text=g.status, font=F["small"], fg=RED, bg=SURF, anchor="w", justify="left",
                         wraplength=S(440)).pack(fill="x", pady=(S(12), 0))

    def light_update(self):
        try:
            if getattr(self, "gstatus", None) and self.gstatus.winfo_exists():
                g = self.app.gsync
                st = g.status or "Signed in"
                col = GREEN if st.startswith("Synced") else (AMBER if st.startswith(("Syncing", "Offline"))
                                                             else (RED if g.fix_url or g.need_relogin else SUB))
                self.gstatus.config(text=("\u2713  " if st.startswith("Synced") else "") + st, fg=col)
                if bool(g.fix_url or g.need_relogin) != getattr(self, "_had_fix", False):
                    self._had_fix = bool(g.fix_url or g.need_relogin)
                    self.render_google()
        except tk.TclError:
            pass

    def page_look(self):
        app, S, c = self.app, self.app.S, self.app.cfg
        self.title("Appearance")
        k = self.card()
        r = self.row(k, "Graphics mode", "Liquid-glass look: the whole app is frosted glass over your desktop, with a "
                     "hint of your wallpaper's colour. Uses a little GPU. Off = full performance mode. "
                     "Task Master restarts to apply.", first=True, badge="BETA")
        Toggle(r, app, GRAPHICS, lambda v: (app.set_cfg("graphics", v), app.root.after(400, app.restart)),
               SURF).pack()
        k = self.card()
        self.slider(k, "Transparency", 30, 100, int(c["alpha"] * 100), lambda v: app.set_alpha(v / 100),
                    fmt=lambda v: f"{v}%", first=True)
        self.slider(k, "Widget height", 380, 900, c["h"], app.set_height, res=10, fmt=lambda v: f"{v}px")
        self.toggle(k, "Screen time card", "show_screen_card", "Show today's screen time under your tasks",
                    lambda v: app.show_card(v))
        r = self.row(k, "Where it sits", "Desktop: behind your apps, shown when you look at the desktop")
        chips(r, app, [("desktop", "Desktop"), ("bottom", "Behind apps"), ("top", "On top")],
              c["pin_mode"], app.set_pin, SURF).pack()
        k = self.card()
        r = self.row(k, "Notification position", "Where reminders pop up on your screen", first=True)
        self.button(r, "Test", lambda: app.notifier.notify("Starting in 5 min", "Example task", "2:00 PM \u2013 3:00 PM",
                                                           AMBER, "ring"))
        grid = tk.Frame(k, bg=SURF)
        grid.pack(anchor="w", padx=S(16), pady=(0, S(14)))
        spots = {}

        def paint(sel):
            for kk, l in spots.items():
                l.config(image=aa_shape(S(78), S(28), S(7), BLUE if kk == sel else SURF2, SURF),
                         fg="white" if kk == sel else TXT)

        def pick(kk):
            paint(kk)
            app.set_cfg("toast_pos", kk)
        for r_, vk in enumerate(("t", "b")):
            tk.Label(grid, text="Top" if vk == "t" else "Bottom", font=F["tiny"], fg=SUB, bg=SURF, width=7,
                     anchor="w").grid(row=r_, column=0)
            for c_, hk in enumerate(("l", "c", "r")):
                l = tk.Label(grid, text={"l": "Left", "c": "Centre", "r": "Right"}[hk], font=F["tiny_b"],
                             compound="center", bg=SURF, bd=0, cursor="hand2")
                l.grid(row=r_, column=c_ + 1, padx=S(3), pady=S(3))
                l.bind("<Button-1>", lambda e, kk=vk + hk: pick(kk))
                spots[vk + hk] = l
        paint(c.get("toast_pos", "br"))

    def page_remind(self):
        app, c = self.app, self.app.cfg
        self.title("Reminders")
        k = self.card()
        r = self.row(k, "Remind me before a task starts", first=True)
        chips(r, app, [(0, "Off"), (5, "5m"), (10, "10m"), (15, "15m")], c["pre_notify_min"],
              lambda v: app.set_cfg("pre_notify_min", v), SURF).pack()
        self.toggle(k, "Sounds", "sound", "Reminder sound and the congrats chime")
        self.toggle(k, "Quiet while gaming", "hold_in_fullscreen",
                    "Hold pop-ups while a fullscreen game or video is open (the sound still plays)")

    def page_screen(self):
        app, c = self.app, self.app.cfg
        self.title("Screen time", "Active time counts only while you use the keyboard or mouse.")
        k = self.card()
        self.slider(k, "Away after no input for", 30, 600, c["idle_threshold"],
                    lambda v: app.set_cfg("idle_threshold", v), res=30,
                    fmt=lambda v: f"{v // 60}m {v % 60}s" if v % 60 else f"{v // 60}m", first=True)
        self.toggle(k, "Fullscreen counts as active", "fullscreen_active",
                    "Games with a controller and videos you watch without touching the mouse")
        self.toggle(k, "Playing video counts as active", "screen_motion",
                    "A video (even muted) or a call keeps counting in a window with no keyboard or mouse. "
                    "Uses Windows' media controls and volume level, only while you're idle; music apps "
                    "don't count")

    def page_privacy(self):
        app = self.app
        self.title("Privacy", "Everything stays on this PC unless you sign in with Google.")
        k = self.card()
        self.toggle(k, "Hide from screen recording", "hide_capture",
                    "OBS, Game Bar, Discord, Snipping Tool won't capture Task Master. You still see it.",
                    lambda v: app.apply_capture(), first=True)
        k = self.card()
        has = bool(app.cfg.get("pin"))
        r = self.row(k, "PIN lock", "Locked \u2014 the PIN is needed to see your tasks and screen time"
                     if has else "Lock Task Master behind a 4-digit PIN", first=True)
        if has:
            self.button(r, "Change", lambda: PinDialog(app, "change", on_done=lambda: self.show("privacy")))
            self.button(r, "Remove", lambda: PinDialog(app, "remove", on_done=lambda: self.show("privacy")),
                        fg=RED)
        else:
            self.button(r, "Set PIN", lambda: PinDialog(app, "set", on_done=lambda: self.show("privacy")),
                        BLUE, "#6a9dff", "white")
        if has:
            self.toggle(k, "Auto-lock when idle", "lock_idle",
                        "Lock again after about a minute with no activity")
            r = self.row(k, "Lock now")
            self.button(r, "Lock", lambda: (app.lock(), self.close()))
        if has:
            tk.Label(k, text="Forgot your PIN? On the lock screen, choose \u201cForgot your PIN?\u201d. After an hour "
                             "you sign in with your Google account again (or, without Google, the PIN is removed).",
                     font=F["tiny"], fg=SUB, bg=SURF, wraplength=self.app.S(440), justify="left").pack(
                anchor="w", padx=self.app.S(16), pady=(0, self.app.S(12)))
        k = self.card()
        r = self.row(k, "Your data folder", BASE, first=True)
        self.button(r, "Open", app.open_folder)
        r = self.row(k, "Privacy notice", "What Task Master records and what it sends")
        self.button(r, "Read", lambda: WelcomeDialog(app, readonly=True))

    def page_about(self):
        app = self.app
        self.title("Updates & system")
        k = self.card()
        r = self.row(k, f"{APP_NAME} {APP_VERSION}", "Updates come from GitHub Releases", first=True)
        self.button(r, "Check for updates", lambda: app.updater.check(True))
        self.toggle(k, "Check automatically", "auto_update", "When Task Master starts, then every 6 hours")
        k = self.card()
        self.toggle(k, "Start with Windows", "startup",
                    "Open Task Master when you sign in to Windows (stays on while Focus lock is on)",
                    app.set_startup_setting, first=True)
        self.toggle(k, "Start minimized", "start_minimized",
                    "When Windows starts it, Task Master waits in the tray (click the tray icon to show it)")
        r = self.row(k, "Restart Task Master")
        self.button(r, "Restart", app.restart)
        self.toggle(k, "Show Exit in the menu", "menu_exit",
                    "Turn off to close Task Master only from its taskbar tray icon")

    def focus_lock_card(self, page):
        app = self.app
        k = self.card()
        on = bool(app.cfg.get("hard_close"))
        r = self.row(k, "Focus lock (hard close)",
                     "ON \u2014 closing needs three 20-character codes; a guardian re-opens Task Master"
                     if on else "Make Task Master very hard to close, to help you stay on task",
                     first=True, badge="BETA")
        if on:
            self.button(r, "Turn off", lambda: HardCloseChallenge(
                app, verb="turn Focus lock off",
                on_pass=lambda: (app.disable_hard_close(), self.show(page))), fg=RED)
        else:
            self.button(r, "Turn on", lambda: HardCloseAgree(
                app, on_agree=lambda: (app.enable_hard_close(), self.show(page))), AMBER, "#ffb93a", "#2a1a00")


# ----------------------------------------------------------------------------
# First start: privacy notice + choices (nothing runs at Windows start-up unless you say so)
# ----------------------------------------------------------------------------
POLICY_VERSION = 1
POLICY_TEXT = """Task Master keeps everything on this PC.

WHAT IT RECORDS (only on this computer)
\u2022 Your tasks and reminders.
\u2022 Screen time: which app is in front, its window title, and when you use the keyboard/mouse (to tell active from idle time).
\u2022 Websites: the page titles from your browser window, matched to web addresses from the history file of the browser you are using, on this PC, so sites can be grouped by domain. History is only read in place, never copied or changed.
\u2022 Playing video: whether a player reports "Playing" in the Windows media controls (only the play state and the app, not titles), and while you are idle the current Windows volume level (one number, like the volume mixer shows), to tell watching a video or being on a call from being away. No sound or picture is recorded.
\u2022 PC working alone: while you are away, how busy the processor and network are (overall numbers only), to show downloads or rendering separately. This is never counted as your screen time.
\u2022 Saved in:  %APPDATA%\\Task Master  (database + one JSON file per day). Nothing is uploaded.

WHAT IT SENDS OVER THE INTERNET
\u2022 Only if you sign in with Google: your tasks go to a calendar called "Task Master" in your Google Calendar, and changes made there come back. Your Google sign-in is stored encrypted for your Windows account only. Sign out any time in Settings.
\u2022 Update check: asks GitHub (github.com/sasindu-udantha/Task_master) if a newer version exists. No personal data is sent.

YOUR CONTROL
\u2022 Start with Windows is OFF unless you turn it on (below or in Settings).
\u2022 You can hide Task Master from screen recording in Settings \u2192 Privacy.
\u2022 Uninstall from Windows Settings \u2192 Apps. You will be asked whether to keep or delete your data.
"""


class WelcomeDialog:
    def __init__(self, app, readonly=False):
        self.app = app
        self.readonly = readonly
        S = app.S
        t = self.t = Dialog(app.root)
        t.title(f"Welcome to {APP_NAME}")
        t.configure(bg=BG)
        t.resizable(False, False)
        dark_titlebar(t)
        t.protocol("WM_DELETE_WINDOW", self.decline)
        pad = S(22)
        top = tk.Frame(t, bg=BG)
        top.pack(fill="x", padx=pad, pady=(pad, S(10)))
        self.logo = app.logo_img(56)
        if self.logo:
            tk.Label(top, image=self.logo, bg=BG).pack(side="left", padx=(0, S(14)))
        tf = tk.Frame(top, bg=BG)
        tf.pack(side="left")
        tk.Label(tf, text=f"Welcome to {APP_NAME}", font=F["h1"], fg=TXT, bg=BG).pack(anchor="w")
        tk.Label(tf, text="Please read how your data is handled.", font=F["small"], fg=SUB, bg=BG).pack(anchor="w")
        box = tk.Frame(t, bg=SURF)
        box.pack(fill="both", padx=pad)
        txt = tk.Text(box, width=64, height=18, bg=SURF, fg=TXT, font=F["small"], relief="flat", bd=0,
                      wrap="word", padx=S(14), pady=S(12), highlightthickness=0, cursor="arrow")
        txt.insert("1.0", POLICY_TEXT)
        txt.config(state="disabled")
        txt.pack(fill="both")
        if readonly:
            br = tk.Frame(t, bg=BG)
            br.pack(fill="x", padx=pad, pady=(S(16), pad))
            ok = tk.Label(br, text="Close", font=F["semi"], bg=SURF2, fg=TXT, padx=S(20), pady=S(8), cursor="hand2")
            ok.pack(side="right")
            ok.bind("<Button-1>", lambda e: t.destroy())
            pillify(ok, SURF2, HOVER, radius=S(8))
            t.protocol("WM_DELETE_WINDOW", t.destroy)
            t.lift()
            t.focus_force()
            return
        opts = tk.Frame(t, bg=BG)
        opts.pack(fill="x", padx=pad, pady=(S(14), 0))
        self.startup = False
        self.autoupd = True

        def opt(label, val, setter):
            fr = tk.Frame(opts, bg=BG)
            fr.pack(fill="x", pady=S(4))
            tk.Label(fr, text=label, font=F["body"], fg=TXT, bg=BG).pack(side="left")
            Toggle(fr, app, val, setter, BG).pack(side="right")
        opt("Start Task Master when Windows starts", False, lambda v: setattr(self, "startup", v))
        opt("Check for updates automatically", True, lambda v: setattr(self, "autoupd", v))
        self.graphics = GRAPHICS
        opt("Graphics mode (liquid-glass look, uses a little GPU)", GRAPHICS,
            lambda v: setattr(self, "graphics", v))
        br = tk.Frame(t, bg=BG)
        br.pack(fill="x", padx=pad, pady=(S(16), pad))
        ok = tk.Label(br, text="Accept & continue", font=F["semi"], bg=GREEN, fg="#06210f", padx=S(20),
                      pady=S(8), cursor="hand2")
        ok.pack(side="right")
        ok.bind("<Button-1>", lambda e: self.accept())
        pillify(ok, GREEN, "#34d872", radius=S(8))
        no = tk.Label(br, text="Decline & quit", font=F["semi"], bg=SURF2, fg=TXT, padx=S(16), pady=S(8),
                      cursor="hand2")
        no.pack(side="right", padx=S(8))
        no.bind("<Button-1>", lambda e: self.decline())
        pillify(no, SURF2, HOVER, radius=S(8))
        t.update_idletasks()
        w, h = t.winfo_reqwidth(), t.winfo_reqheight()
        t.geometry(f"+{(t.winfo_screenwidth() - w) // 2}+{max(10, (t.winfo_screenheight() - h) // 2 - 30)}")
        t.attributes("-topmost", True)
        t.lift()
        t.focus_force()
        t.grab_set()

    def accept(self):
        app = self.app
        app.cfg["policy_accepted"] = POLICY_VERSION
        app.cfg["startup"] = self.startup
        app.cfg["auto_update"] = self.autoupd
        app.cfg["graphics"] = self.graphics
        save_cfg(app.cfg)
        if self.graphics != GRAPHICS:
            app.root.after(800, app.restart)
        set_startup(self.startup)
        self.t.grab_release()
        self.t.destroy()
        app.notifier.notify(APP_NAME, "You're all set", "Right-click the widget for Settings \u2014 sign in with "
                            "Google there to sync your calendar.", NV, "check")

    def decline(self):
        self.t.grab_release()
        self.app.quit()


# ----------------------------------------------------------------------------
# Small HTTP helper (stdlib only)
# ----------------------------------------------------------------------------
def http_json(url, method="GET", data=None, headers=None, form=False, timeout=20):
    """-> (status, parsed json or None). Never raises for HTTP errors."""
    h = {"User-Agent": f"TaskMaster/{APP_VERSION}", "Accept": "application/json"}
    h.update(headers or {})
    body = None
    if data is not None:
        if form:
            body = urlencode(data).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded"
        else:
            body = json.dumps(data).encode()
            h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"null")
        except Exception:
            return e.code, None


def http_bytes(url, timeout=20, progress=None, dest=None, accept="application/octet-stream"):
    req = urllib.request.Request(url, headers={"User-Agent": f"TaskMaster/{APP_VERSION}", "Accept": accept})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        total = int(r.headers.get("Content-Length") or 0)
        got = 0
        out = open(dest, "wb") if dest else None
        chunks = []
        try:
            while True:
                b = r.read(65536)
                if not b:
                    break
                got += len(b)
                if out:
                    out.write(b)
                else:
                    chunks.append(b)
                if progress:
                    progress(got, total)
        finally:
            if out:
                out.close()
        return b"".join(chunks) if not dest else None


# ----------------------------------------------------------------------------
# Windows DPAPI: the Google sign-in is encrypted so only your Windows account can read it
# ----------------------------------------------------------------------------
def _dpapi(data, protect):
    if not IS_WIN:
        return data
    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
    crypt32 = ctypes.WinDLL("crypt32")
    buf = ctypes.create_string_buffer(data, len(data))
    inp = BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out = BLOB()
    fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    if not fn(ctypes.byref(inp), None, None, None, None, 0x1, ctypes.byref(out)):   # UI_FORBIDDEN
        raise OSError("DPAPI failed")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


def _client():
    """OAuth client for an installed (desktop) app. Google treats these as public; an override file
    'google_client.json' in the data folder is used if present."""
    for p in (os.path.join(BASE, "google_client.json"), os.path.join(RES_DIR, "google_client.json")):
        try:
            with open(p, encoding="utf-8") as f:
                j = json.load(f)
            j = j.get("installed", j)
            if j.get("client_id"):
                return j["client_id"], j.get("client_secret", "")
        except Exception:
            pass
    k = b"TaskMaster-desktop"
    raw = base64.b64decode(_OC)
    j = json.loads(bytes(c ^ k[i % len(k)] for i, c in enumerate(raw)))
    return j["client_id"], j["client_secret"]


_OC = "L0MQByQEHQA6G0lGX1NJQllAZFNHW31ZQUJSXxgSFRUNFg0GYgZDGTwKSxsGGkULExEAFx9JJwIQDnwIXRUVAl5KAhwEEwMVIRIWGS4OHQAAHFlKBhwGVkNQdgIfAigPBysWF04WAAdJTk9SEy4wOB05XkcKNGMeLzUIA18gZzQsHnwSRy00IXwUNDYuAAFSKQ=="

CAL_SCOPE = "https://www.googleapis.com/auth/calendar.app.created"      # the "Task Master" calendar
EVENTS_SCOPE = "https://www.googleapis.com/auth/calendar.events"       # events in your main calendar
GOOGLE_SCOPES = "openid email profile " + CAL_SCOPE + " " + EVENTS_SCOPE


class GoogleError(Exception):
    def __init__(self, code, data, what):
        err = (data or {}).get("error") if isinstance(data, dict) else None
        reason, msg = "", ""
        if isinstance(err, dict):
            msg = err.get("message", "")
            errs = err.get("errors") or []
            reason = (errs[0].get("reason") if errs else "") or ""
            for d in err.get("details") or []:
                reason = d.get("reason") or reason
        self.code, self.reason, self.msg, self.what = code, reason, msg, what
        super().__init__(f"{what}: {code} {reason} {msg}")


def _project_number():
    try:
        return _client()[0].split("-")[0]
    except Exception:
        return ""
GCAL = "https://www.googleapis.com/calendar/v3"


def make_avatar(app, raw, size, bg, name=""):
    """Round profile photo (antialiased). Falls back to a coloured circle with the first letter."""
    try:
        from PIL import Image, ImageDraw, ImageTk
        import io
        im = Image.open(io.BytesIO(raw)).convert("RGB") if raw else None
        big = size * 4
        canvas = Image.new("RGB", (big, big), _rgb(bg))
        mask = Image.new("L", (big, big), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, big - 1, big - 1), fill=255)
        if im is None:
            raise ValueError
        canvas.paste(im.resize((big, big), Image.LANCZOS), (0, 0), mask)
        return ImageTk.PhotoImage(canvas.resize((size, size), Image.LANCZOS))
    except Exception as e:
        if raw:
            log(f"avatar: {type(e).__name__}: {e}")
        return aa_shape(size, size, size / 2, PURPLE, bg)


def avatar_label(lbl, app, photo, size, bg, name):
    """Show the profile photo, or a coloured circle with the first letter of the name."""
    img = make_avatar(app, photo, size, bg, name)
    is_photo = not isinstance(img, tk.PhotoImage) or photo is not None
    letter = (name or "?").strip()[:1].upper()
    try:
        from PIL import ImageTk  # noqa: F401
        has_pil = True
    except Exception:
        has_pil = False
    if photo is not None and has_pil:
        lbl.config(image=img, text="")
    else:
        lbl.config(image=img, text=letter, compound="center", fg="white",
                   font=(F["semi"][0], max(7, int(size / app.sc / 2.6)), "bold"))
    lbl._img = img


# ----------------------------------------------------------------------------
# Google Calendar two-way sync
#   * your tasks <-> a calendar named "Task Master" in your Google account
#   * network work runs in a background thread; the database is only touched on the UI thread
#   * syncs a few seconds after you change something, every 5 min otherwise,
#     and retries every minute while offline (cheap: one small request)
# ----------------------------------------------------------------------------
class GoogleSync:
    def __init__(self, app):
        self.app = app
        self.q = queue.Queue()
        self.busy = False
        self.login_busy = False
        self.login_cancel = threading.Event()
        self.state = {}             # refresh_token, access_token, expires, email, name, picture, cal_id, sync_token
        self.photo = None           # raw bytes of the profile picture
        self.status = ""
        self.fix_url = None          # link to fix a Google Cloud setting, shown as a button
        self.need_relogin = False    # calendar permission missing -> sign in again
        self.last_ok = 0.0
        self.next_try = time.time() + 8
        self.fail = 0
        self._load()

    # ---- token file (encrypted)
    def _load(self):
        try:
            with open(TOKEN_PATH, "rb") as f:
                blob = _dpapi(f.read(), False)
            d = json.loads(blob)
            self.photo = base64.b64decode(d.pop("photo_b64", "") or b"") or None
            self.state = d
        except FileNotFoundError:
            pass
        except Exception:
            log("token load failed: " + traceback.format_exc())

    def _save(self):
        d = dict(self.state)
        d["photo_b64"] = base64.b64encode(self.photo or b"").decode()
        tmp = TOKEN_PATH + ".tmp"
        with open(tmp, "wb") as f:
            f.write(_dpapi(json.dumps(d).encode(), True))
        os.replace(tmp, TOKEN_PATH)

    @property
    def signed_in(self):
        return bool(self.state.get("refresh_token"))

    # ---- sign in (system browser + loopback, PKCE)
    def login(self):
        if self.login_busy:
            return
        self.login_busy = True
        self.login_cancel.clear()
        self.status = "Waiting for you to sign in in your browser\u2026"
        threading.Thread(target=self._login_worker, daemon=True).start()

    def cancel_login(self):
        self.login_cancel.set()

    def _login_worker(self):
        try:
            cid, csec = _client()
            verifier = secrets.token_urlsafe(64)
            challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
            st = secrets.token_urlsafe(16)
            result = {}

            class H(BaseHTTPRequestHandler):
                def do_GET(self):
                    q = parse_qs(urlparse(self.path).query)
                    if "code" in q or "error" in q:
                        result.update({k: v[0] for k, v in q.items()})
                    ok = "code" in q and q.get("state", [""])[0] == st
                    page = ("<h2>Signed in to Task Master \u2714</h2><p>You can close this tab and go back to the app.</p>"
                            if ok else "<h2>Sign-in was not completed</h2><p>You can close this tab and try again.</p>")
                    body = ("<!doctype html><meta charset=utf-8><title>Task Master</title><body style=\"font-family:"
                            "Segoe UI,sans-serif;background:#121418;color:#eceff4;display:flex;align-items:center;"
                            "justify-content:center;height:90vh;text-align:center\"><div>" + page + "</div>").encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)

                def log_message(self, *a):
                    pass
            srv = HTTPServer(("127.0.0.1", 0), H)
            srv.timeout = 0.5
            redirect = f"http://127.0.0.1:{srv.server_address[1]}"
            url = "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
                "client_id": cid, "redirect_uri": redirect, "response_type": "code", "scope": GOOGLE_SCOPES,
                "code_challenge": challenge, "code_challenge_method": "S256", "state": st,
                "access_type": "offline", "prompt": "consent select_account"})
            webbrowser.open(url)
            t_end = time.time() + 300
            while not result and time.time() < t_end and not self.login_cancel.is_set():
                srv.handle_request()
            srv.server_close()
            if not result:
                self.q.put(("login_fail", "Sign-in cancelled or timed out."))
                return
            if result.get("state") != st or "code" not in result:
                self.q.put(("login_fail", "Google did not finish the sign-in (" + result.get("error", "?") + ")."))
                return
            code, tok = http_json("https://oauth2.googleapis.com/token", "POST", {
                "code": result["code"], "client_id": cid, "client_secret": csec, "redirect_uri": redirect,
                "grant_type": "authorization_code", "code_verifier": verifier}, form=True)
            if code != 200 or not tok or "refresh_token" not in tok:
                self.q.put(("login_fail", f"Google refused the sign-in ({code})."))
                return
            if CAL_SCOPE not in (tok.get("scope") or ""):
                self.q.put(("login_fail", "You signed in, but the calendar permission box wasn't ticked. "
                                          "Click Sign in with Google again and tick \u201cMake secondary Google "
                                          "calendars\u2026\u201d."))
                return
            hdr = {"Authorization": "Bearer " + tok["access_token"]}
            _, info = http_json("https://openidconnect.googleapis.com/v1/userinfo", headers=hdr)
            info = info or {}
            pic = None
            if info.get("picture"):
                for u in (re.sub(r"=s\d+(-c)?$", "", info["picture"]) + "=s128-c", info["picture"]):
                    try:
                        pic = http_bytes(u, accept="image/*")
                        if pic:
                            break
                    except Exception as e:
                        log(f"photo download failed: {e}")
            else:
                log("userinfo has no picture")
            if EVENTS_SCOPE not in (tok.get("scope") or ""):
                log("main calendar permission not given")
            self.q.put(("login_ok", tok, info, pic))
        except Exception as e:
            log(traceback.format_exc())
            self.q.put(("login_fail", f"Sign-in failed: {e}"))

    def logout(self):
        tok = self.state.get("refresh_token")
        email = (self.state.get("email") or "").lower()
        # Remember which calendar belongs to this account and keep the tasks linked to it, so signing
        # in again with the same account carries on where it left off. (Clearing the links here made a
        # second "Task Master" calendar and doubled every task on the next sign-in.)
        if email:
            cals = dict(self.app.cfg.get("google_cals") or {})
            if self.state.get("cal_id"):
                cals[email] = self.state["cal_id"]
            self.app.cfg["google_cals"] = cals
            self.app.cfg["google_last_email"] = email
            save_cfg(self.app.cfg)
        self.state, self.photo = {}, None
        try:
            os.remove(TOKEN_PATH)
        except OSError:
            pass
        self.status = "Signed out"
        if tok:
            threading.Thread(target=lambda: http_json("https://oauth2.googleapis.com/revoke", "POST",
                                                      {"token": tok}, form=True), daemon=True).start()
        self.app.google_changed()

    # ---- periodic driver (called from the UI loop every 2 s)
    def tick(self):
        while True:
            try:
                msg = self.q.get_nowait()
            except queue.Empty:
                break
            self._handle(msg)
        if not self.signed_in or self.busy:
            return
        now = time.time()
        changed = self.app.store.changed_at > self.last_start if hasattr(self, "last_start") else True
        due = now >= self.next_try and (changed and now - self.app.store.changed_at > 1 or now - self.last_ok >= 180)
        if due:
            self.sync()

    def sync(self):
        if self.busy or not self.signed_in:
            return
        st = self.app.store
        self.busy = True
        self.last_start = time.time()
        push = [dict(r) for r in st.db.execute("SELECT * FROM tasks WHERE dirty=1")]
        dels = [(r[0], r[1]) for r in st.db.execute("SELECT gid, gcal FROM gdeleted")]
        job = {"state": dict(self.state), "push": push, "dels": dels, "want_photo": self.photo is None}
        self.status = "Syncing\u2026"
        self.app.google_changed(light=True)
        threading.Thread(target=self._sync_worker, args=(job,), daemon=True).start()

    def _token(self, state):
        if state.get("access_token") and state.get("expires", 0) > time.time() + 60:
            return state["access_token"]
        cid, csec = _client()
        code, tok = http_json("https://oauth2.googleapis.com/token", "POST", {
            "client_id": cid, "client_secret": csec, "refresh_token": state["refresh_token"],
            "grant_type": "refresh_token"}, form=True)
        if code == 400 and tok and tok.get("error") == "invalid_grant":
            raise PermissionError("signed out by Google")
        if code != 200 or not tok:
            raise ConnectionError(f"token refresh {code}")
        state["access_token"] = tok["access_token"]
        state["expires"] = time.time() + int(tok.get("expires_in", 3600))
        return state["access_token"]

    @staticmethod
    def event_body(t):
        body = {"summary": t["title"],
                "extendedProperties": {"private": {"tm_done": "1" if t["done"] else "0", "tm_app": "taskmaster"}},
                "colorId": "10" if t["done"] else None}
        if t.get("all_day"):
            d = dt.date.fromtimestamp(t["start_ts"])
            body["start"] = {"date": d.isoformat(), "dateTime": None}
            body["end"] = {"date": (d + dt.timedelta(days=1)).isoformat(), "dateTime": None}
        else:
            body["start"] = {"dateTime": dt.datetime.fromtimestamp(t["start_ts"]).astimezone().isoformat(),
                             "date": None}
            body["end"] = {"dateTime": dt.datetime.fromtimestamp(t["end_ts"]).astimezone().isoformat(),
                           "date": None}
        return body

    def _sync_worker(self, job):
        state = job["state"]
        res = {"pushed": [], "deleted": [], "items": [], "full": False, "error": None, "auth": False}
        try:
            tk_ = self._token(state)
            H = {"Authorization": "Bearer " + tk_}
            if job.get("want_photo"):
                try:
                    _, info = http_json("https://openidconnect.googleapis.com/v1/userinfo", headers=H)
                    pic = (info or {}).get("picture")
                    if pic:
                        res["photo"] = http_bytes(re.sub(r"=s\d+(-c)?$", "", pic) + "=s128-c", accept="image/*")
                        if info.get("name"):
                            res["name"] = info["name"]
                except Exception as e:
                    log(f"photo refresh failed: {e}")
            cal = state.get("cal_id")
            if cal:
                code, _ = http_json(f"{GCAL}/calendars/{quote(cal, safe='')}", headers=H)
                if code == 404:
                    cal = None
            if not cal:
                tz = time.tzname[0]
                try:
                    import zoneinfo  # noqa
                    tz = dt.datetime.now().astimezone().tzinfo.key  # type: ignore
                except Exception:
                    tz = None
                body = {"summary": "Task Master", "description": "Tasks from the Task Master app"}
                if tz:
                    body["timeZone"] = tz
                code, c = http_json(f"{GCAL}/calendars", "POST", body, headers=H)
                if code == 400 and "timeZone" in body:
                    body.pop("timeZone")
                    code, c = http_json(f"{GCAL}/calendars", "POST", body, headers=H)
                if code not in (200, 201):
                    raise GoogleError(code, c, "create calendar")
                cal = c["id"]
                state["cal_id"] = cal
                state.pop("sync_token", None)
                res["full"] = True
                res["new_cal"] = True
            base = f"{GCAL}/calendars/{quote(cal, safe='')}/events"
            main_ok = EVENTS_SCOPE in (state.get("scope") or "")
            pbase = f"{GCAL}/calendars/primary/events"
            for gid, gcal in job["dels"]:
                b_ = pbase if gcal == "primary" else base
                if gcal == "primary" and not main_ok:
                    res["deleted"].append(gid)
                    continue
                code, _ = http_json(f"{b_}/{quote(gid, safe='')}", "DELETE", headers=H)
                if code in (200, 204, 404, 410):
                    res["deleted"].append(gid)
            for t in job["push"]:
                body = self.event_body(t)
                ev, code = None, 0
                if t.get("gcal") == "primary":           # an event from your main calendar: edit it there
                    if not main_ok or not t.get("gid"):
                        continue
                    body.pop("extendedProperties", None) if not t["done"] else None
                    code, ev = http_json(f"{pbase}/{quote(t['gid'], safe='')}", "PATCH", body, headers=H)
                    if code in (200, 201) and ev:
                        res["pushed"].append((t["id"], ev["id"], ev.get("updated"), t.get("lupdated") or 0))
                    continue
                if t.get("gid") and not res["full"]:
                    code, ev = http_json(f"{base}/{quote(t['gid'], safe='')}", "PATCH", body, headers=H)
                if not ev or code not in (200, 201):
                    clean = {k: v for k, v in body.items() if v is not None}
                    clean["start"] = {k: v for k, v in body["start"].items() if v}
                    clean["end"] = {k: v for k, v in body["end"].items() if v}
                    code, ev = http_json(base, "POST", clean, headers=H)
                if code in (200, 201) and ev:
                    res["pushed"].append((t["id"], ev["id"], ev.get("updated"), t.get("lupdated") or 0))
                elif code in (401, 403):
                    raise GoogleError(code, ev, "save task")
            # pull changes made in Google Calendar
            tokn = state.get("sync_token")
            params = {"singleEvents": "true", "showDeleted": "true", "maxResults": "2500"}
            if tokn:
                params["syncToken"] = tokn
            else:
                res["full"] = True
            page = None
            while True:
                q = dict(params)
                if page:
                    q["pageToken"] = page
                code, data = http_json(base + "?" + urlencode(q), headers=H)
                if code == 410:                         # token expired -> full resync
                    params.pop("syncToken", None)
                    res["full"] = True
                    res["items"] = []
                    page = None
                    continue
                if code != 200 or data is None:
                    raise GoogleError(code, data, "read calendar")
                res["items"] += data.get("items", [])
                page = data.get("nextPageToken")
                if not page:
                    state["sync_token"] = data.get("nextSyncToken")
                    break
            # your main ("primary") calendar: events from a week ago to 60 days ahead
            if main_ok:
                lo = dt.datetime.now().astimezone() - dt.timedelta(days=7)
                hi = dt.datetime.now().astimezone() + dt.timedelta(days=60)
                q = {"singleEvents": "true", "maxResults": "2500", "orderBy": "startTime",
                     "timeMin": lo.isoformat(), "timeMax": hi.isoformat()}
                items, page = [], None
                while True:
                    if page:
                        q["pageToken"] = page
                    code, data = http_json(pbase + "?" + urlencode(q), headers=H)
                    if code != 200 or data is None:
                        log(f"main calendar read: {code}")
                        items = None
                        break
                    items += data.get("items", [])
                    page = data.get("nextPageToken")
                    if not page:
                        break
                if items is not None:
                    res["primary"] = (items, lo.timestamp(), hi.timestamp())
        except PermissionError as e:
            res["error"] = str(e)
            res["auth"] = True
        except GoogleError as e:
            res["error"] = str(e)
            res["gerr"] = (e.code, e.reason, e.msg)
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            res["error"] = f"offline: {e}"
            res["offline"] = True
        except Exception as e:
            res["error"] = f"{type(e).__name__}: {e}"
        res["state"] = state
        self.q.put(("sync_done", res))

    @staticmethod
    def _parse_time(x):
        if not x:
            return None, False
        if x.get("date"):
            d = dt.date.fromisoformat(x["date"])
            return date_ts(d), True
        s = x.get("dateTime")
        if not s:
            return None, False
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp(), False

    def _handle(self, msg):
        kind = msg[0]
        app, st = self.app, self.app.store
        if kind == "login_fail":
            self.login_busy = False
            self.status = msg[1]
            app.google_changed()
        elif kind == "login_ok":
            _, tok, info, pic = msg
            self.login_busy = False
            email = (info.get("email") or "").lower()
            prev = (self.state.get("email") or app.cfg.get("google_last_email") or "").lower()
            if self.state.get("cal_id") and prev == email:
                old_cal = self.state.get("cal_id")
            else:
                old_cal = (app.cfg.get("google_cals") or {}).get(email)
            if prev and prev != email:
                # another Google account: its calendars are different, so link everything afresh
                st.db.execute("UPDATE tasks SET gid=NULL, gupdated=NULL, dirty=1 WHERE gcal IS NULL")
                st.db.execute("DELETE FROM tasks WHERE gcal='primary'")      # the old account's own events
                st.db.execute("DELETE FROM gdeleted")
                st.db.commit()
            app.cfg["google_last_email"] = email
            save_cfg(app.cfg)
            self.state = {"refresh_token": tok["refresh_token"], "access_token": tok["access_token"],
                          "scope": tok.get("scope", ""),
                          "expires": time.time() + int(tok.get("expires_in", 3600)),
                          "email": info.get("email", ""), "name": info.get("name", ""), "cal_id": old_cal}
            self.photo = pic
            self._save()
            st.db.execute("UPDATE tasks SET dirty=1 WHERE gid IS NULL")
            st.db.commit()
            self.status = "Signed in"
            self.fix_url, self.need_relogin = None, False
            self.next_try = 0
            app.google_changed()
            app.notifier.notify("Google Calendar", f"Signed in as {info.get('name') or info.get('email')}",
                                "Your tasks will sync with the \u201cTask Master\u201d calendar.", BLUE, "cal")
            self.sync()
        elif kind == "sync_done":
            res = msg[1]
            self.busy = False
            if res.get("auth"):
                self.status = "Google sign-in expired \u2014 please sign in again"
                self.state = {}
                try:
                    os.remove(TOKEN_PATH)
                except OSError:
                    pass
                app.google_changed()
                return
            # keep cal / tokens even after a partial failure
            new_state = res["state"]
            if res.get("photo") and self.signed_in:
                self.photo = res["photo"]
                if res.get("name"):
                    self.state["name"] = res["name"]
                app.google_changed()
            if self.signed_in:
                self.state.update({k: new_state.get(k) for k in ("access_token", "expires", "cal_id", "sync_token")})
                self._save()
            changed = self.apply(res)
            self.fix_url, self.need_relogin = None, False
            if res["error"]:
                self.fail += 1
                self.next_try = time.time() + min(600, 60 * self.fail)
                if res.get("offline"):
                    self.status = "Offline \u2014 will sync when you're connected"
                elif res.get("gerr"):
                    code, reason, gmsg = res["gerr"]
                    low = (reason + " " + gmsg).lower()
                    if "accessnotconfigured" in low or "service_disabled" in low or "has not been used" in low \
                            or "disabled" in low:
                        self.status = ("Google Calendar API is turned off for this app's Google Cloud project. "
                                       "Click \u201cFix this in Google Cloud\u201d, press Enable, wait a minute, "
                                       "then Sync now.")
                        self.fix_url = ("https://console.developers.google.com/apis/api/calendar-json.googleapis.com/"
                                        f"overview?project={_project_number()}")
                    elif "insufficient" in low or "scope" in low or code == 403:
                        self.status = ("Task Master doesn't have permission to use your calendar. Click "
                                       "\u201cSign in again\u201d and tick the calendar box on Google's page.")
                        self.need_relogin = True
                    else:
                        self.status = f"Google said {code}: {gmsg or reason}"
                else:
                    self.status = "Sync problem: " + res["error"]
                log("sync: " + res["error"])
            else:
                self.fail = 0
                self.last_ok = time.time()
                self.next_try = time.time() + 5
                self.status = "Synced " + fmt_time(time.time())
                if EVENTS_SCOPE not in (self.state.get("scope") or ""):
                    self.status += (" \u2014 only the \u201cTask Master\u201d calendar. Click \u201cSign in again\u201d "
                                    "and allow \u201cView and edit events\u201d to also get events from your main "
                                    "calendar.")
                    self.need_relogin = True
            if changed:
                app.refresh_all()
            app.google_changed(light=True)

    def apply(self, res):
        st = self.app.store
        db = st.db
        changed = False
        if res.get("new_cal"):
            # a fresh "Task Master" calendar: tasks not sent in this round go in on the next one
            sent = [tid for tid, _, _, _ in res["pushed"]]
            q = "UPDATE tasks SET gid=NULL, gupdated=NULL, dirty=1 WHERE gcal IS NULL"
            if sent:
                q += f" AND id NOT IN ({','.join('?' * len(sent))})"
            db.execute(q, sent)
            db.execute("DELETE FROM gdeleted WHERE gcal IS NULL")
        for gid in res["deleted"]:
            db.execute("DELETE FROM gdeleted WHERE gid=?", (gid,))
        for tid, gid, upd, lup in res["pushed"]:
            row = db.execute("SELECT lupdated FROM tasks WHERE id=?", (tid,)).fetchone()
            if row is None:                              # deleted locally while syncing
                db.execute("INSERT OR IGNORE INTO gdeleted VALUES(?)", (gid,))
                continue
            still_dirty = 1 if (row[0] or 0) > lup else 0
            db.execute("UPDATE tasks SET gid=?, gupdated=?, dirty=? WHERE id=?", (gid, upd, still_dirty, tid))
        pushed_ids = {g: u for _, g, u, _ in res["pushed"]}
        feeds = [(res["items"], None)]
        if res.get("primary"):
            items, lo, hi = res["primary"]
            items = [e for e in items if e.get("eventType", "default") == "default"]
            feeds.append((items, "primary"))
            seen = {e["id"] for e in items}
            for r in db.execute("SELECT id, gid FROM tasks WHERE gcal='primary' AND dirty=0 AND start_ts>=? "
                                "AND start_ts<?", (lo, hi)).fetchall():
                if r["gid"] not in seen:                 # deleted in Google Calendar
                    db.execute("DELETE FROM tasks WHERE id=?", (r["id"],))
                    changed = True
        for items, gcal in feeds:
            changed = self._apply_items(db, items, gcal, pushed_ids) or changed
        db.commit()
        return changed

    def _apply_items(self, db, items, gcal, pushed_ids):
        changed = False
        for ev in items:
            gid = ev["id"]
            if pushed_ids.get(gid) and pushed_ids[gid] == ev.get("updated"):
                continue                                 # our own change coming back
            row = db.execute("SELECT * FROM tasks WHERE gid=?", (gid,)).fetchone()
            if ev.get("status") == "cancelled":
                if row is not None:
                    db.execute("DELETE FROM tasks WHERE id=?", (row["id"],))
                    changed = True
                continue
            if row is not None and row["dirty"]:
                continue                                 # changed here too: this PC wins, pushed next
            if row is not None and row["gupdated"] == ev.get("updated"):
                continue
            s0, ad = self._parse_time(ev.get("start"))
            e0, _ = self._parse_time(ev.get("end"))
            if s0 is None:
                continue
            if ad:
                e0 = s0 + 86399
            if e0 is None or e0 <= s0:
                e0 = s0 + 3600
            title = ev.get("summary") or "(No title)"
            done = (ev.get("extendedProperties", {}).get("private", {}).get("tm_done") == "1")
            if row is None:
                db.execute("INSERT INTO tasks(title,start_ts,end_ts,created,all_day,done,done_ts,gid,gupdated,dirty,"
                           "gcal) VALUES(?,?,?,?,?,?,?,?,?,0,?)", (title, s0, e0, time.time(), 1 if ad else 0,
                                                                  1 if done else 0, time.time() if done else None,
                                                                  gid, ev.get("updated"), gcal))
            else:
                moved = abs((row["start_ts"] or 0) - s0) > 1 or abs((row["end_ts"] or 0) - e0) > 1
                db.execute("UPDATE tasks SET title=?, start_ts=?, end_ts=?, all_day=?, done=?, done_ts=?, "
                           "gupdated=?, dirty=0" + (", n_pre=0, n_start=0, n_end=0" if moved else "") +
                           " WHERE id=?", (title, s0, e0, 1 if ad else 0, 1 if done else 0,
                                           (row["done_ts"] or time.time()) if done else None, ev.get("updated"),
                                           row["id"]))
            changed = True
        return changed


# ----------------------------------------------------------------------------
# Updates from GitHub Releases
#   on start (and every 6 h) ask GitHub for the latest release; if it is newer, offer it.
#   The installer is checked against the SHA-256 published with the release before it runs.
# ----------------------------------------------------------------------------
def _github_url(url):
    """Updates are only taken from this app's own GitHub releases, over HTTPS."""
    try:
        p = urlparse(url)
        return p.scheme == "https" and p.hostname == "github.com" and \
            p.path.startswith(f"/{GITHUB_REPO}/releases/download/")
    except Exception:
        return False


def vtuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "0")[:4])


class Updater:
    def __init__(self, app):
        self.app = app
        self.q = queue.Queue()
        self.busy = False
        self.last = 0.0
        self.dialog = None

    def check(self, manual=False):
        if self.busy:
            return
        self.busy = True
        self.last = time.time()
        threading.Thread(target=self._worker, args=(manual,), daemon=True).start()

    @staticmethod
    def _latest_from_page():
        """Newest version without the GitHub API: github.com/<repo>/releases/latest redirects to the
        newest release's page (.../releases/tag/vX.Y.Z). The API allows only 60 checks an hour per
        internet address, and many homes share one address (mobile data / CGNAT), so it often says no."""
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        req = urllib.request.Request(f"https://github.com/{GITHUB_REPO}/releases/latest", method="HEAD",
                                     headers={"User-Agent": f"TaskMaster/{APP_VERSION}"})
        loc = ""
        try:
            urllib.request.build_opener(NoRedirect).open(req, timeout=15).close()
        except urllib.error.HTTPError as e:
            loc = e.headers.get("Location") or ""
        m = re.search(r"/releases/tag/v?([0-9][0-9A-Za-z.\-]*)$", loc)
        return m.group(1) if m else None

    def _worker(self, manual):
        try:
            code, rel = http_json(f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest",
                                  headers={"Accept": "application/vnd.github+json"}, timeout=15)
            if code == 404:
                self.q.put(("none", manual, "No releases yet."))
                return
            if code != 200 or not rel:
                # API refused (usually its hourly limit): read the release page instead
                ver = self._latest_from_page()
                if not ver:
                    self.q.put(("none", manual, "GitHub is busy right now \u2014 try again in an hour."
                                if code in (403, 429) else "Couldn't reach GitHub."))
                    return
                if vtuple(ver) > vtuple(APP_VERSION):
                    base = f"https://github.com/{GITHUB_REPO}/releases"
                    self.q.put(("found", manual, {"version": ver, "notes": "", "size": 0,
                                                  "url": f"{base}/download/v{ver}/TaskMaster-Setup-{ver}.exe",
                                                  "name": f"TaskMaster-Setup-{ver}.exe",
                                                  "sums": f"{base}/download/v{ver}/SHA256SUMS.txt",
                                                  "page": f"{base}/tag/v{ver}"}))
                else:
                    self.q.put(("none", manual, f"You have the latest version ({APP_VERSION})."))
                return
            ver = (rel.get("tag_name") or "").lstrip("vV")
            setup = next((a for a in rel.get("assets", []) if a["name"].lower().endswith(".exe")), None)
            sums = next((a for a in rel.get("assets", []) if "sha256" in a["name"].lower()), None)
            if vtuple(ver) > vtuple(APP_VERSION) and setup:
                self.q.put(("found", manual, {"version": ver, "notes": rel.get("body") or "",
                                              "url": setup["browser_download_url"], "name": setup["name"],
                                              "size": setup.get("size", 0),
                                              "sums": sums["browser_download_url"] if sums else None,
                                              "page": rel.get("html_url")}))
            else:
                self.q.put(("none", manual, f"You have the latest version ({APP_VERSION})."))
        except Exception as e:
            self.q.put(("none", manual, "Couldn't check for updates (offline?)."))

    def tick(self):
        while True:
            try:
                msg = self.q.get_nowait()
            except queue.Empty:
                break
            kind, manual, data = msg
            self.busy = False
            if kind == "found":
                if manual or data["version"] != self.app.cfg.get("skip_version"):
                    if not (self.dialog and self.dialog.t.winfo_exists()):
                        self.dialog = UpdateDialog(self.app, data)
            elif manual:
                self.app.notifier.notify("Updates", data, "", BLUE, "check", sound=False)
        if self.app.cfg.get("auto_update", True) and time.time() - self.last > 6 * 3600 and not self.busy:
            self.check(False)


class UpdateDialog:
    def __init__(self, app, info):
        self.app, self.info = app, info
        S = app.S
        t = self.t = Dialog(app.root)
        t.title(f"{APP_NAME} update")
        t.configure(bg=BG)
        t.resizable(False, False)
        dark_titlebar(t)
        pad = S(22)
        top = tk.Frame(t, bg=BG)
        top.pack(fill="x", padx=pad, pady=(pad, S(8)))
        self.logo = app.logo_img(48)
        if self.logo:
            tk.Label(top, image=self.logo, bg=BG).pack(side="left", padx=(0, S(14)))
        tf = tk.Frame(top, bg=BG)
        tf.pack(side="left")
        tk.Label(tf, text="A new version is ready", font=F["h1"], fg=TXT, bg=BG).pack(anchor="w")
        tk.Label(tf, text=f"{APP_NAME} {info['version']}   \u00b7   you have {APP_VERSION}", font=F["small"], fg=SUB,
                 bg=BG).pack(anchor="w")
        notes = (info["notes"] or "Improvements and fixes.").strip()
        notes = re.sub(r"(?m)^#+\s*", "", notes)
        notes = re.sub(r"(?m)^\s*[-*]\s+", "\u2022 ", notes)
        notes = re.sub(r"\*\*(.+?)\*\*", r"\1", notes)
        notes = re.sub(r"\n{3,}", "\n\n", notes)
        lines = notes.splitlines()[:14]
        box = tk.Frame(t, bg=SURF)
        box.pack(fill="x", padx=pad, pady=(S(6), 0))
        tk.Label(box, text="\n".join(lines), font=F["small"], fg=TXT, bg=SURF, justify="left", anchor="w",
                 wraplength=S(420)).pack(fill="x", padx=S(14), pady=S(12))
        self.msg = tk.Label(t, text="", font=F["small"], fg=SUB, bg=BG, anchor="w")
        self.msg.pack(fill="x", padx=pad, pady=(S(10), 0))
        self.bar = tk.Canvas(t, height=S(6), bg=BG, highlightthickness=0)
        br = tk.Frame(t, bg=BG)
        br.pack(fill="x", padx=pad, pady=(S(10), pad))
        self.go = tk.Label(br, text="Update now", font=F["semi"], bg=BLUE, fg="white", padx=S(20), pady=S(8),
                           cursor="hand2")
        self.go.pack(side="right")
        self.go.bind("<Button-1>", lambda e: self.start())
        pillify(self.go, BLUE, "#6a9dff", radius=S(8))
        later = tk.Label(br, text="Later", font=F["semi"], bg=SURF2, fg=TXT, padx=S(16), pady=S(8), cursor="hand2")
        later.pack(side="right", padx=S(8))
        later.bind("<Button-1>", lambda e: t.destroy())
        pillify(later, SURF2, HOVER, radius=S(8))
        skip = tk.Label(br, text="Skip this version", font=F["small"], fg=DIM, bg=BG, cursor="hand2")
        skip.pack(side="left")
        skip.bind("<Button-1>", lambda e: (app.set_cfg("skip_version", info["version"]), t.destroy()))
        if not FROZEN:
            self.msg.config(text="Running from source: the update opens the download page.")
        t.update_idletasks()
        w, h = t.winfo_reqwidth(), t.winfo_reqheight()
        t.geometry(f"+{(t.winfo_screenwidth() - w) // 2}+{max(10, (t.winfo_screenheight() - h) // 2 - 30)}")
        t.attributes("-topmost", True)
        t.lift()
        t.after(500, lambda: self.app.front_after_popup(t))
        self.prog = None

    def start(self):
        if not FROZEN:
            webbrowser.open(self.info["page"] or f"https://github.com/{GITHUB_REPO}/releases/latest")
            self.t.destroy()
            return
        self.go.unbind("<Button-1>")
        self.msg.config(text="Downloading\u2026")
        self.bar.pack(fill="x", padx=S_(self.app, 22), before=self.msg.master.winfo_children()[-1])
        self.prog = (0, max(1, self.info.get("size") or 1))
        self.q = queue.Queue()
        threading.Thread(target=self._download, daemon=True).start()
        self._poll()

    def _download(self):
        try:
            if not _github_url(self.info["url"]):
                self.q.put(("err", "The update isn't on GitHub \u2014 not downloading it."))
                return
            dest = os.path.join(tempfile.gettempdir(), os.path.basename(self.info["name"]))
            http_bytes(self.info["url"], timeout=60, dest=dest,
                       progress=lambda g, t: setattr(self, "prog", (g, t or self.prog[1])))
            # Only ever run an installer whose SHA-256 matches the checksum file of the same release.
            want = None
            if self.info.get("sums") and _github_url(self.info["sums"]):
                sums = http_bytes(self.info["sums"], timeout=20).decode("utf-8", "replace")
                for line in sums.splitlines():
                    parts = line.split()
                    if len(parts) >= 2 and parts[-1].lstrip("*") == self.info["name"]:
                        want = parts[0].lower()
            h = hashlib.sha256()
            with open(dest, "rb") as f:
                for b in iter(lambda: f.read(1 << 20), b""):
                    h.update(b)
            if not want or h.hexdigest() != want:
                try:
                    os.remove(dest)
                except OSError:
                    pass
                self.q.put(("err", "Couldn't verify the download (checksum missing or wrong). "
                                   "Try again later, or download it from the GitHub page."))
                return
            self.q.put(("ok", dest))
        except Exception as e:
            self.q.put(("err", f"Download failed: {e}"))

    def _poll(self):
        try:
            kind, val = self.q.get_nowait()
        except queue.Empty:
            g, tot = self.prog
            w = max(1, self.bar.winfo_width())
            self.bar.delete("all")
            self.bar.create_rectangle(0, 0, w, S_(self.app, 6), fill=SURF2, outline="")
            self.bar.create_rectangle(0, 0, w * min(1, g / tot), S_(self.app, 6), fill=BLUE, outline="")
            self.msg.config(text=f"Downloading\u2026 {g / 1048576:.1f} / {tot / 1048576:.1f} MB")
            self.t.after(200, self._poll)
            return
        if kind == "err":
            self.msg.config(text=val, fg=RED)
            self.go.bind("<Button-1>", lambda e: self.start())
            return
        self.msg.config(text="Installing\u2026 Task Master will restart in a moment.")
        self.t.update()
        try:
            global _mutex
            guardian_pause()                          # Focus lock: let the installer replace the files
            if IS_WIN and _mutex:
                kernel32.CloseHandle(_mutex)          # let the installer see that Task Master is closing
                _mutex = None
            subprocess.Popen([val, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-"],
                             creationflags=0x00000008 | 0x00000200, close_fds=True)   # detached
        except Exception as e:
            self.msg.config(text=f"Couldn't start the installer: {e}", fg=RED)
            return
        self.app.root.after(800, self.app.quit)


# ----------------------------------------------------------------------------
# Notification-area (tray) icon: show / hide, calendar, settings, updates, restart, exit.
# Native Win32 (ctypes) - no extra library, no polling: Windows calls us when it is clicked.
# ----------------------------------------------------------------------------
class TrayIcon:
    WM_TRAY = 0x8000 + 1

    def __init__(self, app):
        self.app = app
        self.ok = False
        self.events = []
        if not IS_WIN:
            return
        try:
            self._setup()
            self.ok = True
            app.root.after(500, self.poll)
        except Exception:
            log("tray: " + traceback.format_exc())

    def _setup(self):
        LRESULT = ctypes.c_ssize_t
        self.WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)

        class WNDCLASSW(ctypes.Structure):
            _fields_ = [("style", wt.UINT), ("lpfnWndProc", self.WNDPROC), ("cbClsExtra", ctypes.c_int),
                        ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
                        ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH), ("lpszMenuName", wt.LPCWSTR),
                        ("lpszClassName", wt.LPCWSTR)]

        class NOTIFYICONDATAW(ctypes.Structure):
            _fields_ = [("cbSize", wt.DWORD), ("hWnd", wt.HWND), ("uID", wt.UINT), ("uFlags", wt.UINT),
                        ("uCallbackMessage", wt.UINT), ("hIcon", wt.HICON), ("szTip", wt.WCHAR * 128),
                        ("dwState", wt.DWORD), ("dwStateMask", wt.DWORD), ("szInfo", wt.WCHAR * 256),
                        ("uVersion", wt.UINT), ("szInfoTitle", wt.WCHAR * 64), ("dwInfoFlags", wt.DWORD),
                        ("guidItem", ctypes.c_byte * 16), ("hBalloonIcon", wt.HICON)]
        self.NID = NOTIFYICONDATAW
        u = user32
        u.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
        u.DefWindowProcW.restype = LRESULT
        u.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
        u.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int,
                                      ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]
        u.CreateWindowExW.restype = wt.HWND
        u.LoadImageW.argtypes = [wt.HINSTANCE, wt.LPCWSTR, wt.UINT, ctypes.c_int, ctypes.c_int, wt.UINT]
        u.LoadImageW.restype = wt.HANDLE
        u.CreatePopupMenu.restype = wt.HMENU
        u.AppendMenuW.argtypes = [wt.HMENU, wt.UINT, ctypes.c_size_t, wt.LPCWSTR]
        u.TrackPopupMenu.argtypes = [wt.HMENU, wt.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.HWND,
                                     wt.LPVOID]
        u.DestroyMenu.argtypes = [wt.HMENU]
        u.SetForegroundWindow.argtypes = [wt.HWND]
        u.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
        u.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]
        u.RegisterWindowMessageW.argtypes = [wt.LPCWSTR]
        u.DestroyWindow.argtypes = [wt.HWND]
        self.shell = ctypes.WinDLL("shell32")
        self.shell.Shell_NotifyIconW.argtypes = [wt.DWORD, ctypes.c_void_p]
        kernel32.GetModuleHandleW.restype = wt.HMODULE
        hinst = kernel32.GetModuleHandleW(None)
        self._proc = self.WNDPROC(self._wndproc)          # keep a reference (called by Windows)
        wc = WNDCLASSW()
        wc.lpfnWndProc = self._proc
        wc.hInstance = hinst
        wc.lpszClassName = "TaskMasterTrayWindow"
        u.RegisterClassW(ctypes.byref(wc))
        self.hwnd = u.CreateWindowExW(0, "TaskMasterTrayWindow", "Task Master tray", 0, 0, 0, 0, 0,
                                      None, None, hinst, None)
        self.msg_taskbar = u.RegisterWindowMessageW("TaskbarCreated")
        sz = u.GetSystemMetrics(49)                          # SM_CXSMICON
        self.hicon = u.LoadImageW(None, asset("icon.ico"), 1, sz, sz, 0x10)  # IMAGE_ICON, LR_LOADFROMFILE
        self._add()

    def _nid(self, flags):
        n = self.NID()
        n.cbSize = ctypes.sizeof(self.NID)
        n.hWnd = self.hwnd
        n.uID = 1
        n.uFlags = flags
        n.uCallbackMessage = self.WM_TRAY
        n.hIcon = self.hicon
        n.szTip = self.tip()[:127]
        return n

    def tip(self):
        if self.app.locked:
            return f"{APP_NAME} \u2014 locked"
        try:
            return f"{APP_NAME} \u2014 {fmt_dur(self.app.active_today())} screen time today"
        except Exception:
            return APP_NAME

    def _add(self):
        n = self._nid(0x1 | 0x2 | 0x4)                       # NIF_MESSAGE | NIF_ICON | NIF_TIP
        self.shell.Shell_NotifyIconW(0, ctypes.byref(n))     # NIM_ADD

    def update_tip(self):
        if self.ok:
            n = self._nid(0x4)
            self.shell.Shell_NotifyIconW(1, ctypes.byref(n))  # NIM_MODIFY

    def remove(self):
        if self.ok:
            try:
                n = self._nid(0)
                self.shell.Shell_NotifyIconW(2, ctypes.byref(n))  # NIM_DELETE
                user32.DestroyWindow(self.hwnd)
            except Exception:
                pass
            self.ok = False

    def _wndproc(self, hwnd, msg, wp, lp):
        # Windows calls this in the middle of Tk's own message handling, so it must NOT touch Tk:
        # it only notes the click; Tk picks it up a moment later (see poll).
        try:
            if msg == self.WM_TRAY:
                ev = lp & 0xFFFF
                if ev == 0x0202:                             # left click: show / hide
                    self.events.append("left")
                elif ev in (0x0205, 0x007B):                 # right click: menu
                    self.events.append("right")
                    user32.SetForegroundWindow(hwnd)         # allowed now: lets our menu take focus
                return 0
            if msg == self.msg_taskbar:                      # Explorer restarted: put the icon back
                self._add()
                return 0
        except Exception:
            pass
        return user32.DefWindowProcW(hwnd, msg, wp, lp)

    def poll(self):
        """A tiny check 6x a second: just reads a list, no CPU worth measuring."""
        app = self.app
        while self.events:
            ev = self.events.pop(0)
            try:
                if ev == "left":
                    app.toggle_visible()
                else:
                    self.menu()
            except Exception:
                log("tray: " + traceback.format_exc())
        if self.ok:
            app.root.after(150, self.poll)

    def menu(self):
        app = self.app
        items = [("hide", "Hide widget" if app.visible else "Show widget", app.toggle_visible),
                 ("cal", "Calendar", app.open_calendar),
                 ("settings", "Settings", app.open_settings),
                 None,
                 ("update", "Check for updates", lambda: app.updater.check(True)),
                 ("refresh", "Restart Task Master", app.restart),
                 None,
                 ("power", "Exit Task Master", app.request_exit, RED)]
        x, y = app.root.winfo_pointerxy()
        m = PopupMenu(app, items, x - app.S(224), y)
        try:
            h = user32.GetParent(m.t.winfo_id()) or m.t.winfo_id()
            user32.SetForegroundWindow(wt.HWND(h))
            m.t.focus_force()
        except Exception:
            pass


class DevPanel:
    """Developer options (F9) for testing: unlock, remove the PIN, skip the PIN-reset wait, switch
    Focus lock off without the code test. Only opens when developer.md with the developer key is in
    the program folder (see developer_mode); normal installs never have it."""
    def __init__(self, app):
        self.app = app
        S = app.S
        t = self.t = Dialog(app.root)
        t.title("Task Master \u00b7 Developer")
        t.configure(bg=BG)
        dark_titlebar(t)
        t.resizable(False, False)
        t.attributes("-topmost", True)
        self.body = tk.Frame(t, bg=BG)
        self.body.pack(fill="both", expand=True, padx=S(26), pady=S(26))
        self._options()
        t.bind("<Escape>", lambda e: t.destroy())
        t.update_idletasks()
        self._center()
        t.lift()
        t.focus_force()
        t.grab_set()
        if IS_WIN and getattr(app, "my_hwnd", None):
            try:
                force_foreground(t.winfo_id())
            except Exception:
                pass

    def _center(self):
        t = self.t
        t.update_idletasks()
        w, h = t.winfo_reqwidth(), t.winfo_reqheight()
        t.geometry(f"{w}x{h}+{(t.winfo_screenwidth() - w) // 2}+{(t.winfo_screenheight() - h) // 2}")

    def _clear(self):
        for w in self.body.winfo_children():
            w.destroy()

    def _options(self):
        app, S = self.app, self.app.S
        self._clear()
        tk.Label(self.body, text="Developer options", font=F["h1"], fg=TXT, bg=BG).pack(anchor="w")
        tk.Label(self.body, text="For testing \u2014 developer.md is in the program folder.", font=F["small"], fg=SUB,
                 bg=BG).pack(anchor="w", pady=(S(2), S(14)))

        def action(label, desc, fn, danger=False):
            card = tk.Frame(self.body, bg=SURF)
            card.pack(fill="x", pady=S(5))
            left = tk.Frame(card, bg=SURF)
            left.pack(side="left", fill="x", expand=True, padx=S(14), pady=S(10))
            tk.Label(left, text=label, font=F["body"], fg=TXT, bg=SURF, anchor="w").pack(fill="x")
            tk.Label(left, text=desc, font=F["tiny"], fg=SUB, bg=SURF, anchor="w",
                     wraplength=S(300), justify="left").pack(fill="x")
            btn = tk.Label(card, text="Run", font=F["semi"], bg=RED if danger else SURF2,
                           fg="white" if danger else TXT, padx=S(16), pady=S(7), cursor="hand2")
            btn.pack(side="right", padx=S(12))
            btn.bind("<Button-1>", lambda e, fn=fn: self._run(fn))
            pillify(btn, RED if danger else SURF2, "#ff5a5a" if danger else HOVER, radius=S(8))

        action("Unlock now", "Open the app past the PIN lock right now.", self._do_unlock)
        action("Turn off PIN lock", "Remove the PIN completely (no lock screen any more).", self._do_nopin)
        action("Finish PIN-reset wait", "Skip the one-hour wait of a \u201cForgot your PIN?\u201d request now.",
               self._do_reset_now)
        action("Disable Focus lock", "Switch Focus lock off and stop the guardian \u2014 no code challenge.",
               self._do_nohard, danger=True)
        close = tk.Label(self.body, text="Close", font=F["semi"], bg=SURF2, fg=TXT, padx=S(18), pady=S(8),
                         cursor="hand2")
        close.pack(pady=(S(14), 0))
        close.bind("<Button-1>", lambda e: self.t.destroy())
        pillify(close, SURF2, HOVER, radius=S(8))
        self.ok = tk.Label(self.body, text="", font=F["tiny"], fg=GREEN, bg=BG)
        self.ok.pack(pady=(S(8), 0))
        self._center()

    def _run(self, fn):
        try:
            fn()
            self.ok.config(text="Done \u2714")
        except Exception:
            log("developer panel: " + traceback.format_exc())
            self.ok.config(text="Error (see log)", fg=RED)

    def _do_unlock(self):
        if self.app.locked:
            self.app.unlock()

    def _do_nopin(self):
        self.app.clear_pin_reset()
        self.app.set_cfg("pin", "")
        if self.app.locked:
            self.app.unlock()

    def _do_reset_now(self):
        if self.app.cfg.get("pin_reset_at"):
            self.app.set_cfg("pin_reset_at", time.time() - PIN_RESET_WAIT)
            self.app.pin_reset_tick()

    def _do_nohard(self):
        self.app.disable_hard_close()


class PinDialog:
    """Set, change or remove the PIN. mode: "set" | "change" | "remove"."""
    TEXT = {"set": ("Set a PIN", "Choose 4 digits. Your tasks and screen time stay hidden until it's typed.",
                    "Save PIN"),
            "change": ("Change your PIN", "Type your current PIN, then choose a new one.", "Change PIN"),
            "remove": ("Remove the PIN", "Type your current PIN to turn the PIN lock off.", "Remove PIN")}

    def __init__(self, app, mode="set", on_done=None):
        self.app, self.mode, self.on_done = app, mode, on_done
        S = app.S
        t = self.t = Dialog(app.root)
        t.title("Task Master \u00b7 PIN")
        t.configure(bg=BG)
        t.resizable(False, False)
        PAD = S(28)
        wrap = tk.Frame(t, bg=BG)
        wrap.pack(fill="both", expand=True, padx=PAD, pady=(S(24), PAD))
        lg = app.logo_img(40)
        if lg:
            self._lg = lg
            tk.Label(wrap, image=lg, bg=BG).pack()
        title, sub, action = self.TEXT[mode]
        tk.Label(wrap, text=title, font=F["h1"], fg=TXT, bg=BG).pack(pady=(S(8), S(2)))
        tk.Label(wrap, text=sub, font=F["small"], fg=SUB, bg=BG, wraplength=S(300),
                 justify="center").pack()
        self.entries = {}
        rows = {"set": [("new", "New PIN"), ("confirm", "Type it again")],
                "change": [("cur", "Current PIN"), ("new", "New PIN"), ("confirm", "Type it again")],
                "remove": [("cur", "Current PIN")]}[mode]
        big = tkfont.Font(font=F["h1"]); big.configure(size=16)
        vc = (t.register(lambda v: (v.isdigit() and len(v) <= 4) or v == ""), "%P")
        order = [k for k, _ in rows]
        for key, label in rows:
            tk.Label(wrap, text=label, font=F["tiny_b"], fg=SUB, bg=BG).pack(pady=(S(14), S(5)))
            holder, e = rounded_entry(wrap, app, S(170), BG, font=big, show="\u25cf", justify="center",
                                      validate="key", validatecommand=vc)
            holder.pack()
            self.entries[key] = e

            def typed(ev, key=key):
                if ev.keysym in ("Return", "KP_Enter", "Tab", "BackSpace"):
                    return
                if len(self.entries[key].get()) == 4:          # 4 digits: jump to the next box
                    k = order.index(key)
                    if k + 1 < len(order):
                        self.entries[order[k + 1]].focus_set()
                self.msg.config(text="")
            e.bind("<KeyRelease>", typed)
        self.msg = tk.Label(wrap, text="", font=F["small"], fg=RED, bg=BG)
        self.msg.pack(pady=(S(10), 0))
        br = tk.Frame(wrap, bg=BG)
        br.pack(fill="x", pady=(S(12), 0))
        danger = mode == "remove"
        fill, hot = (RED, "#ff6b6b") if danger else (BLUE, "#6a9dff")
        ok = tk.Label(br, text=action, font=F["semi"], bg=fill, fg="white", padx=S(22), pady=S(9),
                      cursor="hand2")
        ok.pack(side="right")
        ok.bind("<Button-1>", lambda e: self.save())
        pillify(ok, fill, hot, radius=S(9))
        no = tk.Label(br, text="Cancel", font=F["semi"], bg=SURF2, fg=TXT, padx=S(18), pady=S(9), cursor="hand2")
        no.pack(side="right", padx=S(8))
        no.bind("<Button-1>", lambda e: t.destroy())
        pillify(no, SURF2, HOVER, radius=S(9))
        rows and self.entries[rows[0][0]].focus_set()
        t.bind("<Return>", lambda e: self.save())
        t.bind("<KP_Enter>", lambda e: self.save())
        t.bind("<Escape>", lambda e: t.destroy())
        t.update_idletasks()
        w, h = max(t.winfo_reqwidth(), S(360)), t.winfo_reqheight()
        t.geometry(f"{w}x{h}+{(t.winfo_screenwidth() - w) // 2}+{(t.winfo_screenheight() - h) // 2}")
        t.lift(); t.focus_force(); t.grab_set()

    def _bad(self, key, text):
        self.msg.config(text=text)
        e = self.entries.get(key)
        if e:
            e.delete(0, "end")
            e.focus_set()

    def save(self):
        app = self.app
        vals = {k: e.get() for k, e in self.entries.items()}
        if self.mode in ("change", "remove"):
            if not pin_verify(vals["cur"], app.cfg.get("pin", "")):
                return self._bad("cur", "That's not your current PIN")
        if self.mode == "remove":
            app.set_cfg("pin", "")
        else:
            if len(vals.get("new", "")) != 4 or not vals["new"].isdigit():
                return self._bad("new", "The PIN must be 4 digits (0\u20139)")
            if vals["new"] != vals["confirm"]:
                return self._bad("confirm", "The two PINs don't match \u2014 type it again")
            app.set_cfg("pin", pin_hash(vals["new"]))
        self.t.grab_release(); self.t.destroy()
        if self.on_done:
            self.on_done()


class HardCloseAgree:
    """Shown before Focus lock is turned on. Must be agreed to each time."""
    def __init__(self, app, on_agree):
        self.app, self.on_agree = app, on_agree
        S = app.S
        t = self.t = Dialog(app.root)
        t.title("Task Master \u00b7 Focus lock")
        t.configure(bg=BG)
        dark_titlebar(t)
        t.resizable(False, False)
        pad = S(22)
        tk.Label(t, text="Turn on Focus lock?", font=F["h1"], fg=TXT, bg=BG).pack(anchor="w", padx=pad, pady=(pad, S(6)))
        body = ("Focus lock makes Task Master very hard to close, on purpose, so it keeps you on track.\n\n"
                "While it is on:\n"
                "\u2022  To close Task Master you must correctly type three separate 20-character codes. One "
                "mistake adds a 1-minute wait, and there is a 30-second wait between codes.\n"
                "\u2022  A second helper program, \u201cTask Master Guardian\u201d, runs in the background and "
                "re-opens Task Master if it is closed any other way \u2013 including from Task Manager.\n"
                "\u2022  \u201cStart with Windows\u201d stays on, so Task Master comes back after you restart the "
                "PC. Your own setting is put back when Focus lock is turned off.\n"
                "\u2022  The guardian is a normal, openly named program (not hidden or disguised). You can always "
                "stop everything by uninstalling Task Master, or with the recovery file described in the README.\n\n"
                "Turning Focus lock back OFF also needs the three-code test.")
        tk.Message(t, text=body, font=F["small"], fg=SUB, bg=BG, width=S(420), justify="left").pack(
            anchor="w", padx=pad)
        br = tk.Frame(t, bg=BG)
        br.pack(fill="x", padx=pad, pady=(S(16), pad))
        ok = tk.Label(br, text="I understand \u2013 turn it on", font=F["semi"], bg=AMBER, fg="#2a1a00",
                      padx=S(18), pady=S(8), cursor="hand2")
        ok.pack(side="right")
        ok.bind("<Button-1>", lambda e: self._go())
        pillify(ok, AMBER, "#ffb93a", radius=S(8))
        no = tk.Label(br, text="Cancel", font=F["semi"], bg=SURF2, fg=TXT, padx=S(16), pady=S(8), cursor="hand2")
        no.pack(side="right", padx=S(8))
        no.bind("<Button-1>", lambda e: t.destroy())
        pillify(no, SURF2, HOVER, radius=S(8))
        t.protocol("WM_DELETE_WINDOW", t.destroy)
        t.update_idletasks()
        w, h = t.winfo_reqwidth(), t.winfo_reqheight()
        t.geometry(f"+{(t.winfo_screenwidth() - w) // 2}+{max(10, (t.winfo_screenheight() - h) // 2 - S(20))}")
        t.lift(); t.focus_force(); t.grab_set()

    def _go(self):
        self.t.grab_release(); self.t.destroy()
        self.on_agree()


_HC_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789#$%&@?+*!="


class HardCloseChallenge:
    """To close (or disable Focus lock): type three 20-character codes correctly."""
    NEED = 3

    def __init__(self, app, on_pass, verb="close Task Master"):
        self.app, self.on_pass = app, on_pass
        S = app.S
        self.ok_count = 0
        self.code = ""
        t = self.t = Dialog(app.root)
        t.title("Task Master \u00b7 Focus lock")
        t.configure(bg=BG)
        dark_titlebar(t)
        t.resizable(False, False)
        t.attributes("-topmost", True)
        pad = S(22)
        tk.Label(t, text="Focus lock", font=F["h1"], fg=TXT, bg=BG).pack(anchor="w", padx=pad, pady=(pad, S(2)))
        self.head = tk.Label(t, text="", font=F["small"], fg=SUB, bg=BG)
        self.head.pack(anchor="w", padx=pad)
        self.verb = verb
        self.mono = tkfont.Font(family="Consolas", size=max(12, S(13)))
        self.codebox = tk.Label(t, text="", font=self.mono, fg=AMBER, bg=SURF2, padx=S(14), pady=S(10))
        self.codebox.pack(fill="x", padx=pad, pady=S(10))
        self.e1 = tk.Entry(t, font=self.mono, bg=SURF2, fg=TXT, insertbackground=TXT, relief="flat", justify="center")
        self.e1.pack(fill="x", padx=pad, ipady=S(5))
        tk.Label(t, text="Type the code, then type it again below", font=F["tiny"], fg=SUB, bg=BG).pack(
            anchor="w", padx=pad, pady=(S(6), 0))
        self.e2 = tk.Entry(t, font=self.mono, bg=SURF2, fg=TXT, insertbackground=TXT, relief="flat", justify="center")
        self.e2.pack(fill="x", padx=pad, pady=(S(4), 0), ipady=S(5))
        self.msg = tk.Label(t, text="", font=F["tiny"], fg=RED, bg=BG)
        self.msg.pack(anchor="w", padx=pad, pady=(S(6), 0))
        br = tk.Frame(t, bg=BG)
        br.pack(fill="x", padx=pad, pady=(S(10), pad))
        self.submit = tk.Label(br, text="Submit", font=F["semi"], bg=BLUE, fg="white", padx=S(20), pady=S(8),
                               cursor="hand2")
        self.submit.pack(side="right")
        self.submit.bind("<Button-1>", lambda e: self.check())
        pillify(self.submit, BLUE, "#6a9dff", radius=S(8))
        giveup = tk.Label(br, text="Keep it open", font=F["semi"], bg=SURF2, fg=TXT, padx=S(16), pady=S(8),
                          cursor="hand2")
        giveup.pack(side="right", padx=S(8))
        giveup.bind("<Button-1>", lambda e: t.destroy())
        pillify(giveup, SURF2, HOVER, radius=S(8))
        t.protocol("WM_DELETE_WINDOW", t.destroy)
        self.e2.bind("<Return>", lambda e: self.check())
        t.update_idletasks()
        w = max(S(420), t.winfo_reqwidth())
        t.geometry(f"{w}x{t.winfo_reqheight()}+{(t.winfo_screenwidth() - w) // 2}+"
                   f"{max(10, (t.winfo_screenheight() - t.winfo_reqheight()) // 2 - S(20))}")
        t.lift(); t.focus_force(); t.grab_set()
        self.new_round()

    def new_round(self):
        self.code = "".join(secrets.choice(_HC_ALPHABET) for _ in range(20))
        self.codebox.config(text=self.code)
        self.head.config(text=f"To {self.verb}, type this code correctly \u2014 "
                              f"{self.ok_count}/{self.NEED} done")
        for e in (self.e1, self.e2):
            e.config(state="normal"); e.delete(0, "end")
        self.e1.focus_set()
        self.submit.config(text="Submit")

    def _wait(self, secs, note):
        for e in (self.e1, self.e2):
            e.delete(0, "end"); e.config(state="disabled")
        self.codebox.config(text="\u2022" * 20)

        def tick(n):
            if not self.t.winfo_exists():
                return
            if n <= 0:
                self.msg.config(text=""); self.new_round(); return
            self.msg.config(text=f"{note} \u2014 wait {n}s", fg=SUB if note.startswith("Code") else RED)
            self.submit.config(text=f"{n}s")
            self.t.after(1000, lambda: tick(n - 1))
        tick(secs)

    def check(self):
        if self.e1["state"] == "disabled":
            return
        a, b = self.e1.get(), self.e2.get()
        if a == self.code and b == self.code:
            self.ok_count += 1
            if self.ok_count >= self.NEED:
                self.t.grab_release(); self.t.destroy(); self.on_pass(); return
            self._wait(30, "Code accepted")
        else:
            self.msg.config(text="Didn't match. A new code will appear.", fg=RED)
            self._wait(60, "Wrong")


# ----------------------------------------------------------------------------
# Main widget
# ----------------------------------------------------------------------------
class App:
    def __init__(self):
        self.cfg = load_cfg()
        self.store = Store()
        self.locked = False
        self.lock_frame = None
        self._pin_buf = ""
        self._quitting = False
        self._fs_glass = False
        self._json_sig = {}
        self.last_active = time.time()
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title(APP_NAME)
        self.root.report_callback_exception = lambda *a: log("".join(traceback.format_exception(*a)))
        self.sc = max(1.0, self.root.winfo_fpixels("1i") / 96.0)
        self.settings_win = None
        try:
            if IS_WIN:
                self.root.iconbitmap(default=asset("icon.ico"))     # every window gets the logo
            else:
                self.root.iconphoto(True, tk.PhotoImage(file=asset("logo_32.png")))
        except Exception:
            pass
        init_fonts(self.root)
        ensure_sounds()
        self.urlbook = UrlBook()
        self.web_open = set()          # expanded website folders
        self.tracker = Tracker(self)
        self.notifier = Notifier(self)
        self.cal_wins = []
        self._lifted = set()
        self.ticks = 0
        self.cur_day = dt.date.today()
        self.parent_hwnd = None
        self.rules = {}
        try:
            self.store.generate()
        except Exception:
            log(traceback.format_exc())
        self.build()
        # started by Windows with "Start minimized" on: stay in the tray until clicked
        start_hidden = IS_WIN and "--startup" in sys.argv and self.cfg.get("start_minimized", False)
        self.glass = None
        if GRAPHICS:
            try:
                self.root.attributes("-transparentcolor", KEY)
                self.root.after(200, lambda: set_acrylic(self.root, GLASS_TINT))
                self.glass = GlassBack(self.root, on_press=self.glass_press, on_drag=self.drag_move,
                                       on_release=self.drag_end, on_menu=self.menu,
                                       on_enter=lambda e: self.on_hover(e, True))
            except tk.TclError:
                log(traceback.format_exc())
        if self.cfg.get("pin"):
            self.lock(startup=True)                # cover data until the PIN is entered
        if not start_hidden:
            self.root.deiconify()
        self.root.update_idletasks()
        round_corners(self.root)
        self.root.after(300, self.apply_pin)
        if self.cfg.get("policy_accepted", 0) < POLICY_VERSION:
            self.root.after(600, lambda: WelcomeDialog(self))
        elif IS_WIN and bool(self.cfg.get("startup")) != startup_enabled():
            set_startup(bool(self.cfg.get("startup")))     # keep registry and setting in step
        self.gsync = GoogleSync(self)
        self.updater = Updater(self)
        self.update_avatar()
        self.visible = not start_hidden
        self.tray = TrayIcon(self)
        if start_hidden and not self.tray.ok:            # no tray icon -> never leave it invisible
            self.root.deiconify()
            self.visible = True
        if self.cfg.get("auto_update", True):
            self.root.after(90000 if "--startup" in sys.argv else 30000, lambda: self.updater.check(False))
        set_low_priority()
        self.root.protocol("WM_DELETE_WINDOW", self.request_exit)
        self.root.bind("<Key>", self._lock_keypress, add="+")    # PIN typing (window level)
        self.root.bind("<F9>", lambda e: self.open_dev(), add="+")   # developer options (only with developer.md)
        self.root.bind_all("<Button>", self._touch, add="+")
        self.root.bind_all("<Key>", self._touch, add="+")
        self.root.bind_all("<Motion>", self._touch, add="+")      # moving over the widget = active
        remove_old_guardian_startup()                   # 2.2.x entry: not used any more
        try:
            os.remove(GUARD_PAUSE)                      # a restart / update finished
        except OSError:
            pass
        if self.cfg.get("hard_close") and IS_WIN:
            for f in (GUARD_OFF, GUARD_PANIC):
                try:
                    os.remove(f)
                except OSError:
                    pass
            self._focus_startup(True)
            if not mutex_alive(GUARD_MUTEX):
                spawn_guardian()
        try:
            self.root.protocol("WM_SAVE_YOURSELF", self.quit)
        except tk.TclError:
            pass
        self.root.after(2000, self.loop)
        self.root.after(20000, self.save_json)
        # every window Task Master opens gets the screen-recording setting
        self.root.bind_class("Toplevel", "<Map>",
                             lambda e: e.widget is e.widget.winfo_toplevel() and
                             set_capture_hidden(e.widget, self.cfg.get("hide_capture")), add="+")
        # (secondary windows stay solid in Graphics mode, so they're always readable and in front)
        self.root.after(500, self.apply_capture)

    def S(self, v):
        return int(round(v * self.sc))

    # ---------- build ----------
    def build(self):
        r, S, c = self.root, self.S, self.cfg
        r.overrideredirect(True)
        r.configure(bg=BG)
        try:
            r.attributes("-alpha", c["alpha"])
        except tk.TclError:
            pass
        W, H = S(c["w"]), S(c["h"])
        x = c["x"] if c["x"] is not None else r.winfo_screenwidth() - W - S(40)
        y = c["y"] if c["y"] is not None else S(60)
        r.geometry(f"{W}x{H}+{x}+{y}")
        self.cv = tk.Canvas(r, bg=BG, highlightthickness=0, bd=0, width=W, height=H)
        self.cv.pack(fill="both", expand=True)
        self.bgshape = self.cv.create_rectangle(0, 0, W - 1, H - 1, fill=BG, outline="" if WIN11 or IS_WIN else BORDER)
        self.bgring = None
        if IS_WIN and not WIN11:                     # Windows 10: thin rounded border, matching the shape
            rr = win10_radius(r)
            self.bgring = round_rect(self.cv, 0, 0, W - 1, H - 1, rr, fill="", outline=BORDER)
        pad = S(10)
        self.inner = tk.Frame(self.cv, bg=BG)
        self.inner_win = self.cv.create_window(pad, pad, anchor="nw", window=self.inner,
                                               width=W - 2 * pad, height=H - 2 * pad)

        hd = tk.Frame(self.inner, bg=BG, cursor="fleur")
        hd.pack(fill="x", padx=S(8), pady=(S(4), S(4)))
        self.h_logo_img = self.logo_img(26)
        if self.h_logo_img:
            self.h_logo = tk.Label(hd, image=self.h_logo_img, bg=BG)
            self.h_logo.pack(side="left", padx=(0, S(8)), anchor="n", pady=(S(4), 0))
        left = tk.Frame(hd, bg=BG)
        left.pack(side="left")
        self.h_title = tk.Label(left, text="Today", font=F["h1"], fg=TXT, bg=BG)
        self.h_title.pack(anchor="w")
        self.h_date = tk.Label(left, text="", font=F["small"], fg=SUB, bg=BG)
        self.h_date.pack(anchor="w")
        right = tk.Frame(hd, bg=BG)
        right.pack(side="right", before=hd.winfo_children()[0])     # icons get their space first
        self.h_bar, self.h_right, self._hfonts = hd, right, {}
        hd.bind("<Configure>", lambda e: self.fit_header(), add="+")
        self.btn_more = self.icon_btn(right, "more", self.menu)
        self.btn_cal = self.icon_btn(right, "cal", self.open_calendar)
        self.btn_screen = self.icon_btn(right, "clock", lambda: self.set_view("screen"))
        self.btn_tasks = self.icon_btn(right, "list", lambda: self.set_view("tasks"))
        self.btn_tasks.bind("<Double-Button-1>", lambda e: self.sync_now())
        self.h_avatar = tk.Label(right, bg=BG, cursor="hand2", bd=0)
        self.h_avatar.bind("<Button-1>", lambda e: self.open_settings())
        self.h_signin = tk.Label(right, text="Sign in", font=F["tiny_b"], bg=BG, fg=TXT, padx=self.S(9),
                                 pady=self.S(3), cursor="hand2")
        self.h_signin.bind("<Button-1>", lambda e: (self.gsync.login(), self.open_settings()))
        pillify(self.h_signin, SURF2, HOVER)
        self.update_avatar()
        for w in (hd, left, self.h_title, self.h_date):
            w.bind("<ButtonPress-1>", self.drag_start)
            w.bind("<B1-Motion>", self.drag_move)
            w.bind("<ButtonRelease-1>", self.drag_end)

        self.body = tk.Frame(self.inner, bg=BG)
        self.body.pack(fill="both", expand=True)
        self.tasks_view = self.build_tasks_view(self.body)
        self.screen_view = tk.Frame(self.body, bg=BG)
        self.s_scroll = ScrollArea(self.screen_view, BG, step=S(20))
        self.s_scroll.pack(fill="both", expand=True)
        for w in (self.cv, self.inner, hd):
            w.bind("<Button-3>", lambda e: self.menu())
        r.bind("<Enter>", self.on_hover, add="+")
        r.bind("<Button-1>", lambda e: self.grab_focus(), add="+")
        self.set_view(c.get("view", "tasks"))

    def fit_header(self):
        """Shrink the header title a little when the icons / Sign in leave too little room, so it is
        never cut off (it used to show as "creen tim")."""
        try:
            hd = self.h_bar
            logo = self.h_logo.winfo_reqwidth() + self.S(8) if getattr(self, "h_logo", None) else 0
            avail = hd.winfo_width() - self.h_right.winfo_reqwidth() - logo - self.S(10)
            if avail <= 10:
                return
            text = self.h_title.cget("text")
            fam = F["h1"][0]
            pick = None
            for size in (15, 14, 13, 12, 11, 10):
                f = self._hfonts.get(size)
                if f is None:
                    f = self._hfonts[size] = tkfont.Font(family=fam, size=size)
                pick = f
                if f.measure(text) <= avail:
                    break
            if str(self.h_title.cget("font")) != str(pick):
                self.h_title.config(font=pick)
        except (tk.TclError, AttributeError):
            pass

    def icon_btn(self, parent, name, cmd):
        # In Graphics mode the gaps around an icon are see-through (click-through), so give each icon a
        # solid glass pill: the whole button area is then clickable, not just the glyph strokes.
        base = SURF2 if GRAPHICS else BG
        l = tk.Label(parent, text=G(name), font=F["icon"], fg=TXT if GRAPHICS else SUB, bg=BG, cursor="hand2",
                     padx=self.S(7), pady=self.S(6))
        l.pack(side="right", padx=self.S(2) if GRAPHICS else 1)
        l.bind("<Button-1>", lambda e: cmd())
        pillify(l, base, HOVER if GRAPHICS else SURF, fg_hover=TXT, radius=self.S(9))
        return l

    def build_tasks_view(self, parent):
        S = self.S
        f = tk.Frame(parent, bg=BG)
        strip = tk.Frame(f, bg=BG)
        strip.pack(fill="x", padx=S(8), pady=(S(4), S(5)))
        self.t_prog = tk.Label(strip, text="", font=F["small_b"], fg=TXT, bg=BG)
        self.t_prog.pack(side="left")
        self.t_active = tk.Label(strip, text="", font=F["small"], fg=SUB, bg=BG)
        self.t_active.pack(side="right")
        self.t_bar = tk.Canvas(f, height=S(4), bg=BG, highlightthickness=0)
        self.t_bar.pack(fill="x", padx=S(8))
        self.t_bar.bind("<Configure>", lambda e: (getattr(self.t_bar, "_sz", None) != (e.width, e.height)
                                                  and (setattr(self.t_bar, "_sz", (e.width, e.height)),
                                                       self.draw_bar())))
        self.t_frac = 0.0
        self.t_scroll = ScrollArea(f, BG, step=S(20))
        self.t_scroll.pack(fill="both", expand=True, pady=(S(8), S(6)))

        add = tk.Label(f, text="+   Add task", font=F["semi"], bg=SURF, fg=TXT, pady=S(9), cursor="hand2")
        add.pack(fill="x", padx=S(6), pady=(0, S(6)))
        add.bind("<Button-1>", lambda e: self.open_add())
        pillify(add, SURF2 if GRAPHICS else SURF, HOVER, radius=S(10), stretch=True)
        # screen time summary card (click -> full Screen time view)
        card = self.t_card = tk.Frame(f, bg=SURF, cursor="hand2")
        if GLASS_EDGE:
            card.config(highlightthickness=1, highlightbackground=GLASS_EDGE, highlightcolor=GLASS_EDGE)
        if self.cfg.get("show_screen_card", True):
            card.pack(fill="x", padx=S(6), pady=(0, S(6)))
        left = tk.Frame(card, bg=SURF)
        left.pack(side="left", fill="y", padx=(S(12), 0), pady=S(9))
        l0 = tk.Label(left, text="SCREEN TIME TODAY", font=F["tiny_b"], fg=DIM, bg=SURF, anchor="w")
        l0.pack(anchor="w")
        self.tc_total = tk.Label(left, text="0m", font=F["h1"], fg=TXT, bg=SURF, anchor="w")
        self.tc_total.pack(anchor="w")
        self.tc_sub = tk.Label(left, text="", font=F["tiny"], fg=SUB, bg=SURF, anchor="w")
        self.tc_sub.pack(anchor="w")
        self.tc_chart = tk.Canvas(card, width=S(128), height=S(52), bg=SURF, highlightthickness=0)
        self.tc_chart.pack(side="right", padx=S(12), pady=S(9))
        cws = [card, left, l0, self.tc_total, self.tc_sub, self.tc_chart]
        for w in cws:
            w.bind("<Button-1>", lambda e: self.set_view("screen"))
            w.bind("<Enter>", lambda e: [x.config(bg=HOVER) for x in cws])
            w.bind("<Leave>", lambda e: [x.config(bg=SURF) for x in cws])

        return f

    def draw_bar(self):
        c = self.t_bar
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        c.create_rectangle(0, 0, w, h, fill=SURF2, outline="")
        if self.t_frac > 0:
            c.create_rectangle(0, 0, max(h, w * self.t_frac), h, fill=GREEN, outline="")

    # ---------- views ----------
    def set_view(self, v):
        self.cfg["view"] = v
        self.tasks_view.pack_forget()
        self.screen_view.pack_forget()
        (self.tasks_view if v == "tasks" else self.screen_view).pack(fill="both", expand=True)
        self.btn_tasks.base_fg = BLUE if v == "tasks" else SUB
        self.btn_screen.base_fg = BLUE if v == "screen" else SUB
        self.btn_tasks.config(fg=self.btn_tasks.base_fg)
        self.btn_screen.config(fg=self.btn_screen.base_fg)
        self.h_title.config(text="Today" if v == "tasks" else "Screen time")
        self.root.after_idle(self.fit_header)
        save_cfg(self.cfg)
        self.refresh_view()

    def refresh_view(self):
        if not self.rules:
            self.rules = {r["id"]: r for r in self.store.rules()}
        d = dt.date.today()
        self.h_date.config(text=f"{d:%a}, {d:%b} {d.day}")
        try:
            if self.cfg["view"] == "tasks":
                self.refresh_tasks()
            else:
                self.refresh_screen()
        except Exception:
            log(traceback.format_exc())

    def refresh_all(self):
        self.rules = {r["id"]: r for r in self.store.rules()}
        self.refresh_view()
        for w in list(self.cal_wins):
            try:
                w.refresh()
            except tk.TclError:
                self.cal_wins.remove(w)

    def active_today(self):
        day = dt.date.today().strftime("%Y-%m-%d")
        return self.store.day_row(day)["active_secs"] + self.tracker.unflushed_active(day)

    def section(self, parent, text, bg=BG, top=10):
        tk.Label(parent, text=text.upper(), font=F["tiny_b"], fg=DIM, bg=bg, anchor="w").pack(
            fill="x", padx=self.S(8), pady=(self.S(top), self.S(3)))

    def refresh_tasks(self, force=False):
        S = self.S
        sa = self.t_scroll
        now = time.time()
        t0 = date_ts(dt.date.today())
        today = self.store.tasks_range(t0, t0 + 86400)
        # Bucket list: tasks from earlier days that were never done (last 30 days)
        missed = [t for t in self.store.tasks_range(t0 - 30 * 86400, t0) if not t["done"]]
        sig = (t0, int(now // 60), self.cfg.get("bucket_open", True), len(self.rules),
               tuple((t["id"], t["title"], t["done"], t["start_ts"], t["end_ts"], t.get("all_day"))
                     for t in today + missed))
        if not force and sig == getattr(self, "_tasks_sig", None):
            return                                   # nothing on screen would change: skip the redraw
        self._tasks_sig = sig
        sa.clear()
        if missed:
            open_ = self.cfg.get("bucket_open", True)
            hd = tk.Frame(sa.inner, bg=BG, cursor="hand2")
            hd.pack(fill="x", padx=S(4), pady=(S(2), S(4)))
            img = aa_shape(S(300), S(34), S(9), "#2a1517", BG)
            box = tk.Label(hd, image=img, bg=BG, bd=0)
            box.pack(fill="x")
            box.bind("<Configure>", lambda e, b=box: b.config(image=aa_shape(max(10, e.width), S(34), S(9),
                                                                               "#2a1517", BG)))
            arrow = tk.Label(box, text="\u25be" if open_ else "\u25b8", font=F["small"], fg="#ff8a8a", bg="#2a1517")
            arrow.place(x=S(12), rely=0.5, anchor="w")
            lab = tk.Label(box, text="Bucket list", font=F["semi"], fg="#ff8a8a", bg="#2a1517")
            lab.place(x=S(30), rely=0.5, anchor="w")
            cnt = tk.Label(box, text=f"{len(missed)} missed", font=F["small_b"], fg="#ffb4b4", bg="#2a1517")
            cnt.place(relx=1.0, x=-S(12), rely=0.5, anchor="e")
            for w in (hd, box, arrow, lab, cnt):
                w.bind("<Button-1>", lambda e: (self.set_cfg("bucket_open", not self.cfg.get("bucket_open", True)),
                                                self.refresh_tasks(force=True)))
            if open_:
                for t in reversed(missed):
                    self.task_row(sa.inner, t, now, show_date=True, bg="#1f1416", bucket=True)
        self.section(sa.inner, "Today", top=2 if not missed else 10)
        if not today:
            tk.Label(sa.inner, text="Nothing planned yet.\nAdd a task and own your day.", font=F["small"],
                     fg=DIM, bg=BG, justify="left").pack(anchor="w", padx=S(8), pady=S(6))
        for t in today:
            self.task_row(sa.inner, t, now)
        sa.commit()
        n = len(today)
        done = sum(1 for t in today if t["done"])
        ontime = sum(1 for t in today if t["done"] and t["done_ts"] and t["done_ts"] <= t["end_ts"])
        self.t_prog.config(text=f"{done}/{n} done" + (f"   \u2605 {ontime} on time" if ontime else ""))
        self.t_active.config(text=f"Active {fmt_dur(self.active_today())}")
        self.t_frac = done / n if n else 0.0
        self.draw_bar()
        self.update_card()

    def update_card(self):
        S = self.S
        if not self.t_card.winfo_ismapped() and not self.cfg.get("show_screen_card", True):
            return
        self.tracker.flush()
        day = dt.date.today().strftime("%Y-%m-%d")
        row = self.store.day_row(day)
        active = max(0, row["active_secs"])
        self.tc_total.config(text=fmt_dur(active))
        top = self.store.top_apps(day, 1)
        idle = max(0, row["on_secs"] - active - row["busy_secs"])
        self.tc_sub.config(text=(f"Top: {top[0][0][:16]} \u00b7 {fmt_dur(top[0][1])}" if top else "Tracking\u2026")
                           + f"   Idle {fmt_dur(idle)}")
        hours = self.store.hourly(day)
        c = self.tc_chart
        c.delete("all")
        w, h = S(128), S(52)
        mx = max(max(hours), 900)
        bw = w / 24
        cur = dt.datetime.now().hour
        base = h - S(14)
        for i, v in enumerate(hours):
            bh = (v / mx) * (base - 2)
            x0 = i * bw + 0.5
            c.create_rectangle(x0, base - max(bh, 1.5 if v else 0), x0 + bw - 1.5, base,
                               fill=BLUE if i == cur else "#3a4352", outline="")
        c.create_line(0, base, w, base, fill=SURF2)
        for i, lab in ((0, "12a"), (6, "6a"), (12, "12p"), (18, "6p")):
            c.create_text(i * bw, h - S(6), text=lab, fill=DIM, font=F["tiny"], anchor="w")

    def task_row(self, parent, t, now, show_date=False, bg=SURF, on_bg=BG, bucket=False):
        S = self.S
        done = bool(t["done"])
        st, en = t["start_ts"], t["end_ts"]
        ad = bool(t.get("all_day"))
        if done:
            color, chip = GREEN, ("On time" if (t["done_ts"] or 0) <= en else "Done")
        elif ad and now <= en:
            color, chip = SUB, ""
        elif now > en:
            color, chip = RED, "Late"
        elif st <= now <= en:
            color, chip = BLUE, f"Now \u00b7 {fmt_left(en - now)} left"
        else:
            color, chip = SUB, (f"in {fmt_left(st - now)}" if st - now < 12 * 3600 else "")
        row = tk.Frame(parent, bg=bg, cursor="hand2")
        if GLASS_EDGE and bg == KEY:
            row.config(highlightthickness=1, highlightbackground=GLASS_EDGE, highlightcolor=GLASS_EDGE)
        row.pack(fill="x", padx=S(4), pady=S(3))
        live = (not done) and st <= now <= en and not t.get("all_day")
        tk.Frame(row, bg=RED if bucket else (BLUE if live else bg), width=S(3)).pack(side="left", fill="y")
        if bucket:                       # missed task: quick actions on the right
            acts = tk.Frame(row, bg=bg)
            acts.pack(side="right", padx=(0, S(6)))
            for g_, tip, fn in (("cal", "Pick a new time", lambda: self.reschedule(t["id"])),
                                ("delete", "Delete", lambda: self.delete_task(t["id"], "one"))):
                b = tk.Label(acts, text=G(g_), font=F["icon_s"], fg=SUB, bg=bg, padx=S(7), pady=S(5),
                             cursor="hand2")
                b.pack(side="left")
                b.bind("<Button-1>", lambda e, fn=fn: fn())
                pillify(b, bg, HOVER, fg_hover=RED if g_ == "delete" else TXT, radius=S(7))
        sz = S(22)
        ring_col = color if color != SUB else "#566070"

        def cb_img(b):
            if done:
                return aa_shape(sz, sz, sz / 2, GREEN, b, check=True)
            return aa_shape(sz, sz, sz / 2, None, b, ring=ring_col, ring_w=max(1.8, S(2)))
        cb = tk.Label(row, image=cb_img(bg), bg=bg, bd=0, cursor="hand2")
        cb._img = cb_img
        cb.pack(side="left", padx=(S(9), S(9)), pady=S(10), anchor="n")
        txt = tk.Frame(row, bg=bg)
        txt.pack(side="left", fill="x", expand=True, pady=S(7))
        title = tk.Label(txt, text=t["title"], font=F["strike"] if done else F["body"],
                         fg=SUB if done else ("#ff8a8a" if bucket else TXT), bg=bg, anchor="w", justify="left",
                         wraplength=S(self.cfg["w"] - (190 if bucket else 120)))
        title.pack(fill="x")
        sub = tk.Frame(txt, bg=bg)
        sub.pack(fill="x")
        when = "Anytime today" if ad and dt.date.fromtimestamp(st) == dt.date.today() else \
            ("Anytime" if ad else f"{fmt_time(st)} \u2013 {fmt_time(en)}")
        if show_date:
            d = dt.date.fromtimestamp(st)
            when = f"{d:%b} {d.day} \u00b7 " + when
        l1 = tk.Label(sub, text=when, font=F["small"], fg=SUB, bg=bg)
        l1.pack(side="left")
        widgets = [row, cb, txt, title, sub, l1]
        if chip:
            l2 = tk.Label(sub, text="   " + chip, font=F["small_b"], fg=color, bg=bg)
            l2.pack(side="left")
            widgets.append(l2)
        r = self.rules.get(t.get("rec_id")) if t.get("rec_id") else None
        if r:
            l3 = tk.Label(sub, text="   " + G("repeat") + " " + describe_rule(r["kind"], r["mask"], r["mday"], True),
                          font=F["tiny"] if not ICON_FONT else F["tiny"], fg=DIM, bg=bg)
            l3.pack(side="left")
            widgets.append(l3)
        tid = t["id"]
        cb.bind("<Button-1>", lambda e: self.toggle_done(tid, cb))

        def hover(on):
            if not on:
                try:
                    x, y = self.root.winfo_pointerxy()
                    w = self.root.winfo_containing(x, y)
                except (KeyError, tk.TclError):
                    w = None
                while w is not None:
                    if w is row:
                        return
                    w = w.master
            for w in widgets:
                try:
                    w.config(bg=HOVER if on else bg)
                    if w is cb:
                        cb.config(image=cb._img(HOVER if on else bg))
                except tk.TclError:
                    pass
        for w in widgets:
            w.bind("<Enter>", lambda e: hover(True), add="+")
            w.bind("<Leave>", lambda e: hover(False), add="+")
            w.bind("<Button-3>", lambda e: self.row_menu(tid))
            if w is not cb:
                w.bind("<Double-Button-1>", lambda e: self.edit_task(tid))
        return row

    def row_menu(self, tid):
        t = self.store.get_task(tid)
        items = [("edit", "Edit", lambda: self.edit_task(tid))]
        if t:
            items.append(("check", "Mark as not done" if t["done"] else "Mark as done",
                          lambda: self.toggle_done(tid, None)))
        items.append(None)
        if t and t.get("rec_id"):
            items += [("delete", "Delete only this one", lambda: self.delete_task(tid, "one"), RED),
                      ("delete", "Delete this & all future", lambda: self.delete_task(tid, "future"), RED)]
        else:
            items.append(("delete", "Delete", lambda: self.delete_task(tid), RED))
        x, y = self.root.winfo_pointerxy()
        PopupMenu(self, items, x, y)

    def reschedule(self, tid):
        """Open the task with today's date picked, so you only choose a new time (or another day)."""
        t = self.store.get_task(tid)
        if not t:
            return
        d = TaskDialog(self, task=t)
        try:
            d.grid.select(dt.date.today())
            d.toggle_grid(False)
            d.set_date(dt.date.today())
            if d.rule:
                d.set_scope("one")
        except Exception:
            pass

    def end_rule(self, rid, occ, keep_id=None):
        """Stop a repeating task from `occ` (YYYY-MM-DD) onward. Past ones stay as history."""
        r = self.store.get_rule(rid)
        self.store.delete_future_occ(rid, occ, keep_id)
        if not r:
            return
        prev = (dt.date.fromisoformat(occ) - dt.timedelta(days=1)).isoformat()
        if prev < r["start_date"]:
            self.store.delete_rule(rid)
        else:
            self.store.update_rule(rid, until_date=prev)

    def delete_task(self, tid, mode="one"):
        t = self.store.get_task(tid)
        if not t:
            return
        if t.get("rec_id") and mode == "future":
            self.end_rule(t["rec_id"], t["occ_date"])
            self.store.delete_task(tid)
        else:
            if t.get("rec_id"):
                self.store.add_skip(t["rec_id"], t["occ_date"])   # so it isn't re-created
            self.store.delete_task(tid)
        self.refresh_all()                                    # Google Calendar follows on the next sync

    def edit_task(self, tid):
        t = self.store.get_task(tid)
        if t:
            TaskDialog(self, task=t)

    def toggle_done(self, tid, widget):
        t = self.store.get_task(tid)
        if not t:
            return
        new = not t["done"]
        self.store.set_done(tid, new)
        if new:
            if time.time() <= t["end_ts"]:
                self.play("chime")
                try:
                    w = widget or self.inner
                    confetti(self, w.winfo_rootx() + w.winfo_width() // 2,
                             w.winfo_rooty() + w.winfo_height() // 2)
                except tk.TclError:
                    pass
            else:
                self.play("ping")
        self.refresh_all()

    # what you're doing right now (Tracker.state) -> label, colour
    STATE_LOOK = {"active": ("Using now", BLUE), "media": ("Watching now", PURPLE),
                  "busy": ("PC working alone", AMBER), "away": ("Away", "#6b7383")}

    def update_state_pill(self):
        """Cheap: only re-colours the small "now" pill when the state changed (called every 2 s)."""
        lbl = getattr(self, "s_state", None)
        st = self.tracker.state
        if lbl is None or getattr(self, "_pill_state", None) == st:
            return
        try:
            if not lbl.winfo_exists():
                return
            text, col = self.STATE_LOOK.get(st, self.STATE_LOOK["away"])
            lbl.config(text="\u25cf " + text, fg=col, image="", padx=self.S(9), pady=self.S(3))
            lbl.base_fg = col
            pillify(lbl, SURF, SURF)                     # rounded pill sized to the new text
            self._pill_state = st
        except tk.TclError:
            pass

    def refresh_screen(self, force=False):
        S = self.S
        self.tracker.flush()
        day = dt.date.today().strftime("%Y-%m-%d")
        row = self.store.day_row(day)
        active, on = max(0, row["active_secs"]), max(0, row["on_secs"])
        media, busy = min(row["media_secs"], active), row["busy_secs"]
        using = max(0.0, active - media)
        idle = max(0.0, on - active - busy)
        # nothing on screen would change (e.g. you're away): skip the rebuild entirely
        sig = (day, int(active // 20), int(on // 60), int(busy // 30), tuple(sorted(self.web_open)),
               self.cfg.get("all_apps", False), self.cfg.get("all_sites", False), int(time.time() // 900))
        if not force and sig == getattr(self, "_screen_sig", None):
            return
        self._screen_sig = sig
        sa = self.s_scroll
        sa.clear()
        inner = sa.inner
        cw = S(self.cfg["w"]) - S(20) - S(20)
        C_USE, C_WATCH, C_BUSY, C_IDLE = BLUE, PURPLE, AMBER, "#3a4352"

        # ---- headline: total + what you're doing now
        top = tk.Frame(inner, bg=BG)
        top.pack(fill="x", padx=S(8))
        tk.Label(top, text=fmt_dur(active), font=F["big"], fg=TXT, bg=BG).pack(side="left")
        self.s_state = tk.Label(top, text="", font=F["tiny_b"], bg=BG, padx=S(9), pady=S(3))
        self.s_state.pack(side="right", anchor="center")
        self._pill_state = None
        self.update_state_pill()
        yday = self.store.day_row((dt.date.today() - dt.timedelta(days=1)).isoformat())["active_secs"]
        diff = active - max(0, yday)
        if yday >= 600 and abs(diff) >= 300:
            cmp_ = f"  \u00b7  {fmt_dur(abs(diff))} {'more' if diff > 0 else 'less'} than yesterday"
        else:
            cmp_ = ""
        tk.Label(inner, text="Screen time today" + cmp_, font=F["small"], fg=SUB, bg=BG).pack(anchor="w",
                                                                                             padx=S(8))

        # ---- where the day went: one bar + a plain-language legend
        parts = [(using, C_USE, "Using", "keyboard & mouse"),
                 (media, C_WATCH, "Watching", "video, call or game"),
                 (busy, C_BUSY, "PC alone", "downloads, rendering \u00b7 not counted"),
                 (idle, C_IDLE, "Idle", "PC on, nobody using it")]
        bar = tk.Canvas(inner, width=cw, height=S(10), bg=BG, highlightthickness=0)
        bar.pack(padx=S(8), pady=(S(12), S(6)), anchor="w")
        tot = sum(p[0] for p in parts)
        if tot <= 0:
            bar.create_rectangle(0, 0, cw, S(10), fill=SURF2, outline="")
        else:
            x = 0.0
            shown = [p for p in parts if p[0] / tot * cw >= 1]
            for k, (v, col, _, _) in enumerate(shown):
                wv = v / tot * cw
                bar.create_rectangle(x, 0, x + wv - (S(2) if k < len(shown) - 1 else 0), S(10), fill=col,
                                     outline="")
                x += wv
        for v, col, name, hint in parts:
            if name in ("Watching", "PC alone") and v < 60:
                continue                                   # keep it short when there's nothing to say
            lr = tk.Frame(inner, bg=BG)
            lr.pack(fill="x", padx=S(8), pady=S(1))
            tk.Label(lr, text="\u25cf", font=F["small"], fg=col, bg=BG).pack(side="left")
            tk.Label(lr, text=name, font=F["small_b"], fg=TXT, bg=BG).pack(side="left", padx=(S(4), 0))
            tk.Label(lr, text=hint, font=F["tiny"], fg=DIM, bg=BG).pack(side="left", padx=(S(6), 0))
            tk.Label(lr, text=fmt_dur(v), font=F["small_b"], fg=TXT if name != "Idle" else SUB,
                     bg=BG).pack(side="right")

        cards = tk.Frame(inner, bg=BG)
        cards.pack(fill="x", padx=S(5), pady=(S(10), 0))
        for label, val in (("PC on", fmt_dur(on)),
                           ("Started", fmt_time(row["first_ts"]) if row["first_ts"] else "\u2013"),
                           ("Last used", fmt_time(row["last_ts"]) if row["last_ts"] else "\u2013")):
            fr = tk.Frame(cards, bg=SURF)
            fr.pack(side="left", fill="x", expand=True, padx=S(3))
            tk.Label(fr, text=val, font=F["semi"], fg=TXT, bg=SURF).pack(anchor="w", padx=S(10), pady=(S(7), 0))
            tk.Label(fr, text=label, font=F["tiny"], fg=SUB, bg=SURF).pack(anchor="w", padx=S(10), pady=(0, S(7)))

        # ---- by hour (stacked: using / watching); point at a bar to see its numbers
        hours = self.store.hourly(day)
        hmedia, hbusy = self.store.hour_states(day)
        hd = tk.Frame(inner, bg=BG)
        hd.pack(fill="x", padx=S(8), pady=(S(14), S(3)))
        tk.Label(hd, text="BY HOUR", font=F["tiny_b"], fg=DIM, bg=BG).pack(side="left")
        tip = tk.Label(hd, text="point at a bar", font=F["tiny"], fg=DIM, bg=BG)
        tip.pack(side="right")
        chh = S(62)
        hc = tk.Canvas(inner, width=cw, height=chh + S(16), bg=BG, highlightthickness=0)
        hc.pack(padx=S(8), anchor="w")
        mx = max(max(hours), 600)
        bw = cw / 24
        cur = dt.datetime.now().hour
        for i, v in enumerate(hours):
            if v <= 0:
                continue
            wv = min(hmedia[i], v)
            x0, x1 = i * bw + 1, i * bw + bw - 1
            h_all = max(2, v / mx * chh)
            h_w = h_all * (wv / v) if v else 0
            hc.create_rectangle(x0, chh - h_all, x1, chh - h_w, fill=C_USE, outline="")
            if h_w >= 1:
                hc.create_rectangle(x0, chh - h_w, x1, chh, fill=C_WATCH, outline="")
        hc.create_line(0, chh, cw, chh, fill=SURF2)
        for i, lab in ((0, "12a"), (6, "6a"), (12, "12p"), (18, "6p")):
            hc.create_text(i * bw + 1, chh + S(8), text=lab, fill=DIM, font=F["tiny"], anchor="w")
        hc.create_text(cur * bw + bw / 2, chh + S(8), text="\u25b2", fill=TXT, font=F["tiny"])

        def hour_tip(e):
            i = max(0, min(23, int(e.x // bw)))
            a = dt.time(i).strftime("%I %p").lstrip("0")
            b = dt.time((i + 1) % 24).strftime("%I %p").lstrip("0")
            extra = []
            if hmedia[i] >= 60:
                extra.append(f"{fmt_dur(hmedia[i])} watching")
            if hbusy[i] >= 60:
                extra.append(f"PC alone {fmt_dur(hbusy[i])}")
            tip.config(text=f"{a}\u2013{b}:  {fmt_dur(hours[i])}" + (f"  ({', '.join(extra)})" if extra else ""),
                       fg=TXT)
        hc.bind("<Motion>", hour_tip)
        hc.bind("<Leave>", lambda e: tip.config(text="point at a bar", fg=DIM))

        def bar_rows(items, colors, kind):
            mxv = max((s for _, s in items), default=1) or 1
            for k, (name, secs) in enumerate(items):
                fr = tk.Frame(inner, bg=BG, cursor="hand2")
                fr.pack(fill="x", padx=S(4), pady=S(1))
                top = tk.Frame(fr, bg=BG)
                top.pack(fill="x", padx=S(4), pady=(S(3), 0))
                nm = name if len(name) <= 28 else name[:27] + "\u2026"
                l1 = tk.Label(top, text=nm, font=F["body"], fg=TXT, bg=BG)
                l1.pack(side="left")
                l3 = tk.Label(top, text=G("right"), font=F["icon_s"], fg=DIM, bg=BG)
                l3.pack(side="right", padx=(S(4), 0))
                pct = f"{secs / active * 100:.0f}%  " if active and secs / active >= 0.01 else ""
                l2 = tk.Label(top, text=pct + (fmt_dur_s(secs) if secs < 3600 else fmt_dur(secs)), font=F["small"],
                              fg=SUB, bg=BG)
                l2.pack(side="right")
                bc = tk.Canvas(fr, height=S(5), bg=BG, highlightthickness=0)
                bc.pack(fill="x", padx=S(4), pady=(S(3), S(3)))
                col = colors[k % len(colors)]

                def draw(e, bc=bc, frac=secs / mxv, col=col):
                    if getattr(bc, '_sz', None) == (e.width, e.height):
                        return
                    bc._sz = (e.width, e.height)
                    bc.delete("all")
                    bc.create_rectangle(0, 0, e.width, e.height, fill=SURF2, outline="")
                    bc.create_rectangle(0, 0, max(e.height, e.width * frac), e.height, fill=col, outline="")
                bc.bind("<Configure>", draw)
                ws = [fr, top, l1, l2, l3]
                for w in ws:
                    w.bind("<Button-1>", lambda e, n=name: DetailWin(self, kind, n, day))
                    w.bind("<Enter>", lambda e, ws=ws: [x.config(bg=SURF) for x in ws])
                    w.bind("<Leave>", lambda e, ws=ws: [x.config(bg=BG) for x in ws])

        def more_link(key, n_hidden, what):
            on_ = self.cfg.get(key, False)
            l = tk.Label(inner, text=("Show less \u25b4" if on_ else f"Show all  \u00b7  {n_hidden} more {what} \u25be"),
                         font=F["tiny_b"], fg=BLUE, bg=BG, cursor="hand2")
            l.pack(anchor="w", padx=S(8), pady=(S(2), 0))
            l.bind("<Button-1>", lambda e: (self.set_cfg(key, not on_), self.refresh_screen(force=True)))

        TOP_N = 6
        self.section(inner, "Apps  \u00b7  click one for full details", top=14)
        apps = self.store.top_apps(day)
        if apps:
            bar_rows(apps if self.cfg.get("all_apps") else apps[:TOP_N], PALETTE, "app")
            if len(apps) > TOP_N:
                more_link("all_apps", len(apps) - TOP_N, "apps")
        else:
            tk.Label(inner, text="Collecting\u2026 use your PC for a minute.", font=F["small"], fg=DIM,
                     bg=BG).pack(anchor="w", padx=S(8))
        self.section(inner, "Websites  \u00b7  \u25b8 open folder  \u00b7  \u203a details", top=14)
        tree = web_tree(web_sessions(self, day))
        if tree:
            self.web_rows(inner, tree if self.cfg.get("all_sites") else tree[:TOP_N], day)
            if len(tree) > TOP_N:
                more_link("all_sites", len(tree) - TOP_N, "sites")
        else:
            tk.Label(inner, text="No browser time yet.", font=F["small"], fg=DIM, bg=BG).pack(anchor="w",
                                                                                            padx=S(8))
        # ---- last 7 days (stacked using / watching) + daily average
        days = [(dt.date.today() - dt.timedelta(days=6 - i)) for i in range(7)]
        wk = self.store.week_states([d.strftime("%Y-%m-%d") for d in days])
        used = [v for v, _ in wk[:-1] if v > 0]
        hd = tk.Frame(inner, bg=BG)
        hd.pack(fill="x", padx=S(8), pady=(S(14), S(3)))
        tk.Label(hd, text="LAST 7 DAYS", font=F["tiny_b"], fg=DIM, bg=BG).pack(side="left")
        if used:
            tk.Label(hd, text=f"avg {fmt_dur(sum(used) / len(used))} a day", font=F["tiny"], fg=SUB,
                     bg=BG).pack(side="right")
        self._screen_inner = inner
        wc = tk.Canvas(inner, width=cw, height=S(96), bg=BG, highlightthickness=0)
        wc.pack(padx=S(8), pady=(0, S(10)), anchor="w")
        mxw = max(max(v for v, _ in wk), 3600)
        slot = cw / 7
        bh_max = S(58)
        base = S(14) + bh_max
        for i, (d, (v, wv)) in enumerate(zip(days, wk)):
            x0 = i * slot + slot * 0.2
            x1 = i * slot + slot * 0.8
            h = (v / mxw) * bh_max
            if v:
                h = max(h, 2)
                hw = h * min(1.0, wv / v)
                wc.create_rectangle(x0, base - h, x1, base - hw, fill=C_USE if i == 6 else "#4a5568", outline="")
                if hw >= 1:
                    wc.create_rectangle(x0, base - hw, x1, base, fill=C_WATCH if i == 6 else "#6b5b95", outline="")
                wc.create_text((x0 + x1) / 2, base - h - S(7),
                               text=(f"{v / 3600:.1f}h" if v >= 3600 else f"{int(v // 60)}m"),
                               fill=TXT if i == 6 else SUB, font=F["tiny"])
            wc.create_text((x0 + x1) / 2, base + S(12), text="Today" if i == 6 else f"{d:%a}"[:2],
                           fill=TXT if i == 6 else DIM, font=F["tiny_b"] if i == 6 else F["tiny"])
        sa.commit()

    def web_rows(self, inner, tree, day):
        """Folder-style list: domain  >  subdomain  >  pages."""
        S = self.S
        colors = ["#14b8a6", "#22d3ee", "#a78bfa", "#f472b6", "#facc15", "#fb923c", "#60a5fa"]
        mx = max(v["secs"] for _, v in tree) or 1

        def line(indent, text, secs, frac, col, key=None, detail=None, folder=False, opened=False, dim=False):
            fr = tk.Frame(inner, bg=BG, cursor="hand2" if (key or detail) else "")
            fr.pack(fill="x", padx=(S(4) + indent, S(4)), pady=S(1))
            top = tk.Frame(fr, bg=BG)
            top.pack(fill="x", padx=S(4), pady=(S(3), 0))
            arrow = tk.Label(top, text=("\u25be" if opened else "\u25b8") if folder else "\u2022",
                             font=F["small"], fg=SUB if folder else DIM, bg=BG, width=2)
            arrow.pack(side="left")
            l1 = tk.Label(top, text=text, font=F["body"] if not dim else F["small"], fg=TXT if not dim else SUB,
                          bg=BG)
            l1.pack(side="left")
            ws = [fr, top, arrow, l1]
            if detail:
                l3 = tk.Label(top, text=G("right"), font=F["icon_s"], fg=DIM, bg=BG, padx=S(6), cursor="hand2")
                l3.pack(side="right")
                l3.bind("<Button-1>", lambda e: detail())
                l3.bind("<Enter>", lambda e: l3.config(fg=TXT))
                l3.bind("<Leave>", lambda e: l3.config(fg=DIM))
            l2 = tk.Label(top, text=fmt_dur_s(secs) if secs < 3600 else fmt_dur(secs), font=F["small"], fg=SUB,
                          bg=BG)
            l2.pack(side="right")
            ws.append(l2)
            if frac is not None:
                bc = tk.Canvas(fr, height=S(4), bg=BG, highlightthickness=0)
                bc.pack(fill="x", padx=(S(26), S(4)), pady=(S(2), S(3)))

                def draw(e, bc=bc):
                    if getattr(bc, '_sz', None) == (e.width, e.height):
                        return
                    bc._sz = (e.width, e.height)
                    bc.delete("all")
                    bc.create_rectangle(0, 0, e.width, e.height, fill=SURF2, outline="")
                    bc.create_rectangle(0, 0, max(e.height, e.width * frac), e.height, fill=col, outline="")
                bc.bind("<Configure>", draw)
            act = (lambda: self.toggle_web(key)) if key else detail
            if act:
                for w in ws:
                    w.bind("<Button-1>", lambda e: act())
                    w.bind("<Enter>", lambda e, ws=ws: [x.config(bg=SURF) for x in ws])
                    w.bind("<Leave>", lambda e, ws=ws: [x.config(bg=BG) for x in ws])

        for k, (dom, info) in enumerate(tree):
            hosts = sorted(info["hosts"].items(), key=lambda kv: -kv[1]["secs"])
            col = colors[k % len(colors)]
            dk = "d:" + dom
            line(0, dom, info["secs"], info["secs"] / mx, col, key=dk, folder=True, opened=dk in self.web_open,
                 detail=lambda dom=dom: DetailWin(self, "domain", dom, day))
            if dk not in self.web_open:
                continue
            # one part only (e.g. just www.youtube.com): show its pages straight away
            single = len(hosts) == 1
            for host, hinfo in hosts:
                hk = "h:" + host
                if not single:
                    line(S(18), host, hinfo["secs"], None, col, key=hk, folder=True, opened=hk in self.web_open,
                         detail=lambda host=host: DetailWin(self, "host", host, day))
                if single or hk in self.web_open:
                    pages = sorted(hinfo["pages"].items(), key=lambda kv: -kv[1])
                    for pg, secs in pages[:12]:
                        line(S(36 if not single else 18), pg if len(pg) <= 40 else pg[:39] + "\u2026", secs, None,
                             col, dim=True)
                    if len(pages) > 12:
                        line(S(36 if not single else 18), f"+ {len(pages) - 12} more pages", sum(
                            v for _, v in pages[12:]), None, col, dim=True,
                             detail=lambda host=host: DetailWin(self, "host", host, day))

    def toggle_web(self, key):
        if key in self.web_open:
            self.web_open.discard(key)
        else:
            self.web_open.add(key)
        self.refresh_screen(force=True)

    # ---------- windows / menus ----------
    def open_add(self, date=None):
        TaskDialog(self, date)

    def open_calendar(self):
        if self.locked:
            return self.show_locked()
        for w in self.cal_wins:
            try:
                w.t.deiconify()
                w.t.lift()
                w.t.focus_force()
                return
            except tk.TclError:
                pass
        self.cal_wins = [CalendarWin(self)]

    def open_dev(self):
        if not developer_mode():
            return                                    # F9 does nothing on normal installs
        if getattr(self, "_dev", None) and self._dev.t.winfo_exists():
            self._dev.t.lift(); self._dev.t.focus_force(); return
        if IS_WIN and getattr(self, "my_hwnd", None):
            force_foreground(self.my_hwnd)
        self._dev = DevPanel(self)

    def show_locked(self):
        """Locked: show the lock screen instead of opening a window with your data."""
        if not self.visible:
            self.toggle_visible()
        else:
            self._focus_lock(force=True)

    def open_settings(self):
        if self.locked:
            return self.show_locked()
        sw = getattr(self, "settings_win", None)
        if sw is not None:
            try:
                sw.t.deiconify()
                sw.t.lift()
                sw.t.focus_force()
                return
            except tk.TclError:
                pass
        SettingsWin(self)

    def logo_img(self, size):
        """App logo (PNG with transparency), picked from the bundled sizes."""
        size = self.S(size)
        best = None
        for s_ in (16, 20, 24, 32, 48, 64, 128, 256):
            if s_ >= size:
                best = s_
                break
        best = best or 256
        key = ("logo", size)
        if key in _AA:
            return _AA[key]
        try:
            img = tk.PhotoImage(file=asset(f"logo_{best}.png"))
            if best > size:
                f = max(1, round(best / size))
                if f > 1:
                    img = img.subsample(f)
            _AA[key] = img
            return img
        except Exception:
            return None

    def toggle_visible(self):
        """Hide the widget to the tray, or bring it back."""
        if self.visible:
            self.root.withdraw()
            self.visible = False
        else:
            self.root.deiconify()
            self.visible = True
            self.root.after(150, lambda: (round_corners(self.root), self.apply_pin(),
                                          GRAPHICS and set_acrylic(self.root, GLASS_TINT), self.glass_z()))
            if self.cfg.get("pin_mode") != "top":
                self.root.after(200, self.push_bottom)
            if self.locked:
                self.root.after(250, lambda: self._focus_lock(force=True))

    def restart(self):
        """Start a fresh copy of Task Master, then close this one."""
        try:
            global _mutex
            guardian_pause()                         # Focus lock: don't let the guardian start a 2nd copy
            if IS_WIN and _mutex:
                kernel32.CloseHandle(_mutex)
                _mutex = None
            # --restart: the new copy must not "take over" (force-close) this one; it closes by itself
            args = [SCRIPT, "--restart"] if FROZEN else [pythonw_exe(), SCRIPT, "--restart"]
            subprocess.Popen(args, close_fds=True, cwd=APP_DIR,
                             creationflags=(0x00000008 | 0x00000200) if IS_WIN else 0)
        except Exception:
            log(traceback.format_exc())
            return
        self.root.after(300, self.quit)

    def update_avatar(self):
        g = getattr(self, "gsync", None)
        if g is not None and g.signed_in:
            avatar_label(self.h_avatar, self, g.photo, self.S(24), BG,
                         g.state.get("name") or g.state.get("email", ""))
            self.h_signin.pack_forget()
            if not self.h_avatar.winfo_ismapped():
                self.h_avatar.pack(side="right", padx=(0, self.S(6)))
        else:
            self.h_avatar.pack_forget()
            if g is not None and not self.h_signin.winfo_ismapped():
                self.h_signin.pack(side="right", padx=(0, self.S(6)))
        self.root.after_idle(self.fit_header)

    def _glassify(self, e):
        """Graphics mode: give a newly opened window the same frosted glass (once)."""
        w = e.widget
        if w is not w.winfo_toplevel() or getattr(w, "_glass", False):
            return
        try:
            if str(w.cget("bg")) != KEY:
                return                       # pop-ups with their own solid colour stay solid
            w._glass = True
            w.attributes("-transparentcolor", KEY)
            w.after(60, lambda: set_acrylic(w, GLASS_TINT))
            w._glassback = GlassBack(w)
        except tk.TclError:
            pass

    def show_card(self, on):
        if on and not self.t_card.winfo_ismapped():
            self.t_card.pack(fill="x", padx=self.S(6), pady=(0, self.S(6)))
            self.update_card()
        elif not on:
            self.t_card.pack_forget()

    def sync_now(self):
        """Double-click on the Tasks icon: check Google Calendar right away."""
        g = self.gsync
        if not g.signed_in:
            self.open_settings()
            return
        g.next_try = 0
        g.sync()
        self.h_date.config(text="Syncing with Google\u2026", fg=AMBER)

    def google_changed(self, light=False):
        """Google sign-in / sync status changed: update the header photo and the Settings panel."""
        if not light and self.cfg.get("pin_reset_stage") == "signin":
            self.root.after_idle(lambda: (self.check_reset_signin(), self.render_reset_box()))
        try:
            if not self.gsync.busy and self.h_date.cget("fg") == AMBER:
                d = dt.date.today()
                self.h_date.config(text=f"{d:%a}, {d:%b} {d.day}", fg=SUB)
            if not light:
                self.update_avatar()
            sw = getattr(self, "settings_win", None)
            if sw is not None and sw.t.winfo_exists():
                if light:
                    sw.light_update()
                else:
                    sw.render_google()
        except tk.TclError:
            pass

    def open_folder(self):
        try:
            os.startfile(BASE)
        except Exception:
            pass

    def make_menu(self):
        return tk.Menu(self.root, tearoff=0, bg=SURF, fg=TXT, activebackground=BLUE, activeforeground="white",
                       bd=0, relief="flat", font=F["body"])

    def popup(self, m):
        x, y = self.root.winfo_pointerxy()
        try:
            m.tk_popup(x, y)
        finally:
            m.grab_release()

    def menu(self):
        scr = self.cfg["view"] == "screen"
        items = [("add", "Add task", self.open_add),
                 ("cal", "Calendar", self.open_calendar),
                 ("list" if scr else "clock", "Tasks" if scr else "Screen time",
                  lambda: self.set_view("tasks" if scr else "screen")),
                 None,
                 ("settings", "Settings", self.open_settings),
                 ("folder", "Open data folder", self.open_folder),
                 None]
        if getattr(self, "tray", None) and self.tray.ok:
            items.append(("hide", "Hide to tray", self.toggle_visible))
        items += [("update", "Check for updates", lambda: self.updater.check(True)),
                  ("refresh", "Restart", self.restart)]
        if self.cfg.get("menu_exit", True):
            items.append(("power", "Exit Task Master", self.request_exit, RED))
        b = self.btn_more
        x, y = b.winfo_rootx() + b.winfo_width() - self.S(224), b.winfo_rooty() + b.winfo_height() + self.S(4)
        if not self.btn_more.winfo_ismapped() or abs(self.root.winfo_pointerx() - b.winfo_rootx()) > self.S(60):
            x, y = self.root.winfo_pointerxy()
        PopupMenu(self, items, x, y)

    # ---------- settings actions ----------
    def _focus_startup(self, on):
        """Focus lock keeps the normal "Start with Windows" entry on (so it survives a restart of the
        PC) and puts your own choice back when it is turned off."""
        if on:
            if self.cfg.get("startup_before_focus") is None:
                self.cfg["startup_before_focus"] = bool(self.cfg.get("startup"))
            self.cfg["startup"] = True
            save_cfg(self.cfg)
            if not startup_enabled():
                set_startup(True)
        else:
            before = self.cfg.get("startup_before_focus")
            if before is not None:
                self.cfg["startup"] = bool(before)
                self.cfg["startup_before_focus"] = None
                save_cfg(self.cfg)
                set_startup(bool(before))

    def set_startup_setting(self, v):
        """The "Start with Windows" switch in Settings."""
        if not v and self.cfg.get("hard_close"):
            self.set_cfg("startup", True)                  # stays on while Focus lock is on
            set_startup(True)
            self.notifier.notify("Focus lock", "Start with Windows stays on",
                                 "It goes back to your choice when you turn Focus lock off.", AMBER, "ring",
                                 sound=False)
            return False
        set_startup(v)
        if self.cfg.get("hard_close"):
            self.cfg["startup_before_focus"] = bool(v)
        return True

    def enable_hard_close(self):
        self.set_cfg("hard_close", True)
        if IS_WIN:
            for f in (GUARD_OFF, GUARD_PANIC):
                try:
                    os.remove(f)
                except OSError:
                    pass
            self._focus_startup(True)
            if not mutex_alive(GUARD_MUTEX):
                spawn_guardian()

    def disable_hard_close(self):
        self.set_cfg("hard_close", False)
        if IS_WIN:
            self._focus_startup(False)
            try:
                open(GUARD_OFF, "w").close()
            except OSError:
                pass

    def set_cfg(self, k, v):
        self.cfg[k] = v
        save_cfg(self.cfg)

    def set_alpha(self, a):
        self.cfg["alpha"] = a
        try:
            self.root.attributes("-alpha", a)
        except tk.TclError:
            pass
        save_cfg(self.cfg)

    def set_height(self, h):
        self.cfg["h"] = int(h)
        S = self.S
        W, H = S(self.cfg["w"]), S(self.cfg["h"])
        self.root.geometry(f"{W}x{H}")
        self.cv.config(width=W, height=H)
        self.cv.coords(self.bgshape, 0, 0, W - 1, H - 1)
        if self.bgring:
            rr = win10_radius(self.root)
            self.cv.coords(self.bgring, rr, 0, W - 1 - rr, 0, W - 1, 0, W - 1, rr, W - 1, H - 1 - rr, W - 1, H - 1,
                           W - 1 - rr, H - 1, rr, H - 1, 0, H - 1, 0, H - 1 - rr, 0, rr, 0, 0)
        pad = S(10)
        self.cv.itemconfigure(self.inner_win, width=W - 2 * pad, height=H - 2 * pad)
        save_cfg(self.cfg)

    def set_pin(self, mode):
        self.set_cfg("pin_mode", mode)
        self.apply_pin()

    def hwnd(self):
        if not IS_WIN:
            return None
        return user32.GetParent(self.root.winfo_id())

    def apply_pin(self):
        """desktop = below every app, but pops above the desktop when you show it (Win+D / click
        the wallpaper). Works on Windows 10 and 11 (no attaching to Explorer windows)."""
        mode = self.cfg.get("pin_mode", "desktop")
        h = self.hwnd()
        self.my_hwnd = h
        if not getattr(self, "_no_tb", False) and h:
            no_taskbar(h)
            self._no_tb = True
        try:
            self.root.attributes("-topmost", mode == "top")
        except tk.TclError:
            pass
        if not h:
            return
        try:
            if self.parent_hwnd:                     # older versions attached to Progman
                user32.SetParent(h, None)
                self.parent_hwnd = None
            if mode in ("desktop", "bottom"):
                self.install_fg_hook()
                fg = user32.GetForegroundWindow()
                self.on_foreground(fg)
        except Exception:
            log(traceback.format_exc())

    def install_fg_hook(self):
        """Event-driven: Windows tells us when the active window changes. No polling."""
        if getattr(self, "_hook", None):
            return
        try:
            self._hookproc = WINEVENTPROC(self._fg_event)
            self._hook = user32.SetWinEventHook(3, 3, None, self._hookproc, 0, 0, 0)  # EVENT_SYSTEM_FOREGROUND
        except Exception:
            self._hook = None
            log(traceback.format_exc())

    def _fg_event(self, hook, event, hwnd, id_obj, id_child, thread, ms):
        try:
            self.on_foreground(hwnd)
        except Exception:
            pass

    def on_foreground(self, fg):
        """Pure Win32 (safe to call from the hook)."""
        mode = self.cfg.get("pin_mode", "desktop")
        h = getattr(self, "my_hwnd", None)
        if not h or not fg:
            return
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(fg, ctypes.byref(pid))
        flags = 0x0013 | 0x0200 | 0x0400              # NOSIZE|NOMOVE|NOACTIVATE|NOOWNERZORDER|NOSENDCHANGING
        topmost = bool(user32.GetWindowLongW(h, -20) & 0x8)       # WS_EX_TOPMOST
        if pid.value == os.getpid():
            # one of our own windows (menu, settings, calendar, a dialog) became active:
            # it must always be in front of the widget, never hidden behind it
            catcher = self.glass.hwnds()[1] if self.glass else None
            if fg not in (h, catcher) and class_name(fg) != "Shell_TrayWnd":
                self.keep_front(fg, flags)
            return                                    # you're using the widget / its dialogs
        # another app is active now -> if a PIN is set, lock like a phone app (WhatsApp-style)
        if self.cfg.get("pin") and not self.locked and not getattr(self, "_quitting", False) \
                and class_name(fg) != "Shell_TrayWnd":
            self._pending_lock = True
            try:
                self.root.after(10, self._switch_lock)
            except tk.TclError:
                pass
        # our windows that were lifted "on top" go back to normal,
        # so Settings / Calendar never float over your browser or other apps
        for w in list(self._lifted):
            self._lifted.discard(w)
            if user32.IsWindow(w):
                user32.SetWindowPos(w, wt.HWND(-2), 0, 0, 0, 0, flags)
        if mode == "top":
            return
        if mode == "desktop" and class_name(fg) in ("Progman", "WorkerW"):
            if not topmost:                                       # desktop shown -> come above it (once)
                user32.SetWindowPos(h, wt.HWND(-1), 0, 0, 0, 0, flags)
        else:
            if topmost:
                user32.SetWindowPos(h, wt.HWND(-2), 0, 0, 0, 0, flags)  # drop topmost (once)
            self.sit_on_desktop(h, flags)
        self.glass_z()

    def keep_front(self, fg, flags=0x0613):
        """One of our own windows is active: keep it in front of the widget. Pure Win32."""
        h = getattr(self, "my_hwnd", None)
        if not h or not fg or fg == h:
            return
        mode = self.cfg.get("pin_mode", "desktop")
        topmost = bool(user32.GetWindowLongW(h, -20) & 0x8)
        fg_top = bool(user32.GetWindowLongW(fg, -20) & 0x8)
        if mode == "top":
            if not fg_top:                           # above the pinned widget, only while you use it
                user32.SetWindowPos(fg, wt.HWND(-1), 0, 0, 0, 0, flags)
                self._lifted.add(fg)
        elif topmost and not fg_top:                 # widget was over the desktop: tuck it behind
            user32.SetWindowPos(h, wt.HWND(-2), 0, 0, 0, 0, flags)
            user32.SetWindowPos(h, wt.HWND(fg), 0, 0, 0, 0, flags)
        # (a menu/pop-up that is itself "on top" is already in front: leave the widget alone,
        #  so it never jumps above your other apps)
        self.glass_z()

    def front_after_popup(self, t):
        """A dialog was briefly 'on top' while opening; drop that, but stay in front of the widget."""
        try:
            if not t.winfo_exists():
                return
            if self.cfg.get("pin_mode") != "top":
                t.attributes("-topmost", False)
            if IS_WIN:
                self.keep_front(user32.GetParent(t.winfo_id()) or t.winfo_id())
        except tk.TclError:
            pass

    def sit_on_desktop(self, h, flags):
        """Put the widget right above the desktop/wallpaper but below every app.
        (HWND_BOTTOM would put it UNDER the wallpaper on Windows 11.)"""
        desk = user32.FindWindowW("Progman", None)
        if not desk:
            user32.SetWindowPos(h, wt.HWND(1), 0, 0, 0, 0, flags)
            return
        user32.GetWindow.argtypes = [wt.HWND, wt.UINT]
        user32.GetWindow.restype = wt.HWND
        # on some systems a WorkerW (wallpaper) sits above Progman: use the highest of them
        w = desk
        cur = user32.GetWindow(desk, 3)              # GW_HWNDPREV = window just above
        while cur and class_name(cur) == "WorkerW":   # only the ones stacked right on it
            w = cur
            cur = user32.GetWindow(cur, 3)
        above = user32.GetWindow(w, 3)
        if self.glass and above and above == self.glass.hwnds()[1]:
            above = user32.GetWindow(above, 3)       # our own click-catcher sits right under the widget
        if above == h:
            return                                   # already in place
        if above:
            user32.SetWindowPos(h, above, 0, 0, 0, 0, flags)   # sits below `above` = just over desktop
        else:
            user32.SetWindowPos(h, wt.HWND(0), 0, 0, 0, 0, flags)

    def push_bottom(self):
        if IS_WIN and getattr(self, "my_hwnd", None):
            self.on_foreground(user32.GetForegroundWindow())

    def grab_focus(self):
        try:
            self.root.focus_force()
        except tk.TclError:
            pass

    def on_hover(self, e, glass=False):
        """Mouse over the widget: take keyboard focus so the scroll wheel works,
        but only when you're on the desktop (never steal focus from an app you're typing in)."""
        if (e.widget is not self.root and not glass) or not IS_WIN:
            return
        fg = user32.GetForegroundWindow()
        if not fg:
            return self.grab_focus()
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(fg, ctypes.byref(pid))
        if pid.value == os.getpid() or class_name(fg) in ("Progman", "WorkerW", "Shell_TrayWnd"):
            self.grab_focus()

    # ---------- drag ----------
    def glass_press(self, e):
        if self.locked:
            self._focus_lock(force=True)     # one click -> ready to type the PIN (Graphics mode)
            return
        self.grab_focus()
        self.drag_start(e)

    def glass_z(self):
        if self.glass:
            try:
                self.glass.z()
            except Exception:
                pass

    def drag_start(self, e):
        self._dx = e.x_root - self.root.winfo_x()
        self._dy = e.y_root - self.root.winfo_y()

    def drag_move(self, e):
        x, y = e.x_root - self._dx, e.y_root - self._dy
        if self.glass:
            if not self.glass.dragging:
                self.glass.begin()
            self.glass.move_to(x, y)
        else:
            self.root.geometry(f"+{x}+{y}")

    def drag_end(self, e):
        if self.glass and self.glass.dragging:
            if self.glass._to is not None:            # finish the last pending move first
                self.root.after_cancel(self.glass._to)
                self.glass._apply()
                self.root.update_idletasks()
            self.glass.end()
        self.cfg["x"], self.cfg["y"] = self.root.winfo_x(), self.root.winfo_y()
        save_cfg(self.cfg)
        self.glass_z()
        if self.cfg.get("pin_mode") in ("desktop", "bottom"):
            self.root.after(50, self.push_bottom)

    # ---------- sound ----------
    def play(self, name):
        if not (winsound and self.cfg.get("sound", True)):
            return
        p = os.path.join(SND_DIR, name + ".wav")
        if os.path.exists(p):
            try:
                winsound.PlaySound(p, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
            except Exception:
                pass

    # ---------- reminders ----------
    def check_tasks(self):
        now = time.time()
        pre = int(self.cfg.get("pre_notify_min", 5)) * 60
        changed = False
        for t in self.store.tasks_to_notify(now + pre + 60):
            st, en, title = t["start_ts"], t["end_ts"], t["title"]
            if not t["n_pre"]:
                if pre and st - pre <= now < st:
                    mins = max(1, int(round((st - now) / 60)))
                    self.notifier.notify(f"Starting in {mins} min", title,
                                         f"{fmt_time(st)} \u2013 {fmt_time(en)}", AMBER, "ring")
                    self.store.mark(t["id"], n_pre=1)
                elif now >= st or not pre:
                    self.store.mark(t["id"], n_pre=1)
            if not t["n_start"] and now >= st:
                if now - st < 600 and now < en:
                    self.notifier.notify("Time to start", title, f"Now until {fmt_time(en)}", NV, "play")
                self.store.mark(t["id"], n_start=1, n_pre=1)
                changed = True
            if not t["n_end"] and now >= en:
                if now - en < 600:
                    self.notifier.notify("Time's up", title, "Done? Tick it for your streak.", BLUE, "clock")
                self.store.mark(t["id"], n_end=1)
                changed = True
        if changed:
            self.refresh_all()

    # ---------- main loop (every 2 s, ~microseconds of work) ----------
    def loop(self):
        try:
            self.tracker.tick()
            self.ticks += 1
            if self.visible and self.cfg.get("view") == "screen":
                self.update_state_pill()
            # Graphics mode: no blur while a fullscreen game / video covers the screen (it can't be seen
            # anyway) -> the GPU is left entirely to the game. The blur comes back when you leave it.
            fs = self.tracker.fullscreen
            if GRAPHICS and self.glass and fs != self._fs_glass:
                self._fs_glass = fs
                if fs:
                    self.glass.lighten()
                else:
                    self.glass.settle()
            if self.ticks % 8 == 0:
                self.check_tasks()
            if self.ticks % 15 == 0:
                self.tracker.flush()
            if self.ticks % 60 == 0:
                self.save_json()
            if self.ticks % 30 == 0 and not self.tracker.fullscreen:
                if self.visible and self.root.winfo_viewable():
                    self.refresh_view()             # skips itself when nothing on screen would change
                self.tray.update_tip()
            if self.ticks % 5 == 0 and self.cfg.get("pin_mode") in ("desktop", "bottom"):
                self.push_bottom()          # safety net (does nothing unless the position is wrong)
            if self.cfg.get("pin_reset_at"):
                self.pin_reset_tick()
            if not self.locked and self.cfg.get("pin") and self.cfg.get("lock_idle") \
                    and time.time() - self.last_active > 60:
                self.lock()
            if self.cfg.get("hard_close") and IS_WIN and not self._quitting \
                    and self.ticks % 3 == 0 and not os.path.exists(GUARD_PANIC) \
                    and not _guardian_paused() and not mutex_alive(GUARD_MUTEX):
                spawn_guardian()
            self.notifier.pump()
            self.gsync.tick()
            self.updater.tick()
            if self.ticks % 1800 == 0:
                self.store.generate()
            if dt.date.today() != self.cur_day:
                self.tracker.flush()
                self.save_json(self.cur_day.isoformat(), force=True)     # finish yesterday's file
                self.cur_day = dt.date.today()
                self.store.generate()
                self.refresh_all()
        except Exception:
            log(traceback.format_exc())
        self.root.after(2000, self.loop)

    def apply_capture(self):
        hide = self.cfg.get("hide_capture", False)
        for w in [self.root] + [x for x in self.root.winfo_children() if isinstance(x, tk.Toplevel)]:
            set_capture_hidden(w, hide)

    def save_json(self, day=None, force=False):
        day = day or dt.date.today().isoformat()
        try:
            row = self.store.day_row(day)
            sig = (int(row["active_secs"] // 60), int(row["on_secs"] // 600), int(row["busy_secs"] // 300),
                   self.store.changed_at)
            if not force and self._json_sig.get(day) == sig:
                return                              # nothing new since the last save (e.g. you're away)
            export_day_json(self, day)
            self._json_sig[day] = sig
        except Exception:
            log(traceback.format_exc())

    def _touch(self, e=None):
        # keep it cheap: only remember the time at most once a second (Motion fires a lot)
        if not self.locked:
            now = time.time()
            if now - self.last_active > 1:
                self.last_active = now

    # ---------- "Forgot your PIN?" ----------
    def clear_pin_reset(self):
        for k in ("pin_reset_at", "pin_reset_email", "pin_reset_stage"):
            self.cfg[k] = DEFAULT_CFG[k]
        save_cfg(self.cfg)

    def request_pin_reset(self):
        g = getattr(self, "gsync", None)
        email = g.state.get("email", "") if g is not None and g.signed_in else ""
        self.cfg["pin_reset_at"] = time.time()
        self.cfg["pin_reset_email"] = email
        self.cfg["pin_reset_stage"] = ""
        save_cfg(self.cfg)
        self._confirm_reset = False
        self.render_reset_box()

    def _finish_pin_reset(self):
        self.clear_pin_reset()
        self.set_cfg("pin", "")
        if self.locked:
            self.unlock()
        self.notifier.notify("PIN lock", "Your PIN was removed",
                             "You can set a new one in Settings \u2192 Privacy.", GREEN, "check")

    def pin_reset_tick(self):
        """Every 2 s while a reset is pending: after the hour, sign out of Google and wait for the same
        account (or, if you weren't signed in with Google, just remove the PIN)."""
        at = self.cfg.get("pin_reset_at")
        if not at:
            return
        if not self.cfg.get("pin"):                        # PIN removed some other way
            self.clear_pin_reset()
            return
        if self.cfg.get("pin_reset_stage") != "signin" and time.time() - at >= PIN_RESET_WAIT:
            if self.cfg.get("pin_reset_email"):
                self.cfg["pin_reset_stage"] = "signin"
                save_cfg(self.cfg)
                if self.gsync.signed_in:
                    self.gsync.logout()                    # signed out; your data stays hidden until you
                if not self.locked:                        # sign in again with the same account
                    self.lock()
                self.render_reset_box()
            else:
                self._finish_pin_reset()
            return
        if self.locked and self.ticks % 15 == 0:          # keep the "min left" text fresh
            self.render_reset_box()

    def check_reset_signin(self):
        """Google sign-in finished: is it the account the reset was asked for?"""
        if self.cfg.get("pin_reset_stage") != "signin" or not self.gsync.signed_in:
            return
        want = (self.cfg.get("pin_reset_email") or "").strip().lower()
        got = (self.gsync.state.get("email") or "").strip().lower()
        if want and got == want:
            self._finish_pin_reset()
        else:
            self._reset_error = f"That was {got or 'another account'}. Sign in as {want}."
            self.gsync.logout()
            self.render_reset_box()

    def render_reset_box(self):
        """The bottom of the lock screen: the "Forgot your PIN?" link, the confirm step, the hour
        countdown, or the "Sign in with Google" button."""
        box = getattr(self, "_reset_box", None)
        if not self.locked or box is None:
            return
        try:
            if not box.winfo_exists():
                return
        except tk.TclError:
            return
        S, CB = self.S, self._lock_cb
        at = self.cfg.get("pin_reset_at")
        stage = self.cfg.get("pin_reset_stage")
        g = getattr(self, "gsync", None)
        if not at:
            view = ("confirm",) if self._confirm_reset else ("link",)
        elif stage == "signin":
            view = ("signin", bool(g and g.login_busy), getattr(self, "_reset_error", ""))
        else:
            view = ("wait", max(1, int((PIN_RESET_WAIT - (time.time() - at)) // 60) + 1))
        if view == self._reset_view:
            return                                          # nothing changed: no redraw
        self._reset_view = view
        for w in box.winfo_children():
            w.destroy()
        W = S(250)

        def link(text, cmd, col=BLUE):
            l = tk.Label(box, text=text, font=F["small_b"], fg=col, bg=CB, cursor="hand2")
            l.bind("<Button-1>", lambda e: cmd())
            return l

        def btn(parent, text, cmd, fill, hot, fg="white"):
            b = tk.Label(parent, text=text, font=F["small_b"], bg=fill, fg=fg, padx=S(14), pady=S(6),
                         cursor="hand2")
            b.bind("<Button-1>", lambda e: cmd())
            pillify(b, fill, hot, radius=S(8))
            return b

        if view[0] == "link":
            link("Forgot your PIN?", lambda: (setattr(self, "_confirm_reset", True), self.render_reset_box()),
                 DIM).pack()
        elif view[0] == "confirm":
            email = g.state.get("email", "") if g is not None and g.signed_in else ""
            txt = (f"In 1 hour you'll be signed out of Google. Sign in again as {email} to unlock and remove "
                   "the PIN. Until then everything stays hidden." if email else
                   "In 1 hour the PIN will be removed. Until then everything stays hidden.")
            tk.Label(box, text="Reset your PIN?", font=F["semi"], fg=TXT, bg=CB).pack()
            tk.Label(box, text=txt + " Remember it before then? Just type it.", font=F["tiny"], fg=SUB, bg=CB,
                     wraplength=W, justify="center").pack(pady=(S(3), S(8)))
            row = tk.Frame(box, bg=CB)
            row.pack()
            btn(row, "Cancel", lambda: (setattr(self, "_confirm_reset", False), self.render_reset_box()),
                SURF2, HOVER, TXT).pack(side="left", padx=S(4))
            btn(row, "Request reset", self.request_pin_reset, BLUE, "#6a9dff").pack(side="left", padx=S(4))
        elif view[0] == "wait":
            tk.Label(box, text=f"PIN reset requested \u00b7 {view[1]} min left", font=F["small_b"], fg=AMBER,
                     bg=CB).pack()
            email = self.cfg.get("pin_reset_email")
            tk.Label(box, text=(f"Then sign in with Google as {email}." if email else
                                "Then the PIN is removed.") + " Type your PIN to cancel.",
                     font=F["tiny"], fg=SUB, bg=CB, wraplength=W, justify="center").pack(pady=(S(2), 0))
        else:
            email = self.cfg.get("pin_reset_email")
            tk.Label(box, text="Sign in to unlock", font=F["semi"], fg=TXT, bg=CB).pack()
            tk.Label(box, text=f"Use your Google account {email}.", font=F["tiny"], fg=SUB, bg=CB,
                     wraplength=W, justify="center").pack(pady=(S(2), S(8)))
            if view[1]:
                tk.Label(box, text="Finish signing in in your browser\u2026", font=F["tiny_b"], fg=AMBER,
                         bg=CB).pack()
            else:
                btn(box, "Sign in with Google", self._reset_login, BLUE, "#6a9dff").pack()
            if view[2]:
                tk.Label(box, text=view[2], font=F["tiny"], fg=RED, bg=CB, wraplength=W,
                         justify="center").pack(pady=(S(6), 0))

    def _reset_login(self):
        self._reset_error = ""
        self.gsync.login()
        self.render_reset_box()

    # ---------- PIN lock ----------
    def _switch_lock(self):
        if getattr(self, "_pending_lock", False) and not self.locked:
            self._pending_lock = False
            self.lock()

    def lock(self, startup=False):
        if self.locked or not self.cfg.get("pin"):
            return
        self.locked = True
        self._pin_buf = ""
        if getattr(self, "tray", None):
            self.tray.update_tip()
        if not startup:                                   # hide any open windows with data on them
            for w in list(self.root.winfo_children()):
                if isinstance(w, tk.Toplevel):
                    try:
                        w.destroy()
                    except tk.TclError:
                        pass
            self.settings_win = None
            self.cal_wins = []
        self._build_lock()

    def _build_lock(self):
        S = self.S
        if self.lock_frame:
            try:
                self.lock_frame.destroy()
            except tk.TclError:
                pass
        self._pin_buf = ""
        # Graphics mode: glass lock screen (the root's own acrylic shows through, blurred desktop).
        # Otherwise: a solid dark panel. Either way the task list behind is hidden.
        LB = KEY if GRAPHICS else "#111318"
        f = self.lock_frame = tk.Frame(self.root, bg=LB)
        f.place(x=0, y=0, relwidth=1, relheight=1)
        f.lift()
        f.bind("<Button-1>", lambda e: self._focus_lock())   # click anywhere -> ready to type
        # Graphics mode: the PIN prompt sits on a solid card, so it stays readable on any wallpaper
        # (on bare glass, light wallpapers made the white text hard to see).
        CB = "#171a20" if GRAPHICS else LB
        box = tk.Frame(f, bg=CB, padx=S(22) if GRAPHICS else 0, pady=S(18) if GRAPHICS else 0)
        box.place(relx=0.5, rely=0.5, anchor="center")
        lg = self.logo_img(44)
        if lg:
            self._lock_logo = lg
            tk.Label(box, image=lg, bg=CB).pack(pady=(0, S(10)))
        tk.Label(box, text="Enter your PIN", font=F["h1"], fg=TXT, bg=CB).pack()
        tk.Label(box, text="Type your 4-digit PIN", font=F["small"], fg=SUB, bg=CB).pack(pady=(S(2), 0))
        dots = tk.Frame(box, bg=CB)
        dots.pack(pady=S(16))
        self._dots = []
        for i in range(4):
            d = tk.Canvas(dots, width=S(18), height=S(18), bg=CB, highlightthickness=0)
            d.pack(side="left", padx=S(8))
            self._dots.append(d)
        self._dot_bg = CB
        self._paint_dots()
        self._lock_msg = tk.Label(box, text="", font=F["small"], fg=RED, bg=CB)
        self._lock_msg.pack(pady=(S(6), 0))
        self._lock_cb = CB
        self._reset_box = tk.Frame(box, bg=CB)
        self._reset_box.pack(pady=(S(8), 0))
        self._reset_view = None
        self._confirm_reset = False
        self.render_reset_box()
        # clicking anywhere on the lock screen makes it ready for typing
        for w in [f, box] + list(box.winfo_children()) + list(dots.winfo_children()):
            w.bind("<Button-1>", lambda e: self._focus_lock(force=True), add="+")
        self.root.after(80, self._focus_lock)

    def _focus_lock(self, force=False):
        """Give the widget keyboard focus for the PIN. Keys are caught on the widget window itself,
        so any part of it having focus is enough. Only takes focus from another app when you asked
        for it (click on the lock screen / show from the tray) - never on an automatic lock."""
        if not self.locked:
            return
        try:
            if IS_WIN and getattr(self, "my_hwnd", None):
                if force:
                    force_foreground(self.my_hwnd)
                else:
                    fg = user32.GetForegroundWindow()
                    pid = wt.DWORD()
                    if fg:
                        user32.GetWindowThreadProcessId(fg, ctypes.byref(pid))
                    if fg and pid.value != os.getpid() and \
                            class_name(fg) not in ("Progman", "WorkerW", "Shell_TrayWnd"):
                        return                    # you're working in another app: don't steal focus
            self.root.focus_force()
        except tk.TclError:
            pass

    def _lock_keypress(self, e):
        """Bound on the widget window (tag "."), so it works whichever part of the widget has focus."""
        if not self.locked:
            return None
        ks = e.keysym
        digit = None
        if e.char and e.char.isdigit():
            digit = e.char
        elif ks.startswith("KP_") and ks[3:].isdigit():          # number pad
            digit = ks[3:]
        if ks in ("BackSpace", "Delete"):
            self._pin_buf = self._pin_buf[:-1]
        elif ks == "Escape":
            self._pin_buf = ""
        elif digit is not None and len(self._pin_buf) < 4:
            self._pin_buf += digit
        else:
            return "break"
        self._pin_changed()
        return "break"

    def _paint_dots(self):
        S = self.S
        bg = getattr(self, "_dot_bg", BG)
        for i, d in enumerate(self._dots):
            d.delete("all")
            on = i < len(self._pin_buf)
            d.create_image(0, 0, anchor="nw",
                           image=aa_shape(S(18), S(18), S(9), BLUE if on else "#39404c", bg))

    def _pin_changed(self):
        self._paint_dots()
        if getattr(self, "_lock_msg", None):
            self._lock_msg.config(text="")
        if len(self._pin_buf) == 4:
            self.root.after(90, self._check_pin)

    def _check_pin(self):
        if not self.locked or len(self._pin_buf) != 4:
            return
        if pin_verify(self._pin_buf, self.cfg.get("pin", "")):
            if self.cfg.get("pin_reset_at"):
                self.clear_pin_reset()             # you remembered it: the reset request is cancelled
                self.notifier.notify("PIN lock", "Reset request cancelled", "You typed the right PIN.", BLUE,
                                     "check", sound=False)
            self.unlock()
        else:
            self._pin_buf = ""
            self._paint_dots()
            if getattr(self, "_lock_msg", None):
                self._lock_msg.config(text="Wrong PIN \u2014 try again")

    def unlock(self):
        self.locked = False
        self.last_active = time.time()
        self._pin_buf = ""
        if getattr(self, "tray", None):
            self.tray.update_tip()
        if self.lock_frame:
            try:
                self.lock_frame.destroy()
            except tk.TclError:
                pass
            self.lock_frame = None

    # ---------- exit (Focus lock aware) ----------
    def request_exit(self):
        """Exit, but if Focus lock is on make it deliberately hard."""
        if self.cfg.get("hard_close") and IS_WIN:
            HardCloseChallenge(self, on_pass=lambda: self.quit(authorized_off=True))
        else:
            self.quit()

    def quit(self, authorized_off=False):
        self._quitting = True
        if self.cfg.get("hard_close") and IS_WIN:
            try:
                if authorized_off:
                    open(GUARD_OFF, "w").close()      # tell the guardian this exit is on purpose
            except OSError:
                pass
        try:
            if getattr(self, "tray", None):
                self.tray.remove()
        except Exception:
            pass
        try:
            self.tracker.close_all()
            self.tracker.flush()
            self.save_json(force=True)
        except Exception:
            log(traceback.format_exc())
        try:
            if IS_WIN and getattr(self, "_hook", None):
                user32.UnhookWinEvent(self._hook)
        except Exception:
            pass
        try:
            self.tracker.flush()
            save_cfg(self.cfg)
        finally:
            self.root.destroy()

    def run(self):
        self.root.mainloop()


_mutex = None


def take_over_old_instance():
    """Close an already-running FocusDesk (saves its data first), so the new copy takes over."""
    try:
        my = os.getpid()
        found = []
        ENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

        def cb(hwnd, lp):
            n = user32.GetWindowTextLengthW(hwnd)
            if 0 < n <= 40:
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, buf, n + 1)
                if buf.value == APP_NAME or buf.value in OLD_TITLES:
                    pid = wt.DWORD()
                    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                    if pid.value != my and exe_of(pid.value) in ("pythonw.exe", "python.exe", "pyw.exe",
                                                                 "taskmaster.exe"):
                        found.append((hwnd, pid.value))
            return True
        proc = ENUMPROC(cb)
        user32.EnumWindows(proc, 0)
        progman = user32.FindWindowW("Progman", None)       # v1.0 attached itself to the desktop
        if progman:
            user32.EnumChildWindows.argtypes = [wt.HWND, ENUMPROC, wt.LPARAM]
            user32.EnumChildWindows(progman, proc, 0)
        if not found:
            return
        user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
        kernel32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
        kernel32.TerminateProcess.argtypes = [wt.HANDLE, wt.UINT]
        for hwnd, pid in found:
            user32.PostMessageW(hwnd, 0x0010, 0, 0)          # WM_CLOSE -> saves + exits
        for hwnd, pid in {(None, p) for _, p in found}:
            h = kernel32.OpenProcess(0x00100001, False, pid)  # SYNCHRONIZE | TERMINATE
            if h:
                if kernel32.WaitForSingleObject(h, 4000) != 0:
                    kernel32.TerminateProcess(h, 0)
                    kernel32.WaitForSingleObject(h, 2000)
                kernel32.CloseHandle(h)
        log(f"took over old instance(s): {[p for _, p in found]}")
    except Exception:
        log(traceback.format_exc())


def main():
    if "--guardian" in sys.argv:
        run_guardian()
        return
    if IS_WIN:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass
        cfg = load_cfg()
        # opening Task Master again = restart it. Not after our own restart (the old copy closes by
        # itself), and not while Focus lock is on (closing it is meant to need the code test).
        if "--startup" not in sys.argv and "--restart" not in sys.argv and not cfg.get("hard_close"):
            take_over_old_instance()
        global _mutex
        for attempt in range(10):
            _mutex = kernel32.CreateMutexW(None, False, MUTEX_NAME)
            if ctypes.get_last_error() != 183:
                break
            kernel32.CloseHandle(_mutex)
            _mutex = None
            if "--restart" not in sys.argv:
                return                       # already running
            time.sleep(0.5)                  # restart: wait for the old copy to finish closing
        else:
            return
    migrate_old_install()
    try:
        App().run()
    except Exception:
        log(traceback.format_exc())
        raise


if __name__ == "__main__":
    main()
