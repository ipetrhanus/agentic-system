"""Re-run jen Code Reviewer nad existujícím runem (po bumpu max_turns).

Použití:
    python scripts/rerun_reviewer.py <repo-path> <run-id>
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dotenv import load_dotenv  # noqa: E402

from agentic.agents import code_reviewer  # noqa: E402
from agentic.config import load_config  # noqa: E402
from agentic.orchestrator.workspace import Workspace  # noqa: E402


async def main() -> int:
    if len(sys.argv) != 3:
        print("Použití: python scripts/rerun_reviewer.py <repo-path> <run-id>", file=sys.stderr)
        return 2
    load_dotenv(ROOT / ".env")
    repo, run_id = sys.argv[1], sys.argv[2]
    cfg = load_config(repo)
    ws = Workspace.load(cfg, run_id)
    print(f"== Repo: {cfg.target_repo}", flush=True)
    print(f"== Run:  {ws.root}", flush=True)
    print("== Spouštím Code Reviewer s navýšeným max_turns...", flush=True)

    text, verdict = await code_reviewer.run(ws)

    print(f"\n== Verdikt: {verdict}", flush=True)
    print(f"== Délka 06_code_review.md: {len(text)} znaků", flush=True)
    print(f"\n== První 1500 znaků:\n{text[:1500]}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
