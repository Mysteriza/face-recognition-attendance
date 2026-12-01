"""Command line entry point.

    python main.py                 launch the full-screen attendance kiosk
    python main.py kiosk           same, explicit command
    python main.py list            list registered identities
    python main.py deactivate 003  stop matching this identity, keep the history
    python main.py delete 003      delete an identity and its attendance
    python main.py attendance      today's presence list
    python main.py attendance --export --start 2026-11-01 --end 2026-11-30
    python main.py backup          consistent copy of the database
    python main.py admin-pin --reset   remove the kiosk admin PIN
    python main.py audit           recent changes made through the app
    python main.py status          environment, model and database summary
    python main.py benchmark       measure performance and write a JSON report
    python main.py providers       compare CPU and GPU execution providers
    python main.py settings        show the effective configuration

Every command loads `config.yaml`, then the hardware performance tier, then
`settings.json`, so the CLI and the window always behave identically. A database
key protected by a passphrase is unlocked with `--passphrase` or the
FACEID_PASSPHRASE environment variable.
"""

from __future__ import annotations

import argparse
import importlib.util
import logging
import os
import signal
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
VENV_DIR = PROJECT_ROOT / ".venv"
REQUIRED_MODULES = (
    "cv2",
    "yaml",
    "numpy",
    "PySide6",
    "cryptography",
    "insightface",
    "onnxruntime",
)
_BOOTSTRAP_MARKER = "FACEID_BOOTSTRAPPED"


def venv_python() -> Path:
    """Interpreter inside this project's private environment."""
    if sys.platform.startswith("win"):
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python"


def missing_modules() -> list[str]:
    """Third-party modules that are not importable in this interpreter."""
    missing: list[str] = []
    for name in REQUIRED_MODULES:
        try:
            found = importlib.util.find_spec(name)
        except (ImportError, ValueError):
            found = None
        if found is None:
            missing.append(name)
    return missing


def _installer() -> int:
    print("First run: setting up the private environment. This may take a few minutes.")
    print("The face model, about 120 MB, is downloaded once.")
    sys.stdout.flush()
    result = subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "install.py")],
        cwd=PROJECT_ROOT,
        check=False,
    )
    return result.returncode


def ensure_environment() -> None:
    """Install missing dependencies, then re-enter the project's own interpreter."""
    missing = missing_modules()
    if not missing:
        return
    if os.environ.get(_BOOTSTRAP_MARKER) == "1":
        print(
            "Setup finished, but these modules are still missing: "
            + ", ".join(missing)
            + ". Run `python install.py` and read the error above.",
            file=sys.stderr,
        )
        raise SystemExit(1)

    print("Missing Python modules: " + ", ".join(missing))
    code = _installer()
    if code != 0:
        raise SystemExit(code)

    target = venv_python()
    if not target.is_file():
        print(f"The installer did not create {target}.", file=sys.stderr)
        raise SystemExit(1)
    if Path(sys.prefix).resolve() == VENV_DIR.resolve():
        return

    env = os.environ.copy()
    env[_BOOTSTRAP_MARKER] = "1"
    result = subprocess.run(
        [str(target), str(PROJECT_ROOT / "main.py"), *sys.argv[1:]],
        cwd=PROJECT_ROOT,
        env=env,
        check=False,
    )
    raise SystemExit(result.returncode)


ensure_environment()

from config import ConfigError, load_config
from src.application import Application
from src.database import DatabaseError, EmployeeNotFoundError

# OpenCV can install its own SIGINT policy during import; restore the safe default
# until run_kiosk swaps in the graceful Qt handler.
signal.signal(signal.SIGINT, signal.SIG_DFL)

LOGGER = logging.getLogger("faceid")


def configure_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def _load_application(args: argparse.Namespace) -> Application:
    config_path = Path(args.config).expanduser() if args.config else None
    config = load_config(config_path)
    configure_logging(config.log_level)
    application = Application(config, passphrase=getattr(args, "passphrase", None))
    if config.log_level != application.config.log_level:
        configure_logging(application.config.log_level)
    return application


