"""The pairing QR must always fit its widget, at every window size.

A fixed 340 px pixmap in a 320 px label (or in a window shrunk on a small
laptop screen) clipped the code and made pairing impossible.
"""

from __future__ import annotations

from slidex.ui.qr_view import MAX_SIDE_PX, MIN_SIDE_PX, QrView

URI = "slidex://192.168.1.20:8765:8766:K7M2QX"


def _logical_size(view: QrView) -> tuple[int, int]:
    pixmap = view.pixmap()
    assert not pixmap.isNull()
    ratio = pixmap.devicePixelRatio() or 1.0
    return (round(pixmap.width() / ratio), round(pixmap.height() / ratio))


def _shown(qapp, width: int, height: int) -> QrView:
    view = QrView()
    view.resize(width, height)
    view.show()
    qapp.processEvents()
    return view


def test_qr_fits_a_small_label(qapp):
    view = _shown(qapp, 200, 200)
    view.set_uri(URI)
    side_x, side_y = _logical_size(view)
    assert side_x == side_y
    assert side_x <= 196  # 200 minus the 4 px breathing room
    assert side_x >= MIN_SIDE_PX - 16


def test_qr_shrinks_and_grows_with_the_widget(qapp):
    view = _shown(qapp, 400, 400)
    view.set_uri(URI)
    large, _ = _logical_size(view)

    view.resize(220, 220)
    qapp.processEvents()
    small, _ = _logical_size(view)

    assert small < large
    assert small <= 216

    view.resize(1200, 1200)
    qapp.processEvents()
    capped, _ = _logical_size(view)
    assert capped <= MAX_SIDE_PX


def test_qr_renders_at_device_pixel_ratio(qapp):
    view = _shown(qapp, 300, 300)
    view.set_uri(URI)
    pixmap = view.pixmap()
    ratio = pixmap.devicePixelRatio() or 1.0
    assert ratio >= 1.0
    # Physical pixels are stored at DPR so HiDPI screens get a crisp code.
    assert pixmap.width() == round(_logical_size(view)[0] * ratio)


def test_qr_clears_without_a_uri(qapp):
    view = _shown(qapp, 300, 300)
    view.set_uri(URI)
    assert not view.pixmap().isNull()
    view.set_uri("")
    assert view.pixmap().isNull()


def test_startup_geometry_fits_the_screen(qapp):
    from slidex.ui.main_window import startup_geometry

    low_w, low_h, start_w, start_h = startup_geometry()
    assert low_w <= start_w
    assert low_h <= start_h
    assert low_w >= 560 and low_h >= 420
    assert start_w >= 560 and start_h >= 420
