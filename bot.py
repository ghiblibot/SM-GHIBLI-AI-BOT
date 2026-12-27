import asyncio
import base64
import io
import logging
import hashlib
import hmac
import os
import time
from typing import Any
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
import uvicorn

from dotenv import load_dotenv
from PIL import Image, ImageOps, ImageStat
import httpx
from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    Update,
)
from telegram.error import TelegramError
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

load_dotenv()
logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=logging.INFO,
)
log = logging.getLogger("sm-ghibli-ai-bot")
logging.getLogger("httpx").setLevel(logging.WARNING)

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
HORDE_API_KEY = os.getenv("HORDE_API_KEY", "0000000000").strip() or "0000000000"
HORDE_API_BASE = "https://aihorde.net/api/v2"
CLOUDFLARE_IMAGE_WORKER_URL = os.getenv("CLOUDFLARE_IMAGE_WORKER_URL", "").strip().rstrip("/")
CLOUDFLARE_IMAGE_WORKER_SECRET = os.getenv("CLOUDFLARE_IMAGE_WORKER_SECRET", "").strip()
HORDE_CLIENT_AGENT = "SM-GHIBLI-AI-BOT:1.0:github.com/ghiblibot/SM-GHIBLI-AI-BOT"
SUPPORT_USERNAME = os.getenv("SUPPORT_USERNAME", "akifahmmed12_2_0").strip().lstrip("@")
HORDE_MAX_WAIT_SECONDS = int(os.getenv("HORDE_MAX_WAIT_SECONDS", "900"))
MAX_IMAGE_BYTES = 20 * 1024 * 1024
PENDING_TTL_SECONDS = 20 * 60

CHANNELS = [
    ("GEN_Z_TEAM_BD", "@GEN_Z_TEAM_BD", "https://t.me/GEN_Z_TEAM_BD"),
    ("viral_tranding_video", "@viral_tranding_video", "https://t.me/viral_tranding_video"),
    ("SM_TEAM_BD", "@SM_TEAM_BD", "https://t.me/SM_TEAM_BD"),
]

STYLE_BUTTONS = {
    "🚀 AUTO PROFESSIONAL EDIT": "Auto Professional",
    "🎨 CREATE GHIBLI PHOTO": "Ghibli-inspired",
    "✨ CREATE 3D ANIME PHOTO": "3D Anime",
    "🖌️ CREATE WATERCOLOR PHOTO": "Watercolor",
    "🌟 CREATE FANTASY PHOTO": "Fantasy",
    "🥰 CREATE CHIBI PHOTO": "Chibi",
}
BUTTON_ROWS = [
    ["🚀 AUTO PROFESSIONAL EDIT", "🎨 CREATE GHIBLI PHOTO"],
    ["✨ CREATE 3D ANIME PHOTO", "🖌️ CREATE WATERCOLOR PHOTO"],
    ["🌟 CREATE FANTASY PHOTO", "🥰 CREATE CHIBI PHOTO"],
    ["🆘 SUPPORT"],
]

CARTOON_OUTPUT_RULES = (
    "MANDATORY GLOBAL OUTPUT RULE: The final result MUST be a fully illustrated CARTOON / ANIMATED ART image, "
    "never ordinary photo retouching and never photorealism. Cartoonize every visible part of the image, including "
    "all people, faces, hair, clothes, objects and the entire background, in ONE consistent chosen illustration style. "
    "Faces must be illustrated too; absolutely no realistic photographic face or skin texture pasted onto cartoon bodies. "
    "Aim for polished professional animated-film artwork with attractive expressive faces, clean eyes, correct anatomy, "
    "crisp details, beautiful harmonious colors, soft cinematic lighting and a carefully finished background. "
    "Preserve the source people and composition as closely as the model allows. The selected style determines the exact "
    "cartoon technique; do not drift into another style. The first Ghibli Art X Bot reference is the quality target: "
    "clean, charming, refined, coherent and beautiful, not distorted, blurry, inconsistent or crude. "
)

