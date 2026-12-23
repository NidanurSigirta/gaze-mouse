"""Command line: ``gaze-mouse <command> [--profile NAME]``.

Commands, in the order a new user runs them::

    gaze-mouse setup     --profile ayse   # first use: 2 calibrations (~2 min each) + training
    gaze-mouse calibrate --profile ayse   # or step by step: one more recording
    gaze-mouse train     --profile ayse   # trains the personal gaze model
    gaze-mouse run       --profile ayse   # live use (add --show-gaze for demo videos)
    gaze-mouse report                     # anonymous summary of all profiles' sessions

    gaze-mouse start                      # setup if needed, then run, then export (what
                                          # GazeMouse.exe does on a double click)
    gaze-mouse export                     # session logs -> one zip to send to the study lead
    gaze-mouse import FILE.zip --profile p01   # the study lead adds a participant's zip
"""

from __future__ import annotations

import argparse
import contextlib
import json
import sys
import time
import traceback
import zipfile
from dataclasses import replace
from pathlib import Path

from . import __version__, i18n, paths
from .config import DEFAULT


def _cmd_calibrate(args) -> int:
    from .collect import record

    return 0 if record(args.profile, args.lang) else 1


def _cmd_train(args) -> int:
    from .tracking import model

    files = paths.calibration_files(args.profile)
    if not files:
        print(f"No calibration recordings for profile '{args.profile}'. Run 'gaze-mouse calibrate' first.")
        return 1
    recordings = [model.load_recording(f) for f in files]
    m = model.train(recordings)
    out = paths.model_path(args.profile)
    model.save(m, recordings, out)
    print(f"Trained on {len(recordings)} recording(s): {out}")
    print("Error on dots never trained on (median, cm):")
    for r in recordings:
        q = model.evaluate(m, r)
        head = f"{q['head_cm']:.2f}" if q["head_cm"] is not None else "-  (old recording, no head phase)"
        print(f"  {r.name:28s} still head {q['still_cm']:.2f}   moving head {head}")
    if len(recordings) < 2:
        print("Tip: record 2-3 calibrations on different sittings; the model gets much more robust.")
    if not any(r.has_head_phase for r in recordings):
        print(
            "Tip: new recordings include a head-movement phase that makes the cursor steadier when you move."
        )
    return 0


def _cmd_setup(args) -> int:
    """First use in one go: a few calibration recordings, then training."""
    from .collect import record

    tr = args.lang == "tr"
    for i in range(args.rounds):
        print(f"{'Kalibrasyon' if tr else 'Calibration'} {i + 1}/{args.rounds}", flush=True)
        if record(args.profile, args.lang, (i + 1, args.rounds)):
            continue
        # Live test 33: the second round was cancelled and the first one was thrown away with it
        if not paths.calibration_files(args.profile):
            print("Kalibrasyon iptal edildi." if tr else "Calibration was cancelled.")
            return 1
        print(
            "Bu tur atlandi; mevcut kayitla devam ediliyor."
            if tr
            else "Round skipped; going on with the recording(s) made.",
            flush=True,
        )
        break
    return _cmd_train(args)


def _cmd_run(args) -> int:
    from .interaction.app import App

    if not paths.model_path(args.profile).exists():
        print(f"No gaze model for profile '{args.profile}'. Run 'gaze-mouse setup' first.")
        return 1
    cfg = replace(DEFAULT, language=args.lang)
    print(__doc__ if args.verbose else "Gaze Mouse - F8 pause, F9 quit", flush=True)
    App(args.profile, cfg, show_gaze=args.show_gaze).run()
    return 0


RESULTS_PREFIX = "gaze-mouse-sonuclar"


def export_results(profile: str, out_dir: Path) -> Path | None:
    """Zip the profile's session logs (gaze numbers, event kinds and timings - no images, no
    typed text) into ``out_dir``, for a participant to send to the study lead. ``None`` if the
    profile has no sessions."""
    files = paths.session_files(profile)
    if not files:
        return None
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{RESULTS_PREFIX}-{time.strftime('%Y%m%d-%H%M%S')}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(f, f.name)
    return out


