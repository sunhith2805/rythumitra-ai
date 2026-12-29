import asyncio
import base64
import os
from typing import List, Optional
import httpx

try:
    from backend.voice import DEFAULT_TTS_VOICE, speech_to_text, text_to_speech
except ImportError:
    from voice import DEFAULT_TTS_VOICE, speech_to_text, text_to_speech

_DEEPGRAM_PLACEHOLDERS = {
    "",
    "paste_your_deepgram_key_here",
    "your_deepgram_api_key_here",
}


def _has_deepgram_key() -> bool:
    return os.getenv("DEEPGRAM_API_KEY", "").strip() not in _DEEPGRAM_PLACEHOLDERS


async def transcribe_audio(
    audio_bytes: bytes,
    content_type: str = "audio/webm",
    language: str = "te",
    keyterms: Optional[List[str]] = None,
) -> Optional[str]:
    """
    Transcribe uploaded audio using Member 1's Deepgram Nova-3 module (priority)
    or Sarvam Saaras fallback. Returns None if neither API key is configured.
    """
    sarvam_key = os.getenv("SARVAM_API_KEY", "").strip()
    lang_norm = (language or "te").strip().lower()

    if _has_deepgram_key():
        if lang_norm in ("telugu", "te"):
            dg_lang = "te"
        elif lang_norm == "tenglish":
            dg_lang = "multi"
        else:
            dg_lang = "en-IN"
        try:
            transcript = await asyncio.to_thread(
                speech_to_text,
                audio_bytes,
                content_type or "audio/webm",
                dg_lang,
                keyterms,
            )
            if transcript:
                return transcript
        except Exception:
            pass

    if sarvam_key:
        url = "https://api.sarvam.ai/speech-to-text"
        headers = {"api-subscription-key": sarvam_key}
        files = {"file": ("audio.webm", audio_bytes, content_type)}
        form_data = {"model": "saaras:v2", "language_code": "te-IN"}
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(url, headers=headers, files=files, data=form_data)
                resp.raise_for_status()
                data = resp.json()
                transcript = data.get("transcript", "").strip()
                if transcript:
                    return transcript
        except Exception:
            pass

    return None


async def synthesize_speech(
    text: str,
    language: str = "telugu",
    voice: str = DEFAULT_TTS_VOICE,
    speed: float = 1.0,
) -> Optional[str]:
    """
    Generate base64 audio for assistant replies:
    - For Telugu, prioritizes Member 1's Deepgram Flux Telugu TTS (MP3).
    - Falls back to Sarvam Bulbul TTS (WAV) if SARVAM_API_KEY is configured.
    - Returns None when unconfigured (frontend falls back to browser speechSynthesis).
    """
    clean_text = (text or "").strip()
    if not clean_text:
        return None

    lang_norm = (language or "telugu").strip().lower()

    if lang_norm in ("telugu", "te") and _has_deepgram_key():
        try:
            mp3_bytes = await asyncio.to_thread(
                text_to_speech,
                clean_text,
                voice or DEFAULT_TTS_VOICE,
                speed,
            )
            if mp3_bytes:
                return base64.b64encode(mp3_bytes).decode("ascii")
        except Exception:
            pass

    sarvam_key = os.getenv("SARVAM_API_KEY", "").strip()
    if not sarvam_key:
        return None

    lang_code = "te-IN" if lang_norm in ("telugu", "te") else "en-IN"
    payload = {
        "inputs": [clean_text[:450]],
        "target_language_code": lang_code,
        "speaker": "meera",
        "model": "bulbul:v1",
    }
    headers = {
        "api-subscription-key": sarvam_key,
        "Content-Type": "application/json",
    }
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                "https://api.sarvam.ai/text-to-speech",
                headers=headers,
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
            audios = data.get("audios", [])
            if audios:
                return audios[0]
    except Exception:
        pass
    return None
