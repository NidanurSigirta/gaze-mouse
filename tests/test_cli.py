import pytest

from gaze_mouse import cli, i18n, paths
from synthetic import calibration_recording


def test_default_profile_uses_the_data_root(data_dir):
    assert paths.profile_dir() == data_dir
    assert paths.profile_dir("ayse") == data_dir / "profiles" / "ayse"


@pytest.mark.parametrize("bad", ["", "../x", "a b", "x" * 40, "ali/veli"])
def test_profile_names_are_safe(bad):
    with pytest.raises(ValueError):
        paths.profile_dir(bad)


def test_train_without_recordings(data_dir, capsys):
    assert cli.main(["train", "--profile", "nobody"]) == 1
    assert "gaze-mouse calibrate" in capsys.readouterr().out


def test_train_and_list_profiles(data_dir, rng, capsys):
    folder = paths.profile_dir("ayse", create=True)
    calibration_recording(folder / "calib_20270101_100000.npz", rng)
    assert cli.main(["train", "--profile", "ayse"]) == 0
    assert paths.model_path("ayse").exists()
    assert cli.main(["profiles"]) == 0
    assert "ayse" in capsys.readouterr().out


def test_setup_records_twice_then_trains(data_dir, rng, monkeypatch):
    calls = []

    def fake_record(profile, lang, round_):  # stands in for the camera
        assert round_ == (len(calls) + 1, 2)
        folder = paths.profile_dir(profile, create=True)
        calibration_recording(folder / f"calib_20270101_10000{len(calls)}.npz", rng)
        calls.append(profile)
        return True

    monkeypatch.setattr("gaze_mouse.collect.record", fake_record)
    assert cli.main(["setup", "--profile", "p01"]) == 0
    assert calls == ["p01", "p01"]
    assert paths.model_path("p01").exists()


def test_setup_stops_when_a_calibration_is_cancelled(data_dir, monkeypatch):
    monkeypatch.setattr("gaze_mouse.collect.record", lambda profile, lang, round_: False)
    assert cli.main(["setup", "--profile", "p02"]) == 1
    assert not paths.model_path("p02").exists()


def test_cancelled_second_round_keeps_the_first(data_dir, rng, monkeypatch, capsys):
    """Live test 33: the second round was cancelled and the first recording was thrown away."""

    def first_only(profile, lang, round_):
        if round_[0] > 1:
            return False
        calibration_recording(paths.profile_dir(profile, create=True) / "calib_20270101_100000.npz", rng)
        return True

    monkeypatch.setattr("gaze_mouse.collect.record", first_only)
    assert cli.main(["setup", "--profile", "p03"]) == 0
    assert paths.model_path("p03").exists()
    assert "atlandi" in capsys.readouterr().out


def test_exe_messages_and_errors_go_to_a_log_file(data_dir, monkeypatch, tmp_path, capsys):
    """Live test 33: a friend's program failed and nothing told us why."""
    log = tmp_path / cli.LOG_NAME
    assert cli.run_logged(["profiles"], log) == 0

    def broken(_args):
        raise RuntimeError("camera exploded")

    monkeypatch.setattr(cli, "_cmd_profiles", broken)
    assert cli.run_logged(["profiles"], log) == 1
    text = log.read_text(encoding="utf-8")
    assert text.count("=== Gaze Mouse") == 2
    assert "RuntimeError: camera exploded" in text and "gonderin" in text
    monkeypatch.setattr(cli, "_cmd_profiles", lambda _a: (_ for _ in ()).throw(SystemExit("Kamera yok")))
    assert cli.run_logged(["profiles"], log) == 1
    assert "Kamera yok" in log.read_text(encoding="utf-8")


def test_run_without_a_model_points_to_setup(data_dir, capsys):
    assert cli.main(["run", "--profile", "nobody"]) == 1
    assert "gaze-mouse setup" in capsys.readouterr().out


def test_export_and_import_results(data_dir, tmp_path, capsys):
    """A participant's sessions travel as one zip and land in the study lead's profile."""
    src = paths.profile_dir(create=True)
    (src / "session_20270101_100000.npz").write_bytes(b"numbers")
    (src / "calib_20270101_090000.npz").write_bytes(b"not exported")
    assert cli.main(["export", "--out", str(tmp_path)]) == 0
    (zip_file,) = tmp_path.glob("gaze-mouse-sonuclar-*.zip")
    assert cli.main(["import", str(zip_file), "--profile", "p07"]) == 0
    assert [f.name for f in paths.session_files("p07")] == ["session_20270101_100000.npz"]
    assert paths.calibration_files("p07") == []


def test_import_ignores_paths_inside_the_zip(data_dir, tmp_path):
    import zipfile

    z = tmp_path / "evil.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("../session_x.npz", b"x")
        f.writestr("notes.txt", b"x")
    assert cli.main(["import", str(z), "--profile", "p08"]) == 1
    assert not (data_dir / "profiles" / "session_x.npz").exists()


def test_export_without_sessions(data_dir, tmp_path):
    assert cli.main(["export", "--profile", "nobody", "--out", str(tmp_path)]) == 1


def test_start_sets_up_runs_and_exports(data_dir, rng, monkeypatch, tmp_path):
    steps = []

    def fake_record(profile, lang, round_):
        calibration_recording(paths.profile_dir(profile, create=True) / f"calib_2027010{len(steps)}.npz", rng)
        steps.append("calibrate")
        return True

    class FakeApp:
        def __init__(self, profile, cfg, show_gaze=False):
            self.profile = profile

        def run(self):
            steps.append("run")
            (paths.profile_dir(self.profile) / "session_20270101_120000.npz").write_bytes(b"x")

    monkeypatch.setattr("gaze_mouse.collect.record", fake_record)
    monkeypatch.setattr("gaze_mouse.interaction.app.App", FakeApp)
    assert cli.main(["start", "--profile", "p09"]) == 0
    assert steps == ["calibrate", "calibrate", "run"]
    assert list(data_dir.parent.glob("gaze-mouse-sonuclar-*.zip"))
    assert cli.main(["start", "--profile", "p09"]) == 0  # second time: no setup
    assert steps[-1] == "run" and steps.count("calibrate") == 2


def test_packaged_program_keeps_data_next_to_the_exe(monkeypatch, tmp_path):
    monkeypatch.delenv("GAZE_MOUSE_DATA", raising=False)
    monkeypatch.setattr("sys.frozen", True, raising=False)
    monkeypatch.setattr("sys.executable", str(tmp_path / "GazeMouse.exe"))
    assert paths.data_root() == tmp_path / "data"


def test_selftest_loads_every_part(capsys):
    code = cli.main(["selftest"])
    out = capsys.readouterr().out
    assert "mediapipe face mesh" in out
    assert code == 0, out


def test_invalid_profile_is_an_error_not_a_crash(data_dir, capsys):
    assert cli.main(["train", "--profile", "../escape"]) == 2


def test_report_without_sessions(data_dir):
    assert cli.main(["report"]) == 1


def test_version(capsys):
    with pytest.raises(SystemExit):
        cli.main(["--version"])
    assert "gaze-mouse" in capsys.readouterr().out


def test_every_language_has_every_text():
    keys = set(i18n.STRINGS["en"])
    for lang, table in i18n.STRINGS.items():
        assert set(table) == keys, lang
    assert i18n.text("close", "tr") == "Kapat"
    assert i18n.text("close", "xx") == "Close"
