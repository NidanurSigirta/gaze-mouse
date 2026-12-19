import pytest

from gaze_mouse.ui.keyboard import LAYOUTS, GazeKeyboard, key_label

PX_PER_CM = 55.8  # 15.6" 1920 x 1080


@pytest.fixture
def kb():
    return GazeKeyboard(1920, 1080)


def test_every_turkish_letter_has_a_key(kb):
    letters = {it.label for it in kb.items if it.kind == "char"}
    assert set("abcçdefgğhıijklmnoöprsştuüvyz") <= letters
    assert set("0123456789") <= letters


def test_special_keys(kb):
    special = [(it.kind, it.label) for it in kb.items if it.kind != "char"]
    assert special == [("backspace", "Sil"), ("space", "Boşluk"), ("enter", "Ara"), ("close", "Kapat")]


def test_keys_are_bigger_than_the_gaze_error(kb):
    for it in kb.items:
        x0, y0, x1, y1 = it.rect
        assert (x1 - x0) / PX_PER_CM >= 2.5
        assert (y1 - y0) / PX_PER_CM >= 2.5


def test_keys_do_not_overlap(kb):
    rects = [it.rect for it in kb.items]
    for i, a in enumerate(rects):
        for b in rects[i + 1 :]:
            assert a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]


def test_keys_stay_on_screen(kb):
    for x0, y0, x1, y1 in (it.rect for it in kb.items):
        assert 0 <= x0 < x1 <= 1920 and kb.preview[3] < y0 < y1 <= 1080


def test_hit_finds_the_key_under_the_gaze(kb):
    q = next(i for i, it in enumerate(kb.items) if it.label == "q")
    x0, y0, x1, y1 = kb.items[q].rect
    assert kb.hit((x0 + x1) / 2, (y0 + y1) / 2) == q
    assert kb.hit(5, 5) is None  # the preview bar is not a key


def test_turkish_capital_i(kb):
    assert key_label("i", "tr") == "İ"
    assert key_label("ı", "tr") == "I"
    assert key_label("i", "en") == "I"


def test_english_layout():
    kb = GazeKeyboard(1920, 1080, lang="en")
    letters = "".join(it.label for it in kb.items if it.kind == "char")
    assert set("ğüşıöç").isdisjoint(letters)
    assert [it.label for it in kb.items if it.kind == "enter"] == ["Search"]
    assert set(LAYOUTS) == {"tr", "en"}


def test_set_text_redraws_the_preview(kb):
    before = kb.base.copy()
    kb.set_text("daha 17")
    assert kb.text == "daha 17"
    assert (kb.base != before).any()
