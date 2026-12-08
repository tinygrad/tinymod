import json, time, uuid
from pathlib import Path

import aiosqlite
import discord
from discord.ext import commands

DATABASE = Path("persist") / "tinymod.db"

def _isoformat(value):
  return value.isoformat() if value is not None else None

def _message_to_data(message: discord.Message) -> dict:
  raw_data = getattr(message, "_raw_data", None)
  data = dict(raw_data) if isinstance(raw_data, dict) else {}
  author = message.author
  raw_author = data.get("author")
  author_data = dict(raw_author) if isinstance(raw_author, dict) else {}
  author_data.update({
    "id": str(author.id),
    "username": getattr(author, "name", str(author)),
    "global_name": getattr(author, "global_name", None),
    "discriminator": getattr(author, "discriminator", None),
    "bot": author.bot,
  })
  raw_member = data.get("member")
  member_data = dict(raw_member) if isinstance(raw_member, dict) else {}
  member_data["nick"] = getattr(author, "nick", None)
  data.update({
    "id": str(message.id),
    "channel_id": str(message.channel.id),
    "author": author_data,
    "member": member_data,
    "content": message.content,
    "timestamp": _isoformat(getattr(message, "created_at", None)),
    "edited_timestamp": _isoformat(getattr(message, "edited_at", None)),
    "tts": getattr(message, "tts", False),
    "mention_everyone": getattr(message, "mention_everyone", False),
    "pinned": getattr(message, "pinned", False),
  })
  guild = getattr(message, "guild", None)
  if guild is not None: data["guild_id"] = str(guild.id)
  message_type = getattr(message, "type", None)
  if message_type is not None: data["type"] = getattr(message_type, "value", message_type)
  flags = getattr(message, "flags", None)
  if flags is not None: data["flags"] = getattr(flags, "value", flags)
  return data

def _member_to_data(member: discord.Member) -> dict:
  guild = getattr(member, "guild", None)
  return {
    "user": {
      "id": str(member.id),
      "username": member.name,
      "global_name": getattr(member, "global_name", None),
      "discriminator": getattr(member, "discriminator", None),
      "bot": member.bot,
    },
    "nick": member.nick,
    "roles": [str(role.id) for role in getattr(member, "roles", ())],
    "joined_at": _isoformat(getattr(member, "joined_at", None)),
    "premium_since": _isoformat(getattr(member, "premium_since", None)),
    "pending": getattr(member, "pending", False),
    "communication_disabled_until": _isoformat(getattr(member, "communication_disabled_until", None)),
    "guild_id": str(guild.id) if guild is not None else None,
  }

class Logging(commands.Cog):
  def __init__(self, bot: commands.Bot):
    self.bot = bot

  async def async_setup(self):
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(DATABASE) as db:
      await db.execute("CREATE TABLE IF NOT EXISTS logging_messages (id TEXT PRIMARY KEY, timestamp INTEGER, channel_id INTEGER, user_id INTEGER, username TEXT, action TEXT, content TEXT, json TEXT)")
      await db.execute("CREATE TABLE IF NOT EXISTS logging_members (id TEXT PRIMARY KEY, timestamp INTEGER, user_id INTEGER, username TEXT, action TEXT, json TEXT)")
      await db.execute("CREATE TABLE IF NOT EXISTS logging_automod (id TEXT PRIMARY KEY, timestamp INTEGER, user_id INTEGER, username TEXT, action TEXT, json TEXT)")
      await db.commit()

  # message logging
  async def log_message(self, action: str, message: discord.Message):
    if message.author.bot: return
    async with aiosqlite.connect(DATABASE) as db:
      await db.execute("INSERT INTO logging_messages (id, timestamp, channel_id, user_id, username, action, content, json) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (str(uuid.uuid4()), time.time(), message.channel.id, message.author.id, str(message.author), action, message.content, json.dumps(_message_to_data(message))))
      await db.commit()

  @commands.Cog.listener()
  async def on_message(self, message: discord.Message):
    await self.log_message("create", message)

  @commands.Cog.listener()
  async def on_message_edit(self, _before: discord.Message, after: discord.Message):
    await self.log_message("update", after)

  @commands.Cog.listener()
  async def on_message_delete(self, message: discord.Message):
    await self.log_message("delete", message)

  # member logging
  async def log_member(self, action: str, member: discord.Member):
    async with aiosqlite.connect(DATABASE) as db:
      await db.execute("INSERT INTO logging_members (id, timestamp, user_id, username, action, json) VALUES (?, ?, ?, ?, ?, ?)", (str(uuid.uuid4()), time.time(), member.id, str(member), action, json.dumps(_member_to_data(member))))
      await db.commit()

  @commands.Cog.listener()
  async def on_member_join(self, member: discord.Member):
    await self.log_member("add", member)

  @commands.Cog.listener()
  async def on_member_update(self, _before: discord.Member, after: discord.Member):
    await self.log_member("update", after)

  @commands.Cog.listener()
  async def on_member_remove(self, member: discord.Member):
    await self.log_member("delete", member)

  # automod logging
  async def log_automod(self, action: str, event: discord.AutoModActionExecutionEvent):
    member = event.member
    username = str(member) if member is not None else str(event.user_id)
    async with aiosqlite.connect(DATABASE) as db:
      await db.execute("INSERT INTO logging_automod (id, timestamp, user_id, username, action, json) VALUES (?, ?, ?, ?, ?, ?)", (str(uuid.uuid4()), time.time(), event.user_id, username, action, json.dumps(event.data)))
      await db.commit()

  @commands.Cog.listener()
  async def on_auto_moderation_action_execution(self, event: discord.AutoModActionExecutionEvent):
    await self.log_automod("action", event)

def setup(bot: commands.Bot):
  bot.add_cog(Logging(bot))
