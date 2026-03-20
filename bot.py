#!/usr/bin/env python3
"""
ClaudeSun8 Telegram Bot
Bot: @ClaudeSun8_bot
"""

import logging
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes,
)

# Bot Token
TOKEN = "8778716781:AAEYAQ8YTt9Dty-ZhNkPU-JY9k5ayJiHcBo"

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /start command."""
    user = update.effective_user
    await update.message.reply_html(
        f"你好，{user.mention_html()}！\n"
        f"我是 <b>ClaudeSun8 Bot</b>，很高兴为你服务！\n\n"
        f"发送任意消息，我会回显给你。\n"
        f"使用 /help 查看所有命令。"
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /help command."""
    await update.message.reply_text(
        "可用命令：\n"
        "/start - 启动 Bot\n"
        "/help  - 显示此帮助\n"
        "/echo  - 回显消息\n\n"
        "或直接发送任意文字，Bot 会回复你。"
    )


async def echo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Echo the user's message."""
    await update.message.reply_text(f"你说：{update.message.text}")


def main() -> None:
    """Start the bot."""
    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, echo))

    logger.info("Bot 已启动，正在监听消息...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