IDENTITY_RULES = (
    "STRICT SOURCE-IMAGE PRESERVATION: create a faithful cartoon restyling of the exact uploaded scene, "
    "not a reinterpretation and not a newly invented cast. Preserve EVERY original person individually. "
    "Keep the exact number of people and their left-to-right order, relative positions, distance, pose, "
    "body proportions, age group, perceived gender presentation, hairstyle, clothing colors and distinctive "
    "facial features. A child must remain the same child; an adult must remain the same adult. Never turn "
    "boys into girls or girls into boys, never merge people, duplicate people, remove anyone, or add anyone. "
    "Keep the original camera angle, crop, perspective, foreground/background arrangement and important "
    "objects. Convert the WHOLE scene consistently into a polished, professional animated-film frame: "
    "coherent character design, clean expressive linework, carefully painted backgrounds, appealing color "
    "grading, dimensional soft lighting, natural shadows, detailed fabrics and hair, clean anatomy, "
    "cinematic composition. This is a style transformation of the source photo, not face replacement. "
    "Identity, subject count and scene layout take priority over decorative creativity."
)
NEGATIVE_RULES = (
    "### extra people, fewer people, duplicate person, cloned face, merged people, gender swap, "
    "boy changed into girl, girl changed into boy, child changed into adult, adult changed into child, "
    "different identity, face swap, unrelated characters, random characters, changed clothes, "
    "changed pose, rearranged group, missing person, extra head, extra face, extra arms, extra fingers, "
    "deformed hands, distorted face, asymmetrical eyes, blurry face, photorealistic face on cartoon body, "
    "inconsistent art style, messy composition, text, watermark, logo, low quality, jpeg artifacts"
)
STYLE_PROMPTS = {
    "Auto Professional": (
        "STYLE BRIEF — AUTO PROFESSIONAL CARTOON ART. Create a premium, polished 2D anime-cartoon illustration "
        "of the exact uploaded photograph, like a beautifully finished animated-film frame. Use refined clean outlines, "
        "expressive but recognizable illustrated faces, elegant simplified shapes, soft painterly shading, detailed hair "
        "and clothing, harmonious rich colors, gentle cinematic lighting and a fully illustrated background. "
        "This is NOT photo retouching: do not preserve photographic skin texture and do not leave any part photorealistic. "
        "Every person, face, object and background element must become part of the same coherent professional cartoon artwork. "
        "Do not turn the result into Ghibli-specific watercolor unless Ghibli style is selected; Auto Professional has its own "
        "premium anime-cartoon finish. " + IDENTITY_RULES + NEGATIVE_RULES
    ),
    "Ghibli-inspired": (
        "STYLE BRIEF — HAND-PAINTED GHIBLI-INSPIRED ANIMATED FILM ART. Transform the complete source photograph into a coherent, beautiful 2D hand-drawn animated-film frame. "
        "Use expressive but recognizable illustrated characters, carefully controlled clean pencil-like outlines, softly simplified facial features, natural expressive eyes, and gently painted shading. "
        "Paint the environment with rich storybook backgrounds, layered foliage, detailed skies, charming architecture and carefully observed everyday objects. "
        "Use warm natural sunlight, soft bounced light, delicate atmospheric perspective, nuanced greens and blues, warm earth tones and harmonious color design. "
        "Textures should feel hand-painted with subtle watercolor/gouache character, not a cheap filter, flat vector art or generic anime screenshot. "
        "Keep the same people, their recognizable facial identity cues, hairstyle, clothing, pose and positions; translate them into the same illustrated world as the background. "
        "The whole image must share one consistent hand-painted 2D art direction. No 3D rendering, no photorealistic face pasted onto a cartoon body, no random fantasy props. "
        "Create an original Ghibli-inspired mood and craft; do not reproduce a specific copyrighted character, film frame or logo. "
        + IDENTITY_RULES + NEGATIVE_RULES
    ),
    "3D Anime": (
        "STYLE BRIEF — PREMIUM 3D ANIMATED ANIME FILM. Rebuild the entire source scene as a polished three-dimensional animated feature-film still. "
        "Characters must have consistent sculpted 3D forms, softly stylized but recognizable faces, carefully modeled hair strands, believable hands, clean eyes and detailed clothing folds. "
        "Use physically coherent materials, soft global illumination, ambient occlusion, gentle subsurface skin shading, realistic contact shadows and cinematic depth of field. "
        "The environment must also be fully 3D and match the characters in rendering quality, scale, perspective and lighting. "
        "Use refined color grading, appealing key and fill light, subtle rim light where appropriate, and a premium animation-studio finish. "
        "Do not make it look like a flat 2D drawing, watercolor painting, plastic toy, low-poly game asset or generic emoji. "
        "Preserve the original scene layout and recognizable identity cues of every person. "
        + IDENTITY_RULES + NEGATIVE_RULES
    ),
    "Watercolor": (
        "STYLE BRIEF — FINE ART WATERCOLOR ILLUSTRATION. Transform the complete source scene into a refined watercolor painting while retaining its recognizable content and composition. "
        "Use transparent layered pigment washes, luminous paper whites, soft wet-on-wet transitions, controlled wet-on-dry edges, delicate brush marks and subtle cold-pressed paper grain. "
        "Build form through elegant color washes rather than thick digital outlines. Keep faces, hands, clothing and important objects legible with carefully placed detail; avoid muddy color mixing. "
        "Backgrounds should have atmospheric washes and graceful transitions, while important foreground subjects receive more controlled edges and detail. "
        "Use a harmonious limited palette, natural light, gentle value structure and sophisticated fine-art finish. "
        "Do not turn the result into oil paint, acrylic, flat vector art, 3D render or a blurry color smear. "
        + IDENTITY_RULES + NEGATIVE_RULES
    ),
    "Fantasy": (
        "STYLE BRIEF — CINEMATIC FANTASY ANIMATION ART. Transform the source photograph into a premium fantasy-film illustration while keeping the original subjects and scene recognizable. "
        "Use an imaginative yet coherent atmosphere: beautiful luminous skies, subtle magical glow, atmospheric mist, enchanted natural details or elegant environmental accents only where they suit the original scene. "
        "Characters remain the same people, with the same clothing, hairstyle, pose and positions; do not replace them with fantasy heroes, change their age or invent extra characters. "
        "Use cinematic composition, carefully controlled light rays, rich but balanced colors, detailed painterly environments, believable perspective and refined material rendering. "
        "Magic must support the original photograph rather than overwhelm it. Keep the result visually polished, emotionally engaging and internally consistent. "
        "Do not add random wings, weapons, crowns, creatures, symbols or text unless explicitly present in the source. "
        + IDENTITY_RULES + NEGATIVE_RULES
    ),
    "Chibi": (
        "STYLE BRIEF — HIGH-QUALITY CHIBI CHARACTER ILLUSTRATION. Convert every original person in the photograph into a consistent, charming chibi character while preserving who each person represents. "
        "Use intentionally cute super-deformed proportions: larger rounded heads, compact bodies, small simplified limbs and expressive but balanced eyes. "
        "Keep each person's recognizable hairstyle, hair color, clothing design and colors, accessories, expression cues, pose and relative position. "
        "For group photos, create exactly one chibi version for each original person, in the same left-to-right order; never merge, duplicate, omit or invent people. "
        "Use clean confident linework, smooth cel shading, subtle highlights, polished color design and a coherent illustrated background based on the original setting. "
        "Keep hands and fingers simple but anatomically readable. The result should look like professionally designed character art, not a rough doodle, sticker pack or 3D toy. "
        "Do not apply chibi proportions to pets, products or landscapes; for non-human/non-person subjects, preserve the subject and use a cute chibi-inspired illustration treatment only when visually appropriate. "
        + IDENTITY_RULES + NEGATIVE_RULES
    ),
}

