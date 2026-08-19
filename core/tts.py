"""Text-to-speech via edge-tts (free Microsoft neural voices), with disk cache."""
import asyncio
import hashlib
import re

from core.config import TTS_CACHE_DIR, VOICES, DEFAULT_VOICE


def _cache_path(text: str, voice_id: str, rate: str):
    key = hashlib.sha256(f"{voice_id}|{rate}|{text}".encode()).hexdigest()[:32]
    return TTS_CACHE_DIR / f"{key}.mp3"


async def _synth(text: str, voice_id: str, rate: str, out_path):
    import edge_tts
    com = edge_tts.Communicate(text, voice_id, rate=rate)
    await com.save(str(out_path))


def speak(text: str, voice: str = DEFAULT_VOICE, rate: str = "+0%") -> bytes | None:
    """Return MP3 bytes for `text` spoken by `voice` (name from VOICES). Cached."""
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return None
    voice_id = VOICES.get(voice, VOICES[DEFAULT_VOICE])["id"]
    path = _cache_path(text, voice_id, rate)
    if not path.exists():
        try:
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = None
            if loop and loop.is_running():
                # inside an existing loop (rare in Streamlit) — run in a fresh thread
                import concurrent.futures
                with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
                    ex.submit(asyncio.run, _synth(text, voice_id, rate, path)).result(timeout=30)
            else:
                asyncio.run(_synth(text, voice_id, rate, path))
        except Exception:
            if path.exists():
                path.unlink(missing_ok=True)
            return None
    data = path.read_bytes()
    if not data:
        path.unlink(missing_ok=True)
        return None
    return data


def speak_slow(text: str, voice: str = DEFAULT_VOICE) -> bytes | None:
    return speak(text, voice, rate="-35%")