def command_kiosk(args: argparse.Namespace) -> int:
    application = _load_application(args)
    try:
        from src.gui.kiosk import run_kiosk

        return run_kiosk(application)
    except ImportError as exc:
        print(f"The kiosk needs PySide6: {exc}", file=sys.stderr)
        print("Run `python install.py`.", file=sys.stderr)
        return 2
    finally:
        application.close()


def command_status(args: argparse.Namespace) -> int:
    application = _load_application(args)
    try:
        for line in application.describe_environment():
            print(line)
        database = application.database
        records = database.list_employees()
        print(f"Identities        {len(records)} ({database.count_employees()} rows)")
        for record in records:
            print(f"  {record.summary}")
        if database.model_signature:
            print(f"Embeddings from   {database.model_signature}")
        cameras = application.probe_cameras()
        print(f"Cameras           {cameras if cameras else 'none detected'}")
    except DatabaseError as exc:
        print(f"Database problem: {exc}", file=sys.stderr)
        return 1
    finally:
        application.close()
    return 0


def command_settings(args: argparse.Namespace) -> int:
    application = _load_application(args)
    try:
        print(f"Configuration    {application.config.source_path}")
        print(f"Settings file    {application.settings.path}")
        print(f"Performance tier {application.tier}")
        for name, values in application.config.to_mapping().items():
            print(f"\n[{name}]")
            for key, value in values.items():
                print(f"  {key:<28} {value}")
        if not application.settings.path.is_file():
            print("\nNo settings.json yet; values above come from config.yaml and the tier.")
    finally:
        application.close()
    return 0


def command_list(args: argparse.Namespace) -> int:
    application = _load_application(args)
    try:
        records = application.database.list_employees()
    except DatabaseError as exc:
        print(f"Database problem: {exc}", file=sys.stderr)
        return 1
    finally:
        application.close()

    if not records:
        print("No identities registered. Run `python main.py register`.")
        return 0
    print(f"{len(records)} identit{'y' if len(records) == 1 else 'ies'}:")
    for record in records:
        print(f"  {record.summary}")
    return 0


def command_delete(args: argparse.Namespace) -> int:
    application = _load_application(args)
    try:
        deleted = application.database.delete_employee(args.employee_id)
    except (DatabaseError, EmployeeNotFoundError) as exc:
        print(f"Could not delete {args.employee_id}: {exc}", file=sys.stderr)
        return 1
    finally:
        application.close()
    print(f"Deleted {args.employee_id}." if deleted else f"{args.employee_id} was not found.")
    return 0 if deleted else 1


def command_deactivate(args: argparse.Namespace) -> int:
    application = _load_application(args)
    try:
        record = application.database.set_employee_active(args.employee_id, not args.undo)
    except (DatabaseError, EmployeeNotFoundError) as exc:
        print(f"Could not update {args.employee_id}: {exc}", file=sys.stderr)
        return 1
    finally:
        application.close()
    state = "active" if record.active else "inactive"
    print(f"{record.employee_id} ({record.full_name}) is now {state}.")
    return 0


def command_attendance(args: argparse.Namespace) -> int:
    application = _load_application(args)
    service = application.attendance
    try:
        if args.export:
            start = date.fromisoformat(args.start) if args.start else None
            end = date.fromisoformat(args.end) if args.end else None
            stamp = start or date.today()
            target = application.config.attendance_dir / f"attendance-{stamp:%Y-%m}.csv"
            path = service.export_csv(target, start, end)
            print(f"Exported {path}")
            return 0
        if args.delete is not None:
            deleted = service.delete(args.delete)
            print("Deleted." if deleted else "That row no longer exists.")
            return 0 if deleted else 1
        work_date = args.date or service.today()
        entries = service.day(work_date)
    except (DatabaseError, ValueError, OSError) as exc:
        print(f"Attendance error: {exc}", file=sys.stderr)
        return 1
    finally:
        application.close()

    if not entries:
        print(f"Nobody recorded on {work_date}.")
        return 0
    late = sum(1 for entry in entries if entry.status == "late")
    print(f"{len(entries)} present on {work_date} ({late} late):")
    for entry in entries:
        print(f"  {entry.summary}")
    return 0


