import os
import io
import random
import time
from datetime import datetime, timezone, timedelta
from typing import Optional

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

from database import (
    init_db, ensure_user, add_xp, add_voice_time,
    get_user, leaderboard_xp, leaderboard_messages, leaderboard_voice,
    user_rank, claim_daily, add_warning, get_warnings, clear_warnings,
    get_config, set_config, inactive_users, reset_user,
)

# ---------- BRANDING FROM .env ----------
BOT_NAME = os.getenv("BOT_NAME", "Astra Cloud")
BOT_DEVELOPER = os.getenv("BOT_DEVELOPER", "NotAstraPlayz")
BOT_LOGO = os.getenv("BOT_LOGO", "")
BOT_VERSION = os.getenv("BOT_VERSION", "v1")
BOT_FOOTER = os.getenv("BOT_FOOTER", f"Made ♡ By {BOT_DEVELOPER}")
PREFIX = os.getenv("PREFIX", "!")
XP_PER_MSG = int(os.getenv("XP_PER_MESSAGE", "10"))
XP_COOLDOWN = int(os.getenv("XP_COOLDOWN_SECONDS", "5"))
TOKEN = os.getenv("DISCORD_TOKEN", "")

# ---------- FRAMES (animation) ----------
SPINNER = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
PULSE = ["●○○", "○●○", "○○●", "○●○"]
WAVE = ["🌊", "🌊 💫", "💫 🌊", "🌊 💫 🌊"]
PROGRESS_BLOCKS = ["▓", "▒", "░"]
HEART_BEAT = ["💖", "💗", "💓", "💗"]

# ---------- INTENTS ----------
intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.guilds = True
intents.voice_states = True

bot = commands.Bot(command_prefix=PREFIX, intents=intents, help_command=None)

# ---------- ANIMATED EMBED HELPERS ----------
def base_embed(title: str, description: str = "", color=discord.Color.from_rgb(120, 80, 255)) -> discord.Embed:
    e = discord.Embed(title=title, description=description, color=color)
    if BOT_LOGO:
        e.set_thumbnail(url=BOT_LOGO)
    e.set_footer(text=f"{BOT_FOOTER}  •  {BOT_VERSION}")
    return e

def brand_embed(description: str = "", color=discord.Color.from_rgb(120, 80, 255)) -> discord.Embed:
    e = base_embed(f"☁️  {BOT_NAME}", description, color)
    return e

async def animate(ctx_or_inter, embed: discord.Embed, frames, steps=6, delay=0.35,
                  interaction: bool = False) -> discord.Message:
    """Edits an embed's footer through animated frames."""
    original_footer = embed.footer.text or BOT_FOOTER
    if interaction:
        msg = await ctx_or_inter.original_response()
    else:
        msg = await ctx_or_inter.send(embed=embed)
    for i in range(steps):
        frame = frames[i % len(frames)]
        embed.set_footer(text=f"{frame}  {original_footer}")
        try:
            await msg.edit(embed=embed)
        except Exception:
            break
        await __import__("asyncio").sleep(delay)
    embed.set_footer(text=f"✨  {original_footer}")
    try:
        await msg.edit(embed=embed)
    except Exception:
        pass
    return msg

# ---------- XP ----------
_last_xp = {}  # (guild_id, user_id) -> timestamp

def xp_progress(xp: int):
    """Level = sqrt(xp/100). Returns level, current_xp_in_level, needed."""
    level = int((xp / 100) ** 0.5)
    floor_xp = level * level * 100
    next_xp = (level + 1) * (level + 1) * 100
    return level, xp - floor_xp, next_xp - floor_xp

def progress_bar(current: int, total: int, size: int = 12) -> str:
    filled = int(size * current / total) if total else 0
    return "▓" * filled + "░" * (size - filled)

# ---------- EVENTS ----------
@bot.event
async def on_ready():
    print(f"✅ {BOT_NAME} {BOT_VERSION} online as {bot.user}")
    try:
        await bot.tree.sync()
        print("✅ Slash commands synced")
    except Exception as e:
        print("Sync error:", e)

    # initialise users already in voice
    for g in bot.guilds:
        for vc in g.voice_channels:
            for m in vc.members:
                if not m.bot:
                    ensure_user(g.id, m.id)

