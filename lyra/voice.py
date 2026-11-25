"""Text-to-speech. Default: Microsoft Edge neural voices (free, very natural).
Optional: ElevenLabs for an even more human voice. Fallback: the browser's own voice."""
import asyncio
import re

import requests

from . import config


def _clean(text: str) -> str:
    text = re.sub(r"https?://\S+", "", text)
    return re.sub(r"[*_#`>|]", "", text).strip()


async def _edge(text: str) -> bytes:
    import edge_tts

    comm = edge_tts.Communicate(text, config.EDGE_VOICE, rate=config.EDGE_RATE, pitch=config.EDGE_PITCH)
    audio = bytearray()
    async for chunk in comm.stream():
        if chunk["type"] == "audio":
            audio.extend(chunk["data"])
    return bytes(audio)


def _elevenlabs(text: str) -> bytes:
    r = requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{config.ELEVENLABS_VOICE_ID}",
        headers={"xi-api-key": config.ELEVENLABS_API_KEY, "accept": "audio/mpeg"},
        json={"text": text, "model_id": "eleven_multilingual_v2",
              "voice_settings": {"stability": 0.45, "similarity_boost": 0.8, "style": 0.3}},
        timeout=30,
    )
    r.raise_for_status()
    return r.content


async def synthesize(text: str) -> bytes | None:
    """Return MP3 bytes, or None to tell the browser to use its built-in voice."""
    text = _clean(text)
    if not text:
        return None
    engine = config.TTS_ENGINE
    if engine == "elevenlabs" and config.ELEVENLABS_API_KEY:
        return await asyncio.to_thread(_elevenlabs, text)
    if engine in ("edge", "elevenlabs"):
        return await _edge(text)
    return None
