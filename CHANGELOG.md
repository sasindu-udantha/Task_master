## 2.3.5

- **Fixed: tasks doubled after signing out of Google and back in.** Signing out used to forget every
  task's link to Google Calendar, so the next sign-in created a second "Task Master" calendar and
  brought your main-calendar events back as extra copies. Now signing in again with the same account
  carries on with the same calendar, and nothing is copied twice. Signing in with a different account
  still starts fresh. The extra copies left by older versions are removed automatically.
- If the "Task Master" calendar is deleted in Google Calendar, Task Master now creates it again and
  puts **all** your tasks back in it (before, only tasks changed since then went back).

## 2.3.4

- **Every window opens in the middle of your screen** – Settings, Calendar, app / website details, Set
  PIN, Focus lock and all other dialogs. Before, some opened in a corner (details had no position at
  all). With two monitors they open on the screen you're using (where the mouse is), and a window
  that's too big for that screen is shrunk to fit.

## 2.3.3

- **Forgot your PIN? – new reset.** On the lock screen choose "Forgot your PIN?" and request a reset.
  After one hour Task Master signs you out of Google and keeps everything hidden until you sign in again
  with the same Google account; then the PIN is removed. Without Google, the PIN is removed after the
  hour. Typing the right PIN during the wait cancels the request. The recovery key is gone.
- **Nothing private while locked:** the tray tooltip no longer shows your screen time, notifications
  don't show task names, and Calendar / Settings from the tray show the lock screen instead.