@bot.event
async def on_message(message: discord.Message):
    if not message.guild or message.author.bot:
        return
    ensure_user(message.guild.id, message.author.id)

    key = (message.guild.id, message.author.id)
    now = time.time()
    if now - _last_xp.get(key, 0) >= XP_COOLDOWN:
        add_xp(message.guild.id, message.author.id, XP_PER_MSG, add_message=True)
        _last_xp[key] = now
    await bot.process_commands(message)

_voice_join = {}

@bot.event
async def on_voice_state_update(member: discord.Member, before, after):
    if member.bot:
        return
    key = (member.guild.id, member.id)
    if before.channel is None and after.channel is not None:
        _voice_join[key] = time.time()
    elif before.channel is not None and after.channel is None:
        start = _voice_join.pop(key, None)
        if start:
            secs = int(time.time() - start)
            add_voice_time(member.id, secs)

# ---------- HELP ----------
@bot.command(name="help")
async def help_cmd(ctx):
    e = brand_embed(
        description=(
            f"**🎉 XP & Levelling**\n"
            f"`{PREFIX}rank` · `{PREFIX}leaderboard [xp|messages|voice]`\n\n"
            f"**🎁 Rewards & Fun**\n"
            f"`{PREFIX}daily` · `{PREFIX}trivia` · `{PREFIX}fact` · `{PREFIX}quote`\n"
            f"`{PREFIX}coinflip` · `{PREFIX}rolldice` · `{PREFIX}8ball`\n\n"
            f"**🤝 Social**\n"
            f"`{PREFIX}hug` · `{PREFIX}wave` · `{PREFIX}highfive`\n\n"
            f"**📊 Activity & Stats**\n"
            f"`{PREFIX}stats` · `{PREFIX}serverstats` · `{PREFIX}streak`\n\n"
            f"**🛡️ Moderation**\n"
            f"`{PREFIX}warn` · `{PREFIX}warnings` · `{PREFIX}clearwarnings` · `{PREFIX}resetactivity`\n"
            f"`{PREFIX}inactive [days]` · `{PREFIX}setinactive <days>` · `{PREFIX}autokick on|off`\n\n"
            f"**📢 Announcements**\n"
            f"`{PREFIX}setannounce <#channel>` · `{PREFIX}announce <message>`\n\n"
            f"**ℹ️ Info**\n"
            f"`{PREFIX}botinfo` · `{PREFIX}serverinfo`"
        )
    )
    await animate(ctx, e, SPINNER, steps=4, delay=0.2)

# ---------- RANK & LEADERBOARD ----------
@bot.command(name="rank")
async def rank_cmd(ctx, member: Optional[discord.Member] = None):
    member = member or ctx.author
    rank, xp = user_rank(ctx.guild.id, member.id)
    if rank is None:
        await ctx.send(embed=brand_embed("❌ No activity yet — send a message first!"))
        return
    level, cur, need = xp_progress(xp)
    bar = progress_bar(cur, need)
    e = base_embed(f"🏆 Rank — {member.display_name}",
                   f"**Rank** `#{rank}`\n**Level** `{level}`\n**XP** `{xp}`\n\n{bar} `{cur}/{need}`",
                   discord.Color.from_rgb(255, 190, 60))
    e.set_thumbnail(url=member.display_avatar.url)
    await animate(ctx, e, PULSE, steps=6, delay=0.3)

@bot.command(name="leaderboard", aliases=["lb", "top"])
async def leaderboard_cmd(ctx, kind: str = "xp"):
    kind = kind.lower()
    if kind in ("xp", "level"):
        rows = leaderboard_xp(ctx.guild.id, 10)
        title = "🏆 XP Leaderboard"
        fmt = lambda r: f"**{(ctx.guild.get_member(r['user_id']) or r['user_id'])}** — `{r['xp']}` XP"
    elif kind in ("messages", "msg"):
        rows = leaderboard_messages(ctx.guild.id, 10)
        title = "💬 Messages Leaderboard"
        fmt = lambda r: f"**{(ctx.guild.get_member(r['user_id']) or r['user_id'])}** — `{r['messages']}` msgs"
    elif kind == "voice":
        rows = leaderboard_voice(ctx.guild.id, 10)
        title = "🎤 Voice Leaderboard"
        fmt = lambda r: f"**{(ctx.guild.get_member(r['user_id']) or r['user_id'])}** — `{(r['voice_seconds'] or 0)//60}` min"
    else:
        await ctx.send(embed=brand_embed("❌ Use: `xp`, `messages`, or `voice`"))
        return
    if not rows:
        await ctx.send(embed=brand_embed("📭 No data yet."))
        return
    desc = "\n".join(f"`{i:>2}.` {fmt(r)}" for i, r in enumerate(rows, 1))
    e = brand_embed(desc, discord.Color.from_rgb(90, 200, 255))
    e.title = title
    await animate(ctx, e, WAVE, steps=6, delay=0.25)

