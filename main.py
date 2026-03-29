import sys
import signal
import queue
import threading
import logging

from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import QTimer

from config import MAX_QUEUE_SIZE
from overlay import SubtitleOverlay

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)
logger = logging.getLogger(__name__)


def main():
    # PyQt5 application must be created first
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    audio_queue = queue.Queue(maxsize=MAX_QUEUE_SIZE)
    text_queue = queue.Queue(maxsize=MAX_QUEUE_SIZE)
    subtitle_queue = queue.Queue(maxsize=MAX_QUEUE_SIZE)
    stop_event = threading.Event()

    overlay = SubtitleOverlay(subtitle_queue)
    overlay.show()

    # Import and start worker threads
    from audio_capture import AudioCaptureThread
    from speech_recognition_worker import STTThread
    from translator import TranslatorThread

    audio_thread = AudioCaptureThread(audio_queue, stop_event)
    stt_thread = STTThread(audio_queue, text_queue, stop_event)
    translator_thread = TranslatorThread(text_queue, subtitle_queue, stop_event)

    threads = [audio_thread, stt_thread, translator_thread]
    for t in threads:
        t.start()

    logger.info("All worker threads started")

    # Allow Ctrl+C to work
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    tick_timer = QTimer()
    tick_timer.timeout.connect(lambda: None)
    tick_timer.start(100)

    # Monitor thread errors
    def check_errors():
        for name, t in [("Audio", audio_thread), ("STT", stt_thread), ("Translator", translator_thread)]:
            if t.error and not t.is_alive():
                overlay._show_message(f"[{name} Error] {t.error}")

    error_timer = QTimer()
    error_timer.timeout.connect(check_errors)
    error_timer.start(1000)

    exit_code = app.exec_()

    # Clean shutdown
    logger.info("Shutting down...")
    stop_event.set()
    for t in threads:
        if t.is_alive():
            t.join(timeout=3)

    sys.exit(exit_code)


if __name__ == "__main__":
    main()
