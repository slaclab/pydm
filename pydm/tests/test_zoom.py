import gc
import weakref

import pytest
from qtpy.QtCore import QPoint, QPointF, QRect, QSize, Qt
from qtpy.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton, QVBoxLayout

from pydm.display import Display
from pydm.main_window import PyDMMainWindow
from pydm.widgets.related_display_button import PyDMRelatedDisplayButton
from pydm.zoom_view import ZoomView, host_window


class LayoutDisplay(Display):
    """A display that uses layouts."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.clicks = 0
        self.label = QLabel("Some text")
        self.button = QPushButton("Click")
        self.button.clicked.connect(self.count_click)
        self.edit = QLineEdit()
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        row.addWidget(self.label)
        row.addWidget(self.button)
        layout.addLayout(row)
        layout.addWidget(self.edit)
        self.resize(300, 200)

    def count_click(self):
        self.clicks += 1

    def ui_filename(self):
        return None


class FixedDisplay(Display):
    """A display that positions its widgets by hand."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.box = QLabel(self)
        self.box.setStyleSheet("background-color: rgb(255, 0, 0);")
        self.box.setGeometry(40, 60, 80, 40)
        self.resize(300, 200)

    def ui_filename(self):
        return None


@pytest.fixture
def main_window(qtbot):
    window = PyDMMainWindow()
    qtbot.addWidget(window)
    window.show()
    return window


def show_display(qtbot, window, display):
    window.set_display_widget(display)
    # The window is resized for the display in the event loop
    qtbot.wait(20)
    return display


def view_position(window, widget):
    """Find where the center of a zoomed widget is in the view"""
    view = window.centralWidget()
    return view.mapFromScene(QPointF(widget.mapTo(view.widget(), widget.rect().center())))


def test_zoom_actions(qtbot, main_window):
    show_display(qtbot, main_window, LayoutDisplay())
    assert main_window.zoom == 1
    main_window.ui.actionZoom_In.trigger()
    assert main_window.zoom == 1.1
    main_window.ui.actionZoom_In.trigger()
    assert main_window.zoom == 1.25
    main_window.ui.actionReset_Zoom.trigger()
    assert main_window.zoom == 1
    main_window.ui.actionZoom_Out.trigger()
    assert main_window.zoom == 0.9


def test_zoom_limits(qtbot, main_window):
    show_display(qtbot, main_window, LayoutDisplay())
    main_window.zoom = 1000
    assert main_window.zoom == main_window.ZOOM_LEVELS[-1]
    assert not main_window.ui.actionZoom_In.isEnabled()
    main_window.zoom = 0
    assert main_window.zoom == main_window.ZOOM_LEVELS[0]
    assert not main_window.ui.actionZoom_Out.isEnabled()
    assert main_window.ui.actionZoom_In.isEnabled()


def test_view_only_used_when_zoomed(qtbot, main_window):
    display = show_display(qtbot, main_window, LayoutDisplay())
    assert main_window.centralWidget() is display

    main_window.zoom = 1.5
    assert isinstance(main_window.centralWidget(), ZoomView)
    assert main_window.display_widget() is display
    assert display.isVisible()

    main_window.zoom = 1
    qtbot.wait(20)
    assert main_window.centralWidget() is display
    assert display.isVisible()
    assert display.window() is main_window


@pytest.mark.parametrize("display_class", [LayoutDisplay, FixedDisplay])
def test_window_follows_zoom(qtbot, main_window, display_class):
    """The window should resize with the display, leaving the display's own size alone"""
    display = show_display(qtbot, main_window, display_class())
    window_size = main_window.size()
    display_size = display.size()

    for _ in range(3):
        main_window.zoom_in()
        qtbot.wait(5)
        change = display.size() - display_size
        assert 0 <= change.width() <= 1 and 0 <= change.height() <= 1
        assert not main_window.centralWidget().horizontalScrollBar().maximum()
        assert not main_window.centralWidget().verticalScrollBar().maximum()
    assert main_window.width() > window_size.width()

    main_window.reset_zoom()
    qtbot.wait(20)
    assert main_window.size() == window_size
    assert display.size() == display_size


def test_scroll_bars_when_screen_is_too_small(qtbot, main_window):
    display = show_display(qtbot, main_window, FixedDisplay())
    window_size = main_window.size()
    display_size = display.size()
    screen = main_window.screen().availableGeometry()

    main_window.zoom = 4
    qtbot.wait(20)
    assert main_window.geometry().right() <= screen.right()
    assert main_window.geometry().bottom() <= screen.bottom()
    # This display's minimum size is its initial size, so it needs to scroll
    assert display.size() == display_size
    assert main_window.centralWidget().horizontalScrollBar().maximum() > 0
    assert main_window.centralWidget().verticalScrollBar().maximum() > 0

    main_window.zoom = 1
    qtbot.wait(20)
    assert main_window.size() == window_size


