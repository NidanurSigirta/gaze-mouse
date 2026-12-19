import json

import numpy as np

from gaze_mouse import paths, report


def events():
    ev = []
    for i in range(4):
        ev.append({"t": i * 10, "type": "menu_open"})
        ev.append({"t": i * 10 + 5, "type": "select", "kind": "target", "how": "dwell", "wait_s": 4 + i,
                   "target_kind": "dugme" if i else "kart"})  # fmt: skip
    ev.append({"t": 50, "type": "menu_open"})
    ev.append({"t": 80, "type": "select", "kind": "close", "how": "timeout", "wait_s": 30})
    ev.append({"t": 90, "type": "keyboard_open"})
    for k in ["char", "char", "backspace", "char", "space", "enter"]:
        ev.append({"t": 95, "type": "key", "kind": k, "how": "dwell", "wait_s": 3.0})
    return ev


def test_summarize_events():
    s = report.summarize_events(events(), 600, "x", cal=1.234)
    assert s.minutes == 10.0
    assert s.calibration_cm == 1.23
    assert (s.menus, s.selections, s.timeouts) == (5, 4, 1)
    assert s.median_selection_s == 5.5
    assert (s.keys, s.letters, s.deletes) == (6, 4, 1)
    assert s.seconds_per_letter == 3.0
    assert s.clicked == {"button": 3, "card": 1}  # old Turkish kinds are translated


def test_participant_row_rates():
    s = report.summarize_events(events(), 600)
    row = report.participant_row([s, s], "P1")
    assert row["sessions"] == 2
    assert row["timeout_rate"] == 0.2
    assert row["delete_rate"] == 0.25


def write_session(path, cal_error=1.5):
    np.savez_compressed(
        path,
        t=np.linspace(0, 300, 9000),
        events=json.dumps(events()),
        cal_error_cm=cal_error,
        screen_px=np.array([1920, 1080]),
        px_per_cm=55.8,
    )


def test_build_anonymises_participants(data_dir):
    for name, err in (("ayse", 1.2), ("mehmet", 2.4)):
        write_session(paths.profile_dir(name, create=True) / "session_20270101_120000.npz", err)
    rows, details = report.build()
    assert [r["participant"] for r in rows] == ["P1", "P2"]
    table = report.markdown_table(rows)
    assert "ayse" not in table and "mehmet" not in table
    assert "| P2 | 1 | 5.0 | 2.4 |" in table
    assert set(details) == {"P1", "P2"}


def test_build_with_no_data(data_dir):
    assert report.build() == ([], {})
