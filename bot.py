import io
import logging
import os
from typing import Optional

from dotenv import load_dotenv
from openai import AsyncOpenAI
from telegram import (
    InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton,
    ReplyKeyboardMarkup, Update,
)
from telegram.ext import (
    Application, CommandHandler, ContextTypes, MessageHandler, filters,
)

load_dotenv()
logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=logging.INFO,
)
log = logging.getLogger("sm-ghibli-ai-bot")

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
SUPPORT_USERNAME = os.getenv("SUPPORT_USERNAME", "akifahmmed12_2_0").lstrip("@")

CHANNELS = [
    ("GEN_Z_TEAM_BD", "@GEN_Z_TEAM_BD", "https://t.me/GEN_Z_TEAM_BD"),
    ("viral_tranding_video", "@viral_tranding_video", "https://t.me/viral_tranding_video"),
    ("SM_TEAM_BD", "@SM_TEAM_BD", "https://t.me/SM_TEAM_BD"),
]

# Button order and requested color sequence: red, blue, green, red, blue, green.
STYLE_BUTTONS = {
    "🎨 CREATE GHIBLI PHOTO": ("Ghibli-inspired", "danger"),
    "✨ CREATE 3D ANIME PHOTO": ("3D Anime", "primary"),
    "🖌️ CREATE WATERCOLOR PHOTO": ("Watercolor", "success"),
    "🌟 CREATE FANTASY PHOTO": ("Fantasy", "danger"),
    "🥰 CREATE CHIBI PHOTO": ("Chibi", "primary"),
}
BUTTON_ROWS = [
    ["🎨 CREATE GHIBLI PHOTO", "✨ CREATE 3D ANIME PHOTO"],
    ["🖌️ CREATE WATERCOLOR PHOTO", "🌟 CREATE FANTASY PHOTO"],
    ["🥰 CREATE CHIBI PHOTO", "🆘 SUPPORT"],
]
STYLE_PROMPTS = {
    "Ghibli-inspired": (
        "Transform the person in the input photo into an original, whimsical "
        "hand-painted Japanese fantasy animation portrait. Use warm natural light, "
        "soft painterly backgrounds, expressive yet faithful facial features, "
        "rich environmental detail, gentle colors, and a magical cozy atmosphere. "
        "Preserve the person's recognizable identity, pose, clothing, and framing. "
        "Do not copy any specific film, character, or existing artwork."
    ),
    "3D Anime": (
        "Turn the person into a polished 3D anime character portrait with appealing "
        "expressive eyes, detailed hair, soft cinematic lighting, dimensional materials, "
        "and a clean richly rendered background. Preserve recognizable identity and pose."
    ),
    "Watercolor": (
        "Recreate the person as a beautiful traditional watercolor illustration, "
        "visible paper texture, delicate pigment blooms, soft layered washes, "
        "natural colors, and carefully preserved facial likeness and pose."
    ),
    "Fantasy": (
        "Transform the person into an original fantasy-anime hero portrait with "
        "subtle magical atmosphere, elegant glowing particles, imaginative scenery, "
        "cinematic light, detailed clothing, and a faithful recognizable likeness."
    ),
    "Chibi": (
        "Create a cute high-quality chibi illustration of the person with a small "
        "stylized body, larger expressive head, charming facial expression, clean "
        "colorful rendering, and recognizable hairstyle, outfit, and identity."
    ),
}

client: Optional[AsyncOpenAI] = AsyncOpenAI(api_key=OPENAI_API_KEY) if OPENAI_API_KEY else None
# Per-process pending result cache. A verified user receives this exact generated image;
# verification never triggers a second generation.
pending_images: dict[int, bytes] = {}
user_styles: dict[int, str] = {}


def main_keyboard() -> ReplyKeyboardMarkup:
    # Telegram ReplyKeyboard buttons do not expose reliable per-button colors
    # in all clients. Keep the requested ordering and labels consistent.
    return ReplyKeyboardMarkup(
        [[KeyboardButton(label) for label in row] for row in BUTTON_ROWS],
        resize_keyboard=True,
        is_persistent=True,
        input_field_placeholder="Choose a photo style or support",
    )


def prompt_message(style: str) -> str:
    if style == "Ghibli-inspired":
        return (
            "🎨 Ghibli Art Creation\n\n"
            "Send me a photo, and I'll transform it into a Ghibli-style masterpiece for you. ✨\n\n"
            "Upload your photo below to start the transformation:"
        )
    title = {
        "3D Anime": "3D Anime Art Creation",
        "Watercolor": "Watercolor Art Creation",
        "Fantasy": "Fantasy Art Creation",
        "Chibi": "Chibi Art Creation",
    }[style]
    return (
        f"🎨 {title}\n\n"
        f"Send me a photo, and I'll transform it into a beautiful {style} artwork for you. ✨\n\n"
        "Upload your photo below to start the transformation:"
    )


