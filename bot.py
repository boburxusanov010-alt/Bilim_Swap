from collections import defaultdict
from datetime import datetime, timedelta
import sqlite3
from telebot import TeleBot, types

TOKEN = "9257475124:AAGl53PJ1am63bBHfs-EbNzKIUTjjnOdfTA"
ADMIN_ID = 7525642998  # Asosiy admin ID raqami
LESSON_PRICE = 10      # Bitta qism/darslikni sotib olish narxi (tanga)

bot = TeleBot(TOKEN)

# Foydalanuvchilarning vaqtinchalik holatlari (states)
user_states = {}

# Har bir chat bo'yicha bot yuborgan xabarlar ID lari
bot_sent_messages = defaultdict(list)

# Oldindan belgilangan darslik kategoriyalari
CATEGORIES = {
    "💻 IT va Dasturlash": [
        "Python Darslari",
        "Web Dasturlash (HTML & CSS)",
        "JavaScript Asoslari",
        "Ma'lumotlar bazasi (SQL va SQLite)",
    ],
    "📐 Aniq fanlar": [
        "Fizika Asoslari",
        "Oliy Matematika",
        "Mantiqiy va Algoritmik Masalalar",
    ],
    "🌍 Tillar va Rivojlanish": [
        "Rus tili Grammatikasi",
        "Psixologiya Asoslari",
        "O'zbekiston tarixi",
    ],
}


def track_bot_message(msg):
    """Bot yuborgan xabarni ro'yxatga oladi."""
    if msg and getattr(msg, "chat", None) and getattr(msg, "message_id", None):
        bot_sent_messages[msg.chat.id].append(msg.message_id)
    return msg


def clear_bot_chat_history(chat_id):
    """Shu chatda bot yuborgan xabarlarni o'chirib tashlaydi."""
    msg_ids = bot_sent_messages.get(chat_id, [])
    for mid in list(set(msg_ids)):
        try:
            bot.delete_message(chat_id, mid)
        except Exception:
            pass
    bot_sent_messages[chat_id] = []


