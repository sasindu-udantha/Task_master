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
- Screen time: active time, apps (with opened/closed times), websites grouped by domain, charts
- Sits on your desktop, very low CPU and memory, can be hidden from screen recording
- Updates itself from GitHub Releases (you choose when)

## Privacy
Everything stays on your PC unless you sign in with Google. See [PRIVACY.md](PRIVACY.md).

## Uninstall
Windows **Settings → Apps → Task Master → Uninstall**. You will be asked whether to keep your data.

## Build it yourself
```
pip install pyinstaller pillow
python build/make_version_info.py 2.0.0
pyinstaller --windowed --onedir --noupx --name TaskMaster --icon assets/icon.ico ^
  --version-file build/version_info.txt --add-data "assets;assets" --hidden-import PIL.ImageTk src/task_master.pyw
"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" /DMyAppVersion=2.0.0 installer\TaskMaster.iss
```

## Releasing a new version
1. Change `APP_VERSION` in `src/task_master.pyw` and add notes at the top of `CHANGELOG.md`.
2. Commit, then `git tag v2.0.1` and `git push --tags`.
3. GitHub Actions builds the installer and publishes the Release. Running copies offer the update.
