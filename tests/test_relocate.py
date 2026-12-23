from gaze_mouse.interaction.desktop import relocate
from gaze_mouse.targets.target import Target

LINK = Target(100, 100, 300, 130, "link", "Haberler")


def test_the_same_element_is_found_where_it_moved():
    moved = Target(100, 160, 300, 190, "link", "Haberler")
    far = Target(100, 900, 300, 930, "link", "Haberler")  # the same text elsewhere on the page
    assert relocate(LINK, [far, moved]) is moved


def test_a_link_whose_text_changed_is_still_found():
    renamed = Target(100, 100, 310, 130, "link", "Haberler (3)")
    assert relocate(LINK, [renamed]) is renamed


def test_a_vanished_element_is_not_found():
    """The ad's Skip button: only the video is left under it."""
    video = Target(0, 0, 1000, 600, "group", "video")
    other_link = Target(100, 100, 900, 400, "link", "big")  # covers the point but far larger
    assert relocate(LINK, [video, other_link]) is None
