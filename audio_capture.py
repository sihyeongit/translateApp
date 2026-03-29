import threading
import queue
import logging

import numpy as np
import pyaudiowpatch as pyaudio

from config import (
    AUDIO_RATE, AUDIO_CHUNK_DURATION,
    AUDIO_OVERLAP_DURATION, AUDIO_BUFFER_SIZE,
)

logger = logging.getLogger(__name__)


class AudioCaptureThread(threading.Thread):
    def __init__(self, audio_queue: queue.Queue, stop_event: threading.Event):
        super().__init__(daemon=True)
        self.audio_queue = audio_queue
        self.stop_event = stop_event
        self.error = None

    def run(self):
        try:
            self._capture_loop()
        except Exception as e:
            logger.error("Audio capture error: %s", e, exc_info=True)
            self.error = str(e)

    def _capture_loop(self):
        p = pyaudio.PyAudio()
        try:
            device = self._find_loopback_device(p)
            if device is None:
                self.error = "No loopback audio device found"
                logger.error(self.error)
                return

            native_rate = int(device["defaultSampleRate"])
            native_channels = max(1, int(device["maxInputChannels"]))

            logger.info(
                "Using loopback device: %s (rate=%d, channels=%d)",
                device["name"], native_rate, native_channels,
            )

            chunk_samples = int(AUDIO_CHUNK_DURATION * AUDIO_RATE)
            overlap_samples = int(AUDIO_OVERLAP_DURATION * AUDIO_RATE)
            buffer = np.array([], dtype=np.float32)

            stream = p.open(
                format=pyaudio.paFloat32,
                channels=native_channels,
                rate=native_rate,
                input=True,
                input_device_index=device["index"],
                frames_per_buffer=AUDIO_BUFFER_SIZE,
            )

            try:
                while not self.stop_event.is_set():
                    try:
                        raw = stream.read(AUDIO_BUFFER_SIZE, exception_on_overflow=False)
                    except IOError:
                        continue

                    audio = np.frombuffer(raw, dtype=np.float32)

                    # Downmix to mono
                    if native_channels > 1:
                        audio = audio.reshape(-1, native_channels).mean(axis=1)

                    # Resample to target rate
                    if native_rate != AUDIO_RATE:
                        num_samples = int(len(audio) * AUDIO_RATE / native_rate)
                        if num_samples > 0:
                            indices = np.linspace(0, len(audio) - 1, num_samples)
                            audio = np.interp(indices, np.arange(len(audio)), audio).astype(np.float32)

                    buffer = np.concatenate([buffer, audio])

                    if len(buffer) >= chunk_samples:
                        chunk = buffer[:chunk_samples]
                        try:
                            self.audio_queue.put(chunk, timeout=0.5)
                        except queue.Full:
                            pass
                        buffer = buffer[chunk_samples - overlap_samples:]
            finally:
                stream.stop_stream()
                stream.close()
        finally:
            p.terminate()

    def _find_loopback_device(self, p):
        try:
            wasapi_info = p.get_host_api_info_by_type(pyaudio.paWASAPI)
        except OSError:
            logger.error("WASAPI not available")
            return None

        default_output_idx = wasapi_info["defaultOutputDevice"]
        default_output = p.get_device_info_by_index(default_output_idx)
        default_output_name = default_output["name"]

        # Try to find the loopback device matching default output
        try:
            for loopback in p.get_loopback_device_info_generator():
                if default_output_name in loopback["name"]:
                    return loopback
            # If no match by name, return first loopback device
            for loopback in p.get_loopback_device_info_generator():
                return loopback
        except AttributeError:
            pass

        return None
