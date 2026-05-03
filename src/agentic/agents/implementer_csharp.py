"""Implementer (C# / .NET) — vyrobí backend kód do ``proposed_changes/backend/``.

Role: senior .NET developer, který převede schválený design (``03_design.md``)
na funkční ASP.NET Core implementaci. Spouští ``dotnet build`` / ``dotnet test``
sám, validuje výstup před ukončením.

System prompt: ``src/agentic/prompts/implementer_csharp.md``.
Tooly: ``Read``, ``Write``, ``Edit``, ``Bash``, ``Grep``, ``Glob``.
cwd: ``<run>/proposed_changes/backend/`` (NIKDY ne kořen target repa).
"""

from __future__ import annotations

from agentic.agents.base import build_options, load_prompt, run_agent
from agentic.orchestrator.workspace import Workspace


SUBDIR = "backend"
NOTES_ARTIFACT = "IMPLEMENTATION_NOTES.md"


async def run(workspace: Workspace, *, revision_context: str | None = None) -> str:
    """Spusť C# implementer. Vrátí obsah ``IMPLEMENTATION_NOTES.md``.

    Argumenty:
        workspace: Aktivní workspace.
        revision_context: ``None`` při první iteraci. Pokud je nastaveno,
            obsahuje text Code Review (případně + uživatelský feedback) —
            implementer **opraví** soubory v ``backend/`` dle review,
            nepřepisuje vše od nuly.

    Vyhodí ``RuntimeError``, pokud agent neuložil ``IMPLEMENTATION_NOTES.md``.
    Pro debug: ``workspace.root / ".impl_csharp.log"``.
    """
    backend_dir = workspace.proposed_changes_dir / SUBDIR
    backend_dir.mkdir(parents=True, exist_ok=True)

    options = build_options(
        system_prompt=load_prompt("implementer_csharp"),
        cwd=backend_dir,
        allowed_tools=["Read", "Write", "Edit", "Bash", "Grep", "Glob"],
        max_turns=200,
    )

    if revision_context is None:
        user_message = (
            "Tvůj cwd je `proposed_changes/backend/`. Zadání, požadavky a návrh "
            "najdeš o dvě úrovně výš (`../../task.txt`, `../../01_requirements.md`, "
            "`../../03_design.md`). Implementuj backend podle designu, validuj "
            "`dotnet build`, ulož `IMPLEMENTATION_NOTES.md` v cwd a ukonči."
        )
    else:
        user_message = (
            "Tvůj backend kód v `proposed_changes/backend/` byl zkritizován "
            "Code Reviewerem. Soubory v cwd jsou tvá předchozí verze — "
            "**nepřepisuj všechno od nuly**, jen oprav body, které review "
            "označuje jako blockery / majors v sekcích týkajících se backendu. "
            "Drobnosti (minors) lze ignorovat, pokud na to není čas. "
            "Po opravě spusť `dotnet build` (musí projít) a aktualizuj "
            "`IMPLEMENTATION_NOTES.md` o sekci 'Iterace N — co se opravilo'.\n\n"
            "Code review:\n\n```\n"
            f"{revision_context}\n"
            "```\n"
        )
    await run_agent(options, user_message, log_path=workspace.root / ".impl_csharp.log")

    notes_path = backend_dir / NOTES_ARTIFACT
    if not notes_path.exists():
        raise RuntimeError(
            f"Implementer (C#) neuložil {NOTES_ARTIFACT}. Zkontroluj logy."
        )
    return notes_path.read_text(encoding="utf-8")