# --- BAZA BILAN ISHLASH ---
def init_db():
    conn = sqlite3.connect("bot_database.db")
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER UNIQUE,
            username TEXT,
            phone TEXT,
            full_name TEXT,
            tokens INTEGER DEFAULT 0,
            is_admin INTEGER DEFAULT 0,
            join_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("PRAGMA table_info(users)")
    columns = [col[1] for col in cursor.fetchall()]
    if "is_admin" not in columns:
        cursor.execute("ALTER TABLE users ADD COLUMN is_admin INTEGER DEFAULT 0")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS lessons (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            category TEXT DEFAULT 'Umumiy',
            lesson_type TEXT,
            video_file_id TEXT,
            duration INTEGER,
            status TEXT DEFAULT 'pending',
            upload_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("PRAGMA table_info(lessons)")
    lesson_columns = [col[1] for col in cursor.fetchall()]
    if "category" not in lesson_columns:
        cursor.execute("ALTER TABLE lessons ADD COLUMN category TEXT DEFAULT 'Umumiy'")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS purchases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            buyer_user_id INTEGER,
            lesson_id INTEGER,
            price INTEGER,
            bought_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.commit()
    conn.close()


init_db()


def ensure_user_db_id(user_id, username=None, full_name=None, is_admin_flag=0):
    """Foydalanuvchiga doimiy, qayta ishlatilmaydigan Baza ID biriktiradi va qaytaradi."""
    conn = sqlite3.connect("bot_database.db")
    cursor = conn.cursor()

    cursor.execute("SELECT id FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()

    if row:
        db_id = row[0]
        if username:
            cursor.execute(
                "UPDATE users SET username = ? WHERE user_id = ?",
                (username, user_id),
            )
        if is_admin_flag == 1:
            cursor.execute(
                "UPDATE users SET is_admin = 1 WHERE user_id = ?",
                (user_id,),
            )
        conn.commit()
        conn.close()
        return db_id

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    safe_name = full_name or "Noma'lum"
    cursor.execute(
        """
        INSERT INTO users (user_id, username, full_name, phone, tokens, is_admin, join_date)
        VALUES (?, ?, ?, 'Kiritilmagan', 0, ?, ?)
        """,
        (user_id, username, safe_name, is_admin_flag, now_str),
    )
    conn.commit()
    db_id = cursor.lastrowid
    conn.close()
    return db_id


def check_admin_exists():
    ensure_user_db_id(
        ADMIN_ID,
        username=None,
        full_name="Asosiy Admin",
        is_admin_flag=1,
    )
    conn = sqlite3.connect("bot_database.db")
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE users SET phone = COALESCE(NULLIF(phone, ''), '998000000000'), is_admin = 1 WHERE user_id = ?",
        (ADMIN_ID,),
    )
    conn.commit()
    conn.close()


check_admin_exists()


def is_admin(user_id):
    if user_id == ADMIN_ID:
        return True
    conn = sqlite3.connect("bot_database.db")
    cursor = conn.cursor()
    cursor.execute(
        "SELECT is_admin FROM users WHERE user_id = ?", (user_id,)
    )
    res = cursor.fetchone()
    conn.close()
    return bool(res and res[0] == 1)


def is_in_user_mode(user_id):
    return is_admin(user_id) and bool(
        user_states.get(user_id, {}).get("view_as_user")
    )


def has_admin_access(user_id):
    return is_admin(user_id) and not is_in_user_mode(user_id)


# --- VAZIYATGA QARAB ALOHIDA MENYULAR ---
def get_cancel_menu():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add(types.KeyboardButton("❌ Bekor qilish"))
    return markup


def get_home_menu():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add(types.KeyboardButton("🏠 Bosh sahifa"))
    return markup


def get_user_menu():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    btn1 = types.KeyboardButton("📁 Darslik yuklash")
    btn2 = types.KeyboardButton("🛒 Darslik sotib olish")
    btn3 = types.KeyboardButton("👤 Profilim")
    btn4 = types.KeyboardButton("▶️ Davom ettirish")
    btn5 = types.KeyboardButton("💬 Fikr-mulohaza")
    markup.row(btn1, btn2)
    markup.row(btn3, btn4)
    markup.row(btn5)
    return markup


def get_main_menu(user_id):
    if is_admin(user_id):
        if is_in_user_mode(user_id):
            markup = get_user_menu()
            markup.row(types.KeyboardButton("👑 Admin panelga qaytish"))
            return markup
        markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
        btn1 = types.KeyboardButton("👥 Foydalanuvchilar ro'yxati")
        btn2 = types.KeyboardButton("💰 Tanga sovg'a")
        btn3 = types.KeyboardButton("➕ Yangi admin qo'shish")
        btn4 = types.KeyboardButton("🏆 Reyting")
        btn5 = types.KeyboardButton("🚪 Admin paneldan chiqish")
        markup.row(btn1, btn2)
        markup.row(btn3, btn4)
        markup.row(btn5)
        return markup
    return get_user_menu()


def reset_to_home(user_id, chat_id, custom_text=None, clean_chat=False):
    if clean_chat:
        clear_bot_chat_history(chat_id)
    if has_admin_access(user_id):
        user_states[user_id] = {"state": "admin_menu", "view_as_user": False}
        msg = custom_text or "🏠 Admin bosh sahifasiga qaytdingiz."
    else:
        view_as_user = is_in_user_mode(user_id)
        user_states[user_id] = {"state": "main_menu", "view_as_user": view_as_user}
        msg = custom_text or "🏠 Bosh sahifaga qaytdingiz."
    track_bot_message(bot.send_message(chat_id, msg, reply_markup=get_main_menu(user_id)))


# --- BEKOR QILISH VA BOSH SAHIFA TUGMALARI ---
@bot.message_handler(
    func=lambda message: message.text in ["❌ Bekor qilish", "🏠 Bosh sahifa"]
)
def handle_cancel_or_home(message):
    user_id = message.from_user.id
    if message.text == "❌ Bekor qilish":
        reset_to_home(
            user_id,
            message.chat.id,
            "❌ Amal bekor qilindi. Asosiy menyu:",
            clean_chat=True,
        )
    else:
        reset_to_home(
            user_id,
            message.chat.id,
            "🏠 Bosh sahifaga xush kelibsiz!",
            clean_chat=True,
        )


# --- /START VA RO'YXATDAN O'TISH ---
@bot.message_handler(commands=["start"])
def send_welcome(message):
    user_id = message.from_user.id
    username = message.from_user.username
    full_name_tg = message.from_user.full_name or "Noma'lum"

    conn = sqlite3.connect("bot_database.db")
    cursor = conn.cursor()
    cursor.execute("SELECT id, phone FROM users WHERE user_id = ?", (user_id,))
    existing = cursor.fetchone()
    conn.close()

    is_new_user = existing is None
    admin_flag = 1 if is_admin(user_id) else 0
    assigned_id = ensure_user_db_id(
        user_id,
        username=username,
        full_name=full_name_tg,
        is_admin_flag=admin_flag,
    )

    if is_admin(user_id):
        user_states[user_id] = {"state": "admin_menu", "view_as_user": False}
        track_bot_message(
            bot.send_message(
                message.chat.id,
                f"Assalomu alaykum, Admin! Xush kelibsiz.\n🆔 Sizning Baza ID raqamingiz: #{assigned_id}",
                reply_markup=get_main_menu(user_id),
            )
        )
        return

    if is_new_user:
        uname_display = f"@{username}" if username else "Mavjud emas"
        admin_msg = (
            f"🔔 Botga yangi foydalanuvchi kirdi!\n\n"
            f"🆔 Baza ID: #{assigned_id} (Telegram ID: {user_id})\n"
            f"👤 Ism: {full_name_tg}\n"
            f"🔗 Username: {uname_display}"
        )
        try:
            bot.send_message(ADMIN_ID, admin_msg)
        except Exception as e:
            print(f"Adminga xabar yuborishda xatolik: {e}")

    phone_val = existing[1] if existing else "Kiritilmagan"

    if not phone_val or phone_val == "Kiritilmagan":
        user_states[user_id] = {"state": "waiting_for_phone"}
        markup = types.ReplyKeyboardMarkup(
            resize_keyboard=True, one_time_keyboard=True
        )
        btn_contact = types.KeyboardButton(
            "📞 Telefon raqamni yuborish", request_contact=True
        )
        markup.add(btn_contact)

        track_bot_message(
            bot.send_message(
                message.chat.id,
                f"Assalomu alaykum! Bilim Swap platformasiga xush kelibsiz. 🚀\n"
                f"🆔 Sizning doimiy ID raqamingiz: #{assigned_id}\n\n"
                f"Ro'yxatdan o'tishni yakunlash uchun pastdagi '📞 Telefon raqamni yuborish' tugmasini bosing:",
                reply_markup=markup,
            )
        )
    else:
        user_states[user_id] = {"state": "main_menu"}
        track_bot_message(
            bot.send_message(
                message.chat.id,
                f"Siz allaqachon ro'yxatdan o'tgansiz (🆔 ID: #{assigned_id}). Kerakli bo'limni tanlang:",
                reply_markup=get_main_menu(user_id),
            )
        )


# --- TELEFON VA F.I.SH QABUL QILISH ---
@bot.message_handler(
    content_types=["text", "contact"],
    func=lambda message: message.from_user.id in user_states
    and user_states[message.from_user.id].get("state")
    in ["waiting_for_phone", "waiting_for_fullname"],
)
def handle_registration(message):
    user_id = message.from_user.id
    state_data = user_states.get(user_id, {})
    current_state = state_data.get("state")

    if current_state == "waiting_for_phone":
        phone = None
        if message.contact:
            phone = message.contact.phone_number
        else:
            markup = types.ReplyKeyboardMarkup(
                resize_keyboard=True, one_time_keyboard=True
            )
            btn_contact = types.KeyboardButton(
                "📞 Telefon raqamni yuborish", request_contact=True
            )
            markup.add(btn_contact)
            track_bot_message(
                bot.send_message(
                    message.chat.id,
                    "Iltimos, faqat pastdagi '📞 Telefon raqamni yuborish' tugmasini bosing!",
                    reply_markup=markup,
                )
            )
            return

        if phone:
            user_states[user_id] = {"state": "waiting_for_fullname", "phone": phone}
            track_bot_message(
                bot.send_message(
                    message.chat.id,
                    "Rahmat! 📱\nEndi to'liq Familiya, Ism va Sharifingizni kiriting:",
                    reply_markup=get_cancel_menu(),
                )
            )

    elif current_state == "waiting_for_fullname":
        raw_name = message.text.strip()
        full_name = raw_name.title()

        phone = state_data.get("phone")
        username = message.from_user.username

        assigned_id = ensure_user_db_id(
            user_id, username=username, full_name=full_name
        )

        conn = sqlite3.connect("bot_database.db")
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE users SET phone = ?, full_name = ?, username = ? WHERE user_id = ?",
            (phone, full_name, username, user_id),
        )
        conn.commit()
        conn.close()

        user_states[user_id] = {"state": "main_menu"}

        track_bot_message(
            bot.send_message(
                message.chat.id,
                f"🎉 Tabriklaymiz, muvaffaqiyatli ro'yxatdan o'tdingiz!\n\n🆔 Sizning ID raqamingiz: #{assigned_id}\nF.I.Sh: {full_name}\nTel: {phone}",
                reply_markup=get_main_menu(user_id),
            )
        )

        uname_display = f"@{username}" if username else "Mavjud emas"
        admin_msg = (
            f"🔔 Foydalanuvchi ma'lumotlarini to'ldirdi!\n\n"
            f"🆔 ID: #{assigned_id} (Telegram ID: {user_id})\n"
            f"👤 F.I.Sh: {full_name}\n"
            f"📞 Tel: {phone}\n"
            f"🔗 Username: {uname_display}"
        )
        try:
            bot.send_message(ADMIN_ID, admin_msg)
        except Exception as e:
            print(f"Adminga xabar yuborishda xatolik: {e}")