# ---------- DAILY ----------
@bot.command(name="daily")
async def daily_cmd(ctx):
    ok, reward, streak = claim_daily(ctx.guild.id, ctx.author.id)
    if not ok:
        await ctx.send(embed=brand_embed("⏳ You already claimed today's reward — come back tomorrow!"))
        return
    e = base_embed("🎁 Daily Reward Claimed!",
                   f"**+{reward} XP** 💰\n**Streak:** `{streak}` day(s) 🔥",
                   discord.Color.from_rgb(120, 255, 140))
    e.set_thumbnail(url=ctx.author.display_avatar.url)
    await animate(ctx, e, HEART_BEAT, steps=6, delay=0.25)

# ---------- SOCIAL ----------
async def social(ctx, target: Optional[discord.Member], verb: str, emojis: str, color):
    target = target or ctx.author
    e = base_embed(f"{emojis} {ctx.author.display_name} {verb} {target.display_name}!",
                   f"❤️ Spread the love in **{BOT_NAME}**",
                   color)
    e.set_thumbnail(url=target.display_avatar.url)
    await animate(ctx, e, WAVE, steps=5, delay=0.25)

@bot.command()
async def hug(ctx, member: Optional[discord.Member] = None):
    await social(ctx, member, "hugs", "🤗💖", discord.Color.from_rgb(255, 105, 180))

@bot.command()
async def wave(ctx, member: Optional[discord.Member] = None):
    await social(ctx, member, "waves at", "👋✨", discord.Color.from_rgb(120, 200, 255))

@bot.command(name="highfive")
async def highfive_cmd(ctx, member: Optional[discord.Member] = None):
    await social(ctx, member, "high-fives", "🙌🔥", discord.Color.from_rgb(255, 190, 60))

# ---------- FUN ----------
TRIVIA = [
    ("What is the capital of France?", "Paris"),
    ("How many legs does a spider have?", "8"),
    ("What planet is known as the Red Planet?", "Mars"),
    ("What is 12 × 12?", "144"),
    ("Who painted the Mona Lisa?", "Leonardo da Vinci"),
    ("What is the largest ocean?", "Pacific"),
    ("Which gas do plants absorb?", "Carbon dioxide"),
]
FACTS = [
    "🐙 Octopuses have three hearts.",
    "🍯 Honey never spoils — it can last 3000 years.",
    "🌌 There are more stars in the universe than grains of sand on Earth.",
    "🦈 Sharks existed before trees.",
    "🧠 Your brain uses about 20% of your body's energy.",
]
QUOTES = [
    "🌟 'The only way to do great work is to love what you do.' — Steve Jobs",
    "💪 'Believe you can and you're halfway there.' — Theodore Roosevelt",
    "🚀 'Don't watch the clock; do what it does. Keep going.' — Sam Levenson",
    "🌱 'Success is not final, failure is not fatal.' — Winston Churchill",
]
EIGHT_BALL = ["Yes ✅", "No ❌", "Maybe 🤔", "Definitely 💯", "Ask again later ⏳",
              "Very likely ✨", "Unlikely 🌧️", "Absolutely! 🔥"]

