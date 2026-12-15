"""Background jobs for the watermark tool, so the window never freezes."""

from PySide6.QtCore import QObject, Signal, Slot

from .. import core


class BatchWorker(QObject):
    log = Signal(str)
    progress = Signal(int, int, str)   # (index, total, file name)
    done = Signal(bool, str)           # (success, summary or error)

    def __init__(self, in_dir, out_dir, texts, profile_id, max_width):
        super().__init__()
        self.args = (in_dir, out_dir, texts, profile_id)   # texts: {caption_id: text}
        self.max_width = max_width
        self._cancel = False

    def cancel(self):
        self._cancel = True

    @Slot()
    def run(self):
        in_dir, out_dir, texts, pid = self.args
        try:
            ok, skipped, failed = core.run_batch(
                in_dir, out_dir, texts, pid, log=self.log.emit,
                progress_callback=lambda i, n, f: self.progress.emit(i, n, f),
                max_width=self.max_width, should_stop=lambda: self._cancel)
            self.done.emit(True, "%d watermarked, %d skipped, %d failed." % (ok, skipped, failed))
        except core.Cancelled:
            self.done.emit(False, "Cancelled.")
        except Exception as e:  # report instead of crashing the thread
            self.log.emit(str(e))
            self.done.emit(False, str(e))


class PreviewWorker(QObject):
    done = Signal(str, str, str)   # (image path or "", source file name, error)

    def __init__(self, in_dir, texts, profile_id, max_width):
        super().__init__()
        self.args = (in_dir, texts, profile_id, max_width)

    @Slot()
    def run(self):
        in_dir, texts, pid, max_width = self.args
        try:
            path, name = core.generate_preview(in_dir, texts, pid, max_width=max_width)
            self.done.emit(path or "", name or "", "")
        except Exception as e:
            self.done.emit("", "", str(e))
