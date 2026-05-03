"""Non-interaktivní smoke test fází 1 a 2 nad **dočasným target repem**.

Vytvoří ``$TMPDIR/agentic-smoke-<id>/`` jako prázdný greenfield target repo,
spustí Repo Scout (v prázdném repu nic neudělá / vůbec se nespustí), pak
Requirements Analyst + Critic, pak Architect + Architecture Critic. Vypíše
verdikty a cestu k artefaktům.

Použití::

    .venv/bin/python scripts/smoke_test.py
"""

from __future__ import annotations

import asyncio
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dotenv import load_dotenv  # noqa: E402

from agentic.agents import (  # noqa: E402
    architect,
    architecture_critic,
    repo_scout,
    requirements_analyst,
    requirements_critic,
)
from agentic.config import is_brownfield, load_config  # noqa: E402
from agentic.detect import detect_stacks  # noqa: E402
from agentic.orchestrator.workspace import Workspace  # noqa: E402


SAMPLE_TASK = (
    "Chci jednoduchou TODO appku. Backend v C# (.NET), frontend v Reactu. "
    "Uživatelé se přihlašují, mají vlastní seznam úkolů, mohou je přidávat, "
    "označit jako hotové a mazat. Autentizace přes JWT."
)


def _heading(label: str) -> None:
    bar = "=" * 70
    print(f"\n{bar}\n== {label}\n{bar}")


async def main() -> int:
    load_dotenv(ROOT / ".env")

    target_repo = Path(tempfile.mkdtemp(prefix="agentic-smoke-"))
    print(f"== Target repo (dočasný greenfield): {target_repo}")

    config = load_config(target_repo)
    config.stacks = detect_stacks(target_repo)
    print(f"== Detekované stacky: {config.stacks or '(žádné — greenfield)'}")
    print(f"== Brownfield mode: {is_brownfield(target_repo)}")
    print(f"== Task: {SAMPLE_TASK}")

    workspace = Workspace.create(config, SAMPLE_TASK)
    print(f"== Run: {workspace.root}")

    if is_brownfield(target_repo):
        _heading("Pre-step: Repo Scout")
        scout = await repo_scout.run(workspace)
        print(scout)

    _heading("Fáze 1: Requirements Analyst")
    analysis = await requirements_analyst.run(workspace)
    print(analysis)

    _heading("Fáze 1: Requirements Critic")
    req_critique, req_verdict = await requirements_critic.run(workspace)
    print(req_critique)
    print(f"\n>> Verdikt fáze 1: {req_verdict}")

    _heading("Fáze 2: Architect")
    design = await architect.run(workspace)
    print(design)

    _heading("Fáze 2: Architecture Critic")
    design_critique, design_verdict = await architecture_critic.run(workspace)
    print(design_critique)
    print(f"\n>> Verdikt fáze 2: {design_verdict}")

    _heading("Hotovo")
    print(f"Artefakty: {workspace.root}")
    print(f"(target repo `{target_repo}` můžeš smazat ručně.)")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
