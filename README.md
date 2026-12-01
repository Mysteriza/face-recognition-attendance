# Face ID Kiosk: local attendance on a small board

**English** | [Bahasa Indonesia](README.id.md)

> **Learning project.** Built to study face recognition and attendance rules. It is
> not a product, not certified for payroll or disciplinary decisions, and not a
> substitute for a supervised check-in.

A single full-screen kiosk for a Raspberry Pi 4 with 4 GB of RAM. The camera watches
the doorway, one face is confirmed at a time, and the employee presses CHECK-IN or
CHECK-OUT. Everything stays on the machine: no cloud, no account, no network after the
face model is downloaded once.

## Screenshots

The kiosk capture leaves the camera idle so no face is shown. Admin screens use
fictitious names and attendance rows.

![Kiosk start screen](screenshots/kiosk.png)

![Admin menu](screenshots/admin-menu.png)

![PIN gate](screenshots/admin-pin.png)

![Attendance list](screenshots/admin-attendance.png)

![Manual attendance](screenshots/admin-manual.png)

![Face registration](screenshots/admin-enrollment.png)

## What it does

- **Press a mode, then scan.** CHECK-IN or CHECK-OUT arms the camera. One confirmed live
  face is saved automatically, then the buttons unlock for the next person. More than one
  face in frame means nothing is saved.
- **Late compensation.** The shipped hours are 09:00 to 17:00 with a 10-minute grace
  period, so the check-in cutoff is 09:10. Arriving at 09:20 records 10 late minutes and
  the kiosk refuses a check-out before 17:10.
- **No duplicates.** Check-in and check-out are each written once per day. A second
  attempt shows the time already recorded.
- **Admin behind a PIN.** The admin menu registers faces, opens the attendance list, and
  writes a manual day with a required reason. An early check-out needs an explicit
  admin override and is written to the audit log.
- **Encrypted local storage.** Names, face embeddings, attendance notes, and the admin
  PIN hash are encrypted with AES-GCM. The database key and every copy of the database
  are owner-only.
- **Designed for weak hardware.** A 4 GB board gets the `sbc` profile: 256-pixel
  detector, one inference thread, detection every fourth frame, 20 FPS camera.

## How it works

1. An administrator opens ADMIN, enters the PIN, and records a person in five guided
   poses. The program stores numerical fingerprints, never a photo.
2. The employee presses CHECK-IN or CHECK-OUT. The camera starts scanning and boxes
   follow every face in view.
3. When exactly one face is confirmed, the attendance row is written automatically and
   the buttons unlock for the next person. A duplicate, an early check-out, or a photo
   shows a clear message instead of writing.
4. The result stays on screen for six seconds while the camera is idle, then the screen
   returns to the start state.

The desktop dashboard that used to ship with this project has been removed. The kiosk
is the only GUI.

## Install

You need Python 3.11 to 3.14, about 1.2 GB of free disk, and a webcam. Linux, Windows,
and macOS work, but the supported deployment is 64-bit Raspberry Pi OS Trixie with
Python 3.13.

```bash
python install.py
```

On Linux use `python3 install.py`. The script creates `.venv`, installs the pinned
requirements, prepares the folders, creates the encryption key, downloads the
`buffalo_s` model once, and runs a self-check. It is safe to run again.

The upper bound is ONNX Runtime: the pinned build publishes wheels up to CPython 3.14,
not 3.15. If `python3` is newer, point the installer at a supported interpreter:

```bash
python3.12 install.py
```

### Raspberry Pi 4

Use **64-bit Raspberry Pi OS Trixie** and install the venv package first:

```bash
sudo apt install python3-venv
python3 install.py
```

`install.py` rejects 32-bit ARM, Python older than 3.12 on ARM, and glibc older than
2.39, because the pinned wheels and PySide6 6.12 need them. The board picks the `sbc`
profile automatically. Delete `settings.json` when moving the project from another
machine, or its pinned detector size overrides the board profile.

A Pi has no battery-backed clock. Enable network time or fit an RTC before using the
attendance rules; otherwise a power cut records the wrong hours. Use a good power
supply and active cooling. A USB SSD is safer for the database than a microSD card.

To start the kiosk at login, copy `deploy/faceid-kiosk.service` to
`~/.config/systemd/user/`, fix its two paths, then run:

```bash
systemctl --user enable --now faceid-kiosk.service
```

## Using it

```bash
python main.py
```

`python main.py kiosk` is the same command. The screen starts with both buttons ready.
Press CHECK-IN, stand in front of the camera, and wait for the automatic save. The screen
shows each step, how many faces are visible, the match progress, and the exact reason
when a save is refused. Press BATAL to stop a scan; an armed scan expires after 30
seconds so it cannot stay ready for the wrong person.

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

The admin menu has four actions: today's attendance list, manual attendance entry, face
registration, and leaving the menu. The list can export the selected month to CSV and
delete a wrong row; both actions are audited.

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