HORDE_HEADERS = {"apikey": HORDE_API_KEY, "Client-Agent": HORDE_CLIENT_AGENT}

def analyze_photo_sensor(image_data: bytes) -> str:
    """Lightweight local photo preflight; does not call an external vision API."""
    try:
        with Image.open(io.BytesIO(image_data)) as opened:
            image = ImageOps.exif_transpose(opened).convert("RGB")
            width, height = image.size
            sample = image.copy()
            sample.thumbnail((256, 256), Image.Resampling.LANCZOS)
            stats = ImageStat.Stat(sample)
            brightness = sum(stats.mean) / 3
            contrast = sum(stats.stddev) / 3
            ratio = width / max(height, 1)
            notes = [f"Source dimensions: {width}x{height}.", f"Aspect ratio: {ratio:.2f}."]
            if brightness < 65:
                notes.append("Source is dark; gently lift shadows and preserve highlights.")
            elif brightness > 205:
                notes.append("Source is bright; protect highlight detail and avoid washed-out colors.")
            else:
                notes.append("Preserve the source's natural light direction and exposure.")
            if contrast < 28:
                notes.append("Add gentle tonal separation without harsh clipping.")
            elif contrast > 78:
                notes.append("Retain shadow and highlight detail in this high-contrast source.")
            if ratio > 1.35:
                notes.append("Landscape framing: preserve the full horizontal scene and edge subjects.")
            elif ratio < 0.75:
                notes.append("Portrait framing: preserve vertical framing and headroom.")
            else:
                notes.append("Preserve the original balanced framing.")
            if min(width, height) < 512:
                notes.append("Source resolution is limited; avoid inventing fine details.")
            return "LOCAL PHOTO SENSOR NOTES (technical analysis only; identify the actual subject from the image): " + " ".join(notes)
    except Exception as exc:
        log.warning("Local photo sensor could not analyze source: %s", exc)
        return "Inspect the uploaded image directly and preserve its real subjects and composition."


