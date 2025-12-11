import logging
import os
import random
from dotenv import load_dotenv
from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove
from telegram.ext import (
    ApplicationBuilder,
    ContextTypes,
    CommandHandler,
    MessageHandler,
    filters,
    ConversationHandler,
)
from db import Database

# Load environment variables
if os.path.exists("local.env"):
    load_dotenv("local.env")
else:
    load_dotenv()
TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = os.getenv("ADMIN_ID")

# Initialize DB
db = Database()

# Logging setup
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)

# Conversation states
WISHLIST = 0

def get_main_keyboard(user_id):
    keyboard = [
        [("Участвовать 🎁")]
    ]
    # Add admin buttons if user is admin
    if str(user_id) == str(ADMIN_ID):
        keyboard.append(["👥 Участники", "🎲 Жеребьевка"])
    
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    await update.message.reply_text(
        "Привет! Я бот Тайный Санта. 🎅\n\n"
        "Нажми кнопку ниже, чтобы принять участие.",
        reply_markup=get_main_keyboard(user_id)
    )

async def join(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    existing_user = db.get_user(user.id)
    
    if existing_user:
        await update.message.reply_text(
            f"Ты уже участвуешь! Твои пожелания:\n_{existing_user[3]}_\n\n"
            "Если хочешь изменить их, напиши новые пожелания сейчас. Если нет — напиши /cancel.",
            parse_mode='Markdown',
            reply_markup=ReplyKeyboardRemove()
        )
        return WISHLIST

    await update.message.reply_text(
        "Отлично! Напиши мне, что ты хочешь получить в подарок, "
        "а что точно дарить не стоит. \n\n"
        "Пример: 'Люблю книги про фантастику. Не люблю сладкое.'\n\n"
        "Напиши свой вишлист сейчас (можно прикрепить ОДНО фото с подписью):",
        reply_markup=ReplyKeyboardRemove()
    )
    return WISHLIST

async def save_wishlist(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    
    wishlist_text = update.message.text
    photo_id = None
    
    # Handle photo
    if update.message.photo:
        photo_id = update.message.photo[-1].file_id
        wishlist_text = update.message.caption
    
    if not wishlist_text and not photo_id:
        await update.message.reply_text("Пожалуйста, напиши текст или отправь фото.")
        return WISHLIST
    
    if not wishlist_text:
        wishlist_text = "[Фото без текста]"

    # Save to DB
    db.add_user(user.id, user.username, user.full_name, wishlist_text, photo_id)
    
    await update.message.reply_text(
        f"Записал! Твои пожелания сохранены!\n"
        f"Теперь жди, когда Санта распределит подарки!",
        reply_markup=get_main_keyboard(user.id)
    )
    return ConversationHandler.END

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    await update.message.reply_text(
        "Действие отменено.", 
        reply_markup=get_main_keyboard(user.id)
    )
    return ConversationHandler.END

async def run_santa(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    
    # Check if admin
    if str(user_id) != str(ADMIN_ID):
        await update.message.reply_text("Эта команда доступна только администратору.")
        return

    users = db.get_all_users() # List of tuples (id, username, fullname, wishlist)
    
    if len(users) < 2:
        await update.message.reply_text(f"Слишком мало участников ({len(users)}). Нужно минимум 2.")
        return

    # Shuffle Logic
    # We shuffle the list, then user[i] gives to user[i+1]
    participants = list(users)
    random.shuffle(participants)
    
    pairs = []
    count = len(participants)
    
    for i in range(count):
        giver = participants[i]
        receiver = participants[(i + 1) % count]
        
        # Save to DB
        db.set_target(giver[0], receiver[0])
        pairs.append((giver, receiver))

    # Send messages
    success_count = 0
    for giver, receiver in pairs:
        giver_id = giver[0]
        receiver_name = receiver[2]  # full_name
        receiver_wishlist = receiver[3]
        receiver_photo = receiver[4]
        
        msg = (
            f"🎅 Хо-хо-хо! Жеребьевка проведена!\n\n"
            f"Ты тайный санта для: **{receiver_name}**\n\n"
            f"🎁 Его/ее пожелания:\n{receiver_wishlist}"
        )
        
        try:
            if receiver_photo:
                await context.bot.send_photo(chat_id=giver_id, photo=receiver_photo, caption=msg, parse_mode='Markdown')
            else:
                await context.bot.send_message(chat_id=giver_id, text=msg, parse_mode='Markdown')
            success_count += 1
        except Exception as e:
            logging.error(f"Could not send message to {giver_id}: {e}")
    
    await update.message.reply_text(
        f"Распределение завершено! Сообщения отправлены {success_count} из {len(users)} участников."
    )

async def show_participants(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    
    # Check if admin
    if str(user_id) != str(ADMIN_ID):
        await update.message.reply_text("Эта команда доступна только администратору.")
        return
    
    users = db.get_all_users()
    if not users:
        await update.message.reply_text("Пока никто не зарегистрировался.")
        return
    
    msg = f"👥 Участники ({len(users)}):\n\n"
    for idx, user in enumerate(users, start=1):
        username = f"@{user[1]}" if user[1] else "Без юзернейма"
        msg += f"{idx}. {user[2]} ({username})\n"
    
    await update.message.reply_text(msg)

def main():
    if not TOKEN:
        print("Ошибка: Не задан BOT_TOKEN в файле .env")
        return

    application = ApplicationBuilder().token(TOKEN).build()

    # Conversation handler for registration
    conv_handler = ConversationHandler(
        entry_points=[
            CommandHandler('join', join),
            MessageHandler(filters.Regex("^Участвовать 🎁$"), join)
        ],
        states={
            WISHLIST: [MessageHandler((filters.TEXT | filters.PHOTO) & ~filters.COMMAND, save_wishlist)],
        },
        fallbacks=[CommandHandler('cancel', cancel)]
    )

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("run", run_santa))
    application.add_handler(MessageHandler(filters.Regex("^🎲 Жеребьевка$"), run_santa))
    
    application.add_handler(CommandHandler("stats", show_participants))
    application.add_handler(MessageHandler(filters.Regex("^👥 Участники$"), show_participants))
    
    application.add_handler(conv_handler)

    print("Бот запущен...")
    application.run_polling()

if __name__ == '__main__':
    main()