@bot.command()
async def trivia(ctx):
    q, a = random.choice(TRIVIA)
    e = base_embed("🧠 Trivia Time!", f"**{q}**\n\nYou have 15 seconds…", discord.Color.from_rgb(255, 200, 90))
    msg = await animate(ctx, e, SPINNER, steps=4, delay=0.15)

    def check(m): return m.author == ctx.author and m.channel == ctx.channel
    try:
        reply = await bot.wait_for("message", timeout=15, check=check)
        if reply.content.strip().lower() == a.lower():
            add_xp(ctx.guild.id, ctx.author.id, 25)
            await ctx.send(embed=brand_embed(f"✅ Correct! **+25 XP** — answer: `{a}`", discord.Color.green()))
        else:
            await ctx.send(embed=brand_embed(f"❌ Wrong! Answer: `{a}`", discord.Color.red()))
    except Exception:
        await ctx.send(embed=brand_embed(f"⏰ Time's up! Answer: `{a}`"))

@bot.command()
async def fact(ctx):
    e = brand_embed(f"💡 **Random Fact**\n\n{random.choice(FACTS)}", discord.Color.from_rgb(140, 220, 255))
    await animate(ctx, e, PULSE, steps=4, delay=0.2)

@bot.command()
async def quote(ctx):
    e = brand_embed(f"✨ **Motivational Quote**\n\n{random.choice(QUOTES)}", discord.Color.from_rgb(255, 170, 220))
    await animate(ctx, e, HEART_BEAT, steps=4, delay=0.2)

@bot.command()
async def coinflip(ctx):
    res = random.choice(["🪙 Heads", "🪙 Tails"])
    await animate(ctx, brand_embed(f"🎲 Flipping…\n\n**Result: {res}**", discord.Color.gold()),
                  SPINNER, steps=8, delay=0.15)

@bot.command(name="rolldice")
async def rolldice_cmd(ctx):
    n = random.randint(1, 6)
    await animate(ctx, brand_embed(f"🎲 Rolling…\n\n**You rolled a `{n}`**", discord.Color.purple()),
                  SPINNER, steps=8, delay=0.15)

@bot.command(name="8ball")
async def eightball(ctx, *, question: str):
    ans = random.choice(EIGHT_BALL)
    e = base_embed("🎱 Magic 8-Ball",
                   f"**Question:** {question}\n**Answer:** {ans}",
                   discord.Color.from_rgb(120, 80, 255))
    await animate(ctx, e, PULSE, steps=6, delay=0.2)

# ---------- ACTIVITY & STATS ----------
@bot.command(name="stats", aliases=["activity"])
async def stats_cmd(ctx, member: Optional[discord.Member] = None):
    member = member or ctx.author
    row = get_user(ctx.guild.id, member.id)
    if not row:
        await ctx.send(embed=brand_embed("📭 No activity yet."))
        return
    level, cur, need = xp_progress(row["xp"] or 0)
    bar = progress_bar(cur, need)
    streak = row["streak"] or 0
    e = base_embed(
        f"📊 Activity — {member.display_name}",
        (
            f"**Level** `{level}`  •  **XP** `{row['xp'] or 0}`\n"
            f"{bar}  `{cur}/{need}`\n\n"
            f"💬 **Messages:** `{row['messages'] or 0}`\n"
            f"🎤 **Voice time:** `{(row['voice_seconds'] or 0)//60}` min\n"
            f"🔥 **Daily streak:** `{streak}`"
        ),
        discord.Color.from_rgb(120, 80, 255),
    )
    e.set_thumbnail(url=member.display_avatar.url)
    await animate(ctx, e, PULSE, steps=5, delay=0.25)

@bot.command(name="streak")
async def streak_cmd(ctx, member: Optional[discord.Member] = None):
    member = member or ctx.author
    row = get_user(ctx.guild.id, member.id)
    streak = (row["streak"] if row else 0) or 0
    e = base_embed(f"🔥 {member.display_name}'s Streak",
                   f"**{streak}** day(s) in a row!",
                   discord.Color.from_rgb(255, 120, 60))
    await animate(ctx, e, HEART_BEAT, steps=5, delay=0.2)

