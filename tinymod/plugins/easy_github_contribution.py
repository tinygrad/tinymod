import asyncio
import logging
import re

import discord
from discord.ext import commands
from github import GithubException

from tinymod.common.github import get_github


CHANNEL_ID = 1069254062131920966
CONTRIBUTOR_ROLE_ID = 1068980606672850944
REPOSITORY = "tinygrad/tinygrad"
ACCEPT_EMOJI = discord.PartialEmoji(name=None, id=1127803062455648316, animated=True)
DENY_EMOJI = discord.PartialEmoji(name=None, id=1128032112486912190, animated=True)
PULL_PATTERN = re.compile(r"/pull/(\d+)")
COMMIT_PR_PATTERN = re.compile(r"#(\d+)")
PR_LINK_MESSAGE = "Please post the link to the PR instead."
UNMERGED_PR_MESSAGE = "Your PR is not merged yet. Please wait for it to be merged before posting it."


def extract_pull_number(content: str) -> int | None:
  match = PULL_PATTERN.search(content)
  return int(match.group(1)) if match is not None else None


def extract_commit_pr_number(commit_message: str) -> int | None:
  match = COMMIT_PR_PATTERN.search(commit_message)
  return int(match.group(1)) if match is not None else None


def extract_commit_sha(content: str) -> str:
  return content.split("/")[-1][:40]


def has_role(member, role_id: int) -> bool:
  get_role = getattr(member, "get_role", None)
  if get_role is not None: return get_role(role_id) is not None
  return any(role.id == role_id for role in getattr(member, "roles", ()))


def pull_is_merged(github, number: int) -> bool:
  """Synchronously read merged status; run this in a worker thread."""
  return github.get_repo(REPOSITORY).get_pull(number).merged


def fetch_commit_message(github, sha: str) -> str:
  """Synchronously read a commit message; run this in a worker thread."""
  return github.get_repo(REPOSITORY).get_commit(sha).commit.message


async def send_dm(user, content: str):
  """Send an optional DM without letting closed DMs abort moderation."""
  try:
    dm_channel = await user.create_dm()
    await dm_channel.send(content)
  except discord.HTTPException:
    logging.info("Could not send a contribution DM to %s", user, exc_info=True)


async def delete_message(message):
  if message is None: return
  try:
    await message.delete()
  except discord.HTTPException:
    logging.info("Could not delete contribution message %s", message, exc_info=True)


async def resolve_referenced_message(bot, interaction: discord.Interaction):
  """Resolve a reply target from the interaction, cache, or Discord API."""
  component_message = interaction.message
  if component_message is None or component_message.reference is None: return None
  reference = component_message.reference
  resolved = reference.resolved
  if isinstance(resolved, discord.DeletedReferencedMessage): return None
  if resolved is not None: return resolved

  cached = reference.cached_message
  if cached is not None: return cached
  if reference.message_id is None: return None

  channel = interaction.channel
  if channel is None or getattr(channel, "id", None) != reference.channel_id:
    channel = bot.get_channel(reference.channel_id)
    if channel is None:
      try:
        channel = await bot.fetch_channel(reference.channel_id)
      except discord.HTTPException:
        logging.info("Could not fetch contribution channel %s", reference.channel_id, exc_info=True)
        return None
  if channel is None: return None
  try:
    return await channel.fetch_message(reference.message_id)
  except discord.HTTPException:
    logging.info("Could not fetch referenced contribution message %s", reference.message_id, exc_info=True)
    return None


async def resolve_member(interaction: discord.Interaction, author):
  """Turn a message author into a guild member when Discord returned a User."""
  if isinstance(author, discord.Member): return author
  guild = interaction.guild
  if guild is None: return None
  member = guild.get_member(author.id)
  if member is not None: return member
  try:
    return await guild.fetch_member(author.id)
  except discord.HTTPException:
    logging.info("Could not fetch contributor member %s", author, exc_info=True)
    return None


async def cleanup_messages(interaction: discord.Interaction, referenced):
  await delete_message(referenced)
  await delete_message(interaction.message)


