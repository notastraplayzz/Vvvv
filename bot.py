import os
import json
import random
import asyncio
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv

import discord
from discord.ext import commands, tasks

# ================= LOAD ENV =================
load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN")
BOT_NAME = os.getenv("BOT_NAME", "Astra Cloud")
LOGO_URL = os.getenv("LOGO_URL", "")
DEVELOPER_NAME = os.getenv("DEVELOPER_NAME", "NotAstraPlayz")
BOT_VERSION = os.getenv("BOT_VERSION", "V1.0")
PREFIX = os.getenv("PREFIX", "!")
INACTIVE_THRESHOLD_DAYS = int(os.getenv("INACTIVE_THRESHOLD_DAYS", 30))
AUTO_KICK = os.getenv("AUTO_KICK", "false").lower() == "true"

DAILY_MIN = int(os.getenv("DAILY_REWARD_MIN", 50))
DAILY_MAX = int(os.getenv("DAILY_REWARD_MAX", 200))
XP_PER_MESSAGE = int(os.getenv("XP_PER_MESSAGE", 5))

if not TOKEN:
    raise SystemExit(
        "❌ DISCORD_TOKEN missing!\n"
        "→ .env file me DISCORD_TOKEN=your_token_here add karo.\n"
        "→ Bot token Discord Developer Portal se lo."
    )

# ================= INTENTS =================
intents = discord.Intents.default()
intents.members = True
intents.message_content = True
intents.guilds = True

bot = commands.Bot(command_prefix=PREFIX, intents=intents, help_command=None)

# ================= DATA STORAGE =================
DATA_FILE = "data.json"

def load_data():
    if not os.path.exists(DATA_FILE):
        return {
            "xp": {},
            "economy": {},
            "last_active": {},
            "streak": {},
            "daily_cooldown": {},
            "guild_settings": {}
        }
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

# ================= EMBED HELPER (BRANDING) =================
def branded_embed(title=None, description=None, color=0x2B2D31, image_url=None):
    embed = discord.Embed(
        title=title,
        description=description,
        color=discord.Colour(color),
        timestamp=datetime.now(timezone.utc)
    )
    embed.set_footer(
        text=f"{BOT_NAME} • {BOT_VERSION}  |  Made ♡ by {DEVELOPER_NAME}",
        icon_url=LOGO_URL or None
    )
    embed.set_author(name=BOT_NAME, icon_url=LOGO_URL or None)
    if image_url:
        embed.set_image(url=image_url)
    return embed

# ================= ANIMATED RAINBOW EMBED =================
RAINBOW_COLORS = [0xFF0000, 0xFF7F00, 0xFFFF00, 0x00FF00, 0x0000FF, 0x4B0082, 0x9400D3]

async def send_rainbow(ctx, title, description, cycles=3):
    embed = branded_embed(title, description, color=RAINBOW_COLORS[0])
    msg = await ctx.send(embed=embed)
    for _ in range(cycles):
        for color in RAINBOW_COLORS:
            await asyncio.sleep(0.9)
            embed.color = discord.Colour(color)
            try:
                await msg.edit(embed=embed)
            except discord.HTTPException:
                break

# ================= EVENTS =================
@bot.event
async def on_ready():
    print(f"✅ {BOT_NAME} {BOT_VERSION} online as {bot.user}")
    await bot.change_presence(
        activity=discord.Activity(
            type=discord.ActivityType.watching,
            name=f"{BOT_NAME} | {PREFIX}help"
        )
    )
    auto_kick_task.start()

@bot.event
async def on_message(message):
    if message.author.bot:
        return

    data = load_data()
    uid = str(message.author.id)
    now = datetime.now(timezone.utc).isoformat()

    # XP
    data["xp"][uid] = data["xp"].get(uid, 0) + XP_PER_MESSAGE

    # last active
    data["last_active"][uid] = now

    # streak
    streak = data["streak"].get(uid, {"count": 0, "last_date": ""})
    today = datetime.now(timezone.utc).date().isoformat()
    if streak["last_date"] != today:
        yesterday = (datetime.now(timezone.utc).date() - timedelta(days=1)).isoformat()
        if streak["last_date"] == yesterday:
            streak["count"] += 1
        else:
            streak["count"] = 1
        streak["last_date"] = today
    data["streak"][uid] = streak

    save_data(data)
    await bot.process_commands(message)

