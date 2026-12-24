import os
import random
import time
import asyncio
from datetime import datetime, timezone
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv          # 👈 ADD THIS

load_dotenv()                            # 👈 AND THIS (must be BEFORE os.getenv calls)

import database as db

# ---------- BRANDING ----------
BOT_NAME = os.getenv("BOT_NAME", "Astra Cloud")
BOT_DEVELOPER = os.getenv("BOT_DEVELOPER", "NotAstraPlayz")
BOT_LOGO = os.getenv("BOT_LOGO", "")
BOT_VERSION = os.getenv("BOT_VERSION", "v1")
BOT_FOOTER = os.getenv("BOT_FOOTER", f"Made ♡ By {BOT_DEVELOPER}")
PREFIX = os.getenv("PREFIX", "!")
XP_PER_MSG = int(os.getenv("XP_PER_MESSAGE", "10"))
XP_COOLDOWN = int(os.getenv("XP_COOLDOWN_SECONDS", "5"))
DAILY_MIN = int(os.getenv("DAILY_REWARD_MIN", "50"))
DAILY_MAX = int(os.getenv("DAILY_REWARD_MAX", "250"))
DEFAULT_INACTIVE = int(os.getenv("INACTIVE_THRESHOLD_DAYS", "14"))
TOKEN = os.getenv("DISCORD_TOKEN", "MTU4NTI4NTE0NzQyOTcwNzk1MQ.GuaTEh.ZL-hlPhlZNBkj9kO5kZNR19Xl0j1hCnjW3TXEU")