def validate_generated_image(image_data: bytes) -> bytes:
    """Reject corrupt or unsupported image outputs before delivery."""
    try:
        with Image.open(io.BytesIO(image_data)) as image:
            image.verify()
        with Image.open(io.BytesIO(image_data)) as image:
            if image.width < 256 or image.height < 256:
                raise ValueError("Generated image is too small.")
            if image.format not in {"PNG", "JPEG", "WEBP"}:
                raise ValueError("Unsupported generated image format.")
        return image_data
    except Exception as exc:
        raise RuntimeError("The image model returned an invalid or damaged image. Please try again.") from exc


def prepare_horde_source(image_data: bytes) -> tuple[str, int, int]:
    """Normalize orientation and encode a correctly sized WEBP source for AI Horde."""
    try:
        with Image.open(io.BytesIO(image_data)) as opened:
            source = ImageOps.exif_transpose(opened).convert("RGB")
            source.thumbnail((512, 512), Image.Resampling.LANCZOS)
            width = max(64, int(round(source.width / 64)) * 64)
            height = max(64, int(round(source.height / 64)) * 64)
            if (width, height) != source.size:
                source = source.resize((width, height), Image.Resampling.LANCZOS)
            buffer = io.BytesIO()
            source.save(buffer, format="WEBP", quality=92, method=5)
            encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
            return encoded, width, height
    except Exception as exc:
        raise ValueError("The uploaded image could not be prepared. Please try another image.") from exc


def prepare_cloudflare_source(image_data: bytes) -> tuple[bytes, int, int]:
    """Prepare a correctly oriented reference image under the model's 512px input limit."""
    try:
        with Image.open(io.BytesIO(image_data)) as opened:
            source = ImageOps.exif_transpose(opened).convert("RGB")
            source.thumbnail((511, 511), Image.Resampling.LANCZOS)
            input_width, input_height = source.size
            scale = 768 / max(input_width, input_height)
            width = max(256, int(round((input_width * scale) / 64)) * 64)
            height = max(256, int(round((input_height * scale) / 64)) * 64)
            buffer = io.BytesIO()
            source.save(buffer, format="PNG", optimize=True)
            return buffer.getvalue(), width, height
    except Exception as exc:
        raise ValueError("The uploaded image could not be prepared. Please try another image.") from exc


async def generate_cloudflare_image(image_data: bytes, style: str) -> bytes:
    """Generate a fast reference-image edit through the secured Cloudflare Workers AI proxy."""
    if not CLOUDFLARE_IMAGE_WORKER_URL or not CLOUDFLARE_IMAGE_WORKER_SECRET:
        raise RuntimeError("Cloudflare image worker is not configured.")
    source, width, height = prepare_cloudflare_source(image_data)
    timeout = httpx.Timeout(150.0, connect=20.0)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as session:
        response = await session.post(
            CLOUDFLARE_IMAGE_WORKER_URL,
            headers={"Authorization": f"Bearer {CLOUDFLARE_IMAGE_WORKER_SECRET}"},
            data={"prompt": CARTOON_OUTPUT_RULES + "\n\n" + STYLE_PROMPTS[style] + "\n\n" + analyze_photo_sensor(image_data), "width": str(width), "height": str(height)},
            files={"image": ("source.png", source, "image/png")},
        )
        if response.status_code != 200:
            raise RuntimeError(
                f"Cloudflare image worker failed ({response.status_code}): {response.text[:300]}"
            )
        if not response.headers.get("content-type", "").startswith("image/") or not response.content:
            raise RuntimeError("Cloudflare image worker returned an invalid image response.")
        return validate_generated_image(response.content)


