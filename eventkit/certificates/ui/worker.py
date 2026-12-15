"""Runs an export on a background thread so the window never freezes."""

from PySide6.QtCore import QObject, Signal, Slot

from ..engine import render as R


class ExportWorker(QObject):
    progress = Signal(int, int)
    done = Signal(bool, str)   # (success, message)

    def __init__(self, mode, people, cert, template, target, conflict="overwrite"):
        super().__init__()
        self.mode, self.people, self.cert, self.template, self.target = mode, people, cert, template, target
        self.conflict = conflict
        self._cancel = False

    def cancel(self):
        self._cancel = True

    @Slot()
    def run(self):
        prog = lambda i, n: self.progress.emit(i, n)
        stop = lambda: self._cancel
        try:
            if self.mode == "combined":
                R.build_pdf(self.people, self.cert, self.template, self.target, prog, stop)
            else:
                R.build_individual(self.people, self.cert, self.template, self.target, prog, stop, self.conflict)
            self.done.emit(True, self.target)
        except R.Cancelled:
            self.done.emit(False, "Export cancelled.")
        except Exception as e:  # report instead of crashing the thread
            self.done.emit(False, str(e))
