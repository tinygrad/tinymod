import asyncio
import logging
import re
from datetime import timezone

import discord
from discord.ext import commands

from tinymod.common.github import get_github


REPOSITORY = "tinygrad/tinygrad"
NUMBER_PATTERN = re.compile(r"##(\d+)")


def extract_issue_number(content: str) -> int | None:
  """Extract the first ##number reference from a message."""
  match = NUMBER_PATTERN.search(content)
  return int(match.group(1)) if match is not None else None


def get_issue_state(issue, is_pr: bool) -> str:
  if not is_pr: return issue.state
  if issue.merged: return "merged"
  if issue.closed_at is not None: return "closed"
  if issue.draft: return "draft"
  return issue.state


def build_issue_embed(issue, number: int, is_pr: bool) -> discord.Embed:
  """Build an embed from an already-fetched PyGithub issue or pull request."""
  embed = discord.Embed(title=issue.title, url=issue.html_url)
  embed.set_author(
    name=issue.user.name or issue.user.login,
    icon_url=issue.user.avatar_url,
    url=issue.user.html_url,
  )
  embed.set_footer(text=f"GitHub {'Pull' if is_pr else 'Issue'} #{number} | {get_issue_state(issue, is_pr)}")

  if is_pr:
    embed.description = f"**{issue.comments} comments, {issue.commits} commits :: +{issue.additions}, -{issue.deletions}**\n"
    if issue.merged: embed.color = discord.Color(0x6F42C1)
    elif issue.closed_at is not None: embed.color = discord.Color(0xD73A49)
    elif issue.draft: embed.color = discord.Color(0x6A737D)
    else: embed.color = discord.Color(0x2CBE4E)
  else:
    embed.description = f"**{issue.comments} comments**\n"
    embed.color = discord.Color(0xD73A49 if issue.closed_at is not None else 0x2CBE4E)

  created = int(issue.created_at.replace(tzinfo=timezone.utc).timestamp())
  updated = int(issue.updated_at.replace(tzinfo=timezone.utc).timestamp())
  embed.description += f"Created at <t:{created}:D>, Updated at <t:{updated}:D>"
  return embed


def fetch_issue_embed(github, number: int) -> discord.Embed:
  """Synchronously fetch and render an issue; run this in a worker thread."""
  issue = github.get_repo(REPOSITORY).get_issue(number)
  is_pr = issue.pull_request is not None
  if is_pr: issue = issue.as_pull_request()
  return build_issue_embed(issue, number, is_pr)


class Linker(commands.Cog):
  def __init__(self, bot: commands.Bot, github=None):
    self.bot = bot
    self._github = github

  def _get_github(self):
    if self._github is None: self._github = get_github()
    return self._github

  @commands.Cog.listener()
  async def on_message(self, message: discord.Message):
    if message.author.bot: return
    if not message.content: return
    number = extract_issue_number(message.content)
    if number is None: return

    logging.info("Trying to link an issue/pr number: %s", number)
    embed = await asyncio.to_thread(fetch_issue_embed, self._get_github(), number)
    logging.info("Linked issue/pr number: %s", number)
    await message.channel.send(embed=embed)


def setup(bot: commands.Bot):
  bot.add_cog(Linker(bot))
