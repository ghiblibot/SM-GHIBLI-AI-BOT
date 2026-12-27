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
from PIL import Image, ImageOps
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
        "Professionally enhance and creatively restyle this exact uploaded image into a polished, "
        "premium-quality visual suitable for a professional portfolio or social media. First identify "
        "the main subject and preserve what the image actually contains: people, animals, products, "
        "vehicles, buildings, landscapes, food, artwork or objects. Keep the same subject identities, "
        "exact visible subject count, defining features, natural proportions, pose, placement, clothing "
        "or surface details, and original scene composition. Do not invent, remove, duplicate, merge, "
        "or replace subjects. Improve lighting, exposure, contrast, color grading, clarity, depth, "
        "background harmony and fine details with tasteful cinematic polish. Make the result look "
        "intentional, clean, realistic-to-the-source and professionally finished; avoid excessive "
        "filters, plastic skin, artificial details, text, logos and watermarks. " 
        + IDENTITY_RULES + NEGATIVE_RULES
    ),
    "Ghibli-inspired": (
        "Transform this exact photograph into a beautiful, hand-painted 2D animated feature-film scene. "
        "Use richly painted natural backgrounds, soft watercolor-like textures, warm cinematic sunlight, "
        "subtle atmospheric depth, expressive but recognizable character drawing, delicate outlines, "
        "harmonious colors and carefully finished animation cel details. Keep the original scene intact. "
        "Create an original animation aesthetic; do not copy a specific film, character, frame or logo. "
        + IDENTITY_RULES + NEGATIVE_RULES
    ),
    "3D Anime": (
        "Transform this exact photograph into a premium 3D animated-film scene. Use polished stylized "
        "3D character rendering, carefully sculpted but recognizable faces, detailed hair and fabric, "
        "soft global illumination, cinematic depth, refined materials and a beautifully composed animated "
        "environment. Keep the original scene intact. " + IDENTITY_RULES + NEGATIVE_RULES
    ),
    "Watercolor": (
        "Transform this exact photograph into a refined watercolor animation scene. Use layered transparent "
        "pigments, delicate paper texture, controlled brush edges, elegant color harmony, softly painted "
        "backgrounds and consistent hand-painted characters. Keep the original scene intact. "
        + IDENTITY_RULES + NEGATIVE_RULES
    ),
    "Fantasy": (
        "Transform this exact photograph into a premium fantasy animation-film scene. Use an enchanting "
        "but coherent environment, subtle magical atmosphere, cinematic lighting, detailed painterly "
        "backgrounds, elegant color grading and polished animated characters. Keep the original scene "
        "intact; fantasy elements must not replace or multiply the people. "
        + IDENTITY_RULES + NEGATIVE_RULES
    ),
    "Chibi": (
        "Transform this exact photograph into a polished group chibi animation scene. Stylize every "
        "original person consistently with cute proportions and larger expressive heads, while preserving "
        "the exact number of people, their individual identity cues, age group, hairstyle, clothing, "
        "relative positions and pose. Do not add, remove, merge or gender-swap anyone. "
        + IDENTITY_RULES + NEGATIVE_RULES
    ),
}

HORDE_HEADERS = {"apikey": HORDE_API_KEY, "Client-Agent": HORDE_CLIENT_AGENT}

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
            data={"prompt": STYLE_PROMPTS[style], "width": str(width), "height": str(height)},
            files={"image": ("source.png", source, "image/png")},
        )
        if response.status_code != 200:
            raise RuntimeError(
                f"Cloudflare image worker failed ({response.status_code}): {response.text[:300]}"
            )
        if not response.headers.get("content-type", "").startswith("image/") or not response.content:
            raise RuntimeError("Cloudflare image worker returned an invalid image response.")
        return response.content


async def generate_image(image_data: bytes, style: str) -> bytes:
    """Prefer fast Cloudflare image editing; fall back to AI Horde if unavailable."""
    if CLOUDFLARE_IMAGE_WORKER_URL and CLOUDFLARE_IMAGE_WORKER_SECRET:
        try:
            started = time.monotonic()
            generated = await generate_cloudflare_image(image_data, style)
            log.info("Cloudflare image generation completed in %.1fs", time.monotonic() - started)
            return generated
        except Exception:
            log.exception("Cloudflare image generation failed; falling back to AI Horde")
    else:
        log.info("Cloudflare image worker is not configured; using AI Horde fallback")
    started = time.monotonic()
    generated = await generate_horde_image(image_data, style)
    log.info("AI Horde image generation completed in %.1fs", time.monotonic() - started)
    return generated


async def generate_horde_image(image_data: bytes, style: str) -> bytes:
    """Submit an aspect-ratio-aware img2img job to AI Horde and retrieve its result."""
    source_image, width, height = prepare_horde_source(image_data)
    payload = {
        "prompt": STYLE_PROMPTS[style],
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
            "🚀 AUTO PROFESSIONAL EDIT\n\n"
            "Send any photo—portrait, group, family, pet, product, vehicle, food, building or landscape. "
            "I'll enhance it with a polished professional finish while keeping the original subject and scene. ✨\n\n"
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
        "Upload any photo and choose AUTO PROFESSIONAL EDIT for an automatic polished edit, "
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
        "ℹ️ Please choose AUTO PROFESSIONAL EDIT or an artistic style, then send your photo.",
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
