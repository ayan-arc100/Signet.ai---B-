import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Any

from google import genai
from google.genai import types

from app.config import settings

logger = logging.getLogger(__name__)

DEFAULT_VOICE_CODE = "en-IN-PrabhatNeural"


async def analyze_voice_sample(audio_bytes: bytes, filename: str) -> dict[str, Any]:
    """Analyze an uploaded voice audio sample using Google Gemini to extract vocal style.
    
    Identifies gender, accent, tone, pitch, and maps to the closest neural voice profile.
    """
    gemini_key = (
        settings.GEMINI_API_KEY_2
        or settings.GEMINI_API_KEY
        or os.getenv("GEMINI_API_KEY_2")
        or os.getenv("GEMINI_API_KEY")
    )

    ext = os.path.splitext(filename)[1].lower().replace(".", "")
    mime = "audio/mp3" if ext in ("mp3", "mpeg") else "audio/wav" if ext == "wav" else "audio/mp4"

    default_profile = {
        "gender": "male",
        "accent": "Indian English",
        "tone": "confident, executive",
        "voice_code": DEFAULT_VOICE_CODE,
        "pitch_adjustment": "+0Hz",
        "rate_adjustment": "+0%",
    }

    if not gemini_key:
        return default_profile

    client = genai.Client(api_key=gemini_key)
    prompt = """
    Analyze this voice sample to clone the speaker's vocal profile for an executive briefing video presenter.
    Identify:
    1. Gender: male or female
    2. Accent: e.g. Indian English, American English, British English
    3. Tone: e.g. confident, calm, professional, warm, energetic
    4. Pitch: e.g. deep, moderate, high
    5. Pace: e.g. normal, slightly slow, slightly fast
    6. Best matching voice code: choose strictly from:
       - 'en-IN-PrabhatNeural' (Male, Indian English, natural, warm)
       - 'en-IN-NeerjaNeural' (Female, Indian English, clear, professional)
       - 'en-US-GuyNeural' (Male, American English, natural executive)
       - 'en-US-JennyNeural' (Female, American English, professional)
       - 'en-US-ChristopherNeural' (Male, American English, deep authoritative)
       - 'en-GB-RyanNeural' (Male, British English, polished)
       - 'en-GB-SoniaNeural' (Female, British English, clear)

    Respond with ONLY a valid JSON object matching this schema:
    {
      "gender": "male",
      "accent": "Indian English",
      "tone": "confident, professional",
      "voice_code": "en-IN-PrabhatNeural",
      "pitch_adjustment": "+0Hz",
      "rate_adjustment": "+0%"
    }
    """

    for model_name in ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash"]:
        try:
            response = await asyncio.wait_for(
                client.aio.models.generate_content(
                    model=model_name,
                    contents=[
                        types.Part.from_bytes(data=audio_bytes, mime_type=mime),
                        prompt,
                    ],
                    config=types.GenerateContentConfig(response_mime_type="application/json"),
                ),
                timeout=12.0,
            )
            raw = (response.text or "").strip()
            if raw:
                data = json.loads(raw)
                voice_code = data.get("voice_code") or DEFAULT_VOICE_CODE
                logger.info("Gemini analyzed voice sample with %s: voice_code=%s, gender=%s", model_name, voice_code, data.get("gender"))
                return {
                    "gender": data.get("gender", "male"),
                    "accent": data.get("accent", "Indian English"),
                    "tone": data.get("tone", "confident, professional"),
                    "voice_code": voice_code,
                    "pitch_adjustment": data.get("pitch_adjustment", "+0Hz"),
                    "rate_adjustment": data.get("rate_adjustment", "+0%"),
                    "model": model_name,
                }
        except Exception as e:
            logger.warning("Gemini voice analysis failed on %s (%s); trying fallback...", model_name, e)

    return default_profile


async def synthesize_cloned_voice(
    script_text: str,
    voice_profile: dict[str, Any],
    output_path: str,
) -> tuple[int, int]:
    """Synthesize speech reading the exact script using edge-tts with the cloned voice profile.
    
    Returns (duration_seconds, file_size_bytes).
    """
    import edge_tts

    voice_code = voice_profile.get("voice_code") or DEFAULT_VOICE_CODE
    pitch = voice_profile.get("pitch_adjustment") or "+0Hz"
    rate = voice_profile.get("rate_adjustment") or "+0%"

    clean_script = script_text.strip()
    if not clean_script:
        clean_script = "Hello, I am your presenter. I am pleased to walk you through this executive briefing."

    out_file = Path(output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)

    try:
        communicate = edge_tts.Communicate(
            text=clean_script,
            voice=voice_code,
            pitch=pitch,
            rate=rate,
        )
        await asyncio.wait_for(communicate.save(str(out_file)), timeout=60.0)
    except Exception as e:
        logger.warning("edge-tts synthesis with %s failed (%s); trying default neural voice...", voice_code, e)
        try:
            communicate = edge_tts.Communicate(
                text=clean_script,
                voice=DEFAULT_VOICE_CODE,
            )
            await asyncio.wait_for(communicate.save(str(out_file)), timeout=45.0)
        except Exception as fb_err:
            logger.error("Default edge-tts synthesis also failed: %s", fb_err)

    file_size = out_file.stat().st_size if out_file.exists() else 0
    words = len(clean_script.split())
    duration_seconds = max(10, min(180, int(words / 2.2)))

    if file_size > 0:
        try:
            import re
            import subprocess
            import imageio_ffmpeg
            ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
            p = subprocess.run([ffmpeg_exe, "-i", str(out_file)], stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True)
            m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", p.stderr)
            if m:
                hours, mins, secs = int(m.group(1)), int(m.group(2)), float(m.group(3))
                duration_seconds = max(1, int(hours * 3600 + mins * 60 + round(secs)))
        except Exception:
            pass

    logger.info("Synthesized cloned voice audio: %s (%d words, ~%ds, %d bytes)", out_file.name, words, duration_seconds, file_size)
    return duration_seconds, file_size
