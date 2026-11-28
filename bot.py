import logging
import json
import os
import asyncio
import re
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder, ContextTypes, MessageHandler,
    CommandHandler, filters, CallbackQueryHandler
)

# ============================================================
# ⚙️ SETTINGS
# ============================================================
TOKEN = "9006733819:AAHA9d3NjReUFS-g7Zl1v4zeiTwJ161Cyv0"          # <-- Yahan NAYA Token dalein
ADMIN_ID = 7192516189              # <-- Aapki ID
BOT_NAME = "My Assistant Bot"
TEST_MODE = True                   # <-- TRUE kar diya hai taaki aap khud test kar sakein
# ============================================================

DATA_FILE = "replies.json"
USERS_FILE = "users.json"
STATS_FILE = "stats.json"
BANNED_FILE = "banned.json"

# ---------- Load/Save ----------
def load_json(path, default):
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return default
    return default

def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

# ---------- Default Data ----------
DATA = load_json(DATA_FILE, {
    "replies": {
        "qr": "Yeh raha QR code 👇\nhttps://t.me/aapka_channel/12",
        "price": "Price list 👇\nhttps://t.me/aapka_channel/13",
        "feature": "Features 👇\nhttps://t.me/aapka_channel/14",
        "hi": "Namaste! Main aapka assistant hoon. Kaise madad kar sakta hoon?",
        "hello": "Hello! Kaise hain aap?",
        "list": "Yeh hamari services ki list hai.",
        "bro": "Haan bhai, batao kya help chahiye?",
        "hlo": "Hello! Batao kya kaam hai?",
        "reply": "Main yahan hoon! Aap kya poochhna chahte hain?",
        "kya kar raha": "Main aapka intezaar kar raha tha! Batao kya karna hai?",
        "kha ho": "Main yahan hoon aapke saath! Kaise madad karun?"
    },
    "offline_msg": "Main abhi offline hoon. Aap message chhod dein, main wapas aakar reply karunga.",
    "offline_spam_count": 3,
    "offline_spam_delay": 3,
    "status": "online",
    "welcome_msg": "Namaste! Main aapka assistant hoon. Kaise madad kar sakta hoon?",
    "welcome_enabled": True,
    "auto_reply_enabled": True,
    "maintenance_msg": "🔧 Bot maintenance mode mein hai. Thodi der baad try karein.",
    "maintenance": False,
    "buttons": {},
    "scheduled": [],
    "forward_to_admin": True
})

USERS = load_json(USERS_FILE, [])
STATS = load_json(STATS_FILE, {"total_messages": 0, "started_at": str(datetime.now())})
BANNED = load_json(BANNED_FILE, [])

def is_admin(update: Update):
    return update.effective_user.id == ADMIN_ID

# ---------- /start ----------
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id in BANNED:
        await update.message.reply_text("⛔ Aapko ban kar diya gaya hai.")
        return
    if user_id not in USERS:
        USERS.append(user_id)
        save_json(USERS_FILE, USERS)
    
    if is_admin(update):
        await update.message.reply_text(
            "🤖 *MEGA ADMIN PANEL*\n\n"
            "📌 *Replies:* /add /del /list /clearall\n"
            "🔴 *Mode:* /offline /online /maintenance /setwelcome\n"
            "📢 *Broadcast:* /broadcast /broadcast_photo /schedule /scheduled\n"
            "👥 *Users:* /users /ban /unban /banned\n"
            "📊 *Stats:* /stats /export\n"
            "🔘 *Buttons:* /addbutton /delbutton\n"
            "⚙️ *Settings:* /setoffline_msg /setspam /toggle /help\n\n"
            "💡 *TEST MODE ON HAI:* Ab aap khud apne bot ko message karke reply check kar sakte hain.",
            parse_mode="Markdown"
        )
    else:
        if DATA.get("welcome_enabled", True):
            await update.message.reply_text(DATA.get("welcome_msg", "Namaste!"))

# ---------- /help ----------
async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update): return
    await update.message.reply_text(
        "📖 *COMMANDS GUIDE*\n\n"
        "`/add keyword | reply`\n"
        "`/del keyword`\n"
        "`/list`\n"
        "`/offline` / `/online`\n"
        "`/broadcast text`\n"
        "`/setoffline_msg text`\n"
        "`/setspam 3 3`",
        parse_mode="Markdown"
    )

# ---------- Replies ----------
async def cmd_add(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update): return
    text = update.message.text.partition(" ")[2]
    if "|" not in text:
        await update.message.reply_text("Format: /add keyword | reply"); return
    keyword, reply = text.split("|", 1)
    DATA["replies"][keyword.strip().lower()] = reply.strip()
    save_json(DATA_FILE, DATA)
    await update.message.reply_text(f"✅ '{keyword.strip()}' add ho gaya.")