async def missing_channels(bot, user_id: int) -> list[tuple[str, str, str]]:
    missing = []
    for channel in CHANNELS:
        _, chat_id, _ = channel
        try:
            member = await bot.get_chat_member(chat_id=chat_id, user_id=user_id)
            if member.status in ("left", "kicked"):
                missing.append(channel)
        except Exception:
            log.exception("Membership check failed for %s", chat_id)
            # Fail closed: a permission/configuration error must not bypass the gate.
            missing.append(channel)
    return missing


def join_markup(missing: list[tuple[str, str, str]]) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(f"📢 JOIN {i}", url=url)]
        for i, (_, _, url) in enumerate(missing, start=1)
    ]
    rows.append([InlineKeyboardButton("✅ VERIFY JOIN", callback_data="verify_join")])
    return InlineKeyboardMarkup(rows)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data.pop("selected_style", None)
    await update.effective_message.reply_text(
        "👋 Welcome to SM Ghibli AI Bot!\n\n"
        "Choose one of the five photo styles below, then upload your photo. ✨",
        reply_markup=main_keyboard(),
    )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (update.effective_message.text or "").strip()
    user_id = update.effective_user.id

    if text == "🆘 SUPPORT":
        markup = InlineKeyboardMarkup([[
            InlineKeyboardButton("🆘 OPEN SUPPORT PROFILE", url=f"https://t.me/{SUPPORT_USERNAME}")
        ]])
        await update.effective_message.reply_text(
            "🆘 Need help? Contact our support team using the button below.",
            reply_markup=markup,
        )
        return

    if text in STYLE_BUTTONS:
        style, _requested_color = STYLE_BUTTONS[text]
        context.user_data["selected_style"] = style
        user_styles[user_id] = style
        await update.effective_message.reply_text(prompt_message(style), reply_markup=main_keyboard())
        return

    await update.effective_message.reply_text(
        "ℹ️ Please choose a photo style from the menu, then send your photo.",
        reply_markup=main_keyboard(),
    )


async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    style = context.user_data.get("selected_style")
    if not style:
        await update.effective_message.reply_text(
            "📸 First choose one of the photo styles from the menu.",
            reply_markup=main_keyboard(),
        )
        return
    if client is None:
        await update.effective_message.reply_text(
            "⚙️ AI image generation is not configured yet. Please try again later."
        )
        return

    await update.effective_message.reply_text("⏳ Your photo is being transformed. Please wait...")
    try:
        photo = update.effective_message.photo[-1]
        tg_file = await context.bot.get_file(photo.file_id)
        source = io.BytesIO()
        await tg_file.download_to_memory(out=source)
        source.seek(0)
        source.name = "user-photo.jpg"

        result = await client.images.edit(
            model="gpt-image-2.6-flare",
            image=source,
            prompt=STYLE_PROMPTS[style],
            size="1024x1024",
            quality="medium",
        )
        image_bytes = __import__("base64").b64decode(result.data[0].b64_json)
        missing = await missing_channels(context.bot, user.id)
        if missing:
            pending_images[user.id] = image_bytes
            await update.effective_message.reply_text(
                "🔒 Your artwork is ready! Join the channel(s) below, then tap VERIFY JOIN. "
                "Your photo will be sent after verification.",
                reply_markup=join_markup(missing),
            )
        else:
            await update.effective_message.reply_photo(
                photo=io.BytesIO(image_bytes),
                caption=f"✨ Your {style} photo is ready!",
                reply_markup=main_keyboard(),
            )
            context.user_data.pop("selected_style", None)
    except Exception:
        log.exception("Photo generation failed for user %s", user.id)
        await update.effective_message.reply_text(
            "❌ Sorry, the photo could not be generated right now. Please try again later.",
            reply_markup=main_keyboard(),
        )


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

    image_bytes = pending_images.pop(user_id, None)
    if image_bytes is None:
        await query.edit_message_text(
            "✅ Membership verified! Please choose a style and upload a photo to begin."
        )
        return

    await query.edit_message_text("✅ Membership verified! Sending your artwork...")
    style = user_styles.get(user_id, "Ghibli-inspired")
    await context.bot.send_photo(
        chat_id=user_id,
        photo=io.BytesIO(image_bytes),
        caption=f"✨ Your {style} photo is ready!",
        reply_markup=main_keyboard(),
    )
    context.user_data.pop("selected_style", None)


def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN environment variable is required")
    if not OPENAI_API_KEY:
        log.warning("OPENAI_API_KEY is missing; photo generation will remain disabled")
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    app.add_handler(__import__("telegram.ext", fromlist=["CallbackQueryHandler"]).CallbackQueryHandler(
        verify_callback, pattern="^verify_join$"
    ))
    log.info("SM Ghibli AI Bot starting with long polling")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
