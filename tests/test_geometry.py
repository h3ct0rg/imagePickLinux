from imagetacker import geometry as g


def test_normalize_any_corner_order():
    assert g.normalize_rect(10, 20, 4, 5) == (4, 5, 6, 15)
    assert g.normalize_rect(1, 1, 3, 3) == (1, 1, 2, 2)


def test_min_selection():
    assert not g.is_valid_selection(2, 100)
    assert not g.is_valid_selection(100, 2.9)
    assert g.is_valid_selection(3, 3)


def test_map_selection_identity():
    assert g.map_selection_to_image((10, 20, 30, 40), (100, 100), (0, 0, 100, 100)) == (10, 20, 30, 40)


def test_map_selection_hidpi_scale_2():
    # pantalla lógica 960x540, imagen física 1920x1080 (escala 2)
    assert g.map_selection_to_image((100, 50, 200, 100), (960, 540), (0, 0, 1920, 1080)) == (200, 100, 400, 200)


def test_map_selection_fractional_scale_rounds_outward():
    # escala 1.25: 1536 lógico -> 1920 físico
    x, y, w, h = g.map_selection_to_image((1, 1, 3, 3), (1536, 864), (0, 0, 1920, 1080))
    assert (x, y) == (1, 1)
    assert (x + w, y + h) == (5, 5)


def test_map_selection_with_source_offset_and_clamp():
    # pantalla secundaria a la derecha: source empieza en x=1920
    r = g.map_selection_to_image((-10, 0, 50, 2000), (1920, 1080), (1920, 0, 1920, 1080))
    assert r == (1920, 0, 40, 1080)


def test_screen_source_rect():
    virtual = (0, 0, 3840, 1080)
    img = (3840, 1080)
    assert g.screen_source_rect((1920, 0, 1920, 1080), virtual, img) == (1920, 0, 1920, 1080)
    # imagen HiDPI de un único monitor
    assert g.screen_source_rect((0, 0, 960, 540), (0, 0, 960, 540), (1920, 1080)) == (0, 0, 1920, 1080)


def test_clamp_rect():
    assert g.clamp_rect((-5, -5, 10, 10), (100, 100)) == (0, 0, 5, 5)
    assert g.clamp_rect((200, 200, 10, 10), (100, 100))[2:] == (0, 0)


def test_fit_rect_keeps_aspect_and_never_upscales():
    assert g.fit_rect((100, 50), (400, 400)) == (150, 175, 100, 50)
    x, y, w, h = g.fit_rect((2000, 1000), (1000, 1000))
    assert (w, h) == (1000, 500) and (x, y) == (0, 250)


def test_view_to_image_inverse_of_fit():
    target = g.fit_rect((2000, 1000), (1000, 1000))
    assert g.view_to_image((500, 500), target, (2000, 1000)) == (1000, 500)
    assert g.view_to_image((0, 250), target, (2000, 1000)) == (0, 0)
