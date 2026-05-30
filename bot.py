import telebot
from telebot import types
import sqlite3
import datetime

TOKEN = '8600788902:AAFrIalyblk7LMSgBYsdgyoq9IVcJmx3rTM'
CHANNEL_ID = '-1004247958420'
ADMIN_ID = 6156164665 

bot = telebot.TeleBot(TOKEN)
conn = sqlite3.connect('reports.db', check_same_thread=False)
cur = conn.cursor()
cur.execute('''CREATE TABLE IF NOT EXISTS reports 
              (id INTEGER PRIMARY KEY, date TEXT, point TEXT, user TEXT, 
               nal REAL, alif REAL, dc REAL, eskhata REAL, expense REAL, desc TEXT, total REAL)''')
cur.execute('''CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, name TEXT)''')
conn.commit()

user_state = {}

def is_allowed(user_id):
    if user_id == ADMIN_ID: return True
    cur.execute("SELECT 1 FROM users WHERE user_id=?", (user_id,))
    return cur.fetchone() is not None

def get_markup(user_id):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    if user_id == ADMIN_ID: 
        markup.add("💰 Выручка", "📊 Отчёт")
        markup.add("👥 Пользователи")
    else: markup.add("💰 Выручка")
    markup.add("⬅️ В начало")
    return markup

@bot.message_handler(commands=['start'])
def start(msg):
    if msg.from_user.id != ADMIN_ID and not is_allowed(msg.from_user.id):
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("✅ Разрешить", callback_data=f"allow_{msg.from_user.id}_{msg.from_user.first_name}"))
        bot.send_message(ADMIN_ID, f"👤 Новый: {msg.from_user.first_name}", reply_markup=markup)
    bot.send_message(msg.chat.id, "Салом! Бот готов.", reply_markup=get_markup(msg.from_user.id))

# --- УПРАВЛЕНИЕ ПОЛЬЗОВАТЕЛЯМИ ---
@bot.message_handler(func=lambda msg: msg.text == "👥 Пользователи" and msg.from_user.id == ADMIN_ID)
def show_users(msg):
    cur.execute("SELECT user_id, name FROM users")
    users = cur.fetchall()
    if not users: return bot.send_message(msg.chat.id, "Список пуст.")
    for u in users:
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("🚫 Удалить", callback_data=f"remove_{u[0]}"))
        bot.send_message(msg.chat.id, f"👤 {u[1]} (ID: {u[0]})", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: True)
def callback_handler(call):
    if call.from_user.id != ADMIN_ID: return
    data = call.data.split('_')
    action, uid = data[0], int(data[1])
    if action == "allow":
        cur.execute("INSERT OR REPLACE INTO users (user_id, name) VALUES (?,?)", (uid, data[2]))
        conn.commit()
        bot.edit_message_text(f"✅ {data[2]} добавлен.", ADMIN_ID, call.message.message_id)
    elif action == "remove":
        cur.execute("DELETE FROM users WHERE user_id=?", (uid,))
        conn.commit()
        bot.delete_message(call.message.chat.id, call.message.message_id)
        bot.send_message(ADMIN_ID, f"🚫 Пользователь {uid} удален.")

# --- ОТЧЕТЫ ---
@bot.message_handler(func=lambda msg: msg.text == "📊 Отчёт" and msg.from_user.id == ADMIN_ID)
def report_menu(msg):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True)
    markup.add("📊 ОБЩИЙ ОТЧЁТ", "📍 ПО ТОЧКАМ", "⬅️ В начало")
    bot.send_message(msg.chat.id, "Выберите вид отчета:", reply_markup=markup)
    user_state[msg.chat.id] = {'step': 'report_type'}