@bot.command(name="serverstats")
async def serverstats_cmd(ctx):
    g = ctx.guild
    with __import__("database").db() as c:
        total_xp = c.execute("SELECT COALESCE(SUM(xp),0) FROM users WHERE guild_id=?",
                             (g.id,)).fetchone()[0]
        total_msgs = c.execute("SELECT COALESCE(SUM(messages),0) FROM users WHERE guild_id=?",
                               (g.id,)).fetchone()[0]
        total_voice = c.execute("SELECT COALESCE(SUM(voice_seconds),0) FROM users WHERE guild_id=?",
                                (g.id,)).fetchone()[0]
        tracked = c.execute("SELECT COUNT(*) FROM users WHERE guild_id=?", (g.id,)).fetchone()[0]
    e = base_embed(
        f"📈 {g.name} — Server Activity",
        (
            f"👥 **Members:** `{g.member_count}`\n"
            f"📊 **Tracked users:** `{tracked}`\n"
            f"✨ **Total XP:** `{total_xp:,}`\n"
            f"💬 **Total messages:** `{total_msgs:,}`\n"
            f"🎤 **Total voice:** `{total_voice//3600}h {(total_voice%3600)//60}m`"
        ),
        discord.Color.from_rgb(90, 200, 255),
    )
    await animate(ctx, e, WAVE, steps=5, delay=0.25)

# ---------- INFO ----------
@bot.command(name="botinfo")
async def botinfo_cmd(ctx):
    e = brand_embed(
        (
            f"**🤖 Bot Name:** `{BOT_NAME}`\n"
            f"**👨‍💻 Developer:** `{BOT_DEVELOPER}`\n"
            f"**📦 Version:** `{BOT_VERSION}`\n"
            f"**⚙️ Prefix:** `{PREFIX}`\n"
            f"**🏓 Latency:** `{round(bot.latency*1000)}ms`\n"
            f"**🌐 Servers:** `{len(bot.guilds)}`\n"
            f"**👥 Users:** `{sum(g.member_count for g in bot.guilds)}`"
        ),
    )
    await animate(ctx, e, SPINNER, steps=5, delay=0.2)

@bot.command(name="serverinfo")
async def serverinfo_cmd(ctx):
    g = ctx.guild
    e = base_embed(
        f"🏠 {g.name}",
        (
            f"**Owner:** <@{g.owner_id}>\n"
            f"**Created:** <t:{int(g.created_at.timestamp())}:R>\n"
            f"**Members:** `{g.member_count}`\n"
            f"**Channels:** `{len(g.text_channels)}` text • `{len(g.voice_channels)}` voice\n"
            f"**Roles:** `{len(g.roles)}`\n"
            f"**Boosts:** `{g.premium_subscription_count}` (Tier {g.premium_tier})"
        ),
        discord.Color.from_rgb(90, 200, 255),
    )
    if g.icon:
        e.set_thumbnail(url=g.icon.url)
    await animate(ctx, e, PULSE, steps=4, delay=0.2)

# ---------- MODERATION ----------
@bot.command(name="warn")
@commands.has_permissions(manage_messages=True)
async def warn_cmd(ctx, member: discord.Member, *, reason: str = "No reason provided"):
    add_warning(ctx.guild.id, member.id, ctx.author.id, reason)
    e = base_embed(f"⚠️ {member.display_name} warned",
                   f"**Reason:** {reason}\n**By:** {ctx.author.mention}",
                   discord.Color.from_rgb(255, 160, 60))
    e.set_thumbnail(url=member.display_avatar.url)
    await animate(ctx, e, PULSE, steps=4, delay=0.15)

@bot.command(name="warnings")
async def warnings_cmd(ctx, member: Optional[discord.Member] = None):
    if member:
        rows = get_warnings(ctx.guild.id, member.id)
        title = f"⚠️ Warnings for {member.display_name}"
    else:
        rows = get_warnings(ctx.guild.id)
        title = "⚠️ All Server Warnings"
    if not rows:
        await ctx.send(embed=brand_embed("✅ No warnings found."))
        return
    lines = []
    for r in rows[:15]:
        u = ctx.guild.get_member(r["user_id"])
        who = u.display_name if u else f"`{r['user_id']}`"
        lines.append(f"**{who}** — {r['reason']}  <t:{int(datetime.fromisoformat(r['created_at']).timestamp())}:R>")
    e = base_embed(title, "\n".join(lines), discord.Color.from_rgb(255, 160, 60))
    await animate(ctx, e, PULSE, steps=3, delay=0.15)

@bot.command(name="clearwarnings")
@commands.has_permissions(manage_messages=True)
async def clearwarnings_cmd(ctx, member: discord.Member):
    n = clear_warnings(ctx.guild.id, member.id)
    await ctx.send(embed=brand_embed(f"🧹 Cleared `{n}` warning(s) for {member.mention}."))

