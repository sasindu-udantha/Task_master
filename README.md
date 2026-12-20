<p align="center"><img src="assets/logo_128.png" width="96" alt="Task Master logo"></p>
<h1 align="center">Task Master</h1>
<p align="center">A light desktop to-do list, calendar and screen-time tracker for Windows.</p>

## Download
Get **TaskMaster-Setup-x.y.z.exe** from [Releases](https://github.com/sasindu-udantha/Task_master/releases/latest) and run it.
It installs for your user only (no admin rights) in `%LOCALAPPDATA%\Programs\Task Master`.

> The installer is not code-signed yet, so Windows SmartScreen may say *"Windows protected your PC"* the first
> time. Click **More info → Run anyway**. Every release lists its SHA-256 checksum in `SHA256SUMS.txt`.

## Features
- Tasks with a time or "anytime that day", repeats (daily / weekdays / custom days / monthly), reminders
- Calendar with Day, Week, Month and Schedule views
- Two-way **Google Calendar** sync (a "Task Master" calendar in your Google account)
- Screen time: **Using** (keyboard & mouse) and **Watching** (video, call or game, even muted), apps (with
  opened/closed times), websites grouped by domain, charts. Time the PC spends working alone (downloads,
  rendering) is shown separately and never counted as screen time
- Sits on your desktop, very low CPU and memory, can be hidden from screen recording
- Updates itself from GitHub Releases (you choose when)

## Privacy
Everything stays on your PC unless you sign in with Google. See [PRIVACY.md](PRIVACY.md).

## Focus lock (hard close)
Optional (Settings → Updates & system). It makes Task Master very hard to close on purpose, to help you
stay on task: closing needs three 20-character codes, and an openly named helper, **Task Master Guardian**,
re-opens the app if it is closed any other way. While it is on, the normal **Start with Windows** setting stays
on (the guardian has no start-up entry of its own); your own choice comes back when you turn it off. You agree
to this each time you turn it on, and turning it off needs the same three-code test. Nothing is hidden or
disguised.

**Recovery:** if you ever need to stop the guardian, create an empty file named `DISABLE_GUARDIAN.txt` in
your data folder (`%APPDATA%\Task Master`), or just uninstall Task Master — the uninstaller stops it for you.

**Forgot your PIN?** On the lock screen choose **Forgot your PIN?** → **Request reset**, then wait one hour
(typing the right PIN in the meantime cancels it). If you were signed in with Google, Task Master then signs
you out, and everything stays hidden until you sign in again **with the same Google account** – then the PIN
is removed. Without Google, the PIN is simply removed after the hour. There is no master password.

## Uninstall
Windows **Settings → Apps → Task Master → Uninstall**. You will be asked whether to keep your data.
Uninstalling also stops Focus lock and its guardian.

## Build it yourself
```
pip install pyinstaller pillow
pip install winrt-runtime winrt-Windows.Media.Control winrt-Windows.Foundation winrt-Windows.Foundation.Collections
python build/make_version_info.py 2.0.0
pyinstaller --windowed --onedir --noupx --name TaskMaster --icon assets/icon.ico ^
  --version-file build/version_info.txt --add-data "assets;assets" --hidden-import PIL.ImageTk src/task_master.pyw
"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" /DMyAppVersion=2.0.0 installer\TaskMaster.iss
```

## Releasing a new version
1. Change `APP_VERSION` in `src/task_master.pyw` and add notes at the top of `CHANGELOG.md`.
2. Commit and push to `main`.
3. GitHub Actions builds the installer, creates the tag and publishes the Release. Running copies offer the update.
