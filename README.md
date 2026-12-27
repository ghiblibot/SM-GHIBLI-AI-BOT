# SM GHIBLI AI BOT

Telegram photo-editing bot with five styles:
- Ghibli-inspired hand-painted fantasy animation aesthetic (original artwork, not an official Studio Ghibli product)
- 3D Anime
- Watercolor
- Fantasy
- Chibi

The bot edits the user's uploaded image rather than intentionally inventing a new person. Prompts prioritize the same person's recognizable face, facial structure, skin tone, hair, clothing, pose, and framing. Image models can still alter details; a perfect identity match is not guaranteed.

## Environment variables

- `BOT_TOKEN`: Telegram bot token from BotFather
- `OPENAI_API_KEY`: OpenAI API key with image-edit access
- `SUPPORT_USERNAME`: support Telegram username (default: `akifahmmed12_2_0`)
- `IMAGE_MODEL`: optional image model (default: `gpt-image-2.6-sunburst`)

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Fill in .env values
python bot.py
```

## Deploy on Render

This repository includes a `render.yaml` Background Worker Blueprint. Add `BOT_TOKEN` and `OPENAI_API_KEY` as secret environment variables in Render. Never commit real tokens or API keys to GitHub.

## Required channel setup

Make the bot an administrator in all three required channels so Telegram membership checks can work:
- https://t.me/GEN_Z_TEAM_BD
- https://t.me/viral_tranding_video
- https://t.me/SM_TEAM_BD

## Behavior and limitations

- The bot generates/edits the photo first, then checks membership. If channels are missing, it holds the generated image for verification and sends that same image after the user joins.
- Pending images are held in process memory for up to 20 minutes. A Render restart clears pending images; durable storage has not yet been configured.
- Per-user processing is serialized to prevent overlapping photo jobs.
- Photos and image documents up to 20 MB are accepted.
- Telegram ReplyKeyboard buttons do not reliably support per-button colors. Button order and labels are implemented, but red/blue/green colors cannot be guaranteed on every Telegram client.
- The bot is not affiliated with or endorsed by Studio Ghibli and does not use a Studio Ghibli API.
