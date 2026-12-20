# Task Master — Privacy

Task Master keeps everything on this PC.

WHAT IT RECORDS (only on this computer)
- Your tasks and reminders.
- Screen time: which app is in front, its window title, and when you use the keyboard/mouse (to tell active from idle time).
- Websites: the page titles from your browser window, matched to web addresses from the history file of the browser you are using, on this PC, so sites can be grouped by domain. History is only read in place, never copied or changed.
- Playing video: whether a player reports "Playing" in the Windows media controls (only the play state and the app, not titles), and while you are idle the current Windows volume level (one number, like the volume mixer shows), to tell watching a video or being on a call from being away. No sound or picture is recorded.
- PC working alone: while you are away, how busy the processor and network are (overall numbers only), to show downloads or rendering separately. This is never counted as your screen time.
- Saved in:  %APPDATA%\Task Master  (database + one JSON file per day). Nothing is uploaded.

WHAT IT SENDS OVER THE INTERNET
- Only if you sign in with Google: your tasks go to a calendar called "Task Master" in your Google Calendar, and changes made there come back. Your Google sign-in is stored encrypted for your Windows account only. Sign out any time in Settings.
- Update check: asks GitHub (github.com/sasindu-udantha/Task_master) if a newer version exists. No personal data is sent.

YOUR CONTROL
- Start with Windows is OFF unless you turn it on (below or in Settings).
- You can hide Task Master from screen recording in Settings → Privacy.
- Uninstall from Windows Settings → Apps. You will be asked whether to keep or delete your data.
