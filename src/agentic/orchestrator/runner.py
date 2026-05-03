"""Generická orchestrační smyčka autor↔kritik.

Každá fáze (analýza, návrh, implementace, ...) má stejný tvar:

1. Autor vyrobí svůj artefakt.
2. Kritik vyprodukuje oponenturu + verdikt.
3. Uživatel rozhodne (approve / iterate / reject / edit).
4. Při ``iterate`` se autor pustí znovu s **opravným kontextem**
   (oponentura + případný uživatelský feedback).

Tento modul implementuje uvedenou smyčku jednou pro všechny fáze.
Konkrétní fáze do něj jen propíchne dvojici callablů.
"""

from __future__ import annotations

from typing import Awaitable, Callable, Protocol

from rich.console import Console

from agentic.orchestrator.checkpoints import ask_user, show_artifact
from agentic.orchestrator.workspace import Workspace


class AuthorCallable(Protocol):
    """Asynchronní funkce autorského agenta.

    Argumenty:
        workspace: Aktuální workspace (autor čte / zapisuje artefakty).
        revision_context: ``None`` při první iteraci. Při retry obsahuje
            text oponentury + případný uživatelský feedback —- autor by
            ho měl použít k opravě svého minulého výstupu.

    Vrací: text vyprodukovaného artefaktu (pro vyrenderování v terminálu).
    """

    def __call__(
        self, workspace: Workspace, *, revision_context: str | None = None
    ) -> Awaitable[str]: ...


CriticCallable = Callable[[Workspace], Awaitable[tuple[str, str]]]
"""Async funkce kritika: ``(workspace) -> (text, verdict)``."""


async def run_author_critic_phase(
    *,
    workspace: Workspace,
    console: Console,
    phase_label: str,
    author: AuthorCallable,
    critic: CriticCallable,
    author_artifact: str,
    critic_artifact: str,
    max_iterations: int,
    auto_approve: bool = False,
) -> bool:
    """Spusť jednu fázi (autor↔kritik) s human-in-the-loop checkpointem.

    Argumenty:
        auto_approve: Pokud ``True``, checkpointy se neptají uživatele —
            workflow vždy postoupí dál (kromě tvrdé chyby agenta). Slouží
            pro web/CI mode, kdy není terminál pro Prompt.

    Vrací:
        True — uživatel schválil (nebo auto_approve); jdi dál.
        False — uživatel zamítl (auto_approve nikdy nezamítne); ukonči běh.
    """
    iteration = 1
    revision_context: str | None = None

    while True:
        console.rule(f"[bold cyan]{phase_label} (iterace {iteration})")

        if iteration == 1:
            console.print("[dim]Spouštím autora...[/dim]")
        else:
            console.print("[dim]Spouštím autora znovu (oprava dle oponentury)...[/dim]")

        author_text = await author(workspace, revision_context=revision_context)
        show_artifact(console, author_artifact, author_text)

        console.print("[dim]Spouštím kritika...[/dim]")
        critic_text, verdict = await critic(workspace)
        show_artifact(console, critic_artifact, critic_text)

        if auto_approve:
            console.print(
                f"[yellow]→ auto-approve (verdikt: {verdict})[/yellow]"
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

        # iterate / edit — připravíme kontext pro autora
        revision_context = critic_text
        if decision.feedback:
            revision_context += f"\n\n---\nDodatečný feedback od uživatele:\n{decision.feedback}\n"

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
            # Při ``iterate`` i nad limit povolíme — uživatel ví, co dělá.