async def generate_image(image_data: bytes, style: str) -> bytes:
    """Prefer fast Cloudflare image editing; fall back to AI Horde if unavailable."""
    if CLOUDFLARE_IMAGE_WORKER_URL and CLOUDFLARE_IMAGE_WORKER_SECRET:
        try:
            started = time.monotonic()
            generated = await generate_cloudflare_image(image_data, style)
            log.info("Cloudflare image generation completed in %.1fs", time.monotonic() - started)
            return validate_generated_image(generated)
        except Exception:
            log.exception("Cloudflare image generation failed; falling back to AI Horde")
    else:
        log.info("Cloudflare image worker is not configured; using AI Horde fallback")
    started = time.monotonic()
    generated = await generate_horde_image(image_data, style)
    log.info("AI Horde image generation completed in %.1fs", time.monotonic() - started)
    return validate_generated_image(generated)


async def generate_horde_image(image_data: bytes, style: str) -> bytes:
    """Submit an aspect-ratio-aware img2img job to AI Horde and retrieve its result."""
    source_image, width, height = prepare_horde_source(image_data)
    payload = {
        "prompt": CARTOON_OUTPUT_RULES + "\n\n" + STYLE_PROMPTS[style] + "\n\n" + analyze_photo_sensor(image_data),
        "source_image": source_image,
        "source_processing": "img2img",
        "params": {
            "width": width,
            "height": height,
            "steps": 16,
            "cfg_scale": 7,
            "denoising_strength": 0.42,
            "sampler_name": "k_euler",
            "n": 1,
        },
        "nsfw": False, "censor_nsfw": True, "r2": True, "replacement_filter": True, "dry_run": False,
    }
    timeout = httpx.Timeout(60.0, connect=20.0)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as session:
        submit = await session.post(f"{HORDE_API_BASE}/generate/async", headers=HORDE_HEADERS, json=payload)
        if submit.status_code not in (200, 202):
            raise RuntimeError(f"AI Horde rejected request ({submit.status_code}): {submit.text[:500]}")
        request_id = submit.json().get("id")
        if not request_id:
            raise RuntimeError("AI Horde returned no request ID.")
        deadline = time.monotonic() + HORDE_MAX_WAIT_SECONDS
        while time.monotonic() < deadline:
            await asyncio.sleep(3)
            check = await session.get(f"{HORDE_API_BASE}/generate/check/{request_id}", headers=HORDE_HEADERS)
            if check.status_code != 200:
                raise RuntimeError(f"AI Horde status check failed ({check.status_code}): {check.text[:300]}")
            state = check.json()
            if state.get("faulted"): raise RuntimeError(f"AI Horde job faulted: {state}")
            if state.get("done"): break
        else:
            raise TimeoutError("AI Horde queue timed out; please try again later.")
        response = await session.get(f"{HORDE_API_BASE}/generate/status/{request_id}", headers=HORDE_HEADERS)
        response.raise_for_status()
        result = response.json()
        if result.get("faulted"): raise RuntimeError(f"AI Horde generation faulted: {result}")
        generations = result.get("generations") or []
        if not generations or not generations[0].get("img"): raise RuntimeError("AI Horde returned no image.")
        image_value = generations[0]["img"]
        if image_value.startswith("data:image/"): image_value = image_value.split(",", 1)[1]
        if image_value.startswith(("http://", "https://")):
            download = await session.get(image_value)
            download.raise_for_status()
            generated = download.content
        else:
            generated = base64.b64decode(image_value, validate=True)
        if not generated: raise RuntimeError("AI Horde returned an empty image.")
        return generated


def main_keyboard() -> ReplyKeyboardMarkup:
    # Telegram ReplyKeyboard buttons do not reliably support per-button colors.
    return ReplyKeyboardMarkup(
        [[KeyboardButton(label) for label in row] for row in BUTTON_ROWS],
        resize_keyboard=True,
        is_persistent=True,
        input_field_placeholder="Choose a photo style or support",
    )


