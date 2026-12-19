"""Summaries of live sessions, for user studies.

Each session log (``session_*.npz``) holds gaze numbers and event kinds and timings only.
This module turns them into the numbers reported in the README:

* calibration error (cm, leave-one-out),
* how often the menu was used and how long a selection took,
* how often the menu timed out without a selection (a sign of frustration),
* typing speed and how often letters had to be deleted.

Participants are reported as P1, P2, ... - profile names never appear in the output.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from . import paths
from .tracking.correction import evaluate

# Older logs used Turkish element kinds
LEGACY_KINDS = {
    "dugme": "button",
    "link": "link",
    "menu": "menu_item",
    "sekme": "tab",
    "liste": "list_item",
    "onay kutusu": "checkbox",
    "secenek": "radio",
    "acilir liste": "combobox",
    "yazi alani": "edit",
    "agac": "tree_item",
    "kart": "card",
}


@dataclass
class SessionSummary:
    name: str
    minutes: float
    calibration_cm: float | None
    menus: int
    selections: int
    timeouts: int
    median_selection_s: float | None
    keys: int
    letters: int
    deletes: int
    seconds_per_letter: float | None
    clicked: dict[str, int]


def _calibration_error(d) -> float | None:
    if "cal_error_cm" in d.files:
        return float(d["cal_error_cm"])
    if "cal_P" not in d.files or len(d["cal_P"]) < 4:
        return None
    sw, sh = d["screen_px"]
    screen_cm = np.array([sw, sh]) / float(d["px_per_cm"])
    return evaluate(d["cal_P"], d["cal_T"], screen_cm)["median_cm"]


def summarize_events(
    events: list[dict], duration_s: float, name: str = "", cal: float | None = None
) -> SessionSummary:
    menus = [e for e in events if e["type"] == "menu_open"]
    selects = [e for e in events if e["type"] == "select"]
    timeouts = [e for e in selects if e.get("how") == "timeout"]
    chosen = [e for e in selects if e.get("how") != "timeout"]
    waits = [e["wait_s"] for e in chosen if e.get("how") == "dwell" and "wait_s" in e]
    keys = [e for e in events if e["type"] == "key"]
    letters = [e for e in keys if e["kind"] in ("char", "space")]
    letter_waits = [e["wait_s"] for e in letters if "wait_s" in e]
    clicked: dict[str, int] = {}
    for e in chosen:
        k = e.get("target_kind") or e["kind"]
        k = LEGACY_KINDS.get(k, k)
        clicked[k] = clicked.get(k, 0) + 1
    return SessionSummary(
        name=name,
        minutes=round(duration_s / 60, 1),
        calibration_cm=None if cal is None else round(cal, 2),
        menus=len(menus),
        selections=len(chosen),
        timeouts=len(timeouts),
        median_selection_s=round(float(np.median(waits)), 2) if waits else None,
        keys=len(keys),
        letters=len(letters),
        deletes=sum(e["kind"] == "backspace" for e in keys),
        seconds_per_letter=round(float(np.median(letter_waits)), 2) if letter_waits else None,
        clicked=dict(sorted(clicked.items(), key=lambda kv: -kv[1])),
    )


def summarize_file(path: str | Path) -> SessionSummary:
    d = np.load(path, allow_pickle=False)
    events = json.loads(str(d["events"]))
    t = d["t"]
    duration = float(t[-1] - t[0]) if len(t) > 1 else 0.0
    return summarize_events(events, duration, Path(path).name, _calibration_error(d))


def _median(values):
    values = [v for v in values if v is not None]
    return round(float(np.median(values)), 2) if values else None


def participant_row(summaries: list[SessionSummary], label: str) -> dict:
    sel = sum(s.selections for s in summaries)
    out = sum(s.timeouts for s in summaries)
    letters = sum(s.letters for s in summaries)
    return {
        "participant": label,
        "sessions": len(summaries),
        "minutes": round(sum(s.minutes for s in summaries), 1),
        "calibration_cm": _median([s.calibration_cm for s in summaries]),
        "selections": sel,
        "median_selection_s": _median([s.median_selection_s for s in summaries]),
        "timeout_rate": round(out / (sel + out), 2) if sel + out else None,
        "letters": letters,
        "seconds_per_letter": _median([s.seconds_per_letter for s in summaries]),
        "delete_rate": round(sum(s.deletes for s in summaries) / letters, 2) if letters else None,
    }


COLUMNS = [
    ("participant", "Participant"),
    ("sessions", "Sessions"),
    ("minutes", "Minutes"),
    ("calibration_cm", "Calibration error (cm)"),
    ("selections", "Selections"),
    ("median_selection_s", "Time per selection (s)"),
    ("timeout_rate", "Menus closed by timeout"),
    ("letters", "Letters typed"),
    ("seconds_per_letter", "Time per letter (s)"),
    ("delete_rate", "Deletes per letter"),
]


def markdown_table(rows: list[dict]) -> str:
    def fmt(v):
        return "-" if v is None else str(v)

    lines = [
        "| " + " | ".join(title for _, title in COLUMNS) + " |",
        "|" + "|".join("---" for _ in COLUMNS) + "|",
    ]
    lines += ["| " + " | ".join(fmt(r[key]) for key, _ in COLUMNS) + " |" for r in rows]
    return "\n".join(lines)


def build(profiles: list[str] | None = None, last: int | None = None) -> tuple[list[dict], dict[str, list]]:
    """Rows per participant (anonymised) and the per-session details."""
    profiles = profiles or paths.profiles()
    rows, details = [], {}
    for i, profile in enumerate(profiles, 1):
        files = paths.session_files(profile)
        if last:
            files = files[-last:]
        summaries = []
        for f in files:
            try:
                summaries.append(summarize_file(f))
            except (KeyError, ValueError, OSError) as e:
                print(f"skipping {f.name}: {type(e).__name__}")
        if summaries:
            label = f"P{i}"
            rows.append(participant_row(summaries, label))
            details[label] = [asdict(s) for s in summaries]
    return rows, details
