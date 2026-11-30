import asyncio
import logging
import os
import random
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

logger = logging.getLogger(__name__)


def _render_procedural_background(prompt: str, target_w: int, target_h: int) -> Image.Image:
    """Procedurally create a cinematic, high-fidelity studio background tailored to the user's prompt."""
    p_lower = prompt.lower()

    # 1. Base palette selection based on prompt
    if any(k in p_lower for k in ["tech", "cyber", "podcast", "neon", "lab", "digital", "studio"]):
        base_top = np.array([10, 16, 28], dtype=np.float32)
        base_bot = np.array([14, 22, 38], dtype=np.float32)
        bokeh_palette = [
            (56, 189, 248),   # cyan
            (99, 102, 241),   # indigo
            (168, 85, 247),   # purple
            (14, 165, 233),   # sky blue
        ]
        has_slats = True
        has_desk = False
    elif any(k in p_lower for k in ["skyline", "city", "sunset", "view", "window", "highrise"]):
        base_top = np.array([18, 22, 42], dtype=np.float32)
        base_bot = np.array([36, 24, 38], dtype=np.float32)
        bokeh_palette = [
            (251, 146, 60),   # sunset orange
            (244, 114, 182),  # pink glow
            (254, 215, 170),  # warm yellow
            (129, 140, 248),  # twilight blue
        ]
        has_slats = False
        has_desk = True
    elif any(k in p_lower for k in ["minimalist", "clean", "white", "simple", "neutral", "zen"]):
        base_top = np.array([28, 32, 40], dtype=np.float32)
        base_bot = np.array([20, 24, 30], dtype=np.float32)
        bokeh_palette = [
            (226, 232, 240),  # soft white
            (203, 213, 225),  # light slate
            (148, 163, 184),  # subtle blue gray
        ]
        has_slats = False
        has_desk = False
    else:
        # Default: Executive Modern Boardroom / Office
        base_top = np.array([16, 22, 34], dtype=np.float32)
        base_bot = np.array([22, 28, 44], dtype=np.float32)
        bokeh_palette = [
            (253, 224, 71),   # warm chandelier gold
            (251, 191, 36),   # amber
            (224, 231, 255),  # window daylight
            (186, 230, 253),  # glass reflection
        ]
        has_slats = False
        has_desk = True

    # 2. Instant NumPy Vectorized Gradient
    alphas = np.linspace(0, 1, target_h, dtype=np.float32)[:, None]
    grad_1d = (1 - alphas) * base_top + alphas * base_bot
    grad_2d = np.tile(grad_1d[:, None, :], (1, target_w, 1)).astype(np.uint8)
    img = Image.fromarray(grad_2d, "RGB")

    # 3. Add Background Architectural Elements (e.g. Slats or Windows)
    draw = ImageDraw.Draw(img)
    if has_slats:
        for x in range(int(target_w * 0.65), target_w, 32):
            draw.line([(x, 0), (x, target_h)], fill=(int(base_top[0]) + 12, int(base_top[1]) + 16, int(base_top[2]) + 25), width=8)
    else:
        div_x = int(target_w * 0.72)
        draw.line([(div_x, 0), (div_x, target_h)], fill=(int(base_top[0]) + 15, int(base_top[1]) + 18, int(base_top[2]) + 28), width=6)

    # 4. Composite Bokeh Light Spheres
    bokeh_layer = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
    b_draw = ImageDraw.Draw(bokeh_layer)

    random.seed(abs(hash(prompt)) % 10000)
    for _ in range(8):
        bx = random.randint(int(target_w * 0.1), int(target_w * 0.95))
        by = random.randint(int(target_h * 0.15), int(target_h * 0.60))
        br = random.randint(35, 90)
        col = random.choice(bokeh_palette)
        b_draw.ellipse([bx - br, by - br, bx + br, by + br], fill=(*col, 120))

    bokeh_blurred = bokeh_layer.filter(ImageFilter.GaussianBlur(8))
    img = Image.alpha_composite(img.convert("RGBA"), bokeh_blurred).convert("RGB")

    # 5. Foreground Executive Desk / Surface if applicable
    if has_desk:
        desk_draw = ImageDraw.Draw(img)
        desk_y = int(target_h * 0.72)
        desk_draw.polygon(
            [(0, desk_y + 12), (target_w, desk_y - 8), (target_w, target_h), (0, target_h)],
            fill=(32, 26, 22),
        )

    return img.filter(ImageFilter.GaussianBlur(3))


def generate_scene_background(
    prompt: str,
    target_w: int,
    target_h: int,
    output_path: str,
) -> str:
    """Generate or retrieve a scenic background image for video compositing."""
    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    if not prompt or not prompt.strip():
        prompt = "Modern executive glass boardroom with city skyline, cinematic lighting"

    # Fast, high-fidelity procedural scene rendering matching prompt styling
    bg_img = _render_procedural_background(prompt, target_w, target_h)
    bg_img.save(output_path, "JPEG", quality=95)
    logger.info("Procedural scene background created: %s (%dx%d)", output_path, target_w, target_h)
    return output_path