async def cmd_del(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update): return
    keyword = update.message.text.partition(" ")[2].strip().lower()
    if keyword in DATA["replies"]:
        del DATA["replies"][keyword]
        save_json(DATA_FILE, DATA)
        await update.message.reply_text(f"🗑 '{keyword}' delete ho gaya.")
    else:
        await update.message.reply_text("❌ Nahi mila.")

async def cmd_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update): return
    if not DATA["replies"]:
        await update.message.reply_text("Koi reply nahi hai."); return
    lines = ["📋 *Saved Replies:*\n"]
    for k, v in DATA["replies"].items():
        lines.append(f"• `{k}` → {v[:60]}")
    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")

async def cmd_clearall(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update): return
    DATA["replies"] = {}
    save_json(DATA_FILE, DATA)
    await update.message.reply_text("🗑 Sab replies delete ho gaye.")

# ---------- Mode ----------
async def cmd_offline(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update): return
    DATA["status"] = "offline"; save_json(DATA_FILE, DATA)
    await update.message.reply_text("🔴 Bot OFFLINE mode mein hai.")

async def cmd_online(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update): return
    DATA["status"] = "online"; DATA["maintenance"] = False
    save_json(DATA_FILE, DATA)
    await update.message.reply_text("🟢 Bot ONLINE mode mein hai.")

async def cmd_setoffline_msg(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update): return
    msg = update.message.text.partition(" ")[2].strip()
    if not msg:
        await update.message.reply_text("Format: /setoffline_msg text"); return
    DATA["offline_msg"] = msg; save_json(DATA_FILE, DATA)
    await update.message.reply_text("✅ Offline message set.")

async def cmd_setspam(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update): return
    parts = update.message.text.split()
    if len(parts) != 3:
        await update.message.reply_text("Format: /setspam count delay"); return
    try:
        DATA["offline_spam_count"] = int(parts[1])
        DATA["offline_spam_delay"] = int(parts[2])
        save_json(DATA_FILE, DATA)
        await update.message.reply_text(f"✅ Spam: {parts[1]} baar, {parts[2]} sec gap.")
    except ValueError:
        await update.message.reply_text("❌ Sirf numbers dalein.")

async def cmd_maintenance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update): return
    DATA["maintenance"] = not DATA.get("maintenance", False)
    save_json(DATA_FILE, DATA)
    await update.message.reply_text(f"Maintenance: {'ON 🔧' if DATA['maintenance'] else 'OFF ✅'}")

async def cmd_setwelcome(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update): return
    msg = update.message.text.partition(" ")[2].strip()
    if not msg:
        await update.message.reply_text("Format: /setwelcome text"); return
    DATA["welcome_msg"] = msg; save_json(DATA_FILE, DATA)
    await update.message.reply_text("✅ Welcome message set.")

async def cmd_toggle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update): return
    what = update.message.text.partition(" ")[2].strip().lower()
    if what == "welcome":
        DATA["welcome_enabled"] = not DATA.get("welcome_enabled", True)
        save_json(DATA_FILE, DATA)
        await update.message.reply_text(f"Welcome: {'ON' if DATA['welcome_enabled'] else 'OFF'}")
    elif what == "autoreply":
        DATA["auto_reply_enabled"] = not DATA.get("auto_reply_enabled", True)
        save_json(DATA_FILE, DATA)
        await update.message.reply_text(f"Auto reply: {'ON' if DATA['auto_reply_enabled'] else 'OFF'}")
    elif what == "forward":
        DATA["forward_to_admin"] = not DATA.get("forward_to_admin", True)
        save_json(DATA_FILE, DATA)
        await update.message.reply_text(f"Forward: {'ON' if DATA['forward_to_admin'] else 'OFF'}")
    else:
        await update.message.reply_text("Options: welcome, autoreply, forward")

# ---------- Broadcast ----------
async def cmd_broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update): return
    msg = update.message.text.partition(" ")[2].strip()
    if not msg:
        await update.message.reply_text("Format: /broadcast message"); return
    if not USERS:
        await update.message.reply_text("❌ Koi user nahi."); return
    status = await update.message.reply_text(f"📤 Bhej raha hoon... ({len(USERS)} users)")
    sent, failed = 0, 0
    for uid in USERS:
        if uid in BANNED: continue
        try:
            await context.bot.send_message(chat_id=uid, text=msg)
            sent += 1; await asyncio.sleep(0.05)
        except Exception:
            failed += 1
    await status.edit_text(f"✅ Done!\n📨 Bheja: {sent}\n❌ Fail: {failed}\n👥 Total: {len(USERS)}")

