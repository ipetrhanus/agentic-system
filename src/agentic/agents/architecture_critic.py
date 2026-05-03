"""Architecture Critic — adversariální oponentura ``03_design.md``.

Role: úmyslně nepřátelský oponent návrhu. Hledá tradeoffs, chybějící
pokrytí požadavků, rizika, over/under-engineering, problémy s
operacionalizací. Vrací strukturovaný seznam problémů + verdikt.

System prompt: ``src/agentic/prompts/architecture_critic.md``.
Tooly: ``Read``, ``Write``, ``Edit``.
"""

from __future__ import annotations

import re

from agentic.agents.base import build_options, load_prompt, run_agent
from agentic.orchestrator.workspace import Workspace


ARTIFACT = "04_design_critique.md"
"""Jméno výstupního artefaktu (oponentura návrhu)."""

INPUT_DESIGN = "03_design.md"


async def run(workspace: Workspace) -> tuple[str, str]:
    """Spusť oponenturu architektury. Vrátí ``(text, verdict)``.

    Verdict: ``"APPROVE"`` / ``"NEEDS_REVISION"`` / ``"REJECT"`` / ``"UNKNOWN"``.

    Vyhodí ``RuntimeError``, pokud agent neuložil ``04_design_critique.md``.
    Pro debug: ``workspace.root / ".arch_critic.log"``.
    """
    options = build_options(
        system_prompt=load_prompt("architecture_critic"),
        cwd=workspace.root,
        allowed_tools=["Read", "Write", "Edit"],
        max_turns=40,
        thinking={"type": "adaptive"},
    )

    scout_clause = (
        ", `00_repo_context.md` (brownfield kontext)"
        if workspace.has_artifact("00_repo_context.md")
        else ""
    )
    user_message = (
        f"Přečti `task.txt`, `01_requirements.md`, `02_requirements_critique.md`"
        f"{scout_clause} a `{INPUT_DESIGN}`. Najdi problémy v návrhu a ulož "
        f"oponenturu jako `{ARTIFACT}` ve formátu předepsaném v system promptu."
    )
    await run_agent(options, user_message, log_path=workspace.root / ".arch_critic.log")

    if not workspace.has_artifact(ARTIFACT):
        raise RuntimeError(
            f"Architecture Critic neuložil {ARTIFACT}. Zkontroluj system prompt nebo logy."
        )
    text = workspace.read_artifact(ARTIFACT)
    return text, _extract_verdict(text)


def _extract_verdict(text: str) -> str:
    """Vyparsuj verdikt — robustní vůči markdown formátování.

    Stejná logika jako :func:`agentic.agents.requirements_critic._extract_verdict`.
    Duplikováno úmyslně — pokud přibude třetí kritik, refaktorujeme do
    :mod:`agentic.agents.base`.
    """
    section_match = re.search(
        r"##\s*Verdikt\s*\n+[\s*_]*(APPROVE|NEEDS_REVISION|REJECT)",
        text,
        re.IGNORECASE,
    )
    if section_match:
        return section_match.group(1).upper()
    inline_match = re.search(r"Verdikt[:\s*_]+([A-Z_]+)", text)
    if inline_match:
        candidate = inline_match.group(1).upper()
        if candidate in {"APPROVE", "NEEDS_REVISION", "REJECT"}:
            return candidate
    return "UNKNOWN"
