import asyncio
import json
import logging
import math
import os
import re
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Any, Literal

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from google import genai
from google.genai import types

logger = logging.getLogger(__name__)

GEMINI_API_KEY_2 = (
    os.getenv("GEMINI_API_KEY_2")
    or os.getenv("GEMINI_API_KEY")
    or ""
)


async def detect_facial_landmarks(avatar_path: str) -> dict[str, list[int]]:
    """Use Gemini AI (GEMINI_API_KEY_2) to detect face, mouth, and eyes normalized coordinates."""
    fallback_landmarks = {
        "face": [220, 250, 780, 750],
        "mouth": [580, 420, 660, 580],
        "eyes": [380, 340, 450, 660],
    }

    if not os.path.exists(avatar_path):
        return fallback_landmarks

    try:
        with open(avatar_path, "rb") as f:
            img_bytes = f.read()

        client = genai.Client(api_key=GEMINI_API_KEY_2)
        prompt = (
            "Detect the precise normalized coordinates (0 to 1000) for this presenter portrait photo:\n"
            "1. 'face': [ymin, xmin, ymax, xmax]\n"
            "2. 'mouth': [ymin, xmin, ymax, xmax]\n"
            "3. 'eyes': [ymin, xmin, ymax, xmax]\n"
            "Respond ONLY with a JSON object:\n"
            '{"face": [ymin, xmin, ymax, xmax], "mouth": [ymin, xmin, ymax, xmax], "eyes": [ymin, xmin, ymax, xmax]}'
        )

        for model_name in ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash"]:
            try:
                resp = await asyncio.wait_for(
                    asyncio.to_thread(
                        client.models.generate_content,
                        model=model_name,
                        contents=[
                            types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg"),
                            prompt,
                        ],
                    ),
                    timeout=5.0,
                )
                text = (resp.text or "").strip()
                match = re.search(r"\{.*\}", text, re.DOTALL)
                if match:
                    data = json.loads(match.group(0))
                    if "mouth" in data and len(data["mouth"]) == 4:
                        logger.info("Gemini facial landmark detection succeeded (%s): %s", model_name, data)
                        return data
            except Exception as model_err:
                logger.warning("Gemini model %s landmark check skipped: %s", model_name, model_err)

    except Exception as err:
        logger.warning("Facial landmark detection fallback used: %s", err)

    return fallback_landmarks


