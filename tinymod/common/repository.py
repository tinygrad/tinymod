import asyncio
from pathlib import Path


REPO_DIR = Path("persist") / "tinygrad"
REPO_URL = "https://github.com/tinygrad/tinygrad.git"
_repo_lock = asyncio.Lock()


async def run_process(*args: str, cwd: Path | None = None) -> str:
  process = await asyncio.create_subprocess_exec(
    *args,
    cwd=cwd,
    stdout=asyncio.subprocess.PIPE,
    stderr=asyncio.subprocess.PIPE,
  )
  stdout, stderr = await process.communicate()
  if process.returncode != 0:
    detail = (stderr or stdout).decode(errors="replace").strip()[-2000:]
    raise RuntimeError(f"{args[0]} {args[1]} failed with exit code {process.returncode}: {detail}")
  return stdout.decode(errors="replace")


async def ensure_tinygrad_repo():
  """Clone or update tinygrad, serializing writers shared by both metric plugins."""
  async with _repo_lock:
    if not REPO_DIR.exists():
      REPO_DIR.parent.mkdir(parents=True, exist_ok=True)
      await run_process("git", "clone", REPO_URL, str(REPO_DIR))
      return
    if not (REPO_DIR / ".git").exists():
      raise RuntimeError(f"Repository path exists but is not a git checkout: {REPO_DIR}")
    await run_process("git", "-C", str(REPO_DIR), "fetch", "origin", "master")
    await run_process("git", "-C", str(REPO_DIR), "reset", "--hard", "origin/master")
