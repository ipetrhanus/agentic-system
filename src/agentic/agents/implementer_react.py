"""Implementer (React / TS) — vyrobí frontend kód do ``proposed_changes/frontend/``.

Role: senior frontend developer, který převede design na React aplikaci v TS.
Spouští ``npm install`` / ``npm run build`` / ``npx tsc --noEmit`` sám.

System prompt: ``src/agentic/prompts/implementer_react.md``.
Tooly: ``Read``, ``Write``, ``Edit``, ``Bash``, ``Grep``, ``Glob``.
cwd: ``<run>/proposed_changes/frontend/``.
"""

from __future__ import annotations

from agentic.agents.base import build_options, load_prompt, run_agent
from agentic.orchestrator.workspace import Workspace


SUBDIR = "frontend"
NOTES_ARTIFACT = "IMPLEMENTATION_NOTES.md"


async def run(workspace: Workspace, *, revision_context: str | None = None) -> str:
    """Spusť React implementer. Vrátí obsah ``IMPLEMENTATION_NOTES.md``.

    Argumenty:
        workspace: Aktivní workspace.
        revision_context: ``None`` při první iteraci. Pokud nastaveno,
            obsahuje text Code Review — implementer opraví ``frontend/``,
            nepřepisuje vše.
    """
    frontend_dir = workspace.proposed_changes_dir / SUBDIR
    frontend_dir.mkdir(parents=True, exist_ok=True)

    options = build_options(
        system_prompt=load_prompt("implementer_react"),
        cwd=frontend_dir,
        allowed_tools=["Read", "Write", "Edit", "Bash", "Grep", "Glob"],
        max_turns=200,
    )

    if revision_context is None:
        user_message = (
            "Tvůj cwd je `proposed_changes/frontend/`. Zadání, požadavky a návrh "
            "najdeš o dvě úrovně výš (`../../task.txt`, `../../01_requirements.md`, "
            "`../../03_design.md`). Implementuj frontend podle designu, validuj "
            "`npx tsc --noEmit` a `npm run build`, ulož `IMPLEMENTATION_NOTES.md` "
            "v cwd a ukonči."
        )
    else:
        user_message = (
            "Tvůj frontend kód v `proposed_changes/frontend/` byl zkritizován "
            "Code Reviewerem. Soubory v cwd jsou tvá předchozí verze — "
            "**nepřepisuj všechno od nuly**, jen oprav blockery a majors v "
            "sekcích týkajících se frontendu. Po opravě validuj "
            "`npx tsc --noEmit` a `npm run build` a aktualizuj "
            "`IMPLEMENTATION_NOTES.md` o sekci 'Iterace N — co se opravilo'.\n\n"
            "Code review:\n\n```\n"
            f"{revision_context}\n"
            "```\n"
        )
    await run_agent(options, user_message, log_path=workspace.root / ".impl_react.log")

    notes_path = frontend_dir / NOTES_ARTIFACT
    if not notes_path.exists():
        raise RuntimeError(
            f"Implementer (React) neuložil {NOTES_ARTIFACT}. Zkontroluj logy."
        )
    return notes_path.read_text(encoding="utf-8")
