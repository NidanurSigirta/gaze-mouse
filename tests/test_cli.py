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