class ContributionView(discord.ui.View):
  def __init__(self, bot: commands.Bot):
    super().__init__(timeout=None)
    self.bot = bot

  @discord.ui.button(
    label="Accept",
    emoji=ACCEPT_EMOJI,
    custom_id="egc.accept",
    style=discord.ButtonStyle.success,
  )
  async def accept(self, button: discord.ui.Button, interaction: discord.Interaction):
    if not has_role(interaction.user, self.bot.admin_role_id): return
    await interaction.response.defer()
    referenced = await resolve_referenced_message(self.bot, interaction)
    if referenced is None:
      await cleanup_messages(interaction, None)
      return

    logging.info("Accepting request from %s", referenced.author)
    member = await resolve_member(interaction, referenced.author)
    if member is None:
      logging.warning("Could not resolve contributor member for %s", referenced.author)
      return
    guild = interaction.guild
    role = guild.get_role(CONTRIBUTOR_ROLE_ID) if guild is not None else None
    await member.add_roles(role or discord.Object(id=CONTRIBUTOR_ROLE_ID))
    await send_dm(referenced.author, "You're now a purple!")
    await cleanup_messages(interaction, referenced)

  @discord.ui.button(
    label="Deny",
    emoji=DENY_EMOJI,
    custom_id="egc.deny",
    style=discord.ButtonStyle.danger,
  )
  async def deny(self, button: discord.ui.Button, interaction: discord.Interaction):
    if not has_role(interaction.user, self.bot.admin_role_id): return
    await interaction.response.defer()
    referenced = await resolve_referenced_message(self.bot, interaction)
    if referenced is not None: logging.info("Denying request from %s", referenced.author)
    await cleanup_messages(interaction, referenced)


class EasyGitHubContribution(commands.Cog):
  def __init__(self, bot: commands.Bot, github=None, view: ContributionView | None = None):
    self.bot = bot
    self._github = github
    self.view = ContributionView(bot) if view is None else view

  def _get_github(self):
    if self._github is None: self._github = get_github()
    return self._github

  async def _reject(self, message: discord.Message, dm_text: str):
    await send_dm(message.author, dm_text)
    await message.delete()

  @commands.Cog.listener()
  async def on_message(self, message: discord.Message):
    if message.channel.id != CHANNEL_ID: return
    if message.author.bot: return

    content = message.content
    if content is None or not (
      "https://github.com/tinygrad/tinygrad/" in content
      or "http://github.com/tinygrad/tinygrad/" in content
    ):
      await message.delete()
      return

    logging.info("Handling potential contributor %s with message %s", message.author, content)
    if has_role(message.author, CONTRIBUTOR_ROLE_ID):
      logging.info("%s already has the contributor role.", message.author)
      await self._reject(message, "You already have the contributor role.")
      return

    if "/pull/" in content:
      pr_number = extract_pull_number(content)
      if pr_number is None:
        await self._reject(message, PR_LINK_MESSAGE)
        return
    elif "/commit/" in content:
      try:
        commit_message = await asyncio.to_thread(fetch_commit_message, self._get_github(), extract_commit_sha(content))
      except GithubException:
        logging.info("Could not fetch submitted merge commit", exc_info=True)
        await self._reject(message, PR_LINK_MESSAGE)
        return
      pr_number = extract_commit_pr_number(commit_message)
      if pr_number is None:
        await self._reject(message, PR_LINK_MESSAGE)
        return
    else:
      logging.info("Link is not a PR or commit.")
      await self._reject(message, PR_LINK_MESSAGE)
      return

    logging.info("PR number: %s", pr_number)
    try:
      merged = await asyncio.to_thread(pull_is_merged, self._get_github(), pr_number)
    except GithubException:
      logging.info("Could not fetch submitted PR %s", pr_number, exc_info=True)
      await self._reject(message, PR_LINK_MESSAGE)
      return
    if not merged:
      logging.info("PR %s is not merged.", pr_number)
      await self._reject(message, UNMERGED_PR_MESSAGE)
      return

    logging.info("User %s has a valid PR. Waiting for admin approval.", message.author)
    await message.reply(
      content="",
      allowed_mentions=discord.AllowedMentions(replied_user=False),
      view=self.view,
    )


def setup(bot: commands.Bot):
  cog = EasyGitHubContribution(bot)
  bot.add_cog(cog)
  bot.add_view(cog.view)
