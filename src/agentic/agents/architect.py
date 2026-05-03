"""Architect — vyrobí ``03_design.md`` ze schválených požadavků.

Role: senior softwarový architekt, který převede ``01_requirements.md``
na konkrétní implementační návrh: komponenty, datový model, API kontrakt,
frontend struktura, cross-cutting concerns, ADRs.

System prompt: ``src/agentic/prompts/architect.md``.
Tooly: ``Read`` (musí číst zadání + analýzu + oponenturu), ``Write``, ``Edit``.
"""

from __future__ import annotations

from agentic.agents.base import build_options, load_prompt, run_agent
from agentic.orchestrator.workspace import Workspace


ARTIFACT = "03_design.md"
"""Jméno výstupního artefaktu (architektonický návrh)."""

INPUT_REQUIREMENTS = "01_requirements.md"
INPUT_REQ_CRITIQUE = "02_requirements_critique.md"


async def run(workspace: Workspace, *, revision_context: str | None = None) -> str:
    """Spusť architekta. Vrátí obsah ``03_design.md``.

    Argumenty:
        workspace: Aktivní workspace.
        revision_context: ``None`` při první iteraci. Pokud je nastaveno,
            obsahuje oponenturu z předchozí verze návrhu (a uživatelský
            feedback) — architekt opraví ``03_design.md``.

    Architekt má vždy k dispozici i oponenturu fáze 1 (``02_requirements_critique.md``)
    pro kontext, jaké problémy už byly v požadavcích identifikované.

    Vyhodí ``RuntimeError``, pokud agent neuložil ``03_design.md``.
    Pro debug: ``workspace.root / ".architect.log"``.
    """
    options = build_options(
        system_prompt=load_prompt("architect"),
        cwd=workspace.root,
        allowed_tools=["Read", "Write", "Edit"],
        max_turns=40,
        thinking={"type": "adaptive"},
    )

    if revision_context is None:
        scout_clause = (
            ", `00_repo_context.md` (brownfield kontext)"
            if workspace.has_artifact("00_repo_context.md")
            else ""
        )
        user_message = (
            f"Přečti `task.txt`, `{INPUT_REQUIREMENTS}`, `{INPUT_REQ_CRITIQUE}`"
            f"{scout_clause}. Na jejich základě vyprodukuj architektonický návrh "
            f"a ulož ho jako `{ARTIFACT}` ve formátu předepsaném v system promptu."
        )
    else:
        user_message = (
            "Předchozí verze architektonického návrhu byla zkritizována. "
            f"Přečti svou předchozí verzi v `{ARTIFACT}` a níže uvedenou oponenturu, "
            f"a vyprodukuj **opravenou verzi** návrhu (přepiš `{ARTIFACT}`).\n\n"
            "Oponentura:\n\n"
            "```\n"
            f"{revision_context}\n"
            "```\n\n"
            "Vyřeš všechny BLOCKERY a co nejvíc MAJORŮ. U otázek, které nelze "
            "rozhodnout bez další informace od uživatele, je ponech v sekci "
            "'Otevřené otázky / rizika' a explicitně označ jako neuzavřené."
        )
    await run_agent(options, user_message, log_path=workspace.root / ".architect.log")

    if not workspace.has_artifact(ARTIFACT):
        raise RuntimeError(
            f"Architect neuložil {ARTIFACT}. Zkontroluj system prompt nebo logy."
        )
    return workspace.read_artifact(ARTIFACT)
