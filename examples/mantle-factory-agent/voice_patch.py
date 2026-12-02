"""Send a short silence frame when an Inspector call leaves Flux idle.

Rasa Pro 3.22 handles final transcripts and abnormal reconnects in the
engine. Flux does not accept the WebSocket keep-alive messages other ASR
engines use. Keep this patch limited to idle audio.
"""
import time

import structlog

logger = structlog.get_logger(__name__)

IDLE_SILENCE_SECONDS = 4.0
_MARK = "_zeocore_voice_patch"


def _silence(engine) -> bytes:
    rate = getattr(engine.audio_format, "sample_rate", 16000)
    frame = int(rate * 0.08)
    if engine.audio_format.encoding.value == "mulaw":
        return b"\xff" * frame
    return bytes(frame * 2)


def install() -> bool:
    from websockets.protocol import State

    from rasa.api.voice.asr.v1.deepgram import DeepgramFluxASR

    if getattr(DeepgramFluxASR, _MARK, False):
        return False

    original_send = DeepgramFluxASR.send_audio_chunks

    async def send_audio_chunks(self, chunk):
        self._zeocore_last_sent = time.monotonic()
        await original_send(self, chunk)

    async def send_keep_alive(self):
        last = getattr(self, "_zeocore_last_sent", None)
        if last is None:
            self._zeocore_last_sent = time.monotonic()
            return
        if time.monotonic() - last < IDLE_SILENCE_SECONDS:
            return
        async with self._get_engine_lock():
            socket = self.asr_socket
            if socket is not None and socket.state is State.OPEN:
                await socket.send(_silence(self))
                self._zeocore_last_sent = time.monotonic()

    DeepgramFluxASR.send_audio_chunks = send_audio_chunks
    DeepgramFluxASR.send_keep_alive = send_keep_alive
    setattr(DeepgramFluxASR, _MARK, True)
    return True
