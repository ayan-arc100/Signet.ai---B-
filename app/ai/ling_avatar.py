import asyncio
import base64
import logging
import os
import urllib.parse
from typing import Any

import httpx
from google import genai
from google.genai import types

from app.config import settings

logger = logging.getLogger(__name__)

OPENROUTER_MODEL = "inclusionai/ling-3.2-flash:free"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"


async def analyze_avatar_image(image_bytes: bytes, filename: str) -> dict[str, Any]:
    """Analyze a portrait photo using Gemini 3.1 Flash / Ling 3.2 Flash.

    Scans facial features (age, skin tone, hair, glasses, beard, expression) to construct
    a photorealistic presenter prompt preserving the user's likeness.
    """
    stem = os.path.splitext(filename)[0].replace("_", " ").replace("-", " ").title()
    gemini_key = settings.GEMINI_API_KEY_2 or settings.GEMINI_API_KEY or os.getenv("GEMINI_API_KEY_2") or os.getenv("GEMINI_API_KEY")

    # 1. Try Gemini 3.1/3.5/3.8 Flash Vision (fast, accurate likeness recognition)
    if gemini_key:
        ext = os.path.splitext(filename)[1].lower().replace(".", "")
        mime = "image/png" if ext == "png" else "image/webp" if ext == "webp" else "image/jpeg"
        client = genai.Client(api_key=gemini_key, http_options={"api_version": "v1beta"})
        
        vision_prompt = (
            f"Analyze this portrait photo to create an AI video presenter avatar that preserves this person's likeness. "
            f"The filename suggests: '{stem}'. "
            "Identify their approximate age, gender, ethnicity/skin tone, facial hair/beard, glasses, hairstyle and hair color. "
            "Format your reply exactly as:\n"
            f"Title: {stem} — Executive Presenter\n"
            "Description: <1-2 sentences rich visual description: age, ethnicity, hair, glasses, beard/facial hair, wearing a sharp dark tailored executive suit in a professional briefing studio>"
        )

        for model_name in ["gemini-3.1-flash-lite", "gemini-3.5-flash-lite", "gemini-3.8-flash"]:
            try:
                response = await asyncio.wait_for(
                    client.aio.models.generate_content(
                        model=model_name,
                        contents=[
                            types.Part.from_bytes(data=image_bytes, mime_type=mime),
                            vision_prompt,
                        ],
                    ),
                    timeout=10.0,
                )
                text = (response.text or "").strip()
                if text:
                    name = f"{stem} — Presenter"
                    desc = text
                    if "Title:" in text and "Description:" in text:
                        parts = text.split("Description:")
                        name = parts[0].replace("Title:", "").replace("|", "").strip()
                        desc = parts[1].strip()
                    elif "|" in text:
                        parts = text.split("|")
                        name = parts[0].strip()
                        desc = parts[1].strip()

                    name = name.replace("*", "").replace("#", "").strip()
                    desc = desc.replace("*", "").strip()
                    logger.info("Scanned avatar with %s: name='%s', desc='%s'", model_name, name, desc[:60])
                    return {"name": name or stem, "description": desc, "model": model_name}
            except Exception as e:  # noqa: BLE001
                logger.warning("Gemini model %s vision scan failed (%s); trying fallback...", model_name, e)

    # 2. Try OpenRouter inclusionai/ling-3.2-flash:free fallback
    openrouter_key = settings.OPENROUTER_API_KEY or os.getenv("OPENROUTER_API_KEY")
    if openrouter_key:
        try:
            b64_img = base64.b64encode(image_bytes).decode("utf-8")
            ext = os.path.splitext(filename)[1].lower().replace(".", "")
            mime = "image/png" if ext == "png" else "image/webp" if ext == "webp" else "image/jpeg"

            async with httpx.AsyncClient(timeout=10.0) as http_client:
                res = await http_client.post(
                    OPENROUTER_URL,
                    headers={
                        "Authorization": f"Bearer {openrouter_key}",
                        "HTTP-Referer": "http://localhost:3000",
                        "X-Title": "Signet AI",
                    },
                    json={
                        "model": OPENROUTER_MODEL,
                        "messages": [
                            {
                                "role": "user",
                                "content": [
                                    {
                                        "type": "text",
                                        "text": (
                                            f"Analyze this portrait photo for an AI video avatar presenter. Filename: '{stem}'. "
                                            "Return format: Title: <3-5 word presenter title> | Description: <1 sentence describing face, glasses, beard, attire in executive studio>"
                                        ),
                                    },
                                    {
                                        "type": "image_url",
                                        "image_url": {"url": f"data:{mime};base64,{b64_img}"},
                                    },
                                ],
                            }
                        ],
                    },
                )
                if res.status_code == 200:
                    text = res.json()["choices"][0]["message"]["content"].strip()
                    name = stem
                    desc = "Executive studio portrait avatar."
                    if "Title:" in text and "Description:" in text:
                        parts = text.split("Description:")
                        name = parts[0].replace("Title:", "").replace("|", "").strip()
                        desc = parts[1].strip()
                    elif "|" in text:
                        parts = text.split("|")
                        name = parts[0].strip()
                        desc = parts[1].strip()

                    name = name.replace("*", "").replace("#", "").strip()
                    desc = desc.replace("*", "").strip()
                    return {"name": name or stem, "description": desc, "model": OPENROUTER_MODEL}
        except Exception as e:  # noqa: BLE001
            logger.warning("OpenRouter Ling-3.2-flash analysis failed (%s); using fallback.", e)

    return {
        "name": f"{stem} — Presenter",
        "description": f"AI presenter avatar modeled after uploaded portrait '{stem}'.",
        "model": "local",
    }


