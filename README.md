# SM GHIBLI AI BOT

Telegram photo transformation bot with five styles:
- Ghibli-inspired fantasy animation aesthetic
- 3D Anime
- Watercolor
- Fantasy
- Chibi

## Required environment variables

- `BOT_TOKEN`: Telegram bot token from BotFather
- `OPENAI_API_KEY`: OpenAI API key for image editing
- `SUPPORT_USERNAME`: support Telegram username (default: `akifahmmed12_2_0`)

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

This repository includes a `render.yaml` Background Worker Blueprint. Connect the repository to Render and add `BOT_TOKEN` and `OPENAI_API_KEY` as secret environment variables.

## Required channel setup

Make the bot an administrator in all three required channels so Telegram membership checks can work:
- https://t.me/GEN_Z_TEAM_BD
- https://t.me/viral_tranding_video
- https://t.me/SM_TEAM_BD

## Notes

- Membership is checked after image generation and again when the user taps VERIFY JOIN.
- The generated image is cached in process memory while membership is pending. A process restart clears pending images.
- Telegram ReplyKeyboard button colors are not consistently supported by Telegram clients; button order and labels are implemented, but the red/blue/green visual colors cannot be guaranteed on every client.
- Use original high-level visual descriptions; this bot does not reproduce any particular film, character, or existing artwork.
