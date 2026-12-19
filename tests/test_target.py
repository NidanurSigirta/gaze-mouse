from gaze_mouse.targets.target import Target, nearest


def test_geometry():
    t = Target(10, 20, 110, 70, "button")
    assert (t.cx, t.cy, t.w, t.h, t.area) == (60, 45, 100, 50, 5000)
    assert t.click_point == (60, 45)
    assert Target(0, 0, 10, 10, "card", click=(3, 4)).click_point == (3, 4)


def test_distance_and_contains():
    t = Target(100, 100, 200, 150, "link")
    assert t.distance(150, 120) == 0
    assert t.distance(230, 190) == 50  # 3-4-5 triangle
    assert t.contains(95, 120, pad=5)
    assert not t.contains(94, 120, pad=5)


def test_nearest_prefers_the_closest_then_the_smallest():
    big = Target(0, 0, 500, 500, "list_item")
    small = Target(90, 90, 110, 110, "button")
    far = Target(900, 900, 950, 950, "link")
    assert nearest([big, far, small], 100, 100, k=2) == [small, big]


def test_nearest_drops_duplicates_and_respects_max_dist():
    a = Target(100, 100, 200, 150, "link")
    dup = Target(102, 101, 199, 152, "button")
    far = Target(600, 600, 700, 650, "link")
    # the link and the button inside it count once (the smaller, more specific one)
    assert nearest([a, dup, far], 150, 120) == [dup, far]
    assert nearest([a, dup, far], 150, 120, max_dist=100) == [dup]