@bot.message_handler(func=lambda msg: msg.chat.id in user_state)
def handle_steps(msg):
    if msg.text == "⬅️ В начало":
        if msg.chat.id in user_state: del user_state[msg.chat.id]
        return bot.send_message(msg.chat.id, "Главное меню:", reply_markup=get_markup(msg.chat.id))
    
    uid = msg.chat.id
    state = user_state[uid]
    try:
        # Логика отчетов
        if state.get('step') == 'report_type':
            if msg.text == "📊 ОБЩИЙ ОТЧЁТ":
                cur.execute("SELECT point, SUM(total) FROM reports GROUP BY point")
                rows = cur.fetchall()
                text = "📊 ОБЩИЙ ОТЧЕТ:\n" + "\n".join([f"📍 {r[0]}: {r[1]:,.2f} сом" for r in rows])
                bot.send_message(uid, text, reply_markup=get_markup(uid))
                del user_state[uid]
            elif msg.text == "📍 ПО ТОЧКАМ":
                state['step'] = 'report_point'
                show_points(uid)
        elif state.get('step') == 'report_point':
            month_year = datetime.datetime.now().strftime(".%m.%Y")
            cur.execute("SELECT date, nal, alif, dc, eskhata, expense, total FROM reports WHERE point = ? AND date LIKE ?", (msg.text, f"%{month_year}"))
            rows = cur.fetchall()
            if not rows: bot.send_message(uid, "Данных за этот месяц нет.", reply_markup=get_markup(uid))
            else:
                text = f"📍 ОТЧЕТ ПО ТОЧКЕ: {msg.text}\n\n"
                for r in rows:
                    text += f"📅 {r[0]}\n💵 Нал: {r[1]:,.2f} | 📱 Алиф: {r[2]:,.2f} | 📱 Д.С: {r[3]:,.2f} | 📱 Эсх: {r[4]:,.2f} | 📉 Расх: {r[5]:,.2f}\n💰 Итог: {r[6]:,.2f}\n-----------------\n"
                bot.send_message(uid, text, reply_markup=get_markup(uid))
            del user_state[uid]
            
        # Логика выручки (прежняя)
        elif state.get('step') == 'date':
            state['date'] = msg.text.replace("📅 ", "")
            if state['date'] == "Сегодня": state['date'] = datetime.datetime.now().strftime("%d.%m.%Y")
            elif state['date'] == "Вчера": state['date'] = (datetime.datetime.now() - datetime.timedelta(days=1)).strftime("%d.%m.%Y")
            state['step'] = 'point'; show_points(uid)
        elif state['step'] == 'point':
            state['point'] = msg.text; state['step'] = 'nal'; bot.send_message(uid, "💵 Наличные:")
        elif state['step'] == 'nal':
            state['nal'] = float(msg.text.replace(",", ".")); state['step'] = 'alif'; bot.send_message(uid, "📱 Алиф:")
        elif state['step'] == 'alif':
            state['alif'] = float(msg.text.replace(",", ".")); state['step'] = 'dc'; bot.send_message(uid, "📱 Д.Сити:")
        elif state['step'] == 'dc':
            state['dc'] = float(msg.text.replace(",", ".")); state['step'] = 'eskhata'; bot.send_message(uid, "📱 Эсхата:")
        elif state['step'] == 'eskhata':
            state['eskhata'] = float(msg.text.replace(",", ".")); state['step'] = 'expense'; bot.send_message(uid, "📉 Расход:")
        elif state['step'] == 'expense':
            state['expense'] = float(msg.text.replace(",", ".")); state['step'] = 'desc'; bot.send_message(uid, "📝 Детали:")
        elif state['step'] == 'desc':
            state['desc'] = msg.text
            total = (state['nal'] + state['alif'] + state['dc'] + state['eskhata']) + state['expense']
            cur.execute("INSERT INTO reports (date, point, user, nal, alif, dc, eskhata, expense, desc, total) VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (state['date'], state['point'], msg.from_user.first_name, state['nal'], state['alif'], state['dc'], state['eskhata'], state['expense'], state['desc'], total))
            conn.commit()
            bot.send_message(uid, "✅ Сохранено!", reply_markup=get_markup(uid))
            del user_state[uid]
    except: bot.send_message(uid, "❌ Ошибка. Начните сначала.", reply_markup=get_markup(uid))

@bot.message_handler(func=lambda msg: msg.text == "💰 Выручка")
def step_date(msg):
    if not is_allowed(msg.from_user.id): return bot.send_message(msg.chat.id, "🚫 Нет доступа.")
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True)
    markup.add(f"📅 Сегодня", f"📅 Вчера", "⌨️ Ввести вручную", "⬅️ В начало")
    bot.send_message(msg.chat.id, "Выберите дату:", reply_markup=markup)
    user_state[msg.chat.id] = {'step': 'date'}

def show_points(uid):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True)
    markup.add("1 Ҷиз Биз 102", "2 Ҷиз Биз Цум", "3 Ҷиз Биз Ваданасос", "4 Ҷиз Биз Зем-Зем", "⬅️ В начало")
    bot.send_message(uid, "Выберите точку:", reply_markup=markup)

bot.infinity_polling()