def prompt_message(style: str) -> str:
    if style == "Auto Professional":
        return (
            "🚀 AUTO PROFESSIONAL CARTOON\n\n"
            "Send your photo and I'll transform the complete image into polished professional anime-cartoon art. "
            "Faces, people and background will all become one consistent cartoon illustration. ✨\n\n"
            "Upload your photo to begin:"
        )
    if style == "Ghibli-inspired":
        return (
            "🎨 Ghibli Art Creation\n\n"
            "Send me a photo, and I'll transform it into a Ghibli-style masterpiece for you. ✨\n\n"
            "Upload your photo below to start the transformation:"
        )
    titles = {
        "3D Anime": "3D Anime Art Creation",
        "Watercolor": "Watercolor Art Creation",
        "Fantasy": "Fantasy Art Creation",
        "Chibi": "Chibi Art Creation",
    }
    return (
        f"🎨 {titles[style]}\n\n"
        f"Send me a photo, and I'll transform it into a beautiful {style} artwork for you. ✨\n\n"
        "Upload your photo below to start the transformation:"
    )


async def missing_channels(bot: Any, user_id: int) -> list[tuple[str, str, str]]:
    missing = []
    for channel in CHANNELS:
        _, chat_id, _ = channel
        try:
            member = await bot.get_chat_member(chat_id=chat_id, user_id=user_id)
            if member.status in ("left", "kicked"):
                missing.append(channel)
            elif member.status == "restricted" and not getattr(member, "is_member", False):
                missing.append(channel)
        except TelegramError:
            log.exception("Membership check failed for %s", chat_id)
            # Fail closed: never bypass the membership gate when Telegram rejects a check.
            missing.append(channel)
    return missing


def join_markup(missing: list[tuple[str, str, str]]) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(f"📢 JOIN {channel[0]}", url=channel[2])]
        for channel in missing
    ]
    rows.append([InlineKeyboardButton("✅ VERIFY JOIN", callback_data="verify_join")])
    return InlineKeyboardMarkup(rows)


def get_user_locks(context: ContextTypes.DEFAULT_TYPE) -> dict[int, asyncio.Lock]:
    return context.application.bot_data.setdefault("user_locks", {})


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    for key in ("selected_style", "prompt_style", "style_prompt_message_id"):
        context.user_data.pop(key, None)
    await update.effective_message.reply_text(
        "👋 Welcome to SM Ghibli AI Bot!\n\n"
        "Upload any photo and choose AUTO PROFESSIONAL EDIT for a professional cartoon transformation, "
        "or select another artistic style below. ✨",
        reply_markup=main_keyboard(),
    )


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    for key in ("selected_style", "prompt_style", "style_prompt_message_id"):
        context.user_data.pop(key, None)
    await update.effective_message.reply_text(
        "🛑 Current photo selection cancelled. Choose a style whenever you're ready.",
        reply_markup=main_keyboard(),
    )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message_text = (update.effective_message.text or "").strip()
    if message_text == "🆘 SUPPORT":
        markup = InlineKeyboardMarkup([[
            InlineKeyboardButton(
                "🆘 OPEN SUPPORT PROFILE",
                url=f"https://t.me/{SUPPORT_USERNAME}",
            )
        ]])
        await update.effective_message.reply_text(
            "🆘 Need help? Contact our support team using the button below.",
            reply_markup=markup,
        )
        return

    style = STYLE_BUTTONS.get(message_text)
    if style:
        context.user_data["selected_style"] = style
        context.user_data["prompt_style"] = style
        prompt = await update.effective_message.reply_text(
            prompt_message(style),
            reply_markup=main_keyboard(),
        )
        context.user_data["style_prompt_message_id"] = prompt.message_id
        return

    await update.effective_message.reply_text(
        "ℹ️ Please choose a cartoon style, then send your photo. Every style creates cartoon artwork.",
        reply_markup=main_keyboard(),
    )


async def get_image_bytes(update: Update, context: ContextTypes.DEFAULT_TYPE) -> tuple[bytes, str, str]:
    message = update.effective_message
    if message.photo:
        telegram_file = await context.bot.get_file(message.photo[-1].file_id)
        filename, mime_type = "user-photo.jpg", "image/jpeg"
    elif message.document and (message.document.mime_type or "").startswith("image/"):
        if message.document.file_size and message.document.file_size > MAX_IMAGE_BYTES:
            raise ValueError("The image is larger than 20 MB.")
        telegram_file = await context.bot.get_file(message.document.file_id)
        mime_type = message.document.mime_type or "image/jpeg"
        extension = "png" if mime_type == "image/png" else "webp" if mime_type == "image/webp" else "jpg"
        filename = f"user-photo.{extension}"
    else:
        raise ValueError("Please send a photo or an image file.")

    output = io.BytesIO()
    await telegram_file.download_to_memory(out=output)
    image_data = output.getvalue()
    if not image_data:
        raise ValueError("The uploaded image is empty.")
    if len(image_data) > MAX_IMAGE_BYTES:
        raise ValueError("The image is larger than 20 MB.")
    return image_data, filename, mime_type


