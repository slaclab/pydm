"""
The widgets provided by PyDM.

Every widget can be imported directly from this package, but the module that implements it is only loaded once it is
first used. This keeps displays from paying for what they do not use. Plots in particular depend on pyqtgraph, which is
slow to import.
"""

import importlib
from typing import TYPE_CHECKING

__all__ = [
    "PyDMChannel",
    "PyDMByteIndicator",
    "PyDMMultiStateIndicator",
    "PyDMCheckbox",
    "PyDMDrawingLine",
    "PyDMDrawingRectangle",
    "PyDMDrawingTriangle",
    "PyDMDrawingEllipse",
    "PyDMDrawingCircle",
    "PyDMDrawingArc",
    "PyDMDrawingPie",
    "PyDMDrawingChord",
    "PyDMDrawingImage",
    "PyDMDrawingPolyline",
    "PyDMDrawingPolygon",
    "PyDMDrawingIrregularPolygon",
    "PyDMEmbeddedDisplay",
    "PyDMEnumComboBox",
    "PyDMEnumButton",
    "PyDMImageView",
    "PyDMLabel",
    "PyDMLineEdit",
    "PyDMPushButton",
    "PyDMRelatedDisplayButton",
    "PyDMShellCommand",
    "PyDMSlider",
    "PyDMSpinbox",
    "PyDMSymbol",
    "PyDMWaveformTable",
    "PyDMScaleIndicator",
    "PyDMTimePlot",
    "PyDMArchiverTimePlot",
    "PyDMWaveformPlot",
    "PyDMScatterPlot",
    "PyDMEventPlot",
    "PyDMTabWidget",
    "PyDMTemplateRepeater",
    "PyDMNTTable",
    "PyDMDateTimeEdit",
    "PyDMDateTimeLabel",
    "PyDMDrawing",
    "PyDMFrame",
]

# The module which implements each of the names in __all__.
_MODULES = {
    "PyDMChannel": "channel",
    "PyDMByteIndicator": "byte",
    "PyDMMultiStateIndicator": "byte",
    "PyDMCheckbox": "checkbox",
    "PyDMDrawingLine": "drawing",
    "PyDMDrawingRectangle": "drawing",
    "PyDMDrawingTriangle": "drawing",
    "PyDMDrawingEllipse": "drawing",
    "PyDMDrawingCircle": "drawing",
    "PyDMDrawingArc": "drawing",
    "PyDMDrawingPie": "drawing",
    "PyDMDrawingChord": "drawing",
    "PyDMDrawingImage": "drawing",
    "PyDMDrawingPolyline": "drawing",
    "PyDMDrawingPolygon": "drawing",
    "PyDMDrawingIrregularPolygon": "drawing",
    "PyDMEmbeddedDisplay": "embedded_display",
    "PyDMEnumComboBox": "enum_combo_box",
    "PyDMEnumButton": "enum_button",
    "PyDMImageView": "image",
    "PyDMLabel": "label",
    "PyDMLineEdit": "line_edit",
    "PyDMPushButton": "pushbutton",
    "PyDMRelatedDisplayButton": "related_display_button",
    "PyDMShellCommand": "shell_command",
    "PyDMSlider": "slider",
    "PyDMSpinbox": "spinbox",
    "PyDMSymbol": "symbol",
    "PyDMWaveformTable": "waveformtable",
    "PyDMScaleIndicator": "scale",
    "PyDMTimePlot": "timeplot",
    "PyDMArchiverTimePlot": "archiver_time_plot",
    "PyDMWaveformPlot": "waveformplot",
    "PyDMScatterPlot": "scatterplot",
    "PyDMEventPlot": "eventplot",
    "PyDMTabWidget": "tab_bar",
    "PyDMTemplateRepeater": "template_repeater",
    "PyDMNTTable": "nt_table",
    "PyDMDateTimeEdit": "datetime",
    "PyDMDateTimeLabel": "datetime",
    "PyDMDrawing": "drawing",
    "PyDMFrame": "frame",
}

if TYPE_CHECKING:
    # Lets type checkers and editors see the names that are really provided by __getattr__.
    from .channel import PyDMChannel
    from .byte import PyDMByteIndicator
    from .byte import PyDMMultiStateIndicator
    from .checkbox import PyDMCheckbox
    from .drawing import (
        PyDMDrawing,
        PyDMDrawingLine,
        PyDMDrawingRectangle,
        PyDMDrawingTriangle,
        PyDMDrawingEllipse,
        PyDMDrawingCircle,
        PyDMDrawingArc,
        PyDMDrawingPie,
        PyDMDrawingChord,
        PyDMDrawingImage,
        PyDMDrawingPolyline,
        PyDMDrawingPolygon,
        PyDMDrawingIrregularPolygon,
    )
    from .embedded_display import PyDMEmbeddedDisplay
    from .enum_combo_box import PyDMEnumComboBox
    from .enum_button import PyDMEnumButton
    from .image import PyDMImageView
    from .label import PyDMLabel
    from .line_edit import PyDMLineEdit
    from .pushbutton import PyDMPushButton
    from .related_display_button import PyDMRelatedDisplayButton
    from .shell_command import PyDMShellCommand
    from .slider import PyDMSlider
    from .spinbox import PyDMSpinbox
    from .symbol import PyDMSymbol
    from .waveformtable import PyDMWaveformTable
    from .scale import PyDMScaleIndicator
    from .timeplot import PyDMTimePlot
    from .archiver_time_plot import PyDMArchiverTimePlot
    from .waveformplot import PyDMWaveformPlot
    from .scatterplot import PyDMScatterPlot
    from .eventplot import PyDMEventPlot
    from .tab_bar import PyDMTabWidget
    from .template_repeater import PyDMTemplateRepeater
    from .nt_table import PyDMNTTable
    from .datetime import PyDMDateTimeEdit
    from .datetime import PyDMDateTimeLabel
    from .frame import PyDMFrame


def __getattr__(name):
    if name in _MODULES:
        value = getattr(importlib.import_module(f".{_MODULES[name]}", __name__), name)
        globals()[name] = value
        return value

    # All of the submodules used to be loaded along with this package, so keep them available as attributes.
    if not name.startswith("_"):
        try:
            return importlib.import_module(f".{name}", __name__)
        except ModuleNotFoundError as ex:
            if ex.name != f"{__name__}.{name}":
                raise
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    return sorted(set(globals()) | set(__all__))
