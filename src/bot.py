from __future__ import annotations

import logging
from typing import Iterable

from telegram import (
    ChatMember,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
    Update,
)
from telegram.constants import ChatMemberStatus
from telegram.error import TimedOut
from telegram.ext import (
    AIORateLimiter,
    Application,
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from .config import (
    get_bot_token,
    get_export_chat_ids,
    get_greeting_video_path,
    get_required_channels,
    get_rules_message,
    send_greeting_as_document,
)
from .cache import (
    clear_greeting_video_file_id,
    get_greeting_video_file_id,
    set_greeting_video_file_id,
)
from .database import get_db
from .export_excel import export_participants
from .messages import VIDEO_CAPTION

logger = logging.getLogger(__name__)
RULES_MESSAGE = get_rules_message()
GREETING_VIDEO_PATH = get_greeting_video_path()
SEND_GREETING_AS_DOCUMENT = send_greeting_as_document()
EXPORT_CHAT_IDS = get_export_chat_ids()


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None:
        return

    user = update.effective_user
    logger.info("/start requested by %s", user.id)

    await _send_greeting_media(update)

    channels = get_required_channels()
    keyboard = InlineKeyboardMarkup(
        _channel_buttons(channels)
        + [[InlineKeyboardButton(text="Obunani tekshirish", callback_data="check_subscription")]]
    )
    channels_list = "\n".join(f"• {_channel_url(channel)}" for channel in channels)
    text = f"{RULES_MESSAGE}\n\nMajburiy kanallar:\n{channels_list}"
    await update.message.reply_text(text, reply_markup=keyboard)

    db = get_db()
    participant = db.get_participant(user.id)
    if participant:
        context.user_data["subscription_verified"] = True
        context.user_data["unique_number"] = int(participant["unique_number"])
        context.user_data["campaign_answer"] = participant["campaign_answer"]
    else:
        context.user_data["subscription_verified"] = False
        context.user_data.pop("unique_number", None)
        context.user_data.pop("campaign_answer", None)


async def handle_check_subscription(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query is None:
        return

    await query.answer()
    user = query.from_user
    bot = context.bot

    missing_channels: list[str] = []
    channels = get_required_channels()
    for channel in channels:
        try:
            member = await bot.get_chat_member(channel, user.id)
        except Exception as exc:  # Telegram might return forbidden if bot is not admin
            logger.warning("Failed to fetch membership for %s in %s: %s", user.id, channel, exc)
            missing_channels.append(channel)
            continue

        if not _is_member(member):
            missing_channels.append(channel)

    if missing_channels:
        links = "\n".join(_channel_url(channel) for channel in missing_channels)
        message = "Siz hali barcha kanallarga obuna bo‘lmadingiz:\n" + links
        keyboard = InlineKeyboardMarkup(
            _channel_buttons(missing_channels)
            + [[InlineKeyboardButton(text="Yana tekshirish", callback_data="check_subscription")]]
        )
        await query.edit_message_text(message, reply_markup=keyboard)
        return

    context.user_data["subscription_verified"] = True

    await query.edit_message_text("Rahmat! Endi qisqa savolga javob bering.")
    await query.message.reply_text(
        "Shahar bilbordlarida Avalon rolikini ko’rdingizmi?",
        reply_markup=_campaign_question_keyboard(),
    )


def _is_member(member: ChatMember) -> bool:
    return member.status in {
        ChatMemberStatus.MEMBER,
        ChatMemberStatus.OWNER,
        ChatMemberStatus.ADMINISTRATOR,
    }


def _channel_buttons(channels: Iterable[str]) -> list[list[InlineKeyboardButton]]:
    buttons: list[list[InlineKeyboardButton]] = []
    for channel in channels:
        buttons.append(
            [
                InlineKeyboardButton(
                    text="Avalon rasmiy kanal",
                    url=_channel_url(channel),
                )
            ]
        )
    return buttons


def _campaign_question_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(text="Ha", callback_data="campaign_answer_yes"),
                InlineKeyboardButton(text="Y‘oq", callback_data="campaign_answer_no"),
            ]
        ]
    )


def _display_channel(channel: str) -> str:
    return channel.removeprefix("@").strip()


def _channel_url(channel: str) -> str:
    username = _display_channel(channel)
    if channel.startswith(("http://", "https://")):
        return channel
    return f"https://t.me/{username}"