@bot.command(name="resetactivity")
@commands.has_permissions(administrator=True)
async def resetactivity_cmd(ctx, member: discord.Member):
    reset_user(ctx.guild.id, member.id)
    await ctx.send(embed=brand_embed(f"♻️ Reset activity for {member.mention}."))

@bot.command(name="setinactive")
@commands.has_permissions(administrator=True)
async def setinactive_cmd(ctx, days: int):
    set_config(ctx.guild.id, inactive_days=days)
    await ctx.send(embed=brand_embed(f"✅ Inactive threshold set to **{days} days**."))

@bot.command(name="autokick")
@commands.has_permissions(administrator=True)
async def autokick_cmd(ctx, mode: str):
    mode = mode.lower()
    if mode not in ("on", "off"):
        await ctx.send(embed=brand_embed("❌ Use `on` or `off`."))
        return
    set_config(ctx.guild.id, auto_kick=1 if mode == "on" else 0)
    await ctx.send(embed=brand_embed(f"✅ Auto-kick turned **{mode}**."))

@bot.command(name="inactive")
@commands.has_permissions(manage_messages=True)
async def inactive_cmd(ctx, days: Optional[int] = None):
    cfg = get_config(ctx.guild.id)
    days = days or cfg["inactive_days"] or 14
    rows = inactive_users(ctx.guild.id, days)
    if not rows:
        await ctx.send(embed=brand_embed(f"✅ No inactive users in the last {days} days."))
        return
    lines = []
    for r in rows[:20]:
        m = ctx.guild.get_member(r["user_id"])
        if not m:
            continue
        lines.append(f"• {m.mention} — last active <t:{int(datetime.fromisoformat(r['last_xp_at']).timestamp())}:R>" if r["last_xp_at"] else f"• {m.mention} — no data")
    e = base_embed(f"😴 Inactive Members ({len(rows)})",
                   "\n".join(lines) or "None",
                   discord.Color.from_rgb(160, 160, 160))
    await animate(ctx, e, PULSE, steps=4, delay=0.2)

    if cfg["auto_kick"]:
        kicked = 0
        for r in rows:
            m = ctx.guild.get_member(r["user_id"])
            if m and not m.bot:
                try:
                    await m.kick(reason=f"Auto-kick: inactive {days}+ days")
                    kicked += 1
                except Exception:
                    pass
        await ctx.send(embed=brand_embed(f"🦶 Auto-kicked `{kicked}` inactive member(s)."))

# ---------- ANNOUNCEMENTS ----------
@bot.command(name="setannounce")
@commands.has_permissions(administrator=True)
async def setannounce_cmd(ctx, channel: discord.TextChannel):
    set_config(ctx.guild.id, announcement_channel=channel.id)
    await ctx.send(embed=brand_embed(f"✅ Announcement channel set to {channel.mention}."))

@bot.command(name="announce")
@commands.has_permissions(administrator=True)
async def announce_cmd(ctx, *, message: str):
    cfg = get_config(ctx.guild.id)
    ch_id = cfg["announcement_channel"] or ctx.channel.id
    channel = ctx.guild.get_channel(ch_id)
    if not channel:
        await ctx.send(embed=brand_embed("❌ Announcement channel not found."))
        return

    header = base_embed("📢 Announcement", message, discord.Color.from_rgb(120, 80, 255))
    header.set_author(name=ctx.guild.name, icon_url=ctx.guild.icon.url if ctx.guild.icon else None)
    await animate(ctx, header, WAVE, steps=6, delay=0.25)

    # DM every member
    sent, failed = 0, 0
    dm_embed = base_embed(f"📢 {ctx.guild.name} — Announcement", message, discord.Color.from_rgb(120, 80, 255))
    for m in ctx.guild.members:
        if m.bot:
            continue
        try:
            await m.send(embed=dm_embed)
            sent += 1
        except Exception:
            failed += 1
    from database import log_announcement
    log_announcement(ctx.guild.id, message, sent)
    await ctx.send(embed=brand_embed(f"📨 Announcement sent!\n**DM Delivered:** `{sent}` • **Failed:** `{failed}`"))

