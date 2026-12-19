from gaze_mouse import i18n
from gaze_mouse.ui.talk import MAX_PHRASES, TalkBoard, load_phrases

PX_PER_CM = 55.8  # 15.6" 1920 x 1080


def board(lang="tr"):
    return TalkBoard(1920, 1080, load_phrases(lang), lang=lang)


def test_phrases_and_side_buttons():
    b = board()
    kinds = [it.kind for it in b.items]
    assert kinds.count("say") == len(i18n.PHRASES["tr"])
    assert kinds[-3:] == ["help", "write", "close"]
    assert any(it.label == "Susadım" for it in b.items)


def test_tiles_are_big_and_on_screen():
    for it in board().items:
        x0, y0, x1, y1 = it.rect
        assert (x1 - x0) / PX_PER_CM >= 3 and (y1 - y0) / PX_PER_CM >= 3
        assert 0 <= x0 < x1 <= 1920 and 0 <= y0 < y1 <= 1080


def test_tiles_do_not_overlap():
    rects = [it.rect for it in board().items]
    for i, a in enumerate(rects):
        for b in rects[i + 1 :]:
            assert a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]


def test_help_is_the_biggest_button():
    b = board()
    help_ = next(it for it in b.items if it.kind == "help")
    assert help_.area == max(it.area for it in b.items if it.kind != "say")


def test_alarm_screen_has_only_stop():
    b = board()
    normal = b.render()
    b.set_alarm(True)
    assert [it.kind for it in b.items] == ["stop"]
    assert (b.render() != normal).any()
    x0, y0, x1, y1 = b.items[0].rect
    assert b.hit((x0 + x1) / 2, (y0 + y1) / 2) == 0
    b.set_alarm(False)
    assert len(b.items) > 1


def test_custom_phrases(tmp_path):
    f = tmp_path / "phrases.txt"
    f.write_text("# the family's own words\nOyun oynayalım\n\nKitap oku\n", encoding="utf-8")
    assert load_phrases("tr", f) == ["Oyun oynayalım", "Kitap oku"]
    f.write_text("\n".join(f"p{i}" for i in range(20)), encoding="utf-8")
    assert len(load_phrases("tr", f)) == MAX_PHRASES
    assert load_phrases("en", tmp_path / "missing.txt")[0] == "Yes"


def test_long_phrase_wraps_inside_its_tile():
    b = TalkBoard(1920, 1080, ["Pozisyonumu değiştirir misin lütfen çok rahatsızım"] * 12)
    assert b.render().shape == (1080, 1920, 3)
