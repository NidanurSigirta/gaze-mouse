"""Command line: ``gaze-mouse <command> [--profile NAME]``.

Commands, in the order a new user runs them::

    gaze-mouse setup     --profile ayse   # first use: 2 calibrations (~2 min each) + training
    gaze-mouse calibrate --profile ayse   # or step by step: one more recording
    gaze-mouse train     --profile ayse   # trains the personal gaze model
    gaze-mouse run       --profile ayse   # live use (add --show-gaze for demo videos)
    gaze-mouse report                     # anonymous summary of all profiles' sessions
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace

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

    for i in range(args.rounds):
        print(f"Calibration {i + 1}/{args.rounds}", flush=True)
        if i > 0:
            print("  Tip: stand up and sit down again first, so the model learns different sittings.")
        if not record(args.profile, args.lang):
            print("Calibration was cancelled.")
            return 1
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
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except ValueError as e:  # for example an invalid profile name
        print(f"error: {e}", file=sys.stderr)
        return 2