async def generate_avatar_from_prompt(prompt: str) -> dict[str, Any]:
    """Generate an avatar presenter concept from text using Google Gemini or OpenRouter."""
    clean_prompt = prompt.strip() or "Professional executive briefing host"

    # 1. Prioritize Google Gemini with GEMINI_API_KEY_2
    gemini_key = settings.GEMINI_API_KEY_2 or settings.GEMINI_API_KEY or os.getenv("GEMINI_API_KEY_2") or os.getenv("GEMINI_API_KEY")
    if gemini_key:
        client = genai.Client(api_key=gemini_key)
        instruction = (
            f"Design an avatar presenter persona based strictly on this user prompt: '{clean_prompt}'. "
            "Accurately reflect the requested character (e.g. school boy, robot, doctor, teacher, casual, executive). "
            "Do NOT force corporate suits unless requested. "
            "Return format: Title: <3-4 word name and character> | Description: <1 sentence detailed visual appearance, age, attire, and features>"
        )
        for m_name in ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash"]:
            try:
                response = await asyncio.wait_for(
                    client.aio.models.generate_content(
                        model=m_name,
                        contents=instruction,
                    ),
                    timeout=8.0,
                )
                text = (response.text or "").strip()
                if text:
                    name = clean_prompt[:25].title()
                    desc = clean_prompt
                    if "Title:" in text and "Description:" in text:
                        parts = text.split("Description:")
                        name = parts[0].replace("Title:", "").replace("|", "").strip()
                        desc = parts[1].strip()
                    elif "|" in text:
                        parts = text.split("|")
                        name = parts[0].strip()
                        desc = parts[1].strip()
                    name = name.replace("*", "").replace("#", "").strip()
                    desc = desc.replace("*", "").strip()
                    logger.info("Generated avatar persona with %s: name='%s'", m_name, name)
                    return {"name": name or "AI Avatar", "description": desc, "model": m_name}
            except Exception as e:  # noqa: BLE001
                logger.warning("Gemini model %s prompt generation error: %s", m_name, e)

    # 2. Try OpenRouter inclusionai/ling-3.2-flash:free fallback
    openrouter_key = settings.OPENROUTER_API_KEY or os.getenv("OPENROUTER_API_KEY")
    if openrouter_key:
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                res = await client.post(
                    OPENROUTER_URL,
                    headers={
                        "Authorization": f"Bearer {openrouter_key}",
                        "HTTP-Referer": "http://localhost:3000",
                        "X-Title": "Signet AI",
                    },
                    json={
                        "model": OPENROUTER_MODEL,
                        "messages": [
                            {
                                "role": "user",
                                "content": (
                                    f"Design an avatar presenter persona based strictly on this user prompt: '{clean_prompt}'. "
                                    "Accurately reflect the requested character (e.g. school boy, robot, doctor, teacher, casual, executive). "
                                    "Do NOT force corporate suits unless requested. "
                                    "Return format: Title: <3-4 word name and character> | Description: <1 sentence detailed visual appearance, age, attire, and features>"
                                ),
                            }
                        ],
                    },
                )
                if res.status_code == 200:
                    text = res.json()["choices"][0]["message"]["content"].strip()
                    name = "AI Host"
                    desc = clean_prompt
                    if "Title:" in text and "Description:" in text:
                        parts = text.split("Description:")
                        name = parts[0].replace("Title:", "").replace("|", "").strip()
                        desc = parts[1].strip()

                    name = name.replace("*", "").replace("#", "").strip()
                    desc = desc.replace("*", "").strip()
                    return {"name": name or "AI Host", "description": desc, "model": OPENROUTER_MODEL}
        except Exception as e:  # noqa: BLE001
            logger.warning("OpenRouter Ling avatar generation failed (%s); using fallback.", e)

    return {
        "name": clean_prompt[:30].title(),
        "description": f"AI avatar presenter generated from: {clean_prompt}",
        "model": "local",
    }