# --- ADMIN PANELGA QAYTISH ---
@bot.message_handler(
    func=lambda message: is_admin(message.from_user.id)
    and message.text == "👑 Admin panelga qaytish"
)
def return_to_admin_panel(message):
    user_id = message.from_user.id
    assigned_id = ensure_user_db_id(
        user_id,
        username=message.from_user.username,
        full_name=message.from_user.full_name,
        is_admin_flag=1,
    )
    user_states[user_id] = {"state": "admin_menu", "view_as_user": False}
    track_bot_message(
        bot.send_message(
            message.chat.id,
            f"👑 Admin panelga qaytdingiz! (🆔 Baza ID: #{assigned_id})",
            reply_markup=get_main_menu(user_id),
        )
    )


# --- ADMIN PANEL TUGMALARI VA AMALLARI ---
@bot.message_handler(
    func=lambda message: has_admin_access(message.from_user.id)
    and message.text
    in [
        "👥 Foydalanuvchilar ro'yxati",
        "💰 Tanga sovg'a",
        "➕ Yangi admin qo'shish",
        "🏆 Reyting",
        "🚪 Admin paneldan chiqish",
    ]
)
def handle_admin_menu(message):
    user_id = message.from_user.id
    text = message.text

    if text == "🚪 Admin paneldan chiqish":
        user_states[user_id] = {"state": "main_menu", "view_as_user": True}
        track_bot_message(
            bot.send_message(
                message.chat.id,
                "🚪 Siz admin paneldan chiqdingiz va oddiy foydalanuvchi menyusiga o'tdingiz.\n\nAdmin panelga qaytish uchun '👑 Admin panelga qaytish' tugmasini bosing yoki /start buyrug'ini yuboring.",
                reply_markup=get_main_menu(user_id),
            )
        )
        return

    if text == "👥 Foydalanuvchilar ro'yxati":
        conn = sqlite3.connect("bot_database.db")
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, user_id, full_name, phone, tokens, username, join_date, is_admin FROM users ORDER BY id ASC"
        )
        users = cursor.fetchall()
        conn.close()

        if not users:
            track_bot_message(
                bot.send_message(
                    message.chat.id,
                    "Hozircha botga kirgan foydalanuvchilar yo'q.",
                    reply_markup=get_main_menu(user_id),
                )
            )
            return

        header = f"📋 Barcha foydalanuvchilar ro'yxati (Jami: {len(users)} ta):\n\n"
        current_chunk = header

        for idx, u in enumerate(users, start=1):
            uid, tg_uid, name, phone, tokens, uname, j_date, adm_flag = u
            uname_str = f"@{uname}" if uname else "Yo'q"
            role_str = "👑 Admin" if adm_flag == 1 else "👤 Foydalanuvchi"
            entry = (
                f"{idx}. Baza ID: #{uid} | TG ID: {tg_uid} ({role_str})\n"
                f"   👤 F.I.Sh: {name or 'Noma’lum'}\n"
                f"   📞 Tel: {phone or 'Kiritilmagan'}\n"
                f"   🔗 Username: {uname_str}\n"
                f"   💰 Tangalar: {tokens} ta | 📅 Sana: {j_date or 'Noma’lum'}\n"
                f"-----------------------------------\n"
            )

            if len(current_chunk) + len(entry) > 3500:
                track_bot_message(bot.send_message(message.chat.id, current_chunk))
                current_chunk = entry
            else:
                current_chunk += entry

        if current_chunk:
            track_bot_message(
                bot.send_message(
                    message.chat.id,
                    current_chunk,
                    reply_markup=get_main_menu(user_id),
                )
            )

    elif text == "💰 Tanga sovg'a":
        user_states[user_id] = {
            "state": "waiting_for_gift_info",
            "view_as_user": False,
        }
        track_bot_message(
            bot.send_message(
                message.chat.id,
                "Foydalanuvchiga tanga sovg'a qilish uchun quyidagi formatda yuboring:\n\n[Baza ID] [Tanga miqdori]\nMasalan: 1 50",
                reply_markup=get_cancel_menu(),
            )
        )

    elif text == "➕ Yangi admin qo'shish":
        user_states[user_id] = {
            "state": "waiting_for_new_admin_id",
            "view_as_user": False,
        }
        track_bot_message(
            bot.send_message(
                message.chat.id,
                "Yangi admin qilmoqchi bo'lgan foydalanuvchining Telegram ID raqamini yuboring:",
                reply_markup=get_cancel_menu(),
            )
        )

    elif text == "🏆 Reyting":
        one_week_ago = (datetime.now() - timedelta(days=7)).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
        conn = sqlite3.connect("bot_database.db")
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT u.full_name, COUNT(l.id) as cnt 
            FROM lessons l 
            JOIN users u ON l.user_id = u.user_id 
            WHERE l.upload_date >= ? AND l.status = 'approved'
            GROUP BY l.user_id 
            ORDER BY cnt DESC LIMIT 10
        """,
            (one_week_ago,),
        )
        top_users = cursor.fetchall()
        conn.close()

        if not top_users:
            track_bot_message(
                bot.send_message(
                    message.chat.id,
                    "🏆 Oxirgi 1 hafta ichida tasdiqlangan darsliklar mavjud emas.",
                    reply_markup=get_main_menu(user_id),
                )
            )
            return

        rating_text = "🏆 Haftalik eng faol darslik yuklovchilar reytingi:\n\n"
        for idx, tu in enumerate(top_users, 1):
            name, count = tu
            rating_text += f"{idx}. {name} — {count} ta video\n"

        track_bot_message(
            bot.send_message(
                message.chat.id,
                rating_text,
                reply_markup=get_main_menu(user_id),
            )
        )


# --- ADMIN INPUTLARINI QABUL QILISH ---
@bot.message_handler(
    func=lambda message: has_admin_access(message.from_user.id)
    and message.from_user.id in user_states
    and user_states[message.from_user.id].get("state")
    in [
        "waiting_for_gift_info",
        "waiting_for_new_admin_id",
        "waiting_for_token_amount",
    ]
)
def handle_admin_inputs(message):
    user_id = message.from_user.id
    state_data = user_states.get(user_id, {})
    state = state_data.get("state")
    text = message.text.strip()

    conn = sqlite3.connect("bot_database.db")
    cursor = conn.cursor()

    if state == "waiting_for_gift_info":
        try:
            parts = text.split()
            target_db_id = int(parts[0])
            amount = int(parts[1])

            cursor.execute(
                "SELECT user_id FROM users WHERE id = ?", (target_db_id,)
            )
            target = cursor.fetchone()
            if not target:
                track_bot_message(
                    bot.send_message(
                        message.chat.id,
                        "❌ Bunday Baza ID raqamli foydalanuvchi topilmadi.",
                        reply_markup=get_cancel_menu(),
                    )
                )
                conn.close()
                return

            tg_user_id = target[0]
            cursor.execute(
                "UPDATE users SET tokens = tokens + ? WHERE user_id = ?",
                (amount, tg_user_id),
            )
            conn.commit()
            conn.close()

            track_bot_message(
                bot.send_message(
                    message.chat.id,
                    f"✅ Muvaffaqiyatli! #{target_db_id} Baza ID egasiga {amount} ta tanga sovg'a qilindi.",
                    reply_markup=get_main_menu(user_id),
                )
            )
            try:
                bot.send_message(
                    tg_user_id,
                    f"🎁 Admin tomonidan sizga {amount} ta tanga sovg'a qilindi! 💰",
                )
            except Exception:
                pass

            user_states[user_id] = {"state": "admin_menu", "view_as_user": False}
        except Exception:
            track_bot_message(
                bot.send_message(
                    message.chat.id,
                    "❌ Xato format! Qaytadan kiriting (Masalan: 1 50)",
                    reply_markup=get_cancel_menu(),
                )
            )
            conn.close()

    elif state == "waiting_for_new_admin_id":
        conn.close()
        try:
            new_admin_tg_id = int(text)
            assigned_admin_db_id = ensure_user_db_id(
                new_admin_tg_id, is_admin_flag=1
            )

            track_bot_message(
                bot.send_message(
                    message.chat.id,
                    f"✅ Telegram ID: {new_admin_tg_id} (🆔 Baza ID: #{assigned_admin_db_id}) bo'lgan foydalanuvchi muvaffaqiyatli admin qilindi!",
                    reply_markup=get_main_menu(user_id),
                )
            )
            user_states[user_id] = {"state": "admin_menu", "view_as_user": False}
        except Exception:
            track_bot_message(
                bot.send_message(
                    message.chat.id,
                    "❌ Xatolik yuz berdi. To'g'ri Telegram ID kiriting.",
                    reply_markup=get_cancel_menu(),
                )
            )

    elif state == "waiting_for_token_amount":
        try:
            tokens_to_add = int(text)
            lesson_id = state_data.get("lesson_id")
            target_user_id = state_data.get("target_user_id")

            cursor.execute(
                "UPDATE lessons SET status = 'approved' WHERE id = ?",
                (lesson_id,),
            )
            cursor.execute(
                "UPDATE users SET tokens = tokens + ? WHERE user_id = ?",
                (tokens_to_add, target_user_id),
            )
            conn.commit()

            cursor.execute(
                "SELECT tokens FROM users WHERE user_id = ?", (target_user_id,)
            )
            new_tokens = cursor.fetchone()[0]
            conn.close()

            track_bot_message(
                bot.send_message(
                    message.chat.id,
                    f"✅ Video muvaffaqiyatli tasdiqlandi va foydalanuvchiga {tokens_to_add} ta tanga berildi!",
                    reply_markup=get_main_menu(user_id),
                )
            )

            try:
                bot.send_message(
                    target_user_id,
                    f"🎉 Siz yuborgan video darslik Admin tomonidan tasdiqlandi va hisobingizga {tokens_to_add} ta tanga qo'shildi! 💰\nJami tangalaringiz: {new_tokens} ta",
                )
            except Exception:
                pass

            user_states[user_id] = {"state": "admin_menu", "view_as_user": False}
        except ValueError:
            track_bot_message(
                bot.send_message(
                    message.chat.id,
                    "❌ Iltimos, faqat raqam kiriting (masalan: 10):",
                    reply_markup=get_cancel_menu(),
                )
            )
            conn.close()


# --- FOYDALANUVCHI MENYUSI ---
@bot.message_handler(
    func=lambda message: not has_admin_access(message.from_user.id)
    and message.text
    in [
        "📁 Darslik yuklash",
        "🛒 Darslik sotib olish",
        "👤 Profilim",
        "▶️ Davom ettirish",
        "💬 Fikr-mulohaza",
    ]
)
def handle_user_menu(message):
    user_id = message.from_user.id
    text = message.text
    view_as_user = is_in_user_mode(user_id)

    assigned_id = ensure_user_db_id(
        user_id,
        username=message.from_user.username,
        full_name=message.from_user.full_name,
        is_admin_flag=1 if is_admin(user_id) else 0,
    )

    if text == "📁 Darslik yuklash":
        markup = types.InlineKeyboardMarkup()
        for cat_name in CATEGORIES.keys():
            markup.add(
                types.InlineKeyboardButton(
                    cat_name, callback_data=f"upload_cat_{cat_name}"
                )
            )
        track_bot_message(
            bot.send_message(
                message.chat.id,
                "📁 Yuklamoqchi bo'lgan darsligingiz uchun kategoriyani tanlang:",
                reply_markup=get_cancel_menu(),
            )
        )
        track_bot_message(
            bot.send_message(
                message.chat.id,
                "Yo'nalishni tanlang:",
                reply_markup=markup,
            )
        )

    elif text == "👤 Profilim":
        conn = sqlite3.connect("bot_database.db")
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, full_name, phone, tokens FROM users WHERE user_id = ?",
            (user_id,),
        )
        user = cursor.fetchone()
        cursor.execute(
            "SELECT COUNT(*) FROM lessons WHERE user_id = ? AND status = 'approved'",
            (user_id,),
        )
        lesson_count = cursor.fetchone()[0]
        cursor.execute(
            "SELECT COUNT(*) FROM purchases WHERE buyer_user_id = ?",
            (user_id,),
        )
        bought_count = cursor.fetchone()[0]
        conn.close()

        u_id = user[0] if user else assigned_id
        f_name = user[1] if user else (message.from_user.full_name or "Noma'lum")
        phone = user[2] if user else "Kiritilmagan"
        tokens = user[3] if user else 0

        profile_text = (
            f"👤 Profil ma'lumotlari:\n\n"
            f"🆔 ID raqam: #{u_id}\n"
            f"🔸 F.I.Sh: {f_name}\n"
            f"📞 Telefon raqam: {phone}\n"
            f"💰 Balansdagi tangalar: {tokens} ta\n"
            f"📚 Tasdiqlangan darsliklar soni: {lesson_count} ta\n"
            f"🛒 Sotib olingan darsliklar: {bought_count} ta"
        )
        track_bot_message(
            bot.send_message(
                message.chat.id,
                profile_text,
                reply_markup=get_main_menu(user_id),
            )
        )

    elif text == "💬 Fikr-mulohaza":
        user_states[user_id] = {
            "state": "waiting_for_feedback",
            "view_as_user": view_as_user,
        }
        track_bot_message(
            bot.send_message(
                message.chat.id,
                "💬 Fikr-mulohaza, botdagi kamchiliklar yoki qo'shilishi kerak bo'lgan yangiliklar haqida yozib qoldiring.\n\nXabaringiz adminga yuboriladi:",
                reply_markup=get_cancel_menu(),
            )
        )

    elif text == "🛒 Darslik sotib olish":
        conn = sqlite3.connect("bot_database.db")
        cursor = conn.cursor()
        cursor.execute("SELECT tokens FROM users WHERE user_id = ?", (user_id,))
        bal_row = cursor.fetchone()
        user_tokens = bal_row[0] if bal_row else 0
        conn.close()

        markup = types.InlineKeyboardMarkup()
        for cat_name in CATEGORIES.keys():
            markup.add(
                types.InlineKeyboardButton(
                    cat_name, callback_data=f"buy_cat_{cat_name}"
                )
            )
        track_bot_message(
            bot.send_message(
                message.chat.id,
                f"🛒 Qaysi yo'nalishdagi darslikni sotib olmoqchisiz?\n💰 Sizning balansingiz: {user_tokens} ta tanga | 🏷 Narx: {LESSON_PRICE} tanga",
                reply_markup=get_home_menu(),
            )
        )
        track_bot_message(
            bot.send_message(
                message.chat.id,
                "Kategoriyani tanlang:",
                reply_markup=markup,
            )
        )

    elif text == "▶️ Davom ettirish":
        conn = sqlite3.connect("bot_database.db")
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT lesson_type, COALESCE(NULLIF(category, ''), 'Umumiy')
            FROM lessons
            WHERE user_id = ?
            GROUP BY lesson_type
            ORDER BY MAX(id) DESC
            """,
            (user_id,),
        )
        user_lessons = cursor.fetchall()
        conn.close()

        if not user_lessons:
            track_bot_message(
                bot.send_message(
                    message.chat.id,
                    "Siz hali birorta darslik kiritmagansiz. Davom ettirish uchun avval '📁 Darslik yuklash' orqali darslik qo'shing.",
                    reply_markup=get_main_menu(user_id),
                )
            )
            return

        markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
        for lesson_name, _ in user_lessons:
            markup.add(types.KeyboardButton(f"📖 {lesson_name}"))
        markup.add(types.KeyboardButton("❌ Bekor qilish"))

        user_states[user_id] = {
            "state": "choosing_continuation_lesson",
            "view_as_user": view_as_user,
        }
        track_bot_message(
            bot.send_message(
                message.chat.id,
                "▶️ Davom ettirmoqchi bo'lgan darsligingizni pastdagi tugmalardan tanlang:",
                reply_markup=markup,
            )
        )


