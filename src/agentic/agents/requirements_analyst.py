"""Requirements Analyst — vyrobí ``01_requirements.md`` z volného zadání.

Role: byznys/produktový analytik, který převede volný text uživatele
na strukturovaný požadavkový dokument (cíl, aktéři, FR/NFR, akceptační
kritéria, předpoklady, otevřené otázky).

System prompt: ``src/agentic/prompts/requirements_analyst.md``.
Tooly: ``Read``, ``Write``, ``Edit`` (potřebuje uložit dokument).
"""

from __future__ import annotations

from agentic.agents.base import build_options, load_prompt, run_agent
from agentic.orchestrator.workspace import Workspace


ARTIFACT = "01_requirements.md"
"""Jméno výstupního artefaktu, na kterém staví Requirements Critic."""


async def run(workspace: Workspace, *, revision_context: str | None = None) -> str:
    """Spusť analytika nad ``workspace.user_task``. Vrátí obsah dokumentu.

    Argumenty:
        workspace: Aktivní workspace.
        revision_context: ``None`` při první iteraci. Pokud je nastaveno,
            obsahuje text předchozí oponentury + uživatelský feedback —
            analyst má dle něj opravit svůj minulý výstup (``01_requirements.md``).

    Vyhodí ``RuntimeError``, pokud agent nevyrobí očekávaný soubor —
    typicky znamená, že selhal Write tool nebo agent skončil příliš brzy.
    Pro diagnostiku se podívej do ``workspace.root / ".analyst.log"``.
    """
    options = build_options(
        system_prompt=load_prompt("requirements_analyst"),
        cwd=workspace.root,
        allowed_tools=["Read", "Write", "Edit"],
    )

    if revision_context is None:
        scout_hint = ""
        if workspace.has_artifact("00_repo_context.md"):
            scout_hint = (
                "\n\n**Brownfield mód:** v adresáři je k dispozici "
                "`00_repo_context.md` od Repo Scout. Přečti ho pomocí Read "
                "a respektuj konvence/stack existujícího repa při formulaci "
                "požadavků."
            )
        user_message = (
            "Zadání uživatele:\n\n"
            f"```\n{workspace.user_task}\n```"
            f"{scout_hint}\n\n"
            f"Vyprodukuj požadavkový dokument a ulož ho jako `{ARTIFACT}`."
        )
    else:
        user_message = (
            "Předchozí verze požadavkového dokumentu byla zkritizována. "
            f"Přečti svou předchozí verzi v `{ARTIFACT}` a níže uvedenou oponenturu, "
            f"a vyprodukuj **opravenou verzi** dokumentu (přepiš `{ARTIFACT}`).\n\n"
            "Oponentura:\n\n"
            "```\n"
            f"{revision_context}\n"
            "```\n\n"
            "Vyřeš všechny BLOCKERY a co nejvíc MAJORŮ. U otázek, které nelze "
            "rozhodnout bez další informace od uživatele, je ponech v sekci "
            "'Otevřené otázky' a explicitně označ jako neuzavřené."
        )
    await run_agent(options, user_message, log_path=workspace.root / ".analyst.log")

    if not workspace.has_artifact(ARTIFACT):
        raise RuntimeError(
            f"Requirements Analyst neuložil {ARTIFACT}. Zkontroluj system prompt nebo logy."
        )
    return workspace.read_artifact(ARTIFACT)
