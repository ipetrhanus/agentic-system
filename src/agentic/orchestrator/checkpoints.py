"""Human-in-the-loop checkpoints — interaktivní schvalování v terminálu.

Po každé dvojici autor↔kritik se workflow zastaví a zeptá se uživatele,
zda pokračovat dál, iterovat, nebo skončit. Tento modul zapouzdřuje
pretty-print artefaktů a interaktivní dotaz s validovanými volbami.

Závisí na knihovně ``rich`` pro markdown rendering a interaktivní prompt.
"""

from __future__ import annotations

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.prompt import Prompt

from agentic.orchestrator.state_machine import CheckpointDecision


def show_artifact(console: Console, title: str, content: str) -> None:
    """Vyrenderuj artefakt v markdown rámečku s nadpisem."""
    console.print(Panel(Markdown(content), title=title, border_style="cyan"))


def ask_user(
    console: Console,
    *,
    phase: str,
    verdict: str,
    iteration: int,
    max_iterations: int,
) -> CheckpointDecision:
    """Zeptej se uživatele, jak pokračovat po skončené iteraci.

    Argumenty:
        console: ``rich`` Console pro výstup.
        phase: Lidský název fáze (zobrazí se v hlavičce checkpointu).
        verdict: Verdikt kritika (``APPROVE`` / ``NEEDS_REVISION`` /
            ``REJECT`` / ``UNKNOWN``). Použije se pro nastavení rozumného
            defaultu.
        iteration: Číslo aktuální iterace (1-based).
        max_iterations: Maximální počet iterací z konfigurace.

    Vrací :class:`CheckpointDecision`. Default volby:

    * verdikt ``NEEDS_REVISION`` → default ``iterate``;
    * jinak → default ``approve``.
    """
    console.print()
    console.rule(f"[bold yellow]Checkpoint: {phase} (iterace {iteration}/{max_iterations})")
    console.print(f"Verdikt kritika: [bold]{verdict}[/bold]")
    console.print()
    console.print("Možnosti:")
    console.print("  [green]a[/green] — approve (jdi dál i přes výhrady kritika)")
    console.print("  [yellow]i[/yellow] — iterate (nech autora opravit dle oponentury)")
    console.print("  [red]r[/red] — reject (zruš celý běh)")
    console.print("  [cyan]e[/cyan] — edit (přidej vlastní feedback k oponentuře)")

    choice = Prompt.ask(
        "Co dál?",
        choices=["a", "i", "r", "e"],
        default="i" if verdict == "NEEDS_REVISION" else "a",
    )

    if choice == "a":
        return CheckpointDecision(action="approve")
    if choice == "r":
        return CheckpointDecision(action="reject")
    if choice == "e":
        feedback = Prompt.ask("Tvůj dodatečný feedback (volitelné)")
        return CheckpointDecision(action="iterate", feedback=feedback)
    return CheckpointDecision(action="iterate")
