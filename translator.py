import threading
import queue
import time
import logging

from deep_translator import GoogleTranslator

logger = logging.getLogger(__name__)


class TranslatorThread(threading.Thread):
    def __init__(self, text_queue: queue.Queue, subtitle_queue: queue.Queue, stop_event: threading.Event):
        super().__init__(daemon=True)
        self.text_queue = text_queue
        self.subtitle_queue = subtitle_queue
        self.stop_event = stop_event
        self.error = None

    def run(self):
        translator = GoogleTranslator(source="en", target="ko")

        while not self.stop_event.is_set():
            try:
                english_text = self.text_queue.get(timeout=0.5)
            except queue.Empty:
                continue

            # Drain queue - only translate the latest text
            try:
                while True:
                    english_text = self.text_queue.get_nowait()
            except queue.Empty:
                pass

            korean_text = self._translate_with_retry(translator, english_text)

            if korean_text is None:
                korean_text = "[번역 실패]"

            try:
                self.subtitle_queue.put((english_text, korean_text), timeout=0.5)
            except queue.Full:
                pass

    def _translate_with_retry(self, translator: GoogleTranslator, text: str, max_retries: int = 3) -> str | None:
        for attempt in range(max_retries):
            try:
                return translator.translate(text)
            except Exception as e:
                logger.warning("Translation attempt %d failed: %s", attempt + 1, e)
                if attempt < max_retries - 1:
                    time.sleep(0.5 * (attempt + 1))
        return None