def import_results(zip_file: Path, profile: str) -> int:
    """Add the session logs of a participant's zip to ``profile``. Only ``session_*.npz`` files
    are taken (nothing else is extracted, and no paths from inside the zip are used)."""
    dest = paths.profile_dir(profile, create=True)
    n = 0
    with zipfile.ZipFile(zip_file) as z:
        for name in z.namelist():
            base = Path(name).name
            if base.startswith("session_") and base.endswith(".npz") and base == name:
                (dest / base).write_bytes(z.read(name))
                n += 1
    return n


def _cmd_export(args) -> int:
    out = export_results(args.profile, Path(args.out) if args.out else paths.data_root().parent)
    if out is None:
        print("No sessions to export yet.")
        return 1
    print(f"Results: {out}")
    return 0


def _cmd_import(args) -> int:
    n = import_results(Path(args.file), args.profile)
    print(f"{n} session(s) added to profile '{args.profile}'. Now: gaze-mouse report {args.profile}")
    return 0 if n else 1


def _cmd_start(args) -> int:
    """Double-click flow: first use runs the setup; then live use; afterwards the session logs
    are put into one zip next to the program, ready to send."""
    tr = args.lang == "tr"
    if not paths.model_path(args.profile).exists():
        print(
            "Ilk kullanim: ekrandaki noktalara bakin (2 kez, ~2'ser dakika)."
            if tr
            else "First use: look at the dots on the screen (twice, ~2 minutes each).",
            flush=True,
        )
        if _cmd_setup(args) != 0:
            return 1
    code = _cmd_run(args)
    out = export_results(args.profile, paths.data_root().parent)
    if out is not None:
        msg = "Sonuclar bu dosyada (gondermek icin): " if tr else "Your results (to send): "
        print(msg + str(out), flush=True)
    return code


def selftest() -> list[tuple[str, str]]:
    """Load every heavy part without a camera or a screen action: used to check the packaged
    program on this computer and in the release pipeline. Returns (part, "ok" / error)."""
    import numpy as np

    def mediapipe_face_mesh():
        import mediapipe as mp

        with mp.solutions.face_mesh.FaceMesh(max_num_faces=1, refine_landmarks=True) as mesh:
            mesh.process(np.zeros((480, 640, 3), np.uint8))

    def gaze_model():
        from sklearn.linear_model import RidgeCV

        RidgeCV().fit(np.random.default_rng(0).normal(size=(20, 16)), np.zeros((20, 2)))

    def screen_and_menu():
        from .ui.talk import TalkBoard, load_phrases

        TalkBoard(1920, 1080, load_phrases("tr")).render()

    def desktop_control():
        import pynput.keyboard
        import pynput.mouse  # noqa: F401

        if sys.platform == "win32":
            import uiautomation  # noqa: F401

    def voice():
        if sys.platform != "win32":
            return
        import comtypes

        from .interaction.speech import _make_voice

        comtypes.CoInitialize()
        print(f"    voice: {_make_voice('tr').Voice.GetDescription()}")

    results = []
    for name, check in [
        ("mediapipe face mesh", mediapipe_face_mesh),
        ("gaze model (scikit-learn)", gaze_model),
        ("menus and fonts", screen_and_menu),
        ("mouse, keyboard, UI Automation", desktop_control),
        ("speech", voice),
    ]:
        try:
            check()
            results.append((name, "ok"))
        except Exception as e:  # report every part, do not stop at the first
            # Without a voice the program still works (only the talk board is silent)
            level = "warning" if name == "speech" else "error"
            results.append((name, f"{level}: {type(e).__name__}: {e}"))
    return results


def _cmd_selftest(_args) -> int:
    results = selftest()
    for name, status in results:
        print(f"  {name:32s} {status}")
    return 1 if any(s.startswith("error") for _, s in results) else 0


def _cmd_report(args) -> int:
    from . import report

    rows, details = report.build(args.profiles or None, args.last)
    if not rows:
        print("No session logs found.")
        return 1
    print(report.markdown_table(rows))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump({"participants": rows, "sessions": details}, f, indent=2)
        print(f"\nDetails: {args.json}")
    return 0


