import threading
import queue
import io
import wave
import logging

import numpy as np
import speech_recognition as sr

from config import AUDIO_RATE, SILENCE_RMS_THRESHOLD

logger = logging.getLogger(__name__)


class STTThread(threading.Thread):
    def __init__(self, audio_queue: queue.Queue, text_queue: queue.Queue, stop_event: threading.Event):
        super().__init__(daemon=True)
        self.audio_queue = audio_queue
        self.text_queue = text_queue
        self.stop_event = stop_event
        self.error = None

    def run(self):
        recognizer = sr.Recognizer()
        recognizer.energy_threshold = 300
        recognizer.dynamic_energy_threshold = False
        logger.info("STT thread started (Google Web Speech API)")

        prev_text = ""

        while not self.stop_event.is_set():
            try:
                audio_chunk = self.audio_queue.get(timeout=0.5)
            except queue.Empty:
                continue

            # Skip silent chunks
            rms = np.sqrt(np.mean(audio_chunk ** 2))
            if rms < SILENCE_RMS_THRESHOLD:
                continue

            try:
                text = self._transcribe(recognizer, audio_chunk)
            except sr.UnknownValueError:
                continue
            except sr.RequestError as e:
                logger.error("Google Speech API error: %s", e)
                self.error = f"Speech API error: {e}"
                continue
            except Exception as e:
                logger.error("STT error: %s", e, exc_info=True)
                continue

            if not text or text.isspace():
                continue

            # Deduplicate overlapping text
            if prev_text:
                deduped = self._deduplicate(prev_text, text)
                if deduped and not deduped.isspace():
                    text = deduped

            if text and not text.isspace():
                try:
                    self.text_queue.put(text.strip(), timeout=0.5)
                except queue.Full:
                    pass
                prev_text = text.strip()

    def _transcribe(self, recognizer: sr.Recognizer, audio_chunk: np.ndarray) -> str:
        # Convert float32 numpy array to PCM16 wav bytes for SpeechRecognition
        pcm16 = (audio_chunk * 32767).clip(-32768, 32767).astype(np.int16)
        audio_data = sr.AudioData(pcm16.tobytes(), AUDIO_RATE, 2)
        return recognizer.recognize_google(audio_data, language="en-US")

    def _deduplicate(self, prev_text: str, new_text: str) -> str:
        prev_words = prev_text.split()
        new_words = new_text.split()

        if not prev_words or not new_words:
            return new_text

        max_overlap = min(len(prev_words), len(new_words))
        best = 0
        for length in range(1, max_overlap + 1):
            if prev_words[-length:] == new_words[:length]:
                best = length

        if best > 0:
            remaining = new_words[best:]
            return " ".join(remaining) if remaining else ""
        return new_text
