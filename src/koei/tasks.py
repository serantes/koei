"""Functions that run in another thread, to keep the window responsive."""

import logging
import threading

from PySide6.QtCore import QObject, Signal, Slot

logger = logging.getLogger(__name__)


class Tasks(QObject):
    """Runs functions in threads and hands over their results.

    The threads do not delay the end of the program.
    """

    _finished = Signal(object, object, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._finished.connect(self._on_finished)

    def run(self, function, callback):
        """Run a function without arguments.

        Args:
            function: What to run in the thread.
            callback: Function that receives, in the thread of the interface,
                the result and an error or ''.
        """
        threading.Thread(
            target=self._work, args=(function, callback), daemon=True).start()

    def _work(self, function, callback):
        result, error = None, ""
        try:
            result = function()
        except Exception as exception:
            logger.debug("Task failed", exc_info=True)
            error = str(exception) or type(exception).__name__
        try:
            self._finished.emit(callback, result, error)
        except RuntimeError:
            pass  # The window was closed in the meantime.

    @Slot(object, object, str)
    def _on_finished(self, callback, result, error):
        callback(result, error)
