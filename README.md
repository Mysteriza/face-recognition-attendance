# Face ID Kiosk: local attendance on a small board

**English** | [Bahasa Indonesia](README.id.md)

> **Learning project.** Built to study face recognition and attendance rules. It is not
> a product, not certified for payroll or discipline, and not a substitute for a human.

A full-screen kiosk for a Raspberry Pi 4 with 4 GB of RAM. The camera watches the
doorway, one face is confirmed at a time, and the employee presses CHECK-IN or CHECK-OUT.
Everything stays local: no cloud, no account, no network after the one model download.

## Screenshots

Kiosk capture leaves the camera idle; admin screens use fictitious names and rows.

![Kiosk start screen](screenshots/kiosk.png)

![Admin menu](screenshots/admin-menu.png)

![PIN gate](screenshots/admin-pin.png)

![Attendance list](screenshots/admin-attendance.png)

![Manual attendance](screenshots/admin-manual.png)

![Face registration](screenshots/admin-enrollment.png)

## What it does

- **Recognition before a click.** The camera scans continuously and labels faces with
  name and confidence. CHECK-IN or CHECK-OUT arms the automatic save; more than one face
  in frame means nothing is saved, and the buttons unlock for the next person.
- **Late compensation.** The shipped hours are 09:00 to 17:00 with a 10-minute grace
  period, so the check-in cutoff is 09:10. Arriving at 09:20 records 10 late minutes and
  the kiosk refuses a check-out before 17:10.
- **No duplicates.** Check-in and check-out are each written once per day. A second
  attempt shows the time already recorded.
- **Admin behind a PIN.** The admin menu registers faces, opens the attendance list, and
  writes a manual day with a required reason. Selected rows turn green; one row can be
  edited, one or many can be deleted. An early check-out needs an admin override and is audited.
- **Encrypted local storage.** Names, face embeddings, attendance notes, and the admin
  PIN hash are encrypted with AES-GCM. The database key and every copy of the database
  are owner-only.
- **Designed for weak hardware.** A 4 GB board gets the `sbc` profile: 256-pixel
  detector, one inference thread, detection every fourth frame, 20 FPS camera, and ONNX
  Runtime worker threads that sleep instead of spinning between frames.

## How it works

1. An administrator opens ADMIN, enters the PIN, and records a person in five guided
   poses, with a moving head diagram showing each turn or tilt. No photo is stored.
2. The camera scans continuously; boxes follow every face, even before a button is pressed.
3. The employee presses CHECK-IN or CHECK-OUT, then the kiosk arms the save. When
   exactly one face is confirmed, the row is written automatically and the buttons
   unlock for the next person. A duplicate, an early check-out, or a photo shows a
   clear message instead of writing.
4. The result stays on screen for six seconds while the camera is idle, then the screen
   returns to the start state.

The desktop dashboard that used to ship with this project has been removed. The kiosk
is the only GUI.

## Quick start

```bash
python main.py
```

On Linux, macOS, and Raspberry Pi use `python3 main.py`.

The first run checks Python and platform, creates `.venv`, installs pinned dependencies
(about 200 MB), downloads the model (about 120 MB, once), creates key/database/settings,
then opens the kiosk. Internet is needed once; later starts open in seconds.

A half-installed or copied `.venv` is repaired or rebuilt, and `install.py` remains for
an explicit setup. The only OS package you may need provides `venv`; see below.

## Install by system

You need Python 3.11 to 3.14 and a webcam. Python 3.15 is not supported yet because the
pinned ONNX Runtime build has no wheel for it; use 3.12 or 3.13 in that case.

### Windows 10 and 11

