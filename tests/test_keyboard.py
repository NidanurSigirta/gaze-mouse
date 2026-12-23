import pytest

from gaze_mouse.ui import words
from gaze_mouse.ui.keyboard import HIDDEN, LAYOUTS, GazeKeyboard, key_label

PX_PER_CM = 55.8  # 15.6" 1920 x 1080


@pytest.fixture(params=["", "mer"], ids=["numbers", "suggestions"])
def kb(request):
    return GazeKeyboard(1920, 1080, text=request.param)


def shown(kb):
    return [it for it in kb.items if it.rect != HIDDEN]


def test_every_turkish_letter_has_a_key(kb):
    letters = {it.label for it in shown(kb) if it.kind == "char"}
    assert set("abcçdefgğhıijklmnoöprsştuüvyz") <= letters


def test_number_row_or_suggestions():
    plain, typing = GazeKeyboard(1920, 1080), GazeKeyboard(1920, 1080, text="mer")
    assert set("0123456789") <= {it.label for it in shown(plain) if it.kind == "char"}
    assert [it.label for it in shown(typing) if it.kind == "word"] == words.suggest("mer", "tr")
    assert not set("0123456789") & {it.label for it in shown(typing) if it.kind == "char"}
    assert len(plain.items) == len(typing.items)  # same items in the same order: indices stay valid


def test_special_keys(kb):
    special = [(it.kind, it.label) for it in shown(kb) if it.kind not in ("char", "word")]
    assert special == [("backspace", "Sil"), ("space", "Boşluk"), ("enter", "Ara"), ("close", "Kapat")]


def test_keys_are_bigger_than_the_gaze_error(kb):
    for it in shown(kb):
        x0, y0, x1, y1 = it.rect
        assert (x1 - x0) / PX_PER_CM >= 2.5
        assert (y1 - y0) / PX_PER_CM >= 2.5


def test_keys_do_not_overlap(kb):
    rects = [it.rect for it in shown(kb)]
    for i, a in enumerate(rects):
        for b in rects[i + 1 :]:
            assert a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]


def test_keys_stay_on_screen(kb):
    for x0, y0, x1, y1 in (it.rect for it in shown(kb)):
        assert 0 <= x0 < x1 <= 1920 and kb.preview[3] < y0 < y1 <= 1080


def test_suggestions():
    assert words.suggest("mer", "tr")[0] == "merhaba"
    assert words.suggest("daha 17", "tr") == []  # numbers
    assert words.suggest("youtube ", "tr") == []  # a new word has not started
    assert words.suggest("merhaba", "tr") == []  # nothing longer
    assert all(w.startswith("wea") for w in words.suggest("wea", "en"))
    kb = GazeKeyboard(1920, 1080, text="google hav")
    i = next(i for i, it in enumerate(kb.items) if it.kind == "word" and it.rect != HIDDEN)
    assert kb.items[i].label == "hava"
    assert kb.completion(i) == "a "


def test_word_lists_have_no_duplicates_or_upper_case():
    for lang, ws in words.WORDS.items():
        assert len(ws) == len(set(ws)), lang
        assert all(w == w.lower() for w in ws), lang


def test_hit_finds_the_key_under_the_gaze(kb):
    q = next(i for i, it in enumerate(kb.items) if it.label == "q")
    x0, y0, x1, y1 = kb.items[q].rect
    assert kb.hit((x0 + x1) / 2, (y0 + y1) / 2) == q
    assert kb.hit(5, 5) is None  # the preview bar is not a key


def key(kb, ch):
    return next(i for i, it in enumerate(kb.items) if it.label == ch and it.rect != HIDDEN)


def test_near_a_key_edge_the_letter_of_a_known_word_wins():
    """Live test 34: 18 % of letters were deleted right after typing (the neighbour key)."""
    kb = GazeKeyboard(1920, 1080, text="mer")  # "merhaba": h comes next
    h, g, j = key(kb, "h"), key(kb, "g"), key(kb, "j")
    x0, y0, x1, y1 = kb.items[g].rect
    cy = (y0 + y1) / 2
    assert kb.hit(x1 - 0.2 * (x1 - x0), cy) == h  # on the edge of "g", next to "h"
    assert kb.hit((x0 + x1) / 2, cy) == g  # the middle of a key always types that key
    jx0, _, jx1, _ = kb.items[j].rect
    assert kb.hit(jx0 + 0.1 * (jx1 - jx0), cy) == h  # on the other side, too


def test_word_aware_keys_leave_unknown_words_and_new_words_alone():
    for text in ("", "google ", "qzx"):  # no word started / not a known word
        kb = GazeKeyboard(1920, 1080, text=text)
        g = key(kb, "g")
        x0, y0, x1, y1 = kb.items[g].rect
        assert kb.hit(x1 - 0.1 * (x1 - x0), (y0 + y1) / 2) == g
    assert words.next_letters("mer", "tr") >= {"h"}
    assert words.next_letters("qzx", "tr") == frozenset()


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
