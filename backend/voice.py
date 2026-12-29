import os
import sys
from pathlib import Path
import httpx
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent

# Load backend/.env first, then fall back to root .env without overriding
load_dotenv(BACKEND_DIR / ".env")
load_dotenv(PROJECT_ROOT / ".env", override=False)

STT_URL = "https://api.deepgram.com/v1/listen"
TTS_URL = "https://api.deepgram.com/v2/speak"

DEFAULT_STT_MODEL = "nova-3"
DEFAULT_TTS_VOICE = "flux-pavan-te"

_PLACEHOLDER_KEYS = {
    "",
    "paste_your_deepgram_key_here",
    "your_deepgram_api_key_here",
}


def _get_deepgram_api_key() -> str:
    """Read DEEPGRAM_API_KEY dynamically and reject blank/placeholder values."""
    api_key = os.getenv("DEEPGRAM_API_KEY", "").strip()
    if api_key in _PLACEHOLDER_KEYS:
        raise ValueError(
            "DEEPGRAM_API_KEY is missing or still a placeholder in backend/.env"
        )
    return api_key


def _normalize_speed(voice: str, speed: float) -> float:
    """Clamp and snap speech speed to Deepgram Flux TTS valid 0.05 increments."""
    try:
        numeric_speed = float(speed)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid speed value: {speed!r}") from exc

    # Deepgram Flux allows 0.5-1.5 for English voices and 0.85-1.15 for other languages
    is_english = voice.strip().lower().endswith("-en")
    min_speed, max_speed = (0.5, 1.5) if is_english else (0.85, 1.15)
    clamped = max(min_speed, min(max_speed, numeric_speed))
    snapped = round(round(clamped / 0.05) * 0.05, 2)
    return max(min_speed, min(max_speed, snapped))


def speech_to_text(
    audio_bytes: bytes,
    content_type: str = "audio/webm",
    language: str = "te",
) -> str:
    """Transcribe farmer speech bytes to text using Deepgram Nova-3."""
    if not audio_bytes:
        return ""

    api_key = _get_deepgram_api_key()
    headers = {
        "Authorization": f"Token {api_key}",
        "Content-Type": content_type or "audio/webm",
    }
    params = {
        "model": DEFAULT_STT_MODEL,
        "language": language,
        "smart_format": "true",
    }

    with httpx.Client(timeout=30.0) as client:
        response = client.post(
            STT_URL,
            headers=headers,
            params=params,
            content=audio_bytes,
        )
        response.raise_for_status()
        result = response.json()

    channels = result.get("results", {}).get("channels") or []
    if not channels:
        return ""
    alternatives = channels[0].get("alternatives") or []
    if not alternatives:
        return ""
    return str(alternatives[0].get("transcript", "")).strip()


def text_to_speech(
    text: str,
    voice: str = DEFAULT_TTS_VOICE,
    speed: float = 1.0,
) -> bytes:
    """Synthesize Telugu speech to MP3 bytes using Deepgram Flux TTS."""
    clean_text = (text or "").strip()
    if not clean_text:
        raise ValueError("text must not be empty for text_to_speech")

    api_key = _get_deepgram_api_key()
    normalized_speed = _normalize_speed(voice, speed)

    headers = {
        "Authorization": f"Token {api_key}",
        "Content-Type": "application/json",
    }
    params = {
        "model": voice,
        "encoding": "mp3",
        "speed": str(normalized_speed),
    }

    with httpx.Client(timeout=30.0) as client:
        response = client.post(
            TTS_URL,
            headers=headers,
            params=params,
            json={"text": clean_text},
        )
        response.raise_for_status()
        return response.content


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    sample = "నమస్కారం! మీ ఎరువుల ఖర్చు 3000 రూపాయలుగా రికార్డ్ చేశాను."
    output_path = BACKEND_DIR / "test_telugu_reply.mp3"

    try:
        audio_data = text_to_speech(sample)
        with open(output_path, "wb") as f:
            f.write(audio_data)
        print(f"Saved {output_path} — play it to hear Telugu voice!")
        heard = speech_to_text(audio_data, content_type="audio/mpeg", language="te")
        print("Deepgram heard:", heard)
    except ValueError as err:
        print(f"Configuration error: {err}")
        sys.exit(1)
    except httpx.HTTPStatusError as err:
        print(f"Deepgram API error ({err.response.status_code}): {err.response.text}")
        sys.exit(1)