def command_backup(args: argparse.Namespace) -> int:
    application = _load_application(args)
    try:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        target = application.config.database_path.parent / "backups" / f"faces-{stamp}.db"
        path = application.database.backup_to(target)
        key = application.config.key_path
    except (DatabaseError, OSError) as exc:
        print(f"Backup failed: {exc}", file=sys.stderr)
        return 1
    finally:
        application.close()
    print(f"Database backed up to {path}")
    if application.config.database.encrypt:
        print(f"Copy the key as well, or the backup cannot be read: {key}")
    return 0


def command_admin_pin(args: argparse.Namespace) -> int:
    from src.admin_pin import AdminPinStore

    application = _load_application(args)
    try:
        store = AdminPinStore(application.database)
        if args.reset:
            removed = store.reset()
            print(
                "Administrator PIN removed. The kiosk will ask for a new one."
                if removed
                else "No administrator PIN was stored."
            )
            return 0 if removed else 1
        print("Use --reset to remove the administrator PIN.")
        return 0
    except DatabaseError as exc:
        print(f"Could not update the administrator PIN: {exc}", file=sys.stderr)
        return 1
    finally:
        application.close()


def command_audit(args: argparse.Namespace) -> int:
    application = _load_application(args)
    try:
        entries = application.database.audit_entries(args.limit)
    except DatabaseError as exc:
        print(f"Could not read the audit trail: {exc}", file=sys.stderr)
        return 1
    finally:
        application.close()
    if not entries:
        print("The audit trail is empty.")
        return 0
    for at, action, detail in entries:
        print(f"{at}  {action:<20} {detail}")
    return 0


def command_benchmark(args: argparse.Namespace) -> int:
    from src.benchmark import run_benchmark
    application = _load_application(args)
    try:
        print("Benchmarking the live pipeline. Keep the camera pointed at a face.")
        report = run_benchmark(
            application,
            duration=args.duration,
            warmup=args.warmup,
        )
        print(report.describe())
        target = application.config.benchmark.target_display_fps
        print(report.verdict(target))
        path = report.write(application.config.benchmark_dir)
        print(f"Report written to {path}")
    except Exception as exc:  # noqa: BLE001 - CLI must print, never traceback-dump
        LOGGER.error("Benchmark failed: %s", exc)
        return 1
    finally:
        application.close()
    return 0


def command_providers(args: argparse.Namespace) -> int:
    from src.benchmark import compare_providers, describe_provider_comparison

    application = _load_application(args)
    try:
        print(f"Compute: {application.describe_compute()}")
        print("Timing detection and embedding per execution provider (no camera needed).")
        timings = compare_providers(
            application,
            frames=args.frames,
            providers=args.provider,
            det_size=args.det_size,
        )
        print(describe_provider_comparison(timings))
    except Exception as exc:  # noqa: BLE001 - CLI must print, never traceback-dump
        LOGGER.error("Provider comparison failed: %s", exc)
        return 1
    finally:
        application.close()
    return 0