# ================= MODERATION / INACTIVITY =================
@bot.command()
@commands.has_permissions(administrator=True)
async def inactive(ctx, days: int = None):
    """List inactive members. Usage: !inactive [days]"""
    days = days or INACTIVE_THRESHOLD_DAYS
    data = load_data()
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    inactive_list = []
    for member in ctx.guild.members:
        if member.bot:
            continue
        uid = str(member.id)
        last = data["last_active"].get(uid)
        if last:
            last_dt = datetime.fromisoformat(last)
            if last_dt < cutoff:
                inactive_list.append(member)
        else:
            inactive_list.append(member)

    if not inactive_list:
        return await ctx.send(embed=branded_embed("✅ No Inactive Members", f"Sab active hain last {days} din me."))

    desc = "\n".join(f"• {m.mention} ({m})" for m in inactive_list[:30])
    await ctx.send(embed=branded_embed(f"😴 Inactive Members ({len(inactive_list)})", desc))

@bot.command()
@commands.has_permissions(administrator=True)
async def warn(ctx, member: discord.Member, *, reason="Inactive on server"):
    """Warn a user via DM."""
    try:
        await member.send(embed=branded_embed("⚠️ Warning", f"Aapko warning di gayi hai.\n**Reason:** {reason}"))
        await ctx.send(embed=branded_embed("✅ Warn Sent", f"{member.mention} ko DM warning bhej di gayi."))
    except discord.Forbidden:
        await ctx.send(embed=branded_embed("❌ DM Failed", f"{member.mention} ke DM band hain."))

@bot.command()
@commands.has_permissions(administrator=True)
async def resetactivity(ctx, member: discord.Member):
    """Reset a user's activity timestamp."""
    data = load_data()
    data["last_active"][str(member.id)] = datetime.now(timezone.utc).isoformat()
    save_data(data)
    await ctx.send(embed=branded_embed("🔄 Activity Reset", f"{member.mention} ki activity reset ho gayi."))

@bot.command()
@commands.has_permissions(administrator=True)
async def setthreshold(ctx, days: int):
    """Set inactive threshold in days."""
    global INACTIVE_THRESHOLD_DAYS
    INACTIVE_THRESHOLD_DAYS = days
    await ctx.send(embed=branded_embed("⚙️ Threshold Set", f"Ab inactive threshold **{days} din** hai."))

@bot.command()
@commands.has_permissions(administrator=True)
async def toggleautokick(ctx):
    """Toggle auto-kick for inactive members."""
    global AUTO_KICK
    AUTO_KICK = not AUTO_KICK
    await ctx.send(embed=branded_embed("⚙️ Auto-Kick", f"Auto-kick ab **{'ON' if AUTO_KICK else 'OFF'}** hai."))

@tasks.loop(hours=6)
async def auto_kick_task():
    if not AUTO_KICK:
        return
    for guild in bot.guilds:
        data = load_data()
        cutoff = datetime.now(timezone.utc) - timedelta(days=INACTIVE_THRESHOLD_DAYS)
        for member in guild.members:
            if member.bot or member.guild_permissions.administrator:
                continue
            uid = str(member.id)
            last = data["last_active"].get(uid)
            if last and datetime.fromisoformat(last) < cutoff:
                try:
                    await member.kick(reason=f"Auto-kick: inactive for {INACTIVE_THRESHOLD_DAYS} days")
                except Exception:
                    pass

# ================= DM ALL =================
@bot.command()
@commands.has_permissions(administrator=True)
async def dmall(ctx, *, message: str):
    """DM all members (excluding bots). Usage: !dmall <message>"""
    await ctx.send(embed=branded_embed("📨 DM Campaign Started", "Sab members ko DM bheja ja raha hai..."))
    success = 0
    failed = 0
    for member in ctx.guild.members:
        if member.bot:
            continue
        try:
            await member.send(embed=branded_embed(f"📢 {BOT_NAME} Announcement", message))
            success += 1
        except discord.Forbidden:
            failed += 1
        except Exception:
            failed += 1
        await asyncio.sleep(1.2)  # rate limit safety

    await ctx.send(embed=branded_embed(
        "✅ DM Campaign Complete",
        f"**Success:** {success}\n**Failed:** {failed}"
    ))

# ================= XP LEADERBOARD =================
@bot.command(name="leaderboard", aliases=["lb", "xplb"])
async def leaderboard(ctx):
    """Show XP leaderboard."""
    data = load_data()
    xp_data = data.get("xp", {})
    sorted_xp = sorted(xp_data.items(), key=lambda x: x[1], reverse=True)[:10]

    if not sorted_xp:
        return await ctx.send(embed=branded_embed("📊 Leaderboard", "Abhi koi XP data nahi hai."))

    lines = []
    for rank, (uid, xp) in enumerate(sorted_xp, start=1):
        member = ctx.guild.get_member(int(uid))
        name = member.display_name if member else f"User {uid}"
        medal = "🥇" if rank == 1 else "🥈" if rank == 2 else "🥉" if rank == 3 else f"{rank}."
        lines.append(f"{medal} **{name}** — {xp} XP")

    await ctx.send(embed=branded_embed("🏆 XP Leaderboard", "\n".join(lines)))