def _render_lipsync_frames(
    avatar_path: str,
    audio_path: str,
    output_mp4: str,
    landmarks: dict[str, list[int]],
    format_type: Literal["landscape", "portrait", "square"] = "landscape",
    resolution: Literal["1080p", "720p"] = "720p",
    background_path: str | None = None,
) -> tuple[float, int]:
    """Render lip-synced video by animating mouth in sync with audio dynamics."""
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()

    # Determine resolution
    if format_type == "portrait":
        target_w, target_h = (1080, 1920) if resolution == "1080p" else (720, 1280)
    elif format_type == "square":
        target_w, target_h = (1080, 1080) if resolution == "1080p" else (720, 720)
    else:  # landscape
        target_w, target_h = (1920, 1080) if resolution == "1080p" else (1280, 720)

    with tempfile.TemporaryDirectory() as tmp_dir:
        wav_path = os.path.join(tmp_dir, "speech.wav")

        # 1. Convert audio to 16kHz mono WAV for dynamic analysis
        subprocess.run(
            [ffmpeg_exe, "-y", "-i", audio_path, "-ac", "1", "-ar", "16000", wav_path],
            check=True,
            capture_output=True,
        )

        with wave.open(wav_path, "rb") as wf:
            n_frames = wf.getnframes()
            rate = wf.getframerate()
            raw_data = wf.readframes(n_frames)
            audio_samples = np.frombuffer(raw_data, dtype=np.int16).astype(np.float32)

        duration = len(audio_samples) / rate
        fps = 25
        total_video_frames = max(25, int(duration * fps))
        hop_length = int(rate / fps)

        # 2. Compute RMS Energy per frame
        max_abs = np.max(np.abs(audio_samples))
        audio_norm = audio_samples / max_abs if max_abs > 0 else audio_samples

        energies = []
        for i in range(total_video_frames):
            start = i * hop_length
            end = min(start + hop_length, len(audio_norm))
            if end > start:
                chunk = audio_norm[start:end]
                rms = float(np.sqrt(np.mean(chunk**2)))
            else:
                rms = 0.0
            energies.append(rms)

        energies_arr = np.array(energies)
        max_e = np.max(energies_arr) if len(energies_arr) > 0 and np.max(energies_arr) > 0 else 1.0
        energies_arr = np.clip(energies_arr / (max_e * 0.65), 0.0, 1.0)
        # Smoothing kernel for natural speech articulation
        kernel = np.array([0.15, 0.70, 0.15])
        energies_arr = np.convolve(energies_arr, kernel, mode="same")

        # 3. Prepare Base Avatar Image & Composition
        orig_img = Image.open(avatar_path).convert("RGB")
        ow, oh = orig_img.size

        # Create target canvas: either custom background scene or dark studio gradient
        if background_path and os.path.exists(background_path):
            try:
                bg_img = Image.open(background_path).convert("RGB")
                bw, bh = bg_img.size
                scale_bg = max(target_w / bw, target_h / bh)
                scaled_bw = int(bw * scale_bg)
                scaled_bh = int(bh * scale_bg)
                bg_resized = bg_img.resize((scaled_bw, scaled_bh), Image.Resampling.LANCZOS)
                cx = (scaled_bw - target_w) // 2
                cy = (scaled_bh - target_h) // 2
                canvas = bg_resized.crop((cx, cy, cx + target_w, cy + target_h))
                # Subtle camera bokeh blur
                canvas = canvas.filter(ImageFilter.GaussianBlur(2.0))
            except Exception as e:
                logger.warning("Failed to composite background (%s): %s", background_path, e)
                canvas = Image.new("RGB", (target_w, target_h), (12, 17, 28))
        else:
            canvas = Image.new("RGB", (target_w, target_h), (12, 17, 28))

        # Scale avatar to fit canvas while preserving aspect ratio
        scale = min(target_w / ow, target_h / oh)
        scaled_w = int(ow * scale)
        scaled_h = int(oh * scale)
        scaled_avatar = orig_img.resize((scaled_w, scaled_h), Image.Resampling.LANCZOS)

        pos_x = (target_w - scaled_w) // 2
        pos_y = max(0, target_h - scaled_h)

        if background_path and os.path.exists(background_path) and (scaled_w < target_w or scaled_h < target_h):
            # Soft feathered edge mask for presenter blending
            blend_mask = Image.new("L", (scaled_w, scaled_h), 255)
            mask_draw = ImageDraw.Draw(blend_mask)
            edge_pad = max(8, int(min(scaled_w, scaled_h) * 0.05))
            # Darken border edges
            mask_draw.rectangle([0, 0, edge_pad, scaled_h], fill=0)
            mask_draw.rectangle([scaled_w - edge_pad, 0, scaled_w, scaled_h], fill=0)
            blend_mask = blend_mask.filter(ImageFilter.GaussianBlur(edge_pad))
            canvas.paste(scaled_avatar, (pos_x, pos_y), blend_mask)
        else:
            canvas.paste(scaled_avatar, (pos_x, pos_y))

        # Map mouth coordinates to target canvas
        mouth_norm = landmarks.get("mouth", [580, 420, 660, 580])
        mx0_orig = int(mouth_norm[1] / 1000.0 * ow)
        my0_orig = int(mouth_norm[0] / 1000.0 * oh)
        mx1_orig = int(mouth_norm[3] / 1000.0 * ow)
        my1_orig = int(mouth_norm[2] / 1000.0 * oh)

        mx0 = pos_x + int(mx0_orig * scale)
        my0 = pos_y + int(my0_orig * scale)
        mx1 = pos_x + int(mx1_orig * scale)
        my1 = pos_y + int(my1_orig * scale)

        pad_x = max(10, int((mx1 - mx0) * 0.25))
        pad_y = max(10, int((my1 - my0) * 0.35))
        crop_box = (
            max(0, mx0 - pad_x),
            max(0, my0 - pad_y),
            min(target_w, mx1 + pad_x),
            min(target_h, my1 + pad_y + 10),
        )

        mouth_crop = canvas.crop(crop_box)
        mc_w, mc_h = mouth_crop.size

        # 4. Spawn FFmpeg Process writing via pipe
        cmd = [
            ffmpeg_exe,
            "-y",
            "-f", "rawvideo",
            "-vcodec", "rawvideo",
            "-s", f"{target_w}x{target_h}",
            "-pix_fmt", "rgb24",
            "-r", str(fps),
            "-i", "-",
            "-i", audio_path,
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-b:a", "192k",
            "-shortest",
            output_mp4,
        ]

        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        # 5. Render frames with synchronized lip movement & natural head breathing
        for f_idx in range(total_video_frames):
            energy = float(energies_arr[f_idx]) if f_idx < len(energies_arr) else 0.0

            # Subtle breathing head oscillation
            head_dy = int(math.sin(f_idx * 0.08) * 1.5)

            frame = canvas.copy()

            if energy > 0.08 and mc_w > 10 and mc_h > 10:
                # Mouth opening proportional to audio energy
                open_factor = 1.0 + (energy * 0.40)
                new_h = int(mc_h * open_factor)

                m_stretched = mouth_crop.resize((mc_w, new_h), Image.Resampling.BILINEAR)

                # Soft feathered mask for seamless face blending
                mask = Image.new("L", (mc_w, new_h), 0)
                mask_draw = ImageDraw.Draw(mask)
                mask_draw.ellipse(
                    [4, 4, mc_w - 4, new_h - 4],
                    fill=int(220 * min(1.0, energy * 1.5)),
                )
                mask = mask.filter(ImageFilter.GaussianBlur(3))

                dest_y = crop_box[1] + head_dy - int((new_h - mc_h) * 0.4)
                frame.paste(m_stretched, (crop_box[0], dest_y), mask)

            if proc.stdin:
                proc.stdin.write(frame.tobytes())

        if proc.stdin:
            proc.stdin.close()
        proc.wait()

        out_size = os.path.getsize(output_mp4) if os.path.exists(output_mp4) else 0
        logger.info("Lip-synced video generated successfully: %s (%d bytes, %.1fs)", output_mp4, out_size, duration)
        return duration, out_size


async def generate_lipsync_video(
    avatar_path: str,
    audio_path: str,
    output_path: str,
    format_type: Literal["landscape", "portrait", "square"] = "landscape",
    resolution: Literal["1080p", "720p"] = "720p",
    background_path: str | None = None,
) -> tuple[float, int]:
    """High-level async interface to generate an AI lip-synced video combining avatar, background, and cloned voice audio."""
    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    # 1. Detect facial landmarks with Gemini AI
    landmarks = await detect_facial_landmarks(avatar_path)

    # 2. Render frames & encode video via FFmpeg
    return await asyncio.to_thread(
        _render_lipsync_frames,
        avatar_path=avatar_path,
        audio_path=audio_path,
        output_mp4=output_path,
        landmarks=landmarks,
        format_type=format_type,
        resolution=resolution,
        background_path=background_path,
    )