def command_calibrate(args: argparse.Namespace) -> int:
    from src.calibration import fit
    from src.calibration_audit import measure

    application = _load_application(args)
    try:
        measurement = measure(application.create_gallery())
        if measurement is None:
            print(
                "Need at least two identities, each with two samples, to compare "
                "same-person and different-person scores."
            )
            return 1
        print(measurement.describe())
        calibration = fit(measurement.genuine, measurement.impostor)
        print(calibration.describe())
        threshold = application.config.recognition.similarity_threshold
        print(measurement.threshold_advice(threshold))
        if args.save:
            overrides = {
                "recognition": {
                    "confidence_impostor_ceiling": calibration.impostor_ceiling,
                    "confidence_genuine_floor": calibration.genuine_floor,
                }
            }
            application.save_settings(overrides)
            print("Saved the measured anchors to settings.json.")
        else:
            print("Re-run with --save to use these anchors in the app.")
    except Exception as exc:  # noqa: BLE001 - CLI must print, never traceback-dump
        LOGGER.error("Calibration failed: %s", exc)
        return 1
    finally:
        application.close()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="face-id",
        description="Local face recognition with InsightFace, ONNX Runtime, and SQLite.",
    )
    parser.add_argument("--config", default=None, help="path to config.yaml")
    parser.add_argument(
        "--passphrase",
        default=None,
        help="passphrase for an encrypted database (or set FACEID_PASSPHRASE)",
    )
    parser.add_argument("--version", action="version", version="Face ID 1.0")
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("kiosk", help="launch the full-screen attendance kiosk (default)")
    subparsers.add_parser("status", help="show environment, model, and database summary")
    subparsers.add_parser("settings", help="show the effective configuration")
    subparsers.add_parser("list", help="list registered identities")

    delete = subparsers.add_parser("delete", help="delete an identity and its attendance")
    delete.add_argument("employee_id", help="ID to delete, for example 003")

    deactivate = subparsers.add_parser(
        "deactivate", help="stop matching an identity but keep its history"
    )
    deactivate.add_argument("employee_id", help="ID to deactivate, for example 003")
    deactivate.add_argument("--undo", action="store_true", help="reactivate instead")

    attendance = subparsers.add_parser("attendance", help="show or export attendance")
    attendance.add_argument("--date", default=None, help="day to list, YYYY-MM-DD")
    attendance.add_argument("--export", action="store_true", help="write a CSV instead")
    attendance.add_argument("--start", default=None, help="export from this day")
    attendance.add_argument("--end", default=None, help="export up to this day")
    attendance.add_argument("--delete", type=int, default=None, help="delete one row by id")

    subparsers.add_parser("backup", help="write a consistent copy of the database")

    admin_pin = subparsers.add_parser(
        "admin-pin", help="reset the kiosk administrator PIN"
    )
    admin_pin.add_argument(
        "--reset", action="store_true", help="remove the PIN so the kiosk asks for a new one"
    )

    audit = subparsers.add_parser("audit", help="recent changes made through the app")
    audit.add_argument("--limit", type=int, default=25)
    benchmark = subparsers.add_parser("benchmark", help="measure performance")
    benchmark.add_argument("--duration", type=float, default=None, help="measured seconds")
    benchmark.add_argument("--warmup", type=float, default=None, help="warmup seconds")

    providers = subparsers.add_parser(
        "providers", help="compare CPU and GPU execution providers"
    )
    providers.add_argument(
        "--frames", type=int, default=15, help="frames timed per provider (default 15)"
    )
    providers.add_argument(
        "--provider",
        action="append",
        default=None,
        help="limit the comparison to one provider name (repeatable)",
    )
    providers.add_argument(
        "--det-size",
        type=int,
        default=None,
        help="override model.det_size for the comparison (e.g. 480)",
    )

    calibrate = subparsers.add_parser(
        "calibrate", help="measure the confidence scale on this database"
    )
    calibrate.add_argument(
        "--save",
        action="store_true",
        help="store the measured anchors in settings.json",
    )

    return parser


_HANDLERS = {
    None: command_kiosk,
    "kiosk": command_kiosk,
    "status": command_status,
    "settings": command_settings,
    "list": command_list,
    "delete": command_delete,
    "deactivate": command_deactivate,
    "attendance": command_attendance,
    "backup": command_backup,
    "admin-pin": command_admin_pin,
    "audit": command_audit,
    "benchmark": command_benchmark,
    "providers": command_providers,
    "calibrate": command_calibrate,
}


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    handler = _HANDLERS.get(args.command or None)
    if handler is None:  # pragma: no cover - argparse rejects unknown commands
        parser.print_help()
        return 2
    try:
        return handler(args)
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nInterrupted.")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