def _cmd_profiles(_args) -> int:
    for p in paths.profiles():
        n_cal, n_ses = len(paths.calibration_files(p)), len(paths.session_files(p))
        model = "model" if paths.model_path(p).exists() else "no model"
        print(f"{p:16s} {n_cal} calibration(s), {n_ses} session(s), {model}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gaze-mouse", description="Hands-free computer control with a webcam."
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    def with_profile(p):
        p.add_argument("--profile", default=paths.DEFAULT_PROFILE, help="whose data to use (one per person)")
        p.add_argument("--lang", default="tr", choices=i18n.LANGUAGES, help="on-screen language")
        return p

    with_profile(sub.add_parser("calibrate", help="record calibration data (~1.5 min)")).set_defaults(
        func=_cmd_calibrate
    )
    setup = with_profile(sub.add_parser("setup", help="first use: calibrate a few times, then train"))
    setup.add_argument("--rounds", type=int, default=2, help="number of calibration recordings")
    setup.set_defaults(func=_cmd_setup)
    with_profile(sub.add_parser("train", help="train the gaze model of a profile")).set_defaults(
        func=_cmd_train
    )
    run = with_profile(sub.add_parser("run", help="live gaze control"))
    run.add_argument("--show-gaze", action="store_true", help="show a ring where you look (for demo videos)")
    run.add_argument("-v", "--verbose", action="store_true")
    run.set_defaults(func=_cmd_run)
    rep = sub.add_parser("report", help="anonymous summary of session logs")
    rep.add_argument("profiles", nargs="*", help="profiles to include (default: all)")
    rep.add_argument("--last", type=int, help="only the last N sessions of each profile")
    rep.add_argument("--json", help="also write per-session details to this JSON file")
    rep.set_defaults(func=_cmd_report)
    sub.add_parser("profiles", help="list profiles").set_defaults(func=_cmd_profiles)
    start = with_profile(sub.add_parser("start", help="setup if needed, run, then export the results"))
    start.add_argument("--rounds", type=int, default=2, help=argparse.SUPPRESS)
    start.add_argument("--show-gaze", action="store_true", help=argparse.SUPPRESS)
    start.add_argument("-v", "--verbose", action="store_true", help=argparse.SUPPRESS)
    start.set_defaults(func=_cmd_start)
    exp = with_profile(sub.add_parser("export", help="zip the session logs to send to the study lead"))
    exp.add_argument("--out", help="folder for the zip (default: next to the data folder)")
    exp.set_defaults(func=_cmd_export)
    imp = sub.add_parser("import", help="add a participant's results zip to a profile")
    imp.add_argument("file", help="the gaze-mouse-sonuclar-*.zip file")
    imp.add_argument("--profile", required=True, help="participant code, for example p01")
    imp.set_defaults(func=_cmd_import)
    sub.add_parser("selftest", help="check that every part loads (no camera needed)").set_defaults(
        func=_cmd_selftest
    )
    return parser


LOG_NAME = "gaze-mouse-log.txt"


class _Tee:
    """Writes to the console and to the log file."""

    def __init__(self, *streams):
        self.streams = streams

    def write(self, s):
        for st in self.streams:
            with contextlib.suppress(Exception):
                st.write(s)
                st.flush()
        return len(s)

    def flush(self):
        for st in self.streams:
            with contextlib.suppress(Exception):
                st.flush()


def run_logged(argv: list[str], log_file: Path) -> int:
    """Run with every message - and the error, if the program fails - also written to
    ``log_file``, so a participant can send it. The log has the program's messages only: no
    images, no typed or spoken text, no names of what was clicked."""
    out, err = sys.stdout, sys.stderr
    with contextlib.suppress(OSError):
        log_file.parent.mkdir(parents=True, exist_ok=True)
    with open(log_file, "a", encoding="utf-8") as log:
        log.write(f"\n=== Gaze Mouse {__version__}  {time.strftime('%Y-%m-%d %H:%M:%S')} ===\n")
        sys.stdout, sys.stderr = _Tee(out, log), _Tee(err, log)
        try:
            return main(argv)
        except SystemExit as e:
            if e.code not in (None, 0):
                print(e.code)
            return 1 if e.code not in (None, 0) else 0
        except BaseException:
            traceback.print_exc()
            print(
                f"\nProgram bir hatayla durdu. Lutfen {log_file.name} dosyasini gonderin.\n"
                f"The program stopped with an error. Please send {log_file.name}."
            )
            return 1
        finally:
            sys.stdout, sys.stderr = out, err


def main(argv: list[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    if not argv and paths.is_frozen():  # GazeMouse.exe double-clicked
        code = run_logged(["start"], paths.data_root().parent / LOG_NAME)
        input("\nEnter: kapat / close")
        return code
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except ValueError as e:  # for example an invalid profile name
        print(f"error: {e}", file=sys.stderr)
        return 2
