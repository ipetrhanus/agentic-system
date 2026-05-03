"""Requirements Critic — adversariální oponentura ``01_requirements.md``.

Role: úmyslně nepřátelský oponent, který má **najít slabiny**
v požadavkovém dokumentu (chybějící edge cases, skryté předpoklady,
nemeřitelná NFR, bezpečnostní díry, ...). Vrací strukturovaný seznam
problémů roztříděný na blockery / majory / minory + verdikt.

System prompt: ``src/agentic/prompts/requirements_critic.md``.
Tooly: ``Read`` (musí přečíst zadání + analýzu), ``Write``, ``Edit``.
"""

from __future__ import annotations

import re

from agentic.agents.base import build_options, load_prompt, run_agent
from agentic.orchestrator.workspace import Workspace


ARTIFACT = "02_requirements_critique.md"
"""Jméno výstupního artefaktu (oponentura)."""

INPUT_ARTIFACT = "01_requirements.md"
"""Vstupní artefakt — výstup Requirements Analyst."""


async def run(workspace: Workspace) -> tuple[str, str]:
    """Spusť oponenturu. Vrátí dvojici ``(text, verdict)``.

    Verdict je jeden z:

    * ``"APPROVE"`` — bez blockerů a majorů, můžeme dál.
    * ``"NEEDS_REVISION"`` — autor by měl dokument opravit.
    * ``"REJECT"`` — dokument je tak špatný, že je lepší začít znovu.
    * ``"UNKNOWN"`` — verdict se nepodařilo z textu vyparsovat
      (orchestrator pak typicky deleguje rozhodnutí na uživatele).

    Vyhodí ``RuntimeError``, pokud agent neuložil ``02_requirements_critique.md``.
    Pro debug se podívej do ``workspace.root / ".critic.log"``.
    """
    options = build_options(
        system_prompt=load_prompt("requirements_critic"),
        cwd=workspace.root,
        allowed_tools=["Read", "Write", "Edit"],
        thinking={"type": "adaptive"},
    )

    scout_hint = (
        " Pokud existuje `00_repo_context.md` (brownfield mód), přečti ho také — "
        "kritika by měla zohlednit konvence/stack existujícího repa."
    ) if workspace.has_artifact("00_repo_context.md") else ""
    user_message = (
        f"Přečti původní zadání v `task.txt` a požadavkový dokument v "
        f"`{INPUT_ARTIFACT}`.{scout_hint} Najdi všechny problémy a ulož oponenturu "
        f"jako `{ARTIFACT}` ve formátu předepsaném v system promptu."
    )
    await run_agent(options, user_message, log_path=workspace.root / ".critic.log")

    if not workspace.has_artifact(ARTIFACT):
        raise RuntimeError(
            f"Requirements Critic neuložil {ARTIFACT}. Zkontroluj system prompt nebo logy."
        )
    text = workspace.read_artifact(ARTIFACT)
    return text, _extract_verdict(text)


def _extract_verdict(text: str) -> str:
    """Vyparsuj verdikt z markdown dokumentu, robustně proti formátování.

    Strategie:

    1. Hledá sekci ``## Verdikt`` následovanou jedním z klíčových slov,
       povoluje hvězdičky/podtržítka kolem pro tučné formátování.
    2. Fallback: hledá inline tvar ``Verdikt: <X>`` nebo ``Verdikt **X**``
       kdekoli v dokumentu.

    Vrátí ``"UNKNOWN"``, pokud nic nematchuje — caller by měl eskalovat
    rozhodnutí na uživatele místo aby implicitně schvaloval.
    """
    # Nejdřív zkusíme přesný formát "## Verdikt ... APPROVE/NEEDS_REVISION/REJECT".
    section_match = re.search(
        r"##\s*Verdikt\s*\n+[\s*_]*(APPROVE|NEEDS_REVISION|REJECT)",
        text,
        re.IGNORECASE,
    )
    if section_match:
        return section_match.group(1).upper()
    # Fallback: cokoli ve formátu "Verdikt: <X>" / "Verdikt **X**".
    inline_match = re.search(
        r"Verdikt[:\s*_]+([A-Z_]+)",
        text,
    )
    if inline_match:
        candidate = inline_match.group(1).upper()
        if candidate in {"APPROVE", "NEEDS_REVISION", "REJECT"}:
            return candidate
    return "UNKNOWN"
