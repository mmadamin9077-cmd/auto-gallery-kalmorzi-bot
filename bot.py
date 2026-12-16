
import os
import sqlite3
from datetime import datetime

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, ContextTypes, filters
)

TOKEN = os.getenv("BOT_TOKEN")
CHANNEL = "@autogallerykalmorzi"
ADMINS = {
    int(x) for x in os.getenv("ADMIN_IDS", "").split(",")
    if x.strip().isdigit()
}

db = sqlite3.connect("bot.db", check_same_thread=False)
db.execute("""CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    name TEXT,
    status TEXT DEFAULT 'pending',
    receipt TEXT
)""")
db.execute("""CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
)""")
db.execute("INSERT OR IGNORE INTO settings VALUES ('amount','900000')")
db.execute("INSERT OR IGNORE INTO settings VALUES ('card','شماره کارت تنظیم نشده')")
db.commit()


def setting(key):
    return db.execute(
        "SELECT value FROM settings WHERE key=?", (key,)
    ).fetchone()[0]


def save_setting(key, value):
    db.execute(
        "INSERT OR REPLACE INTO settings VALUES (?,?)", (key, str(value))
    )
    db.commit()


def count_users():
    return db.execute(
        "SELECT COUNT(*) FROM users WHERE status='approved'"
    ).fetchone()[0]


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🚘 به AUTO GALLERY KALMORZI خوش آمدید\n\n"
        f"💰 مبلغ شرکت: {int(setting('amount')):,} تومان\n"
        f"💳 شماره کارت: {setting('card')}\n"
        f"👥 شرکت‌کنندگان تأییدشده: {count_users()}\n\n"
        "برای ثبت‌نام دستور /register را بزنید."
    )


async def register(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    try:
        member = await context.bot.get_chat_member(CHANNEL, user.id)
        if member.status not in ("member", "administrator", "creator"):
            raise ValueError()
    except Exception:
        await update.message.reply_text(
            "ابتدا عضو کانال شوید:\nhttps://t.me/autogallerykalmorzi"
        )
        return

    db.execute(
        "INSERT OR REPLACE INTO users (id,name,status) VALUES (?,?,'pending')",
        (user.id, user.full_name)
    )
    db.commit()

    context.user_data["waiting_receipt"] = True

    await update.message.reply_text(
        f"💰 مبلغ پرداخت: {int(setting('amount')):,} تومان\n"
        f"💳 شماره کارت: {setting('card')}\n\n"
        "پس از پرداخت، عکس رسید را ارسال کنید."
    )


async def receipt(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.user_data.get("waiting_receipt"):
        return

    if not update.message.photo:
        await update.message.reply_text("لطفاً عکس رسید را ارسال کنید.")
        return

    user = update.effective_user
    file_id = update.message.photo[-1].file_id

    db.execute(
        "UPDATE users SET receipt=?, status='pending' WHERE id=?",
        (file_id, user.id)
    )
    db.commit()
    context.user_data["waiting_receipt"] = False

    await update.message.reply_text(
        "رسید شما دریافت شد. پس از تأیید مدیر ثبت‌نام نهایی می‌شود."
    )

    keyboard = InlineKeyboardMarkup([[
        InlineKeyboardButton("تأیید پرداخت", callback_data=f"ok:{user.id}"),
        InlineKeyboardButton("رد پرداخت", callback_data=f"no:{user.id}")
    ]])

    for admin in ADMINS:
        try:
            await context.bot.send_photo(
                admin, file_id,
                caption=f"رسید جدید\nنام: {user.full_name}\nشناسه: {user.id}",
                reply_markup=keyboard
            )
        except Exception:
            pass


async def review(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()

    if q.from_user.id not in ADMINS:
        await q.answer("شما مدیر نیستید.", show_alert=True)
        return

    action, user_id = q.data.split(":")
    user_id = int(user_id)
    status = "approved" if action == "ok" else "rejected"

    db.execute("UPDATE users SET status=? WHERE id=?", (status, user_id))
    db.commit()

    if status == "approved":
        message = f"پرداخت شما تأیید شد ✅\nتعداد شرکت‌کنندگان: {count_users()}"
    else:
        message = "پرداخت شما تأیید نشد. با مدیر تماس بگیرید."

    await context.bot.send_message(user_id, message)
    await q.edit_message_caption(
        f"وضعیت: {status}\nتعداد تأییدشده: {count_users()}"
    )


async def setamount(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMINS:
        return
    if len(context.args) != 1 or not context.args[0].isdigit():
        await update.message.reply_text("مثال: /setamount 900000")
        return
    save_setting("amount", context.args[0])
    await update.message.reply_text("مبلغ جدید ذخیره شد.")


async def setcard(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMINS:
        return
    card = " ".join(context.args)
    if not card:
        await update.message.reply_text("مثال: /setcard 1234567890123456")
        return
    save_setting("card", card)
    await update.message.reply_text("شماره کارت تغییر کرد.")


async def count(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        f"👥 تعداد شرکت‌کنندگان تأییدشده: {count_users()}"
    )


async def admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMINS:
        return
    await update.message.reply_text(
        "دستورهای مدیریت:\n"
        "/setamount 900000\n"
        "/setcard شماره‌کارت\n"
        "/count"
    )


def main():
    if not TOKEN or not ADMINS:
        raise RuntimeError("BOT_TOKEN و ADMIN_IDS باید تنظیم شوند.")

    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("register", register))
    app.add_handler(CommandHandler("count", count))
    app.add_handler(CommandHandler("admin", admin))
    app.add_handler(CommandHandler("setamount", setamount))
    app.add_handler(CommandHandler("setcard", setcard))
    app.add_handler(CallbackQueryHandler(review, pattern=r"^(ok|no):"))
    app.add_handler(MessageHandler(filters.PHOTO, receipt))
    app.run_polling()


if __name__ == "__main__":
    main()
