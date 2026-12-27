import os
import sys

from pydm import Display
from qtpy.QtCore import QTimer


class SlotError(Display):
    """This is used by a test to find out what happens after an error in an event handler."""

    def __init__(self, parent=None, args=None, macros=None):
        super().__init__(parent, args=args, macros=macros)
        QTimer.singleShot(0, self.fail)
        QTimer.singleShot(100, self.succeed)

    def fail(self):
        raise ValueError("test")

    def succeed(self):
        print("still running")
        sys.stdout.flush()
        os._exit(0)