# --- FIKR-MULOHAZA QABUL QILISH ---
@bot.message_handler(
    content_types=["text"],
    func=lambda message: not has_admin_access(message.from_user.id)
    and message.from_user.id in user_states
    and user_states[message.from_user.id].get("state") == "waiting_for_feedback"
    and message.text
    not in ["📹 Video yuklash", "❌ Bekor qilish", "🏠 Bosh sahifa", "👑 Admin panelga qaytish"],
)
def handle_feedback_text(message):
    user_id = message.from_user.id
    feedback_text = message.text.strip()
    view_as_user = is_in_user_mode(user_id)

    if not feedback_text:
        track_bot_message(
            bot.send_message(
                message.chat.id,
                "❌ Iltimos, bo'sh matn yubormang. Fikr-mulohazangizni yozing:",
                reply_markup=get_cancel_menu(),
            )
        )
        return

    f_name = message.from_user.full_name or "Noma'lum"
    uname = message.from_user.username
    u_db_id = ensure_user_db_id(user_id, username=uname, full_name=f_name)

    conn = sqlite3.connect("bot_database.db")
    cursor = conn.cursor()
    cursor.execute(
        "SELECT full_name, phone, username FROM users WHERE user_id = ?",
        (user_id,),
    )
    user_info = cursor.fetchone()
    conn.close()

    if user_info and user_info[0]:
        f_name = user_info[0]
    phone = user_info[1] if user_info and user_info[1] else "Kiritilmagan"
    uname = user_info[2] if user_info and user_info[2] else uname

    uname_str = f"@{uname}" if uname else "Mavjud emas"
    admin_feedback_msg = (
        f"💬 Yangi fikr-mulohaza / taklif!\n\n"
        f"🆔 Baza ID: #{u_db_id} | TG ID: {user_id}\n"
        f"👤 F.I.Sh: {f_name}\n"
        f"📞 Tel: {phone}\n"
        f"🔗 Username: {uname_str}\n\n"
        f"📝 Xabar matni:\n{feedback_text}"
    )

    try:
        bot.send_message(ADMIN_ID, admin_feedback_msg)
        user_states[user_id] = {
            "state": "main_menu",
            "view_as_user": view_as_user,
        }
        track_bot_message(
            bot.send_message(
                message.chat.id,
                "✅ Fikr-mulohazangiz adminga yuborildi! E'tiboringiz va taklifingiz uchun rahmat.",
                reply_markup=get_main_menu(user_id),
            )
        )
    except Exception as e:
        print(f"Adminga fikr-mulohaza yuborishda xatolik: {e}")
        track_bot_message(
            bot.send_message(
                message.chat.id,
                "❌ Xabarni yuborishda vaqtincha xatolik yuz berdi. Iltimos, keyinroq qayta urinib ko'ring.",
                reply_markup=get_main_menu(user_id),
            )
        )