def progress_message(percent: int, detail: str = "AI is creating your artwork") -> str:
    # This is an estimated progress indicator; the image API does not expose real percentages.
    percent = max(1, min(100, int(percent)))
    filled = percent // 10
    bar = "🟩" * filled + "⬜" * (10 - filled)
    return (
        "🎨 SM GHIBLI AI — PHOTO GENERATION\n\n"
        f"⏳ {detail}\n"
        f"{bar}\n"
        f"📊 Estimated progress: {percent}%\n\n"
        "ℹ️ Progress is an estimate, not a live measurement from the AI service."
    )


async def update_progress(status_message: Any, started_at: float, stop_event: asyncio.Event) -> None:
    stages = [
        (15, "Preparing your original photo..."),
        (35, "Sending your photo to the AI..."),
        (55, "Creating the artwork..."),
        (75, "Refining image details..."),
        (90, "Finalizing your artwork..."),
    ]
    last_percent = 0
    while not stop_event.is_set():
        elapsed = time.monotonic() - started_at
        # Smooth, time-based estimate that intentionally stops at 90% until the API returns.
        percent = min(90, 15 + int(elapsed // 5) * 5)
        detail = stages[0][1]
        for threshold, label in stages:
            if percent >= threshold:
                detail = label
        if percent != last_percent:
            try:
                await status_message.edit_text(
                    progress_message(percent, detail),
                    reply_markup=InlineKeyboardMarkup([[
                        InlineKeyboardButton("📊 VIEW PROGRESS", callback_data="view_progress")
                    ]]),
                )
                last_percent = percent
            except TelegramError:
                log.debug("Progress message update skipped", exc_info=True)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=4)
        except asyncio.TimeoutError:
            pass


async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    message = update.effective_message
    # A photo can be sent normally or as a Telegram reply to the bot's style prompt.
    # In either case, start immediately using the style selected by the user.
    style = context.user_data.get("selected_style")
    replied_to = message.reply_to_message
    if replied_to and replied_to.message_id == context.user_data.get("style_prompt_message_id"):
        style = context.user_data.get("prompt_style") or style
    if not style:
        await update.effective_message.reply_text(
            "📸 First choose one of the photo styles from the menu.",
            reply_markup=main_keyboard(),
        )
        return
    locks = get_user_locks(context)
    lock = locks.setdefault(user.id, asyncio.Lock())
    if lock.locked():
        await update.effective_message.reply_text(
            "⏳ Your previous photo is still processing. Please wait for it to finish."
        )
        return

    async with lock:
        status_message = await update.effective_message.reply_text(
            progress_message(5, "Starting your photo edit..."),
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("📊 VIEW PROGRESS", callback_data="view_progress")
            ]]),
        )
        progress_stop = asyncio.Event()
        progress_task = asyncio.create_task(
            update_progress(status_message, time.monotonic(), progress_stop)
        )
        try:
            image_data, filename, mime_type = await get_image_bytes(update, context)
            generated = await generate_image(image_data, style)
            progress_stop.set()
            await progress_task
            await status_message.edit_text(
                progress_message(100, "Your artwork has been generated!"),
            )

            missing = await missing_channels(context.bot, user.id)
            if missing:
                context.application.bot_data.setdefault("pending_images", {})[user.id] = {
                    "image": generated,
                    "style": style,
                    "expires_at": time.time() + PENDING_TTL_SECONDS,
                }
                await status_message.edit_text(
                    "🔒 Your artwork is ready! Join the required channel(s) below, then tap VERIFY JOIN. "
                    "I'll send this same generated image after verification.",
                    reply_markup=join_markup(missing),
                )
            else:
                await update.effective_message.reply_photo(
                    photo=io.BytesIO(generated),
                    caption=f"✨ Your {style} photo is ready!",
                    reply_markup=main_keyboard(),
                )
                for key in ("selected_style", "prompt_style", "style_prompt_message_id"):
                    context.user_data.pop(key, None)
                await status_message.delete()
        except ValueError as exc:
            await status_message.edit_text(f"⚠️ {exc}")
        except Exception:
            log.exception("Photo edit failed for user %s", user.id)
            await status_message.edit_text(
                "❌ Sorry, the photo could not be edited right now. Please try again later."
            )
        finally:
            progress_stop.set()
            if not progress_task.done():
                progress_task.cancel()
                try:
                    await progress_task
                except asyncio.CancelledError:
                    pass


