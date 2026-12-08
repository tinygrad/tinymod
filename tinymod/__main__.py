import logging
import os

from dotenv import load_dotenv

from tinymod.bot import TinyMod


def required_env(name: str) -> str:
  value = os.getenv(name)
  if not value:
    raise RuntimeError(f'Environment variable "{name}" not found. Add it to your local .env file.')
  return value


def main():
  load_dotenv()
  logging.basicConfig(
    level=logging.DEBUG if os.getenv("DEBUG") else logging.INFO,
    format="%(asctime)s [%(levelname)s] <%(filename)s:%(funcName)s> %(message)s",
  )

  token = required_env("TOKEN")
  required_env("GH_TOKEN")
  bot = TinyMod(
    guild_id=int(os.getenv("GUILD_ID", "1068976834382925865")),
    admin_role_id=int(os.getenv("ADMIN_ROLE_ID", "1068980562477465670")),
  )
  bot.run(token)


if __name__ == "__main__":
  main()