# --- CALLBACKLAR ---
@bot.callback_query_handler(func=lambda call: True)
def handle_callbacks(call):
    user_id = call.from_user.id
    data = call.data
    view_as_user = is_in_user_mode(user_id)

    ensure_user_db_id(
        user_id,
        username=call.from_user.username,
        full_name=call.from_user.full_name,
        is_admin_flag=1 if is_admin(user_id) else 0,
    )

    if data.startswith("upload_cat_"):
        cat_name = data.replace("upload_cat_", "")
        user_states[user_id] = {
            "state": "waiting_for_lesson_type",
            "category": cat_name,
            "is_continuation": False,
            "view_as_user": view_as_user,
        }
        bot.answer_callback_query(call.id)
        bot.edit_message_text(
            f"📁 Kategoriya: {cat_name}.\n\nFandan darslik nomini kiriting (masalan: Python Darslari):",
            call.message.chat.id,
            call.message.message_id,
        )
        track_bot_message(
            bot.send_message(
                call.message.chat.id,
                "✍️ Darslik nomini yozing yoki bekor qiling:",
                reply_markup=get_cancel_menu(),
            )
        )

    elif data.startswith("buy_cat_"):
        cat_name = data.replace("buy_cat_", "")
        conn = sqlite3.connect("bot_database.db")
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT MIN(l.id) AS first_lesson_id, l.lesson_type
            FROM lessons l
            WHERE l.status = 'approved'
              AND l.user_id != ?
              AND (l.category = ? OR l.category IS NULL OR l.category = 'Umumiy')
            GROUP BY l.user_id, l.lesson_type
            ORDER BY first_lesson_id DESC
            LIMIT 20
            """,
            (user_id, cat_name),
        )
        lessons = cursor.fetchall()
        conn.close()

        bot.answer_callback_query(call.id)

        if not lessons:
            bot.edit_message_text(
                f"🛒 {cat_name} yo'nalishida hozircha tasdiqlangan darsliklar yo'q.",
                call.message.chat.id,
                call.message.message_id,
            )
            track_bot_message(
                bot.send_message(
                    call.message.chat.id,
                    "🏠 Bosh sahifaga qaytishingiz mumkin:",
                    reply_markup=get_home_menu(),
                )
            )
            return

        markup = types.InlineKeyboardMarkup()
        for first_id, l_type in lessons:
            markup.add(
                types.InlineKeyboardButton(
                    f"📚 {l_type}", callback_data=f"confirm_buy_{first_id}"
                )
            )

        bot.edit_message_text(
            f"🛒 {cat_name} — mavjud darsliklar ({LESSON_PRICE} tanga / qism):\nSotib olmoqchi bo'lgan darslikni tanlang:",
            call.message.chat.id,
            call.message.message_id,
            reply_markup=markup,
        )

    elif data.startswith("confirm_buy_"):
        lesson_id = int(data.replace("confirm_buy_", ""))
        conn = sqlite3.connect("bot_database.db")
        cursor = conn.cursor()

        cursor.execute(
            """
            SELECT lesson_type, video_file_id, duration, status, user_id
            FROM lessons
            WHERE id = ?
            """,
            (lesson_id,),
        )
        lesson_row = cursor.fetchone()

        if not lesson_row or lesson_row[3] != "approved":
            conn.close()
            bot.answer_callback_query(
                call.id, "❌ Bu darslik topilmadi yoki hali tasdiqlanmagan.", show_alert=True
            )
            return

        l_type, file_id, dur, _, author_tg_id = lesson_row

        if author_tg_id == user_id:
            conn.close()
            bot.answer_callback_query(
                call.id, "❌ O'zingiz yuklagan darslikni sotib olmaysiz.", show_alert=True
            )
            return

        cursor.execute("SELECT tokens FROM users WHERE user_id = ?", (user_id,))
        buyer_row = cursor.fetchone()
        buyer_tokens = buyer_row[0] if buyer_row else 0

        if buyer_tokens < LESSON_PRICE:
            conn.close()
            bot.answer_callback_query(
                call.id,
                f"❌ Tangangiz yetarli emas! Kerak: {LESSON_PRICE}, sizda: {buyer_tokens}",
                show_alert=True,
            )
            return

        cursor.execute(
            "UPDATE users SET tokens = tokens - ? WHERE user_id = ?",
            (LESSON_PRICE, user_id),
        )
        cursor.execute(
            """
            INSERT INTO purchases (buyer_user_id, lesson_id, price)
            VALUES (?, ?, ?)
            """,
            (user_id, lesson_id, LESSON_PRICE),
        )
        conn.commit()
        cursor.execute("SELECT tokens FROM users WHERE user_id = ?", (user_id,))
        rem_tokens = cursor.fetchone()[0]

        cursor.execute(
            """
            SELECT id, video_file_id, duration
            FROM lessons
            WHERE user_id = ? AND lesson_type = ? AND status = 'approved'
            ORDER BY id ASC
            """,
            (author_tg_id, l_type),
        )
        parts = cursor.fetchall()
        total_parts = len(parts)
        part_index = next((idx for idx, p in enumerate(parts) if p[0] == lesson_id), 0)
        part_num = part_index + 1
        conn.close()

        bot.answer_callback_query(call.id, f"✅ {part_num}-qism sotib olindi!")

        has_next = (part_index + 1) < total_parts
        video_markup = types.InlineKeyboardMarkup()
        if has_next:
            next_lesson_id = parts[part_index + 1][0]
            video_markup.add(
                types.InlineKeyboardButton(
                    "▶️ Davomini ko'rish", callback_data=f"next_part_{next_lesson_id}"
                )
            )

        mins = (dur or 0) // 60
        secs = (dur or 0) % 60
        caption = (
            f"📚 {l_type} — {part_num}-qism\n"
            f"⏱ Davomiyligi: {mins} min {secs} sek\n"
            f"💰 Yechildi: {LESSON_PRICE} tanga (Qolgan balans: {rem_tokens} ta)"
        )
        track_bot_message(
            bot.send_video(
                call.message.chat.id,
                file_id,
                caption=caption,
                reply_markup=video_markup if has_next else None,
            )
        )

    elif data.startswith("next_part_"):
        next_lesson_id = int(data.replace("next_part_", ""))
        conn = sqlite3.connect("bot_database.db")
        cursor = conn.cursor()

        cursor.execute(
            """
            SELECT lesson_type, video_file_id, duration, status, user_id
            FROM lessons
            WHERE id = ?
            """,
            (next_lesson_id,),
        )
        lesson_row = cursor.fetchone()

        if not lesson_row or lesson_row[3] != "approved":
            conn.close()
            bot.answer_callback_query(
                call.id, "❌ Keyingi qism topilmadi yoki hali tasdiqlanmagan.", show_alert=True
            )
            return

        l_type, file_id, dur, _, author_tg_id = lesson_row

        cursor.execute("SELECT tokens FROM users WHERE user_id = ?", (user_id,))
        buyer_row = cursor.fetchone()
        buyer_tokens = buyer_row[0] if buyer_row else 0

        if buyer_tokens < LESSON_PRICE:
            conn.close()
            bot.answer_callback_query(
                call.id,
                f"❌ Keyingi qismni sotib olish uchun {LESSON_PRICE} tanga kerak (sizda: {buyer_tokens} ta).",
                show_alert=True,
            )
            return

        cursor.execute(
            "UPDATE users SET tokens = tokens - ? WHERE user_id = ?",
            (LESSON_PRICE, user_id),
        )
        cursor.execute(
            """
            INSERT INTO purchases (buyer_user_id, lesson_id, price)
            VALUES (?, ?, ?)
            """,
            (user_id, next_lesson_id, LESSON_PRICE),
        )
        conn.commit()
        cursor.execute("SELECT tokens FROM users WHERE user_id = ?", (user_id,))
        rem_tokens = cursor.fetchone()[0]

        cursor.execute(
            """
            SELECT id, video_file_id, duration
            FROM lessons
            WHERE user_id = ? AND lesson_type = ? AND status = 'approved'
            ORDER BY id ASC
            """,
            (author_tg_id, l_type),
        )
        parts = cursor.fetchall()
        total_parts = len(parts)
        part_index = next((idx for idx, p in enumerate(parts) if p[0] == next_lesson_id), 0)
        part_num = part_index + 1
        conn.close()

        bot.answer_callback_query(call.id, f"✅ {part_num}-qism sotib olindi!")

        has_next = (part_index + 1) < total_parts
        video_markup = types.InlineKeyboardMarkup()
        if has_next:
            following_lesson_id = parts[part_index + 1][0]
            video_markup.add(
                types.InlineKeyboardButton(
                    "▶️ Davomini ko'rish", callback_data=f"next_part_{following_lesson_id}"
                )
            )

        mins = (dur or 0) // 60
        secs = (dur or 0) % 60
        caption = (
            f"📚 {l_type} — {part_num}-qism\n"
            f"⏱ Davomiyligi: {mins} min {secs} sek\n"
            f"💰 Yechildi: {LESSON_PRICE} tanga (Qolgan balans: {rem_tokens} ta)"
        )
        track_bot_message(
            bot.send_video(
                call.message.chat.id,
                file_id,
                caption=caption,
                reply_markup=video_markup if has_next else None,
            )
        )

    elif data.startswith("approve_lesson_"):
        if not is_admin(user_id):
            bot.answer_callback_query(call.id, "Sizda bu huquq yo'q!")
            return

        parts = data.split("_")
        lesson_id = int(parts[2])
        target_user_id = int(parts[3])

        user_states[user_id] = {
            "state": "waiting_for_token_amount",
            "lesson_id": lesson_id,
            "target_user_id": target_user_id,
            "view_as_user": False,
        }
        bot.answer_callback_query(call.id)
        track_bot_message(
            bot.send_message(
                call.message.chat.id,
                "💰 Ushbu videoga beriladigan tanga miqdorini raqam ko'rinishida yuboring (masalan: 10):",
                reply_markup=get_cancel_menu(),
            )
        )


# --- DARS NOMI, DAVOM ETTIRISH VA VIDEO QABUL QILISH ---
@bot.message_handler(
    func=lambda message: not has_admin_access(message.from_user.id)
    and message.from_user.id in user_states
    and user_states[message.from_user.id].get("state")
    == "choosing_continuation_lesson"
)
def handle_continuation_lesson_choice(message):
    user_id = message.from_user.id
    raw_text = (message.text or "").strip()
    selected_lesson = raw_text[2:].strip() if raw_text.startswith("📖 ") else raw_text

    conn = sqlite3.connect("bot_database.db")
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT COALESCE(NULLIF(category, ''), 'Umumiy')
        FROM lessons
        WHERE user_id = ? AND lesson_type = ?
        ORDER BY id DESC LIMIT 1
        """,
        (user_id, selected_lesson),
    )
    row = cursor.fetchone()
    conn.close()

    if not row:
        track_bot_message(
            bot.send_message(
                message.chat.id,
                "❌ Iltimos, ro'yxatdagi darslik tugmalaridan birini tanlang yoki '❌ Bekor qilish' tugmasini bosing.",
                reply_markup=get_cancel_menu(),
            )
        )
        return

    category = row[0]
    view_as_user = is_in_user_mode(user_id)
    user_states[user_id] = {
        "state": "waiting_for_video_file",
        "category": category,
        "lesson_type": selected_lesson,
        "is_continuation": True,
        "view_as_user": view_as_user,
    }

    track_bot_message(
        bot.send_message(
            message.chat.id,
            f"✅ Tanlangan darslik: {selected_lesson}\n"
            f"📂 Kategoriya: {category}\n\n"
            f"📋 Qoidalar: Yangi qism videosi davomiyligi kamida 10 minut (600 sekund) bo'lishi kerak. Video adminga tekshiruvga yuboriladi.\n\n"
            f"Iltimos, davom videosini yuboring:",
            reply_markup=get_cancel_menu(),
        )
    )