async def handle_campaign_answer(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query is None:
        return

    await query.answer()
    answer = "Ha" if query.data.endswith("yes") else "Y‘oq"
    context.user_data["campaign_answer"] = answer

    user = query.from_user
    db = get_db()
    unique_number = context.user_data.get("unique_number")

    if unique_number:
        db.update_campaign_answer(user.id, answer)
        await query.edit_message_text(
            f"Siz allaqachon ro‘yxatdan o‘tgansiz. Sizning ishtirokchi raqamingiz: {unique_number}"
        )
        return

    # no DB record yet; campaign answer will be saved on contact submission

    reply_keyboard = ReplyKeyboardMarkup(
        [[KeyboardButton(text="Kontakt ulashish", request_contact=True)]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )

    await query.edit_message_text("Rahmat! Endi raqamni olish uchun kontakt yuboring.")
    await query.message.reply_text(
        "Quyidagi tugmani bosib, telefon raqamingizni ulashing",
        reply_markup=reply_keyboard,
    )


async def handle_contact(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None or update.message.contact is None:
        return

    if not context.user_data.get("subscription_verified"):
        await update.message.reply_text("Avval kanallarga obuna bo‘ling va «Obunani tekshirish» tugmasini bosing.")
        return

    contact = update.message.contact
    user = update.effective_user

    if contact.user_id and contact.user_id != user.id:
        await update.message.reply_text("Iltimos, faqat o‘zingizning kontaktingizni yuboring.")
        return

    db = get_db()
    channels = get_required_channels()
    unique_number, created = db.record_participant(
        telegram_id=user.id,
        username=user.username,
        first_name=user.first_name,
        last_name=user.last_name,
        phone=contact.phone_number,
        subscribed_channels=channels,
        campaign_answer=context.user_data.get("campaign_answer"),
    )

    if created:
        export_participants()

    context.user_data["unique_number"] = unique_number

    await update.message.reply_text(f"Rahmat! Sizning noyob raqamingiz: {unique_number}", reply_markup=ReplyKeyboardRemove())


async def handle_give_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.message
    chat = update.effective_chat
    if message is None or chat is None:
        return

    if chat.id not in EXPORT_CHAT_IDS:
        return

    try:
        excel_path = export_participants()
    except Exception:
        logger.exception("Failed to export participants file")
        await message.reply_text("Faylni tayyorlashda xatolik yuz berdi. Keyinroq urinib ko‘ring.")
        return

    try:
        with excel_path.open("rb") as document:
            await message.reply_document(
                document=document,
                filename=excel_path.name,
                caption="Yangilangan ishtirokchilar ro‘yxati",
            )
    except Exception:
        logger.exception("Failed to send participants file")
        await message.reply_text("Faylni yuborishda xatolik yuz berdi. Keyinroq urinib ko‘ring.")


async def _send_greeting_media(update: Update) -> None:
    caption = VIDEO_CAPTION
    cached_file_id = get_greeting_video_file_id(SEND_GREETING_AS_DOCUMENT)

    if cached_file_id:
        try:
            if SEND_GREETING_AS_DOCUMENT:
                await update.message.reply_document(document=cached_file_id, caption=caption)
            else:
                await update.message.reply_video(video=cached_file_id, caption=caption, supports_streaming=True)
            return
        except TimedOut:
            logger.warning("Sending cached video timed out, falling back to file upload")
            clear_greeting_video_file_id()

    try:
        with GREETING_VIDEO_PATH.open("rb") as media_file:
            if SEND_GREETING_AS_DOCUMENT:
                message = await update.message.reply_document(
                    document=media_file,
                    caption=caption,
                    read_timeout=180,
                    write_timeout=180,
                )
                file_id = message.document.file_id if message.document else None
            else:
                message = await update.message.reply_video(
                    video=media_file,
                    caption=caption,
                    supports_streaming=True,
                    read_timeout=180,
                    write_timeout=180,
                )
                file_id = message.video.file_id if message.video else None
    except TimedOut:
        logger.exception("Timed out while uploading the greeting video")
        await update.message.reply_text(
            "Video odatdagidan uzoqroq yuklanmoqda. Bir daqiqadan so‘ng /start yuborib ko‘ring "
            "yoki muammo takrorlansa administratorga yozing."
        )
        return

    if file_id:
        set_greeting_video_file_id(file_id, SEND_GREETING_AS_DOCUMENT)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None:
        return
    await update.message.reply_text("/start yuborib jarayonni qayta boshlang.")


def build_application() -> Application:
    application = (
        ApplicationBuilder()
        .token(get_bot_token())
        .rate_limiter(AIORateLimiter())
        .build()
    )

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("give", handle_give_command))
    application.add_handler(CallbackQueryHandler(handle_campaign_answer, pattern="^campaign_answer_(yes|no)$"))
    application.add_handler(CallbackQueryHandler(handle_check_subscription, pattern="^check_subscription$"))
    application.add_handler(MessageHandler(filters.CONTACT, handle_contact))
    application.add_error_handler(handle_error)
    return application


async def handle_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.error("Unhandled error while processing update %s", update, exc_info=context.error)


def main() -> None:
    logging.basicConfig(
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        level=logging.INFO,
    )
    application = build_application()
    logger.info("Bot is running")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()


async def handle_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.error("Unhandled error while processing update %s", update, exc_info=context.error)