async def verify_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    missing = await missing_channels(context.bot, user_id)
    if missing:
        await query.edit_message_text(
            "🔒 You still need to join the channel(s) below, then verify again.",
            reply_markup=join_markup(missing),
        )
        return

    pending = context.application.bot_data.setdefault("pending_images", {})
    item = pending.get(user_id)
    if not item or item["expires_at"] < time.time():
        pending.pop(user_id, None)
        await query.edit_message_text(
            "⌛ Your pending photo has expired. Please choose a style and upload the photo again."
        )
        return

    await query.edit_message_text("✅ Membership verified! Sending your artwork...")
    try:
        await context.bot.send_photo(
            chat_id=user_id,
            photo=io.BytesIO(item["image"]),
            caption=f"✨ Your {item['style']} photo is ready!",
            reply_markup=main_keyboard(),
        )
        pending.pop(user_id, None)
        for key in ("selected_style", "prompt_style", "style_prompt_message_id"):
            context.user_data.pop(key, None)
    except Exception:
        log.exception("Could not deliver pending image to user %s", user_id)
        await context.bot.send_message(
            chat_id=user_id,
            text="⚠️ I couldn't send your photo. Please tap VERIFY JOIN again.",
            reply_markup=main_keyboard(),
        )


async def view_progress_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer(
        "📊 The displayed percentage is an estimate. The AI service does not provide exact live progress.",
        show_alert=True,
    )


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    log.error("Unhandled Telegram bot error", exc_info=context.error)


def build_telegram_application() -> Application:
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN environment variable is required")
    telegram_app = Application.builder().token(BOT_TOKEN).build()
    telegram_app.add_handler(CommandHandler("start", start))
    telegram_app.add_handler(CommandHandler("cancel", cancel))
    telegram_app.add_handler(MessageHandler(filters.PHOTO | filters.Document.IMAGE, handle_photo))
    telegram_app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    telegram_app.add_handler(CallbackQueryHandler(verify_callback, pattern="^verify_join$"))
    telegram_app.add_handler(CallbackQueryHandler(view_progress_callback, pattern="^view_progress$"))
    telegram_app.add_error_handler(error_handler)
    return telegram_app


WEBHOOK_PATH = "/telegram-webhook"
WEBHOOK_SECRET = hashlib.sha256(BOT_TOKEN.encode("utf-8")).hexdigest() if BOT_TOKEN else ""
telegram_application = None


@asynccontextmanager
async def lifespan(web_app: FastAPI):
    global telegram_application
    telegram_application = build_telegram_application()
    await telegram_application.initialize()
    await telegram_application.start()

    hostname = os.getenv("RENDER_EXTERNAL_HOSTNAME", "").strip()
    if not hostname:
        raise RuntimeError("RENDER_EXTERNAL_HOSTNAME is missing")
    webhook_url = f"https://{hostname}{WEBHOOK_PATH}"
    await telegram_application.bot.set_webhook(
        url=webhook_url,
        secret_token=WEBHOOK_SECRET,
        allowed_updates=Update.ALL_TYPES,
    )
    log.info("Telegram webhook configured: %s", webhook_url)
    yield
    await telegram_application.stop()
    await telegram_application.shutdown()


app = FastAPI(lifespan=lifespan)


@app.get("/healthz")
async def healthz():
    return {"status": "ok", "service": "sm-ghibli-ai-bot"}


@app.post(WEBHOOK_PATH)
async def telegram_webhook(request: Request):
    supplied_secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    if not hmac.compare_digest(supplied_secret, WEBHOOK_SECRET):
        raise HTTPException(status_code=403, detail="Invalid webhook secret")
    if telegram_application is None:
        raise HTTPException(status_code=503, detail="Bot is starting")
    try:
        payload = await request.json()
        update = Update.de_json(payload, telegram_application.bot)
        await telegram_application.update_queue.put(update)
    except Exception:
        log.exception("Could not process incoming Telegram update")
        raise HTTPException(status_code=400, detail="Invalid Telegram update")
    return JSONResponse({"ok": True})


if __name__ == "__main__":
    port = int(os.getenv("PORT", "10000"))
    uvicorn.run("bot:app", host="0.0.0.0", port=port)
