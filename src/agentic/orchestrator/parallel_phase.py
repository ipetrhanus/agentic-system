"""Orchestrace fáze 3 — paralelní implementeři + iterativní Code Reviewer.

Fáze 3 má jiný tvar než fáze 1+2:

1. **Více autorů paralelně** (Implementer C# + Implementer React) — každý
   pracuje v jiném subadresáři a běží souběžně přes ``asyncio.gather``.
2. **Jeden kritik (Code Reviewer)** běží AŽ POTÉ, co všichni implementeři
   skončili — potřebuje vidět všechny balíčky.
3. **Iterativní opravy:** pokud reviewer vrátí ``NEEDS_REVISION`` a uživatel
   zvolí *iterate*, znovu se pustí **všichni implementeři s Code Review
   jako revision_context**. Implementeři neopravují vše od nuly — svoje
   soubory v ``proposed_changes/<sub>/`` čtou jako svou předchozí verzi.
"""

from __future__ import annotations

import asyncio
from typing import Awaitable, Callable

from rich.console import Console

from agentic.orchestrator.checkpoints import ask_user, show_artifact
from agentic.orchestrator.workspace import Workspace


ImplementerCallable = Callable[..., Awaitable[str]]
"""``async def impl(workspace, *, revision_context: str | None = None) -> notes_text``."""

ReviewerCallable = Callable[[Workspace], Awaitable[tuple[str, str]]]
"""``async def review(workspace) -> (text, verdict)``."""


async def run_parallel_implementation_phase(
    *,
    workspace: Workspace,
    console: Console,
    phase_label: str,
    implementers: dict[str, ImplementerCallable],
    reviewer: ReviewerCallable,
    review_artifact: str,
    auto_approve: bool = False,
    max_iterations: int = 2,
    initial_revision_context: str | None = None,
) -> bool:
    """Spusť implementační fázi: paralelní implementeři + sekvenční reviewer + iterace.

    Argumenty:
        implementers: Mapa ``{stack_label: callable}``.
        reviewer: Code Reviewer callable, vrací ``(text, verdict)``.
        auto_approve: Po review nezeptá uživatele, vrátí True.
        max_iterations: Max kolikrát autor↔kritik. Default 2.

    Vrací ``True`` při approve, ``False`` při reject.
    """
    if not implementers:
        console.print(
            f"[yellow]⚠ {phase_label} přeskočeno — žádný relevantní stack nebyl detekován.[/yellow]"
        )
        return True

    iteration = 1
    revision_context: str | None = initial_revision_context

    while True:
        if iteration == 1 and revision_context is None:
            console.rule(f"[bold cyan]{phase_label} — paralelní implementeři")
        else:
            console.rule(
                f"[bold cyan]{phase_label} — iterace {iteration} (oprava dle review)"
            )
        for label in implementers:
            console.print(f"[dim]Spouštím Implementer: {label}...[/dim]")

        # Paralelní spuštění všech implementerů.
        tasks = [impl(workspace, revision_context=revision_context) for impl in implementers.values()]
        results = await asyncio.gather(*tasks)

        for label, notes_text in zip(implementers.keys(), results):
            console.rule(f"[bold green]{label} — IMPLEMENTATION_NOTES.md")
            show_artifact(console, f"{label} notes", notes_text)

        console.print("[dim]Spouštím Code Reviewer...[/dim]")
        review_text, verdict = await reviewer(workspace)
        show_artifact(console, review_artifact, review_text)

        if auto_approve:
            console.print(
                f"[yellow]→ auto-approve (verdikt code review: {verdict})[/yellow]"
            )
            return True

        decision = ask_user(
            console,
            phase=phase_label,
            verdict=verdict,
            iteration=iteration,
            max_iterations=max_iterations,
        )

        if decision.action == "approve":
            console.print(f"[green]✓ {phase_label} schváleno.[/green]")
            return True
        if decision.action == "reject":
            console.print("[red]✗ Run zrušen.[/red]")
            return False

        # iterate / edit — připravíme review jako revision_context pro implementery.
        revision_context = review_text
        if decision.feedback:
            revision_context += (
                "\n\n---\nDodatečný feedback od uživatele:\n"
                f"{decision.feedback}\n"
            )

        iteration += 1
        if iteration > max_iterations:
            console.print(
                f"[yellow]⚠ Dosažen limit {max_iterations} iterací — eskalace na uživatele.[/yellow]"
            )
            decision = ask_user(
                console,
                phase=f"{phase_label} (nad limit)",
                verdict=verdict,
                iteration=iteration - 1,
                max_iterations=max_iterations,
            )
            if decision.action == "approve":
                return True
            if decision.action == "reject":
                return False
            # Iterate i nad limit povolíme — uživatel ví, co dělá.
