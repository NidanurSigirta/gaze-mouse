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


def test_a_link_under_a_larger_link_is_followed():
    """YouTube replaces a video's links with a preview while the gaze rests on it."""
    preview = Target(50, 50, 500, 300, "link", "")
    assert relocate(LINK, [preview]) is preview
    button = Target(100, 100, 300, 130, "button", "Skip")
    assert relocate(button, [Target(50, 50, 500, 300, "button", "")]) is None


def test_a_thumbnail_link_that_left_the_tree_is_still_clicked():
    """YouTube: the thumbnail is a link only while its preview plays; the menu stops it."""
    thumbnail = Target(828, 184, 1343, 475, "link", "")
    title = Target(828, 488, 1285, 514, "link", "Video")  # still there, but elsewhere
    assert relocate(thumbnail, [title]) is thumbnail
    skip = Target(100, 100, 300, 130, "button", "Skip")
    assert relocate(skip, [title]) is None  # a vanished button is never clicked


def test_a_vanished_element_is_not_found():
    """The ad's Skip button: only the video is left under it."""
    video = Target(0, 0, 1000, 600, "group", "video")
    assert relocate(LINK, [video]) is None
