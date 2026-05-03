"""Repo Scout — read-only orientace v existujícím target repu.

Spustí se v **brownfield** módu jako pre-step před Requirements Analyst.
Vyprodukuje ``00_repo_context.md`` se stručným popisem repa (stack,
struktura, konvence, entry points). Tento dokument je pak vstupem pro
všechny následující agenty.

System prompt: ``src/agentic/prompts/repo_scout.md``.
Tooly: ``Read``, ``Grep``, ``Glob`` (čtení) + ``Write`` (jen pro vlastní výstup).

**Důležité:** Scout pracuje s ``cwd=target_repo`` (ne s ``workspace.root``),
aby viděl reálné soubory projektu. Output ale píše do ``workspace.root``,
proto v promptu používá absolutní cestu k výstupnímu artefaktu.
"""

from __future__ import annotations

import os

from agentic.agents.base import build_options, load_prompt, run_agent
from agentic.orchestrator.workspace import Workspace


ARTIFACT = "00_repo_context.md"


async def run(workspace: Workspace) -> str:
    """Spusť Repo Scout nad target repem. Vrátí obsah ``00_repo_context.md``.

    Vyhodí ``RuntimeError``, pokud agent neuložil výstup.
    Pro debug: ``workspace.root / ".repo_scout.log"``.
    """
    target_repo = workspace.config.target_repo
    artifact_abs = workspace.root / ARTIFACT
    # Cesta relativní k cwd agenta (target_repo) — agent ji použije ve Write.
    artifact_rel = os.path.relpath(artifact_abs, target_repo)

    options = build_options(
        system_prompt=load_prompt("repo_scout"),
        cwd=target_repo,
        allowed_tools=["Read", "Grep", "Glob", "Write"],
        max_turns=60,
    )

    user_message = (
        f"Toto je kořen target repa: `{target_repo}`. "
        f"Provedeš orientační průzkum repa **read-only** (žádné úpravy zdrojových souborů). "
        f"Výsledný kontext-dokument ulož přesně na cestu `{artifact_rel}` "
        f"(relativně ke kořeni repa, kde právě pracuješ)."
    )
    await run_agent(options, user_message, log_path=workspace.root / ".repo_scout.log")

    if not workspace.has_artifact(ARTIFACT):
        raise RuntimeError(
            f"Repo Scout neuložil {ARTIFACT}. Zkontroluj system prompt nebo logy."
        )
    return workspace.read_artifact(ARTIFACT)
