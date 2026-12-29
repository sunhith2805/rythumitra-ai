import base64
import os
from typing import Optional
import httpx


async def transcribe_audio(audio_bytes: bytes, content_type: str = "audio/webm", language: str = "te") -> Optional[str]:
    """
    Transcribe uploaded audio using Deepgram (priority) or Sarvam Saaras.
    Returns None if neither API key is configured.
    """
    deepgram_key = os.getenv("DEEPGRAM_API_KEY", "").strip()
    sarvam_key = os.getenv("SARVAM_API_KEY", "").strip()

    if deepgram_key:
        dg_lang = "te" if language in ("telugu", "te") else "en-IN"
        url = f"https://api.deepgram.com/v1/listen?model=nova-2&language={dg_lang}&smart_format=true"
        headers = {
            "Authorization": f"Token {deepgram_key}",
            "Content-Type": content_type,
        }
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(url, headers=headers, content=audio_bytes)
                resp.raise_for_status()
                data = resp.json()
                transcript = (
                    data.get("results", {})
                    .get("channels", [{}])[0]
                    .get("alternatives", [{}])[0]
                    .get("transcript", "")
                    .strip()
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


async def synthesize_speech(text: str, language: str = "telugu") -> Optional[str]:
    """
    Generate base64 WAV audio via Sarvam Bulbul TTS if SARVAM_API_KEY is set.
    Returns None when unconfigured (frontend automatically falls back to browser speechSynthesis).
    """
    sarvam_key = os.getenv("SARVAM_API_KEY", "").strip()
    if not sarvam_key or not text.strip():
        return None

    lang_code = "te-IN" if language == "telugu" else "en-IN"
    payload = {
        "inputs": [text[:450]],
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
            resp = await client.post("https://api.sarvam.ai/text-to-speech", headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            audios = data.get("audios", [])
            if audios:
                return audios[0]
    except Exception:
        pass
    return None