def test_display_fills_resized_window(qtbot, main_window):
    display = show_display(qtbot, main_window, LayoutDisplay())
    main_window.zoom = 2
    main_window.resize(700, 580)
    qtbot.wait(20)
    view = main_window.centralWidget()
    assert display.size() == QSize(view.width() // 2, view.height() // 2)


def test_fixed_positions_are_scaled(qtbot, main_window):
    """A display with no layouts should have its contents scaled, both in position and in size"""
    show_display(qtbot, main_window, FixedDisplay())
    main_window.zoom = 2
    qtbot.wait(20)
    view = main_window.centralWidget()
    image = view.grab().toImage()
    ratio = image.devicePixelRatio()
    red = [
        (x, y)
        for x in range(image.width())
        for y in range(image.height())
        if image.pixelColor(x, y).getRgb()[:3] == (255, 0, 0)
    ]
    xs, ys = zip(*red)
    bounds = QRect(QPoint(min(xs), min(ys)), QPoint(max(xs), max(ys)))
    assert bounds == QRect(int(80 * ratio), int(120 * ratio), int(160 * ratio), int(80 * ratio))


def test_mouse_and_keyboard(qtbot, main_window):
    display = show_display(qtbot, main_window, LayoutDisplay())
    main_window.zoom = 2
    main_window.activateWindow()
    qtbot.wait(20)
    viewport = main_window.centralWidget().viewport()
    qtbot.mouseClick(viewport, Qt.LeftButton, pos=view_position(main_window, display.button))
    assert display.clicks == 1
    qtbot.mouseClick(viewport, Qt.LeftButton, pos=view_position(main_window, display.edit))
    qtbot.keyClicks(viewport, "abc")
    assert display.edit.text() == "abc"

    # Focus should survive changes in zoom
    main_window.zoom = 1
    qtbot.wait(20)
    assert display.edit.hasFocus()
    main_window.zoom = 1.5
    qtbot.wait(20)
    assert display.edit.hasFocus()


def test_display_never_becomes_a_window(qtbot, main_window):
    """The display shouldn't flash up as its own window when the zoom changes"""

    class WindowSpy(LayoutDisplay):
        shown_as_window = False

        def showEvent(self, event):
            self.shown_as_window |= self.isWindow()
            super().showEvent(event)

    display = show_display(qtbot, main_window, WindowSpy())
    display.shown_as_window = False
    for zoom in (2, 1.5, 1):
        main_window.zoom = zoom
        qtbot.wait(20)
        assert display.isVisible()
    assert not display.shown_as_window


def test_popups_are_normal_windows(qtbot, main_window):
    display = show_display(qtbot, main_window, LayoutDisplay())
    main_window.zoom = 2
    qtbot.wait(20)
    menu = QMenu(display.button)
    menu.addAction("Test")
    menu.popup(display.button.mapToGlobal(QPoint(0, 0)))
    assert menu.graphicsProxyWidget() is None
    assert menu.isVisible()
    menu.close()


def test_style_sheet_is_inherited(qtbot, main_window):
    display = show_display(qtbot, main_window, LayoutDisplay())
    main_window.setStyleSheet("PyDMMainWindow QLabel { color: rgb(1, 2, 3); }")
    for zoom in (2, 1, 0.5):
        main_window.zoom = zoom
        qtbot.wait(20)
        assert display.label.palette().color(display.label.foregroundRole()).getRgb()[:3] == (1, 2, 3)


def test_unscaled_view_looks_the_same(qtbot, main_window):
    """A widget in a ZoomView at 100% should be drawn exactly as it would be without one"""
    main_window.setStyleSheet("PyDMMainWindow { background-color: rgb(20, 40, 60); }")
    display = show_display(qtbot, main_window, LayoutDisplay())
    expected = main_window.grab().toImage()

    main_window.takeCentralWidget()
    view = ZoomView(main_window)
    view.set_widget(display)
    main_window.setCentralWidget(view)
    qtbot.wait(20)
    assert main_window.grab().toImage() == expected


def test_zoom_applies_to_new_displays(qtbot, main_window):
    first = show_display(qtbot, main_window, LayoutDisplay())
    main_window.zoom = 1.5
    second = LayoutDisplay()
    second.previous_display = first
    show_display(qtbot, main_window, second)
    assert main_window.centralWidget().widget() is second
    assert second.size() == QSize(300, 200)
    assert first.parent() is None

    main_window.back()
    qtbot.wait(20)
    assert main_window.centralWidget().widget() is first
    assert first.isVisible()
    assert not second.isVisible()


def test_zoom_before_first_display(qtbot, main_window):
    main_window.zoom = 2
    display = show_display(qtbot, main_window, LayoutDisplay())
    assert main_window.centralWidget().widget() is display
    assert display.size() == QSize(300, 200)


def test_replaced_display_is_released(qtbot, main_window):
    main_window.zoom = 2
    reference = weakref.ref(show_display(qtbot, main_window, LayoutDisplay()))
    show_display(qtbot, main_window, LayoutDisplay())
    gc.collect()
    assert reference() is None


def test_display_window(qtbot, main_window):
    """Display.window() should find the main window at any zoom, including from a display inside another one"""
    display = LayoutDisplay()
    inner = LayoutDisplay()
    display.layout().addWidget(inner)
    assert display.window() is display
    assert inner.window() is display
    show_display(qtbot, main_window, display)
    for zoom in (1, 2, 0.5, 1):
        main_window.zoom = zoom
        assert display.window() is main_window
        assert inner.window() is main_window


def test_related_display_button_uses_main_window(qtbot, main_window, monkeypatch):
    opened = []
    monkeypatch.setattr(main_window, "open", lambda filename, macros=None: opened.append(filename))
    display = LayoutDisplay()
    display._loaded_file = __file__
    button = PyDMRelatedDisplayButton(parent=display)
    display.layout().addWidget(button)
    show_display(qtbot, main_window, display)
    for zoom in (1, 2):
        main_window.zoom = zoom
        assert host_window(button) is main_window
        button.open_display(__file__)
    assert opened == [__file__, __file__]