# ---------- SLASH COMMANDS (mirrors) ----------
@bot.tree.command(name="rank", description="Show your XP rank")
async def slash_rank(interaction: discord.Interaction, member: Optional[discord.Member] = None):
    member = member or interaction.user
    rank, xp = user_rank(interaction.guild_id, member.id)
    if rank is None:
        await interaction.response.send_message(embed=brand_embed("❌ No activity yet."), ephemeral=True)
        return
    level, cur, need = xp_progress(xp)
    bar = progress_bar(cur, need)
    e = base_embed(f"🏆 Rank — {member.display_name}",
                   f"**Rank** `#{rank}`\n**Level** `{level}`\n**XP** `{xp}`\n\n{bar} `{cur}/{need}`",
                   discord.Color.from_rgb(255, 190, 60))
    await interaction.response.send_message(embed=e)

@bot.tree.command(name="leaderboard", description="Show leaderboard")
@app_commands.choices(kind=[
    app_commands.Choice(name="XP", value="xp"),
    app_commands.Choice(name="Messages", value="messages"),
    app_commands.Choice(name="Voice", value="voice"),
])
async def slash_lb(interaction: discord.Interaction, kind: str = "xp"):
    if kind == "xp":
        rows = leaderboard_xp(interaction.guild_id, 10)
        title = "🏆 XP Leaderboard"
        fmt = lambda r: f"**{(interaction.guild.get_member(r['user_id']) or r['user_id'])}** — `{r['xp']}` XP"
    elif kind == "messages":
        rows = leaderboard_messages(interaction.guild_id, 10)
        title = "💬 Messages Leaderboard"
        fmt = lambda r: f"**{(interaction.guild.get_member(r['user_id']) or r['user_id'])}** — `{r['messages']}` msgs"
    else:
        rows = leaderboard_voice(interaction.guild_id, 10)
        title = "🎤 Voice Leaderboard"
        fmt = lambda r: f"**{(interaction.guild.get_member(r['user_id']) or r['user_id'])}** — `{(r['voice_seconds'] or 0)//60}` min"
    if not rows:
        await interaction.response.send_message(embed=brand_embed("📭 No data yet."), ephemeral=True)
        return
    desc = "\n".join(f"`{i:>2}.` {fmt(r)}" for i, r in enumerate(rows, 1))
    e = brand_embed(desc, discord.Color.from_rgb(90, 200, 255))
    e.title = title
    await interaction.response.send_message(embed=e)

@bot.tree.command(name="daily", description="Claim your daily reward")
async def slash_daily(interaction: discord.Interaction):
    ok, reward, streak = claim_daily(interaction.guild_id, interaction.user.id)
    if not ok:
        await interaction.response.send_message(embed=brand_embed("⏳ Already claimed today!"), ephemeral=True)
        return
    e = base_embed("🎁 Daily Reward Claimed!",
                   f"**+{reward} XP** 💰\n**Streak:** `{streak}`",
                   discord.Color.from_rgb(120, 255, 140))
    await interaction.response.send_message(embed=e)

@bot.tree.command(name="stats", description="Show activity stats")
async def slash_stats(interaction: discord.Interaction, member: Optional[discord.Member] = None):
    member = member or interaction.user
    row = get_user(interaction.guild_id, member.id)
    if not row:
        await interaction.response.send_message(embed=brand_embed("📭 No activity yet."), ephemeral=True)
        return
    level, cur, need = xp_progress(row["xp"] or 0)
    bar = progress_bar(cur, need)
    e = base_embed(f"📊 Activity — {member.display_name}",
                   f"**Level** `{level}`  •  **XP** `{row['xp'] or 0}`\n{bar}  `{cur}/{need}`\n\n"
                   f"💬 **Messages:** `{row['messages'] or 0}`\n"
                   f"🎤 **Voice:** `{(row['voice_seconds'] or 0)//60}` min\n"
                   f"🔥 **Streak:** `{row['streak'] or 0}`",
                   discord.Color.from_rgb(120, 80, 255))
    await interaction.response.send_message(embed=e)

# ---------- MAIN ----------
if __name__ == "__main__":
    init_db()
    if not TOKEN:
        raise SystemExit("❌ DISCORD_TOKEN missing in .env")
    bot.run(TOKEN)