async def cmd_broadcast_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update): return
    if not update.message.reply_to_message or not update.message.reply_to_message.photo:
        await update.message.reply_text("Photo ko reply karke: /broadcast_photo caption"); return
    caption = update.message.text.partition(" ")[2].strip()
    photo_id = update.message.reply_to_message.photo[-1].file_id
    if not USERS:
        await update.message.reply_text("❌ Koi user nahi."); return
    sent, failed = 0, 0
    for uid in USERS:
        if uid in BANNED: continue
        try:
            await context.bot.send_photo(chat_id=uid, photo=photo_id, caption=caption)
            sent += 1; await asyncio.sleep(0.05)
        except Exception:
            failed += 1
    await update.message.reply_text(f"✅ Photo broadcast: {sent} sent, {failed} failed")

async def cmd_schedule(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update): return
    text = update.message.text.partition(" ")[2]
    parts = text.split(" ", 2)
    if len(parts) < 3:
        await update.message.reply_text("Format: /schedule YYYY-MM-DD HH:MM message"); return
    try:
        dt = datetime.strptime(f"{parts[0]} {parts[1]}", "%Y-%m-%d %H:%M")
    except ValueError:
        await update.message.reply_text("❌ Date galat. Example: 2025-12-31 18:30"); return
    DATA["scheduled"].append({"time": dt.isoformat(), "msg": parts[2]})
    save_json(DATA_FILE, DATA)
    await update.message.reply_text(f"⏰ Scheduled: {dt.strftime('%d-%m-%Y %H:%M')}")

async def cmd_scheduled(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update): return
    if not DATA["scheduled"]:
        await update.message.reply_text("Koi scheduled nahi."); return
    lines = ["⏰ *Scheduled:*\n"]
    for i, s in enumerate(DATA["scheduled"]):
        t = datetime.fromisoformat(s["time"]).strftime("%d-%m-%Y %H:%M")
        lines.append(f"{i+1}. {t} → {s['msg'][:50]}")
    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")

# ---------- Users ----------
async def cmd_users(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update): return
    await update.message.reply_text(f"👥 Users: {len(USERS)}\n⛔ Banned: {len(BANNED)}")

async def cmd_ban(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update): return
    try:
        uid = int(update.message.text.partition(" ")[2].strip())
    except ValueError:
        await update.message.reply_text("Format: /ban user_id"); return
    if uid not in BANNED:
        BANNED.append(uid); save_json(BANNED_FILE, BANNED)
        await update.message.reply_text(f"⛔ {uid} banned.")
    else:
        await update.message.reply_text("Already banned.")

async def cmd_unban(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update): return
    try:
        uid = int(update.message.text.partition(" ")[2].strip())
    except ValueError:
        await update.message.reply_text("Format: /unban user_id"); return
    if uid in BANNED:
        BANNED.remove(uid); save_json(BANNED_FILE, BANNED)
        await update.message.reply_text(f"✅ {uid} unbanned.")
    else:
        await update.message.reply_text("Not banned.")

async def cmd_banned(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update): return
    if not BANNED:
        await update.message.reply_text("Koi banned nahi."); return
    await update.message.reply_text("⛔ *Banned:*\n" + "\n".join(str(u) for u in BANNED), parse_mode="Markdown")

# ---------- Stats ----------
async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update): return
    await update.message.reply_text(
        f"📊 *Stats*\n\n"
        f"👥 Users: {len(USERS)}\n"
        f"⛔ Banned: {len(BANNED)}\n"
        f"💬 Messages: {STATS.get('total_messages', 0)}\n"
        f"📝 Replies: {len(DATA['replies'])}\n"
        f"⏰ Scheduled: {len(DATA['scheduled'])}\n"
        f"🟢 Status: {DATA['status']}\n"
        f"🔧 Maintenance: {DATA.get('maintenance', False)}\n"
        f"📅 Started: {STATS.get('started_at', 'N/A')}",
        parse_mode="Markdown"
    )

async def cmd_export(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update): return
    export = {"replies": DATA["replies"], "users": USERS, "stats": STATS, "banned": BANNED}
    with open("export.json", "w", encoding="utf-8") as f:
        json.dump(export, f, ensure_ascii=False, indent=2)
    await update.message.reply_document(document=open("export.json", "rb"), filename="bot_backup.json")

# ---------- Buttons ----------
async def cmd_addbutton(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update): return
    text = update.message.text.partition(" ")[2]
    if "|" not in text:
        await update.message.reply_text("Format: /addbutton keyword | Label1, Label2"); return
    keyword, labels = text.split("|", 1)
    DATA["buttons"][keyword.strip().lower()] = [l.strip() for l in labels.split(",")]
    save_json(DATA_FILE, DATA)
    await update.message.reply_text(f"✅ Buttons added for '{keyword.strip()}'.")