# ================= ECONOMY =================
@bot.command()
async def daily(ctx):
    """Claim daily reward."""
    data = load_data()
    uid = str(ctx.author.id)
    now = datetime.now(timezone.utc)
    last = data["daily_cooldown"].get(uid)

    if last:
        last_dt = datetime.fromisoformat(last)
        if now - last_dt < timedelta(hours=24):
            remaining = timedelta(hours=24) - (now - last_dt)
            return await ctx.send(embed=branded_embed(
                "⏳ Daily Cooldown",
                f"Aap daily reward **{remaining}** baad claim kar sakte hain."
            ))

    reward = random.randint(DAILY_MIN, DAILY_MAX)
    data["economy"][uid] = data["economy"].get(uid, 0) + reward
    data["daily_cooldown"][uid] = now.isoformat()
    save_data(data)

    await ctx.send(embed=branded_embed(
        "💰 Daily Reward",
        f"Aapne **{reward} coins** claim kiye!\n**Total balance:** {data['economy'][uid]} coins"
    ))

@bot.command()
async def balance(ctx):
    data = load_data()
    bal = data["economy"].get(str(ctx.author.id), 0)
    await ctx.send(embed=branded_embed("💳 Balance", f"**{ctx.author.display_name}**, aapka balance: **{bal} coins**"))

@bot.command()
async def trivia(ctx):
    """Simple trivia question."""
    questions = [
        ("Bharat ki rajdhani kya hai?", ["Delhi", "Mumbai", "Kolkata", "Chennai"], 0),
        ("2 + 2 * 3 = ?", ["8", "6", "10", "12"], 0),
        ("Python kaunsi language hai?", ["Programming", "Markup", "Database", "OS"], 0),
        ("Discord ka founder kaun hai?", ["Jason Citron", "Mark Zuckerberg", "Elon Musk", "Bill Gates"], 0),
    ]
    q, opts, ans = random.choice(questions)
    letters = ["🇦", "🇧", "🇨", "🇩"]
    desc = "\n".join(f"{letters[i]} {opt}" for i, opt in enumerate(opts))
    embed = branded_embed("🧠 Trivia", f"**{q}**\n\n{desc}\n\nReact karo sahi answer pe!")
    msg = await ctx.send(embed=embed)
    for emoji in letters:
        await msg.add_reaction(emoji)

@bot.command()
async def funfact(ctx):
    facts = [
        "Octopuses ke 3 hearts hote hain.",
        "Bananas technically berries hain.",
        "Honey kabhi kharab nahi hota.",
        "Lightning Sun ki surface se 5x garam hoti hai.",
    ]
    await ctx.send(embed=branded_embed("🎲 Fun Fact", random.choice(facts)))

@bot.command()
async def quote(ctx):
    quotes = [
        "Success is not final, failure is not fatal.",
        "Dream big. Start small. Act now.",
        "The best way to predict the future is to create it.",
        "Discipline beats motivation.",
    ]
    await ctx.send(embed=branded_embed("💡 Motivational Quote", f"*{random.choice(quotes)}*"))

@bot.command()
async def coinflip(ctx):
    result = random.choice(["Heads 🪙", "Tails 🪙"])
    await ctx.send(embed=branded_embed("🪙 Coin Flip", f"Result: **{result}**"))

@bot.command()
async def dice(ctx):
    result = random.randint(1, 6)
    await ctx.send(embed=branded_embed("🎲 Dice Roll", f"Aapne roll kiya: **{result}**"))

@bot.command(name="8ball")
async def eightball(ctx, *, question: str):
    answers = [
        "Haan, bilkul.", "Nahi, bilkul nahi.", "Shayad.", "Pakka nahi.",
        "Dobara pucho.", "Signs positive hain.", "Trust mat karo."
    ]
    await ctx.send(embed=branded_embed("🎱 Magic 8-Ball", f"**Q:** {question}\n**A:** {random.choice(answers)}"))

# ================= FUN INTERACTIONS =================
async def send_interaction(ctx, target: discord.Member, action: str, gifs: list):
    gif = random.choice(gifs)
    embed = branded_embed(
        f"{action}",
        f"**{ctx.author.display_name}** ne **{target.display_name}** ko {action.lower()}!",
        image_url=gif
    )
    await ctx.send(embed=embed)

@bot.command()
async def hug(ctx, member: discord.Member):
    await send_interaction(ctx, member, "🤗 Hug", [
        "https://media.tenor.com/images/1c2f5b7c1b0e4f7c9d3e2a1b6c8d9e0f/tenor.gif"
    ])