Install Python 3.12 or 3.13 from [python.org](https://www.python.org/downloads/) and tick
**Add python.exe to PATH**. Open PowerShell in the project folder and run:

```powershell
python main.py
```

If `python` is not found, use `py -3.12 main.py`. Allow the camera in
**Settings > Privacy > Camera**. No virtualenv command or administrator shell is needed.

### Linux

Ubuntu and Debian:

```bash
sudo apt update && sudo apt install python3 python3-venv
python3 main.py
```

Fedora: `sudo dnf install python3`, then `python3 main.py`. If `python3 --version` is
3.15 or newer, call a supported interpreter explicitly, for example `python3.12 main.py`.

### macOS

Install Python 3.12 or 3.13 from [python.org](https://www.python.org/downloads/) or with
`brew install python@3.13`, then run `python3 main.py`. Allow camera access when macOS
asks. If Homebrew is not linked as `python3`, use `python3.13 main.py`.

### Raspberry Pi 4

Use **64-bit Raspberry Pi OS Trixie**, which ships Python 3.13:

```bash
sudo apt update && sudo apt install python3-venv
python3 main.py
```

The board gets the `sbc` profile automatically. Delete `settings.json` when moving the
project from another machine. Enable network time or fit an RTC, use a good power supply
and active cooling, and prefer a USB SSD for the database.

To start at login, copy `deploy/faceid-kiosk.service` to `~/.config/systemd/user/`, fix
its two paths, then run `systemctl --user enable --now faceid-kiosk.service`.

### If setup stops

| Symptom | What to do |
| --- | --- |
| `python` not found | Install Python, or use `py -3.12 main.py` on Windows |
| Python 3.15 or newer | Run `python3.12 main.py` or another supported interpreter |
| `No module named venv` | Debian/Ubuntu/Pi: `sudo apt install python3-venv` |
| Download fails | Check the network, then run `python main.py` again |
| Camera does not open | Close other camera apps and check OS camera permission |

## Using it

```bash
python main.py
```

`python main.py kiosk` is the same command. The screen starts with both buttons ready.
Press CHECK-IN, stand in front of the camera, and wait for the automatic save. Green
means saved, amber means a warning or duplicate, and red means it was refused. The screen
shows the visible faces, match progress, and the exact reason. Press BATAL to stop a
scan; an armed scan expires after 30 seconds so it cannot stay ready for the wrong person.

The first time an administrator presses ADMIN, the screen asks for a six-digit PIN. You
can provision it before the first run:

```bash
FACEID_ADMIN_PIN=123456 python main.py
```

The PIN is stored as an encrypted scrypt hash in the `admin_credentials` table. Five
wrong attempts lock the keypad for a minute, the lockout survives a restart, and the
admin menu locks itself after two minutes without activity.

Forgot the PIN:

```bash
python main.py admin-pin --reset
```

The admin menu covers attendance, manual entry, face registration, language, and leaving.
Change language from ADMIN > Ganti bahasa / Language. Click a row to highlight it, then
Edit baris; use Ctrl+click, Shift+click, or Pilih semua to mark several rows and
Hapus N baris removes them together. A double-click opens the editor. Export, edit, and
delete are audited.

### Maintenance commands

```bash
python main.py status
python main.py attendance
python main.py attendance --export --start 2026-11-01 --end 2026-11-30
python main.py list
python main.py deactivate 003
python main.py delete 003
python main.py backup
python main.py audit
python main.py providers
python main.py benchmark
```

### Stopping it

From the terminal press `Ctrl+C`. The kiosk handles it and closes cleanly. `Ctrl+Q` also
quits the window. Under systemd use `systemctl --user stop faceid-kiosk`. The admin menu
only locks the menu; it does not exit the application.

There is no settings screen. The effective values are printed by
`python main.py settings`; change them in `settings.json` (sparse overrides) or in
`config.yaml` (shipped defaults). Camera, detector, and working hours are all there.

## Where your files live

| Path | What it is |
| --- | --- |
| `database/face_database.db` | Identities, embeddings, attendance, PIN, audit |
| `database/face_key.bin` | The key that unlocks the encrypted values |
| `models/buffalo_s/` | The face model |
| `settings.json` | Your overrides of the shipped configuration |
| `deploy/` | The systemd user unit |

Keep a copy of the key somewhere else, on a USB stick for example. A copy of the
database without the key cannot be read, and there is no way back: every face would
have to be recorded again.

## Limits worth knowing

- **The photo check is not certification.** It catches a flat photo or a still image on
  a screen while the face moves. It does not catch a video replay, a mask, or a person
  who never moves.
- **The similarity percentage is not a probability.** It compares measurements in
  embedding space.
- **Attendance trusts the machine clock.** A Pi without NTP or an RTC will drift.
- **One row per day.** A check-out after midnight belongs to the next day; overnight
  shifts need the admin's manual entry.
- **The admin PIN is a screen lock.** It stops a passer-by, not someone with the key or
  code execution as the same user.
- **Losing the key loses the data.**
- **One camera per program.** Two kiosk processes cannot share one camera.

## Development

Deeper architecture notes, schema, tuning, and troubleshooting live in
[TECHNICAL.md](TECHNICAL.md).

```bash
python -m unittest discover
uv tool run ruff check . --exclude .venv
uv tool run pyright
```

Tests use doubles for the camera and the model, so the suite runs offline. The kiosk
tests run on the offscreen Qt platform.

## Privacy

Names, face data, attendance notes, and the admin PIN hash stay in
`database/face_database.db`, encrypted under the key in `database/face_key.bin`.
Exported CSV files are plain text with full names and notes; they are created owner-only
and must be moved deliberately.

No telemetry, no upload, and no network access once the model is on disk.