async def cmd_delbutton(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update): return
    keyword = update.message.text.partition(" ")[2].strip().lower()
    if keyword in DATA.get("buttons", {}):
        del DATA["buttons"][keyword]; save_json(DATA_FILE, DATA)
        await update.message.reply_text("🗑 Buttons removed.")
    else:
        await update.message.reply_text("❌ Nahi mila.")

async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    keyword = query.data.replace("btn_", "")
    reply = DATA["replies"].get(keyword, "❌ Reply nahi mila")
    await query.message.reply_text(reply)

# ---------- Message Handler ----------
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return
    user_id = update.effective_user.id
    if user_id in BANNED:
        return
    if user_id not in USERS:
        USERS.append(user_id)
        save_json(USERS_FILE, USERS)
    STATS["total_messages"] = STATS.get("total_messages", 0) + 1
    save_json(STATS_FILE, STATS)

    if DATA.get("maintenance", False) and not is_admin(update):
        await update.message.reply_text(DATA.get("maintenance_msg", "Maintenance"))
        return

    if DATA["status"] == "offline" and not is_admin(update):
        for i in range(DATA["offline_spam_count"]):
            await update.message.reply_text(
                f"{DATA['offline_msg']}\n\n({i+1}/{DATA['offline_spam_count']})"
            )
            if i < DATA["offline_spam_count"] - 1:
                await asyncio.sleep(DATA["offline_spam_delay"])
        return

    user_text = update.message.text.lower()

    if not DATA.get("auto_reply_enabled", True) and not is_admin(update):
        return

    # TEST MODE: Agar TEST_MODE True hai, toh Admin ko bhi reply jayega
    if not is_admin(update) or TEST_MODE:
        matched = False
        for keyword, reply in DATA["replies"].items():
            if re.search(rf"\b{re.escape(keyword)}\b", user_text):
                if keyword in DATA.get("buttons", {}):
                    buttons = [
                        [InlineKeyboardButton(b, callback_data=f"btn_{keyword}")]
                        for b in DATA["buttons"][keyword]
                    ]
                    await update.message.reply_text(reply, reply_markup=InlineKeyboardMarkup(buttons))
                else:
                    await update.message.reply_text(reply)
                matched = True
                await asyncio.sleep(0.5)

        if not matched and DATA.get("forward_to_admin", True) and not is_admin(update):
            try:
                await context.bot.forward_message(
                    chat_id=ADMIN_ID,
                    from_chat_id=update.message.chat_id,
                    message_id=update.message.message_id
                )
                await update.message.reply_text("📨 Aapka message admin ko bhej diya gaya hai.")
            except Exception:
                pass

# ---------- Scheduler ----------
async def check_scheduled(context: ContextTypes.DEFAULT_TYPE):
    now = datetime.now()
    to_remove = []
    for i, s in enumerate(DATA["scheduled"]):
        try:
            t = datetime.fromisoformat(s["time"])
            if t <= now:
                for uid in USERS:
                    if uid in BANNED: continue
                    try:
                        await context.bot.send_message(chat_id=uid, text=s["msg"])
                        await asyncio.sleep(0.05)
                    except Exception:
                        pass
                to_remove.append(i)
        except Exception:
            to_remove.append(i)
    for i in reversed(to_remove):
        DATA["scheduled"].pop(i)
    if to_remove:
        save_json(DATA_FILE, DATA)

# ---------- Main ----------
def main():
    logging.basicConfig(format="%(asctime)s - %(levelname)s - %(message)s", level=logging.INFO)
    app = ApplicationBuilder().token(TOKEN).build()

    commands = {
        "start": cmd_start, "help": cmd_help,
        "add": cmd_add, "del": cmd_del, "list": cmd_list, "clearall": cmd_clearall,
        "offline": cmd_offline, "online": cmd_online, "maintenance": cmd_maintenance,
        "setwelcome": cmd_setwelcome, "toggle": cmd_toggle,
        "setoffline_msg": cmd_setoffline_msg, "setspam": cmd_setspam,
        "broadcast": cmd_broadcast, "broadcast_photo": cmd_broadcast_photo,
        "schedule": cmd_schedule, "scheduled": cmd_scheduled,
        "users": cmd_users, "ban": cmd_ban, "unban": cmd_unban, "banned": cmd_banned,
        "stats": cmd_stats, "export": cmd_export,
        "addbutton": cmd_addbutton, "delbutton": cmd_delbutton,
    }
    for name, func in commands.items():
        app.add_handler(CommandHandler(name, func))

    app.add_handler(CallbackQueryHandler(button_callback))
    app.add_handler(MessageHandler(filters.TEXT & (~filters.COMMAND), handle_message))

    job_queue = app.job_queue
    if job_queue:
        job_queue.run_repeating(check_scheduled, interval=60, first=10)

    print("✅ MEGA BOT chal raha hai... (Test Mode ON)")
    app.run_polling()

if __name__ == "__main__":
    main()