@bot.command()
async def wave(ctx, member: discord.Member):
    await send_interaction(ctx, member, "👋 Wave", [
        "https://media.tenor.com/images/2d3e4f5a6b7c8d9e0f1a2b3c4d5e6f7a/tenor.gif"
    ])

@bot.command(name="highfive")
async def highfive(ctx, member: discord.Member):
    await send_interaction(ctx, member, "🙌 High Five", [
        "https://media.tenor.com/images/3e4f5a6b7c8d9e0f1a2b3c4d5e6f7a8b/tenor.gif"
    ])

# ================= ACTIVITY & STATS =================
@bot.command()
async def mystats(ctx):
    data = load_data()
    uid = str(ctx.author.id)
    xp = data["xp"].get(uid, 0)
    bal = data["economy"].get(uid, 0)
    streak = data["streak"].get(uid, {"count": 0})
    last = data["last_active"].get(uid, "N/A")

    embed = branded_embed(
        f"📊 {ctx.author.display_name} ki Stats",
        f"**XP:** {xp}\n**Balance:** {bal} coins\n**Streak:** {streak['count']} din\n**Last Active:** {last[:10] if last != 'N/A' else 'N/A'}"
    )
    embed.set_thumbnail(url=ctx.author.display_avatar.url)
    await ctx.send(embed=embed)

@bot.command()
async def serverstats(ctx):
    data = load_data()
    total_members = len(ctx.guild.members)
    bots = sum(1 for m in ctx.guild.members if m.bot)
    humans = total_members - bots
    total_xp = sum(data["xp"].values())

    await ctx.send(embed=branded_embed(
        "📈 Server Stats",
        f"**Total Members:** {total_members}\n**Humans:** {humans}\n**Bots:** {bots}\n**Total XP:** {total_xp}"
    ))

@bot.command()
async def rank(ctx):
    data = load_data()
    uid = str(ctx.author.id)
    xp_data = sorted(data["xp"].items(), key=lambda x: x[1], reverse=True)
    rank_pos = next((i + 1 for i, (u, _) in enumerate(xp_data) if u == uid), "N/A")
    xp = data["xp"].get(uid, 0)
    await ctx.send(embed=branded_embed("🏅 Your Rank", f"**Rank:** #{rank_pos}\n**XP:** {xp}"))

@bot.command()
async def streak(ctx):
    data = load_data()
    s = data["streak"].get(str(ctx.author.id), {"count": 0})
    await ctx.send(embed=branded_embed("🔥 Activity Streak", f"Aapka streak: **{s['count']} din**"))

# ================= SERVER / BOT INFO =================
@bot.command()
async def serverinfo(ctx):
    g = ctx.guild
    embed = branded_embed("🏠 Server Information", f"**Name:** {g.name}\n**ID:** {g.id}\n**Owner:** {g.owner}\n**Members:** {g.member_count}\n**Created:** {g.created_at.strftime('%Y-%m-%d')}")
    if g.icon:
        embed.set_thumbnail(url=g.icon.url)
    await ctx.send(embed=embed)

@bot.command()
async def botinfo(ctx):
    embed = branded_embed(
        f"🤖 {BOT_NAME} {BOT_VERSION}",
        f"**Developer:** {DEVELOPER_NAME}\n**Prefix:** `{PREFIX}`\n**Servers:** {len(bot.guilds)}\n**Latency:** {round(bot.latency * 1000)}ms"
    )
    await ctx.send(embed=embed)

# ================= HELP =================
@bot.command()
async def help(ctx):
    embed = branded_embed(
        f"📖 {BOT_NAME} Commands",
        f"**Prefix:** `{PREFIX}`\n\n"
        "**XP:** `leaderboard`, `mystats`, `rank`, `streak`\n"
        "**Economy:** `daily`, `balance`, `trivia`, `funfact`, `quote`, `coinflip`, `dice`, `8ball`\n"
        "**Fun:** `hug`, `wave`, `highfive`\n"
        "**Moderation:** `inactive`, `warn`, `resetactivity`, `setthreshold`, `toggleautokick`, `dmall`\n"
        "**Info:** `serverinfo`, `botinfo`, `serverstats`"
    )
    await ctx.send(embed=embed)

# ================= ERROR HANDLER =================
@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.MissingPermissions):
        await ctx.send(embed=branded_embed("❌ Permission Denied", "Aapke paas is command ke liye permission nahi hai."))
    elif isinstance(error, commands.MissingRequiredArgument):
        await ctx.send(embed=branded_embed("❌ Missing Argument", f"Usage: `{PREFIX}{ctx.command.name} {error.param.name}`"))
    else:
        await ctx.send(embed=branded_embed("❌ Error", str(error)))

# ================= RUN =================
bot.run(TOKEN)
