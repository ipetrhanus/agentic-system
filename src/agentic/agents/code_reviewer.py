"""Code Reviewer — read-only review obou implementačních balíčků.

Role: senior reviewer s důrazem na adversariální kontrolu kvality. Prochází
``proposed_changes/{backend,frontend}/`` se zaměřením na pokrytí FR,
bezpečnost, konvence, testy. Vrací ``06_code_review.md`` s verdiktem.

System prompt: ``src/agentic/prompts/code_reviewer.md``.
Tooly: ``Read``, ``Grep``, ``Glob``, ``Write`` (jen pro vlastní výstup).
cwd: ``<run>/proposed_changes/`` — vidí backend i frontend jako podadresáře.
"""

from __future__ import annotations

import re

from agentic.agents.base import build_options, load_prompt, run_agent
from agentic.orchestrator.workspace import Workspace


ARTIFACT = "06_code_review.md"


async def run(workspace: Workspace) -> tuple[str, str]:
    """Spusť code review obou implementačních balíčků. Vrátí ``(text, verdict)``.

    Verdict: ``"APPROVE"`` / ``"NEEDS_REVISION"`` / ``"REJECT"`` / ``"UNKNOWN"``.

    Vyhodí ``RuntimeError``, pokud agent neuložil ``06_code_review.md``.
    """
    review_cwd = workspace.proposed_changes_dir

    options = build_options(
        system_prompt=load_prompt("code_reviewer"),
        cwd=review_cwd,
        allowed_tools=["Read", "Grep", "Glob", "Write"],
        max_turns=300,
        thinking={"type": "adaptive"},
    )

    user_message = (
        "Tvůj cwd je `proposed_changes/`. Vidíš podadresáře `backend/` a "
        "`frontend/` (mohou existovat oba, jen jeden, nebo žádný — pokud "
        "některý implementer neběžel). Zadání a design najdeš o jednu úroveň "
        "výš (`../task.txt`, `../01_requirements.md`, `../03_design.md`). "
        "Prozkoumej kód, najdi blockery/majors/minors a ulož `../06_code_review.md` "
        "ve formátu předepsaném v system promptu."
    )
    await run_agent(options, user_message, log_path=workspace.root / ".code_reviewer.log")

    if not workspace.has_artifact(ARTIFACT):
        raise RuntimeError(
            f"Code Reviewer neuložil {ARTIFACT}. Zkontroluj logy."
        )
    text = workspace.read_artifact(ARTIFACT)
    return text, _extract_verdict(text)


def _extract_verdict(text: str) -> str:
    """Vyparsuj verdikt — stejná logika jako u ostatních kritiků."""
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