async def generate_avatar_image(prompt: str) -> tuple[bytes | None, str]:
    """Generate a high quality video presenter avatar image using Gemini Image or Pollinations Flux.

    Returns (image_bytes, content_type) or (None, "") if generation fails.
    """
    clean_prompt = (
        f"photorealistic portrait of {prompt}, looking directly into camera, "
        "centered framing, professional lighting, 8k uhd, sharp focus"
    )

    # Generate avatar using Pollinations (free, fast, photorealistic)

    # 2. Try Pollinations with dynamic seed and smart rate-limit retry
    import random
    import re
    seed = random.randint(1000, 999999)
    encoded = urllib.parse.quote(clean_prompt)
    pollinations_url = f"https://image.pollinations.ai/prompt/{encoded}?nologo=true&seed={seed}"

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Referer": "https://pollinations.ai/",
    }

    try:
        async with httpx.AsyncClient(timeout=20.0) as http_client:
            p_res = await http_client.get(pollinations_url, headers=headers)
            if p_res.status_code == 200 and len(p_res.content) > 5000:
                logger.info("Successfully generated avatar with Pollinations (bytes: %d)", len(p_res.content))
                return p_res.content, "image/jpeg"

            # If rate-limited (402), check if cooldown is short and auto-retry
            if p_res.status_code == 402:
                err_text = p_res.text
                match = re.search(r"Retry after (\d+)s", err_text)
                if match:
                    wait_sec = min(int(match.group(1)) + 1, 15)
                    logger.info("Pollinations cooldown active. Waiting %d seconds and retrying...", wait_sec)
                    await asyncio.sleep(wait_sec)
                    p_res2 = await http_client.get(pollinations_url, headers=headers)
                    if p_res2.status_code == 200 and len(p_res2.content) > 5000:
                        logger.info("Successfully generated avatar on retry (bytes: %d)", len(p_res2.content))
                        return p_res2.content, "image/jpeg"
    except Exception as e:
        logger.warning("Pollinations avatar generation error: %s", e)

    # 3. Fallback to AI Horde (Fast, decentralized, no IP rate limits)
    try:
        logger.info("Generating avatar via AI Horde fallback...")
        horde_url = "https://aihorde.net/api/v2/generate/async"
        horde_headers = {"apikey": "0000000000", "Content-Type": "application/json"}
        horde_payload = {
            "prompt": clean_prompt,
            "params": {
                "sampler_name": "k_euler",
                "cfg_scale": 7,
                "steps": 20,
                "width": 512,
                "height": 512,
            },
            "models": ["ICBINP - I Can't Believe It's Not Photography", "stable_diffusion"],
            "nsfw": False,
            "censor_nsfw": True,
        }
        async with httpx.AsyncClient(timeout=30.0) as http_client:
            res = await http_client.post(horde_url, headers=horde_headers, json=horde_payload)
            task_id = res.json().get("id")
            if task_id:
                for _ in range(12):
                    await asyncio.sleep(2)
                    check_url = f"https://aihorde.net/api/v2/generate/check/{task_id}"
                    c = await http_client.get(check_url)
                    if c.status_code == 200 and c.json().get("done"):
                        status_url = f"https://aihorde.net/api/v2/generate/status/{task_id}"
                        s = await http_client.get(status_url)
                        gens = s.json().get("generations", [])
                        if gens and gens[0].get("img"):
                            img_res = await http_client.get(gens[0]["img"])
                            if img_res.status_code == 200 and len(img_res.content) > 5000:
                                mime = "image/webp" if "webp" in gens[0]["img"].lower() else "image/jpeg"
                                logger.info("Successfully generated avatar with AI Horde (bytes: %d)", len(img_res.content))
                                return img_res.content, mime
    except Exception as e:
        logger.warning("AI Horde fallback avatar generation error: %s", e)

    return None, ""


