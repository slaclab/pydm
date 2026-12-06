from qtpy.QtCore import Qt
from qtpy.QtWidgets import QApplication, QScrollArea

from pydm.widgets.designer_settings import BasicSettingsEditor
from pydm.widgets.related_display_button import PyDMRelatedDisplayButton


def test_basic_settings_editor_fields_scroll_without_overlap(qtbot):
    button = PyDMRelatedDisplayButton()
    qtbot.addWidget(button)
    filenames = [f"displays/device_{index:02d}.ui" for index in range(48)]
    button.filenames = filenames

    editor = BasicSettingsEditor(button)
    qtbot.addWidget(editor)
    editor.resize(520, 320)
    editor.show()
    QApplication.processEvents()

    for current, following in zip(editor.property_widgets, editor.property_widgets[1:]):
        assert current.geometry().bottom() < following.geometry().top()

    scroll_area = editor.findChild(QScrollArea)
    assert scroll_area.verticalScrollBar().maximum() > 0
    scroll_area.ensureWidgetVisible(editor.property_widgets[-1])
    assert scroll_area.verticalScrollBar().value() > 0
    assert scroll_area.geometry().bottom() < editor.save_btn.geometry().top()

    filename_editor = next(helper for helper in editor.property_widgets if helper._property_name == "filenames")
    assert filename_editor.rowCount() == len(filenames)
    filename_editor.item(0, 0).setText("displays/updated.ui")
    qtbot.mouseClick(editor.update_btn, Qt.LeftButton)
    assert button.filenames == ["displays/updated.ui", *filenames[1:]]
    assert editor.isVisible()