@bot.message_handler(
    func=lambda message: not has_admin_access(message.from_user.id)
    and message.from_user.id in user_states
    and user_states[message.from_user.id].get("state")
    == "waiting_for_lesson_type"
)
def handle_lesson_type_text(message):
    user_id = message.from_user.id
    lesson_type = message.text.strip()
    user_states[user_id]["lesson_type"] = lesson_type
    user_states[user_id]["is_continuation"] = False
    user_states[user_id]["state"] = "waiting_for_video_file"

    track_bot_message(
        bot.send_message(
            message.chat.id,
            f"✅ Dars nomi: {lesson_type}.\n\n📋 Qoidalar: Video davomiyligi kamida 10 minut (600 sekund) bo'lishi kerak. Video adminga tekshiruvga yuboriladi.\n\nIltimos, videosini yuboring:",
            reply_markup=get_cancel_menu(),
        )
    )


@bot.message_handler(
    content_types=["video"],
    func=lambda message: not has_admin_access(message.from_user.id),
)
def handle_video_upload(message):
    user_id = message.from_user.id
    state_data = user_states.get(user_id, {})
    view_as_user = is_in_user_mode(user_id)

    if state_data.get("state") == "waiting_for_video_file":
        video_duration = message.video.duration

        if video_duration < 600:
            track_bot_message(
                bot.send_message(
                    message.chat.id,
                    f"❌ Kechirasiz, video davomiyligi kamida 10 minut (600 sekund) bo'lishi kerak!\nSiz yuborgan video: {video_duration // 60} minut {video_duration % 60} sekund.\n\nIltimos, uzunroq video yuboring:",
                    reply_markup=get_cancel_menu(),
                )
            )
            return

        category = state_data.get("category", "Umumiy")
        lesson_type = state_data.get("lesson_type", "Noma'lum")
        is_continuation = bool(state_data.get("is_continuation", False))
        video_file_id = message.video.file_id

        u_db_id = ensure_user_db_id(
            user_id,
            username=message.from_user.username,
            full_name=message.from_user.full_name,
        )

        conn = sqlite3.connect("bot_database.db")
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO lessons (user_id, category, lesson_type, video_file_id, duration, status) VALUES (?, ?, ?, ?, ?, 'pending')",
            (user_id, category, lesson_type, video_file_id, video_duration),
        )
        lesson_db_id = cursor.lastrowid
        cursor.execute(
            "SELECT full_name, phone FROM users WHERE user_id = ?",
            (user_id,),
        )
        u_info = cursor.fetchone()
        conn.commit()
        conn.close()

        user_states[user_id] = {
            "state": "main_menu",
            "view_as_user": view_as_user,
        }
        status_prefix = (
            f"▶️ «{lesson_type}» darsligining davom videosi"
            if is_continuation
            else "⏳ Videongiz"
        )
        track_bot_message(
            bot.send_message(
                message.chat.id,
                f"{status_prefix} qabul qilindi va Adminga tekshiruvga yuborildi. Admin tasdiqlab tanga belgilagach xabar keladi!",
                reply_markup=get_main_menu(user_id),
            )
        )

        f_name = u_info[0] if u_info and u_info[0] else (message.from_user.full_name or "Noma'lum")
        phone = u_info[1] if u_info and u_info[1] else "Kiritilmagan"
        markup = types.InlineKeyboardMarkup()
        markup.add(
            types.InlineKeyboardButton(
                "✅ Tasdiqlash va tanga berish",
                callback_data=f"approve_lesson_{lesson_db_id}_{user_id}",
            )
        )

        upload_kind = "Davom ettirish (yangi qism)" if is_continuation else "Yangi darslik"
        admin_caption = (
            f"📥 Yangi darslik keldi!\n\n"
            f"📌 Tur: {upload_kind}\n"
            f"👤 Yuboruvchi: {f_name} (ID: #{u_db_id})\n"
            f"📞 Tel: {phone}\n"
            f"📂 Kategoriya: {category}\n"
            f"📚 Fan/Dars: {lesson_type}\n"
            f"⏱ Davomiyligi: {video_duration // 60} min {video_duration % 60} sek"
        )
        try:
            bot.send_video(
                ADMIN_ID, video_file_id, caption=admin_caption, reply_markup=markup
            )
        except Exception as e:
            print(f"Adminga video yuborishda xatolik: {e}")


if __name__ == "__main__":
    print("Bot ishga tushdi...")
    bot.infinity_polling(none_stop=True)