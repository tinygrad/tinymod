"""Shared PyGithub client, created only when a plugin first needs it."""

import os

from github import Auth, Github


_github: Github | None = None


def get_github() -> Github:
  """Return the shared client without requiring credentials at import time."""
  global _github
  if _github is None:
    token = os.environ.get("GH_TOKEN")
    _github = Github(auth=Auth.Token(token)) if token else Github()
  return _github