- F9 no longer opens anything on normal installs (it's a developer tool now).

## 2.3.2

- **No more glitch when a window opens.** Settings, Calendar, details and every dialog now stay
  invisible until they are fully drawn and in place, then appear in one go – no white flash, no jump,
  no light title bar turning dark.
- **Dark title bars everywhere.** Dialogs like Set PIN had a light title bar (Windows reset it when the
  window was made non-resizable); they're dark now.
- **Clearer PIN dialog.** The button says what it does – "Save PIN", "Change PIN", or a red "Remove
  PIN" – with a short explanation for each. Rounded boxes, the cursor jumps to the next box after 4
  digits, Enter saves, Esc closes, and a wrong entry clears just that box. The PIN boxes are no longer
  oversized on high-DPI screens.

## 2.3.1

- **Update check works even when GitHub's API says "too many requests".** The API allows only 60
  checks an hour per internet address, and on mobile data / shared connections many people share one
  address, so Task Master often showed "Couldn't reach GitHub". It now falls back to reading the
  release page (no limit), and still only installs an update whose SHA-256 checksum matches.

## 2.3.0

A clearer screen-time page, smarter activity detection, cleaner and safer internals.

- **Three kinds of activity, shown clearly.** Screen time is now split into **Using** (keyboard &
  mouse) and **Watching** (a video, call or game with no keyboard / mouse). New: **PC alone** – the
  PC working by itself while you're away (downloads, rendering, updates). That is the computer's
  activity, not yours, so it is shown separately and never counted as screen time.
- **New screen-time page:** one bar shows where your day went (Using / Watching / PC alone / Idle)
  with a plain-language legend, a live "Using now / Watching now / Away" pill, a comparison with
  yesterday, when you started and last used the PC, a stacked by-hour chart (point at a bar to see
  its numbers), share of the day for each app, and a 7-day chart with your daily average.
- **Faster:** the page shows the top 6 apps and sites ("Show all" opens the rest) and only redraws
  when something actually changed – it used to rebuild every row of every app once a minute.
  The daily JSON file is only rewritten when there's something new.
- **Graphics mode:** the blur switches off while a fullscreen game or video covers the screen (it
  can't be seen anyway), so the GPU is left to the game; it comes back when you leave fullscreen.
  The PIN prompt now sits on a solid card so it's readable on any wallpaper.
- **Windows 10:** the widget, menus and notifications now have rounded corners too.
- The header title no longer gets cut off by the icons (it used to show as "creen tim"), and the
  hour labels on the Today card are no longer clipped.

- **Playing video counts as active – now without screen capture, and even when muted.** Instead of
  taking low-res screenshots of the window to look for movement, Task Master now uses two light
  signals while you're idle: the Windows media controls (browsers / YouTube, Media Player, Netflix and
  most players report "Playing" there, also while muted – Windows tells Task Master when it changes,
  nothing is polled) and the Windows volume level (for players that don't report). Keyboard and mouse
  stay the main signal. Music apps (Spotify etc.) and the desktop don't count.
- **Recovery key instead of a built-in developer password.** The F9 panel now opens with a recovery
  key made on your PC (shown once when you first set a PIN or turn on Focus lock, stored only as a
  hash). Make a new one in Settings → Privacy. The lock screen shows "Forgot your PIN? Press F9". The
  old password was the same for everyone and visible in the public source code.
- **Focus lock has no separate start-up entry.** While Focus lock is on, the normal "Start with
  Windows" setting stays on and Task Master starts the guardian itself. Your own setting comes back
  when Focus lock is turned off. The guardian also stands down by itself if Focus lock is off.
- **Websites:** only the history file of the browser you're actually using is read, in place – it is
  no longer copied to a temp file. Opera GX, Arc and Zen are now recognised as browsers.
- **Updates are only installed when their SHA-256 checksum matches** (before, a missing checksum file
  meant no check), and only from this app's own GitHub releases.

Fixes

- A PIN with letters could be saved but never typed on the lock screen (locked out). PINs must now be
  4 digits.
- Restart from the tray force-closed the running copy (could lose the last minute of screen time and,
  with Focus lock on, popped up the code test). The new copy now waits for the old one to close.
- With Focus lock on, opening Task Master a second time force-closed the running copy. Now it doesn't.
- With Focus lock on, the guardian could re-open Task Master in the middle of an update or restart.
  It now waits until the update / restart has finished.

## 2.2.9

- Screen time now counts a playing video as active even in a window with no keyboard or mouse: while
  you're idle it checks whether the on-screen picture is still changing (a video), and only stops
  counting when the screen is actually static. It never captures the screen while you type or over a
  fullscreen game, so there's no performance cost during gaming. Toggle in Settings -> Screen time.

## 2.2.8

- Developer panel: press F9 (works even while the PIN lock is on) and enter the developer password to
  open it. From there you can unlock the app, turn the PIN lock off, or switch Focus lock off without
  the code challenge – a safe recovery hatch for the owner.

## 2.2.7

- Nicer "Set / Change PIN" dialog: centred layout with the logo, larger PIN boxes with a highlight,
  and clearer spacing.
- Graphics mode: Task Master no longer shows up in the taskbar / Alt-Tab (the widget and its helper
  window are kept out of it).

## 2.2.6

- Graphics mode: Settings, Calendar and dialogs no longer slip behind the widget – they stay solid
  and always in front. (Only the widget itself and its lock screen are glass.)
- Graphics mode: a single click on the locked widget now takes keyboard focus, so you can type the PIN
  straight away.
- Graphics mode: removed a faint strip showing under the widget (the click-catcher now has rounded
  corners to match).
- "Graphics mode" and "Focus lock" are now tagged BETA.
- Focus lock moved onto the main Settings page so it's easy to find.

## 2.2.5

- Auto-lock on switch: when a PIN is set, Task Master now locks the moment you move to another app
  (like a phone app), as well as after being idle.
- Graphics mode: the header icons (⋯, calendar, clock, list) are now solid glass buttons, so the whole
  button is clickable – no more hunting for the exact spot.
- Graphics mode: the ⋯ menu is fully solid and readable again (it was washed-out / see-through).
- Graphics mode: the PIN lock screen is now glass to match the rest of the app (was a flat black panel);
  it still hides your tasks behind it.

## 2.2.4

- Fixed: typing the PIN on the keyboard did nothing. Moving the mouse over the widget moved keyboard
  focus away from the hidden PIN box, so keystrokes were lost. The PIN is now read on the widget window
  itself, so typing works whichever part of the widget has focus. Number-pad keys work too, Backspace
  deletes a digit and Esc clears.
- An automatic (idle) lock never takes keyboard focus away from the app you're working in; clicking the
  lock screen or opening Task Master from the tray makes it ready for typing.

## 2.2.3

- PIN screen is now just the logo, "Enter your PIN" and four dots – no on-screen keypad. You type the
  PIN on your keyboard.
- Fixed: typing the PIN didn't work in Graphics mode. The lock now takes keyboard focus (bringing the
  widget to the front) so your keystrokes always register, glass or not.

## 2.2.2

- Fixed: in Graphics mode the PIN screen showed no number pad (the glass made the keys see-through).
  The lock screen is now a solid panel, so the keypad is always clearly visible and your data stays
  hidden behind it. The keypad is centred and fits every widget size.

## 2.2.1

- PIN keypad no longer runs off the bottom edge – it now fits even on a short widget.
- "Show Exit in the menu" is now OFF by default (close Task Master from the tray icon; turn it back on
  in Settings → Updates & system if you want Exit in the ⋯ menu).
- PIN auto-lock (about a minute with no activity, WhatsApp-style) now also counts mouse movement over
  the widget as activity, so it won't lock while you're using it.

## 2.2.0

- **PIN lock** (Settings → Privacy): lock Task Master behind a 4-digit PIN, entered on a keypad. Your tasks
  and screen time stay hidden until it's typed. Optional auto-lock after about a minute idle, and a "Lock now"
  button. (The PIN is stored only as a salted hash – never the digits. JSON day-files stay readable as before.)
- **Hide "Exit" from the ⋯ menu** (Settings → Updates & system): when off, Task Master can be closed only
  from its taskbar tray icon.
- **Focus lock / hard close** (Settings → Updates & system, off by default): makes the app very hard to close
  on purpose – closing needs three correctly typed 20-character codes (a mistake adds a 1-minute wait, 30s
  between codes). An openly named helper, "Task Master Guardian", re-opens Task Master if it's closed another
  way, including from Task Manager or after a reboot. You agree each time you turn it on; turning it off needs
  the same test. Recovery: a `DISABLE_GUARDIAN.txt` file in the data folder, or uninstalling.
- Fixed: deleting a task did nothing (a regression from 2.0.1). Delete works again everywhere, including
  "only this one" / "this & all future" for repeating tasks, and the change reaches Google Calendar.
- Fixed: the widget could jump above your other apps after using its menu or a dialog.

## 2.1.3

- Fixed: deleting a task did nothing (the delete step had gone missing in 2.0.1). Delete works again
  from the task menu, the Bucket list and the edit dialog, including "only this one" and
  "this & all future" for repeating tasks; the change also goes to Google Calendar.
- Fixed: "Edit this & all future" on repeating tasks.
- Fixed: the widget could jump above your browser and other apps after using its menu or a dialog.
  Settings / Calendar windows also stop staying on top once you switch to another app.

## 2.1.2

- Graphics mode: dragging a glass window no longer glitches. While it moves it uses plain tinted
  glass (no blur, so no lag or flicker), and switches back to the frosted blur once when you let go.
- Window moves are bundled to at most one per frame, so dragging stays smooth and light on the PC.
- Fixed: in Graphics mode Task Master could close by itself when you switched windows (the
  "which window is active" signal from Windows touched the UI at an unsafe moment).

## 2.1.1

- Graphics mode: the widget can be dragged from anywhere on the glass again (clicks on the
  see-through glass no longer fall through to the desktop), also Settings / Calendar windows.
- Graphics mode: no more dark fringes around text and round shapes – edges now blend into the glass.
- Graphics mode: smoother moving – a lighter blur is used while a window moves, acrylic comes back
  when it stops.
- Menus, Settings, Calendar and task dialogs always open in front of the widget (they could end up
  behind it when the desktop was showing or the widget was pinned "On top").

## Task Master 2.1.0

- **Graphics mode** (Settings → Appearance, also asked in the installer and on first start; off by default):
  a liquid-glass look – the whole app (widget, settings, calendar, dialogs) is frosted glass over your desktop,
  with only a hint of your wallpaper's colour blended in
- Off = **full performance mode** with the flat dark look and no GPU use
- **Add task** button is now above the screen-time card
- New setting to **hide the screen-time card**
- The task list is only redrawn when something on it actually changed

## Task Master 2.0.4

- New setting **Start minimized** (Settings → Updates & system): when Windows starts Task Master, it waits in the tray instead of showing the widget. Click the tray icon to show it.

## Task Master 2.0.3

- The widget now shows **only today's tasks**
- New red **Bucket list** folder on top: tasks you missed on earlier days. Pick a new time (calendar icon) or delete them (✕). It only appears when something was missed; click it to fold/unfold
- **Double-click the Tasks icon** to check Google Calendar for changes right away
- Changes you make in Task Master reach Google Calendar within about a second

## Task Master 2.0.2

- **Your main Google Calendar now syncs too**: events you add, move or delete there show up in Task Master (from a week ago to 60 days ahead). Click **Sign in again** in Settings once to allow it.
- **Tray icon fixed**: left-click hides/shows the widget, right-click opens the menu. Choosing a menu item no longer closes Task Master.
- The tray menu now uses the same dark rounded style as the rest of the app.

## Task Master 2.0.1

- **Tray icon** in the notification area: click to hide/show the widget; right-click for Calendar, Settings, Check for updates, Restart and Exit
- Hover the tray icon to see today's screen time
- Widget menu: Hide to tray, Check for updates, Restart
- New **Settings** window with pages (Google Calendar, Appearance, Reminders, Screen time, Privacy, Updates & system) and smooth sliders
- New dark rounded drop-down menus
- **Sign in** button in the widget header when you are not signed in to Google
- Google sync now shows the real problem (e.g. "Google Calendar API is turned off") with a button to fix it, instead of "Offline"
- Fixed: Google profile photo was not downloaded
- Checks that the calendar permission was given when you sign in

## Task Master 2.0.0

- Now called **Task Master**, with its own installer (no admin rights needed)
- **Google Calendar sync** – sign in with Google; tasks go to a "Task Master" calendar and changes made there come back
- **Automatic updates** – checks GitHub when it starts; you choose when to install
- Privacy notice on first start; "Start with Windows" is off unless you turn it on
- Google Calendar–style calendar (Day / Week / Month / Schedule)
- Screen time with charts, apps opened/closed times and websites grouped by domain
