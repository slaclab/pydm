import math

from qtpy.QtCore import QEvent, Qt
from qtpy.QtGui import QPainter
from qtpy.QtWidgets import QFrame, QGraphicsProxyWidget, QGraphicsScene, QGraphicsView, QVBoxLayout, QWidget


def host_window(widget):
    """
    Find the on-screen window that contains a widget.

    This is the same as `QWidget.window()`, except when the widget is being shown in a ZoomView.  In that case
    `QWidget.window()` stops at the ZoomView's internal container, and this function carries on to the real window.

    Parameters
    ----------
    widget : QWidget

    Returns
    -------
    QWidget
    """
    # QWidget.window is called explicitly because Display overrides window() to call this function.
    window = QWidget.window(widget)
    while window.graphicsProxyWidget() is not None and window.parentWidget() is not None:
        window = QWidget.window(window.parentWidget())
    return window


class ZoomView(QGraphicsView):
    """
    Shows a single widget scaled by a zoom factor.

    The widget is unaware of the scaling: it is laid out in unscaled pixels, in an area the size of the view divided
    by the zoom factor.  If the widget's minimum size doesn't fit in that area, scroll bars are shown.

    Parameters
    ----------
    parent : QWidget
        The window the view belongs to.  The zoomed widget remains a descendant of this window, so that it keeps
        inheriting its style sheet, font, and palette.
    """

    def __init__(self, parent):
        super().__init__(parent)
        self._zoom = 1.0
        self._fitting = False

        self.setFrameShape(QFrame.NoFrame)
        self.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.setRenderHint(QPainter.SmoothPixmapTransform)
        # Let the window's own background show through, like it does behind a widget that isn't zoomed.
        self.viewport().setAutoFillBackground(False)

        # Only top-level widgets can be put in a graphics scene.  Using a container for that, rather than the zoomed
        # widget itself, means the zoomed widget is still an ordinary child widget.
        # BypassGraphicsProxyWidget makes menus, combo box popups, tool tips, and dialogs open as normal windows.
        # Without it, they would be put in the scene too, and get clipped at the edges of the view.
        self._container = QWidget(parent, Qt.Window | Qt.BypassGraphicsProxyWidget)
        self._container.setAttribute(Qt.WA_WindowPropagation)
        self._container.setAttribute(Qt.WA_NoSystemBackground)
        layout = QVBoxLayout(self._container)
        layout.setContentsMargins(0, 0, 0, 0)

        self._scene = QGraphicsScene(self)
        self._proxy = QGraphicsProxyWidget()
        self._proxy.setWidget(self._container)
        self._scene.addItem(self._proxy)
        self.setScene(self._scene)
        self._container.installEventFilter(self)

    def widget(self):
        """The widget being zoomed, or None."""
        item = self._container.layout().itemAt(0)
        return item.widget() if item is not None else None

    def set_widget(self, widget):
        """Show a widget in the view, taking it from its current parent."""
        self._container.layout().addWidget(widget)
        widget.show()
        self._fit_widget()

    def take_widget(self):
        """Remove the widget from the view and return it.  It is left hidden, with no parent."""
        widget = self.widget()
        if widget is not None:
            self._container.layout().removeWidget(widget)
            widget.setParent(None)
        return widget

    def zoom(self):
        return self._zoom

    def set_zoom(self, zoom):
        self._zoom = zoom
        self.resetTransform()
        self.scale(zoom, zoom)
        self._fit_widget()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_widget()

    def eventFilter(self, obj, event):
        # The container's minimum size may have changed, or something other than _fit_widget has resized it.
        if event.type() in (QEvent.LayoutRequest, QEvent.Resize):
            self._fit_widget()
        return super().eventFilter(obj, event)

    def _fit_widget(self):
        """Make the widget fill the view, without going below its minimum size."""
        if self._fitting:
            return
        self._fitting = True
        try:
            minimum = self._container.layout().totalMinimumSize()
            needed_width = round(minimum.width() * self._zoom)
            needed_height = round(minimum.height() * self._zoom)
            width = self.maximumViewportSize().width()
            height = self.maximumViewportSize().height()

            # A scroll bar takes up space, which can make the other scroll bar necessary.
            horizontal_bar_height = self.horizontalScrollBar().sizeHint().height()
            vertical_bar_width = self.verticalScrollBar().sizeHint().width()
            needs_vertical = needed_height > height
            needs_horizontal = needed_width > width - (vertical_bar_width if needs_vertical else 0)
            if needs_horizontal and not needs_vertical:
                needs_vertical = needed_height > height - horizontal_bar_height
            if needs_vertical:
                width -= vertical_bar_width
            if needs_horizontal:
                height -= horizontal_bar_height

            self._container.resize(
                max(minimum.width(), math.floor(width / self._zoom + 1e-6)),
                max(minimum.height(), math.floor(height / self._zoom + 1e-6)),
            )
            self._scene.setSceneRect(0, 0, self._container.width(), self._container.height())
        finally:
            self._fitting = False
