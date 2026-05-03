"""CLI vstupní bod — orchestruje workflow nad libovolným target repem.

Použití::

    # 1) Spusť run nad target repem (zadání jako CLI arg):
    .venv/bin/agentic --repo /path/to/my-app run "Přidej OAuth login"

    # 2) Bez argu se otevře editor (VS Code / $EDITOR):
    .venv/bin/agentic --repo /path/to/my-app run

    # 3) Zadání ze souboru:
    .venv/bin/agentic --repo /path/to/my-app run --task-file task.md

    # 4) Volitelná inicializace (zapíše .agentic/config.toml):
    .venv/bin/agentic --repo /path/to/my-app init

    # 5) Vypiš historii runů v target repu:
    .venv/bin/agentic --repo /path/to/my-app list

    # 6) Vyrenderuj artefakty konkrétního runu:
    .venv/bin/agentic --repo /path/to/my-app show <run-id>

Pokud ``--repo`` chybí, bere se aktuální adresář (``cwd``).

Auth: systém využije přihlášenou Claude Code session (``claude /login``)
nebo ``ANTHROPIC_API_KEY`` v prostředí, pokud je nastavený.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from rich.console import Console

from agentic.agents import (
    architect,
    architecture_critic,
    code_reviewer,
    implementer_csharp,
    implementer_react,
    repo_scout,
    requirements_analyst,
    requirements_critic,
)
from agentic.config import (
    RepoConfig,
    is_brownfield,
    load_config,
    write_default_config,
)
from agentic.detect import detect_stacks
from agentic.editor import edit_task_interactively
from agentic.orchestrator.checkpoints import show_artifact
from agentic.orchestrator.parallel_phase import run_parallel_implementation_phase
from agentic.orchestrator.runner import run_author_critic_phase
from agentic.orchestrator.workspace import Workspace


# ---------------------------------------------------------------------------
# Orchestrace všech implementovaných fází
# ---------------------------------------------------------------------------


async def run_all_phases(
    workspace: Workspace,
    console: Console,
    max_iterations: int,
    *,
    auto_approve: bool = False,
) -> bool:
    """Spusť všechny implementované fáze sekvenčně.

    Při zamítnutí kterékoli fáze se běh ukončí s ``False``.
    Při ``auto_approve=True`` se neptáme uživatele — workflow běží do konce.
    """
    if is_brownfield(workspace.config.target_repo):
        console.rule("[bold magenta]Pre-step: Repo Scout (brownfield)")
        console.print("[dim]Skenuju existující repo, vyrobím 00_repo_context.md...[/dim]")
        scout_text = await repo_scout.run(workspace)
        show_artifact(console, "00_repo_context.md", scout_text)
        console.print("[green]✓ Repo Scout hotov.[/green]\n")

    ok = await run_author_critic_phase(
        workspace=workspace,
        console=console,
        phase_label="Fáze 1: Analýza požadavků",
        author=requirements_analyst.run,
        critic=requirements_critic.run,
        author_artifact=requirements_analyst.ARTIFACT,
        critic_artifact=requirements_critic.ARTIFACT,
        max_iterations=max_iterations,
        auto_approve=auto_approve,
    )
    if not ok:
        return False

    ok = await run_author_critic_phase(
        workspace=workspace,
        console=console,
        phase_label="Fáze 2: Architektonický návrh",
        author=architect.run,
        critic=architecture_critic.run,
        author_artifact=architect.ARTIFACT,
        critic_artifact=architecture_critic.ARTIFACT,
        max_iterations=max_iterations,
        auto_approve=auto_approve,
    )
    if not ok:
        return False

    # === Fáze 3: implementace + code review ================================
    # Spustíme jen implementery, jejichž stacky byly v target repu detekované
    # (greenfield) nebo o kterých mluví design (kdykoli). Aktuálně rozlišujeme
    # podle detected stacks, jinak default = oba.
    implementers: dict[str, callable] = {}
    stacks_lower = {s.lower() for s in workspace.config.stacks}
    has_signal = bool(stacks_lower)
    if (not has_signal) or "dotnet" in stacks_lower:
        implementers["C# / .NET"] = implementer_csharp.run
    if (not has_signal) or "react" in stacks_lower or "node" in stacks_lower:
        implementers["React / TS"] = implementer_react.run

    ok = await run_parallel_implementation_phase(
        workspace=workspace,
        console=console,
        phase_label="Fáze 3: Implementace + Code Review",
        implementers=implementers,
        reviewer=code_reviewer.run,
        review_artifact=code_reviewer.ARTIFACT,
        auto_approve=auto_approve,
        max_iterations=max_iterations,
    )
    if not ok:
        return False

    console.print("\n[bold green]✓ Všechny implementované fáze hotové.[/bold green]")
    console.print(f"[dim]Run: {workspace.root}[/dim]")
    return True


# ---------------------------------------------------------------------------
# Subcommand handlery
# ---------------------------------------------------------------------------


def _resolve_task(args: argparse.Namespace) -> str | None:
    """Najdi zdroj zadání: CLI arg → --task-file → editor."""
    if args.task:
        return args.task.strip() or None
    if args.task_file:
        text = Path(args.task_file).expanduser().read_text(encoding="utf-8").strip()
        return text or None
    return edit_task_interactively()


def _print_header(console: Console, config: RepoConfig, task: str) -> None:
    auth = "ANTHROPIC_API_KEY" if os.environ.get("ANTHROPIC_API_KEY") else "Claude Code session"
    stacks_str = ", ".join(config.stacks) if config.stacks else "(zatím nedetekováno)"
    mode = "brownfield" if is_brownfield(config.target_repo) else "greenfield"
    console.print(
        f"[bold]Target repo:[/bold] [cyan]{config.target_repo}[/cyan]\n"
        f"[bold]Mode:[/bold] {mode}\n"
        f"[bold]Stacky:[/bold] {stacks_str}\n"
        f"[bold]Model:[/bold] {config.model}\n"
        f"[bold]Auth:[/bold] [dim]{auth}[/dim]\n"
        f"[bold]Task:[/bold] {task}\n"
    )


def cmd_run(args: argparse.Namespace) -> int:
    config = load_config(args.repo)
    config.stacks = detect_stacks(config.target_repo)
    if args.max_iterations is not None:
        config.max_iterations = args.max_iterations

    task = _resolve_task(args)
    if not task:
        print("Zadání je prázdné — run zrušen.", file=sys.stderr)
        return 1

    console = Console()
    workspace = Workspace.create(config, task)
    _print_header(console, config, task)
    if args.auto_approve:
        console.print("[yellow]⚠ --auto-approve: checkpointy se neptají uživatele.[/yellow]\n")

    try:
        ok = asyncio.run(
            run_all_phases(
                workspace,
                console,
                config.max_iterations,
                auto_approve=args.auto_approve,
            )
        )
    except KeyboardInterrupt:
        console.print("\n[red]Přerušeno uživatelem.[/red]")
        return 130

    return 0 if ok else 1


def cmd_init(args: argparse.Namespace) -> int:
    config = load_config(args.repo)
    config.stacks = detect_stacks(config.target_repo)
    path = write_default_config(config)
    print(f"Config zapsán do: {path}")
    print(f"Detekované stacky: {config.stacks or '(žádné)'}")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    config = load_config(args.repo)
    if not config.runs_dir.exists():
        print("(žádné runy)")
        return 0
    runs = sorted([p for p in config.runs_dir.iterdir() if p.is_dir()])
    if not runs:
        print("(žádné runy)")
        return 0
    for run in runs:
        artifacts = sorted(p.name for p in run.iterdir() if p.suffix == ".md")
        print(f"{run.name}  [{len(artifacts)} artefaktů]")
    return 0


async def _continue_phase3(
    workspace: Workspace, console: Console, *, max_iterations: int, auto_approve: bool
) -> bool:
    """Re-run fáze 3 nad existujícím runem s code review jako revision_context.

    Předpoklad: ``06_code_review.md`` existuje (jinak není co iterovat).
    Implementery vybíráme podle toho, co je už v ``proposed_changes/``.
    """
    if not workspace.has_artifact(code_reviewer.ARTIFACT):
        raise ValueError(
            f"Run {workspace.run_id} nemá {code_reviewer.ARTIFACT} — není co iterovat."
        )
    initial_review = workspace.read_artifact(code_reviewer.ARTIFACT)

    pc = workspace.proposed_changes_dir
    implementers: dict[str, callable] = {}
    if (pc / "backend").exists():
        implementers["C# / .NET"] = implementer_csharp.run
    if (pc / "frontend").exists():
        implementers["React / TS"] = implementer_react.run

    if not implementers:
        raise ValueError(
            f"Run {workspace.run_id} nemá žádný proposed_changes/{{backend,frontend}}/ — co iterovat?"
        )

    from agentic.orchestrator.parallel_phase import run_parallel_implementation_phase

    return await run_parallel_implementation_phase(
        workspace=workspace,
        console=console,
        phase_label="Iterace fáze 3 (oprava dle review)",
        implementers=implementers,
        reviewer=code_reviewer.run,
        review_artifact=code_reviewer.ARTIFACT,
        auto_approve=auto_approve,
        max_iterations=max_iterations,
        initial_revision_context=initial_review,
    )


def cmd_continue(args: argparse.Namespace) -> int:
    """Pokračuj v existujícím runu — implementeři opraví dle existujícího code review."""
    config = load_config(args.repo)
    if args.max_iterations is not None:
        config.max_iterations = args.max_iterations
    workspace = Workspace.load(config, args.run_id)
    console = Console()
    console.print(
        f"[bold]Continue run:[/bold] [cyan]{workspace.root}[/cyan]\n"
        f"[bold]Mode:[/bold] {'auto-approve' if args.auto_approve else 'interaktivní'}\n"
    )
    try:
        ok = asyncio.run(
            _continue_phase3(
                workspace,
                console,
                max_iterations=config.max_iterations,
                auto_approve=args.auto_approve,
            )
        )
    except (ValueError, FileNotFoundError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        console.print("\n[red]Přerušeno uživatelem.[/red]")
        return 130
    return 0 if ok else 1


def cmd_clean(args: argparse.Namespace) -> int:
    """Smaž staré runy v target repu (ponech posledních N nebo runy mladší X dní)."""
    import shutil
    from datetime import datetime, timedelta

    from agentic.web.process import is_pid_alive, load_meta

    config = load_config(args.repo)
    if not config.runs_dir.exists():
        print("(žádné runy)")
        return 0

    runs = sorted(
        [p for p in config.runs_dir.iterdir() if p.is_dir()],
        key=lambda p: p.name,
        reverse=True,  # nejnovější první
    )
    if not runs:
        print("(žádné runy)")
        return 0

    keep: set[Path] = set()
    if args.keep_last is not None:
        keep.update(runs[: args.keep_last])
    if args.older_than is not None:
        cutoff = datetime.now() - timedelta(days=args.older_than)
        for r in runs:
            mtime = datetime.fromtimestamp(r.stat().st_mtime)
            if mtime > cutoff:
                keep.add(r)

    to_delete = [r for r in runs if r not in keep]
    # Nikdy nemažeme aktuálně běžící runy.
    safe_delete: list[Path] = []
    for r in to_delete:
        meta = load_meta(r)
        if meta is not None and meta.status == "running" and is_pid_alive(meta.pid):
            print(f"⚠ Přeskakuju běžící run: {r.name} (PID {meta.pid})")
            continue
        safe_delete.append(r)

    if not safe_delete:
        print("Nic ke smazání.")
        return 0

    print(f"Smaže se {len(safe_delete)} runů (zachová se {len(keep)}):")
    for r in safe_delete:
        print(f"  - {r.name}")

    if not args.yes:
        try:
            confirm = input("Pokračovat? [y/N] ").strip().lower()
        except EOFError:
            confirm = ""
        if confirm not in {"y", "yes"}:
            print("Zrušeno.")
            return 1

    for r in safe_delete:
        shutil.rmtree(r, ignore_errors=True)
    print(f"Smazáno {len(safe_delete)} runů.")
    return 0


def cmd_promote(args: argparse.Namespace) -> int:
    """Zkopíruj schválené dokumenty do `<target>/docs/` v target repu.

    Mapování (relativně k target repu):

    * ``01_requirements.md`` → ``docs/requirements.md``
    * ``03_design.md`` → ``docs/architecture.md``
    * ``06_code_review.md`` → ``docs/code_review.md`` (pokud existuje)

    Soubor se přepíše bez varování. Pokud je v target repu už novější verze,
    promote stejně přepíše — uživatel zodpovídá za commit/diff.
    """
    import shutil

    config = load_config(args.repo)
    workspace = Workspace.load(config, args.run_id)
    docs_dir = config.target_repo / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)

    mapping = {
        "01_requirements.md": docs_dir / "requirements.md",
        "03_design.md": docs_dir / "architecture.md",
        "06_code_review.md": docs_dir / "code_review.md",
    }

    promoted: list[tuple[str, Path]] = []
    skipped: list[str] = []
    for src_name, dst in mapping.items():
        src = workspace.root / src_name
        if not src.exists():
            skipped.append(src_name)
            continue
        shutil.copy2(src, dst)
        promoted.append((src_name, dst))

    print(f"Promotováno z run {args.run_id}:")
    for src_name, dst in promoted:
        rel = dst.relative_to(config.target_repo)
        print(f"  {src_name} → {rel}")
    if skipped:
        print(f"Přeskočeno (neexistuje v runu): {', '.join(skipped)}")
    if not promoted:
        print("Nic se nepromovalo.")
        return 1
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    config = load_config(args.repo)
    workspace = Workspace.load(config, args.run_id)
    console = Console()
    for path in sorted(workspace.root.iterdir()):
        if path.suffix != ".md":
            continue
        show_artifact(console, path.name, path.read_text(encoding="utf-8"))
    return 0


def cmd_web(args: argparse.Namespace) -> int:
    """Spusť lokální web UI.

    Bez ``--repo`` jede multi-repo mód (čte ``~/.agentic/repos.json``).
    S ``--repo`` jede single-repo mód (registry se ignoruje, vidíš jen ten repo).
    """
    import threading
    import webbrowser

    import uvicorn

    from agentic.web.app import create_app

    refresh = None if args.no_refresh else args.refresh
    fixed_repo = None
    if args.repo is not None:
        fixed_repo = load_config(args.repo).target_repo
    app = create_app(fixed_repo=fixed_repo, auto_refresh_seconds=refresh)

    url = f"http://{args.host}:{args.port}"
    print(f"Web UI běží na {url}")
    if fixed_repo is not None:
        print(f"Single-repo mode: {fixed_repo}")
    else:
        from agentic.registry import REGISTRY_FILE, load_repos

        repos = load_repos()
        print(f"Multi-repo mode (registry: {REGISTRY_FILE})")
        if repos:
            print(f"Registrovaná repa ({len(repos)}):")
            for r in repos:
                print(f"  · {r}")
        else:
            print("Žádná repa zatím zaregistrovaná. Můžeš je přidat přes web.")
    print("Zastavíš Ctrl-C.")

    if not args.no_open:
        threading.Timer(0.7, lambda: webbrowser.open(url)).start()

    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return 0


# ---------------------------------------------------------------------------
# Argument parser
# ---------------------------------------------------------------------------


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agentic",
        description="Multi-agent orchestrátor pro vývoj SW (běží nad libovolným target repem).",
    )
    parser.add_argument(
        "--repo",
        default=None,
        help="Cesta k target repu (default: aktuální adresář).",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="Spusť nový run nad target repem.")
    p_run.add_argument(
        "task",
        nargs="?",
        default=None,
        help="Zadání jako CLI arg. Pokud chybí, otevře se editor.",
    )
    p_run.add_argument(
        "--task-file",
        default=None,
        help="Cesta k souboru se zadáním (markdown).",
    )
    p_run.add_argument(
        "--max-iterations",
        type=int,
        default=None,
        help="Max iterací autor↔kritik (default z config / 2).",
    )
    p_run.add_argument(
        "--auto-approve",
        action="store_true",
        help="Skip HITL checkpointů — workflow jede do konce. Pro web/CI mode.",
    )
    p_run.set_defaults(func=cmd_run)

    p_init = sub.add_parser("init", help="Vytvoř .agentic/config.toml v target repu.")
    p_init.set_defaults(func=cmd_init)

    p_list = sub.add_parser("list", help="Vypiš runy v target repu.")
    p_list.set_defaults(func=cmd_list)

    p_show = sub.add_parser("show", help="Vyrenderuj artefakty zadaného runu.")
    p_show.add_argument("run_id", help="ID runu (z `agentic list`).")
    p_show.set_defaults(func=cmd_show)

    p_continue = sub.add_parser(
        "continue",
        help="Pokračuj v existujícím runu — implementeři opraví dle code review.",
    )
    p_continue.add_argument("run_id", help="ID runu, ve kterém pokračovat.")
    p_continue.add_argument(
        "--auto-approve",
        action="store_true",
        help="Skip HITL checkpointů.",
    )
    p_continue.add_argument(
        "--max-iterations",
        type=int,
        default=None,
        help="Max iterací autor↔kritik (default z config / 2).",
    )
    p_continue.set_defaults(func=cmd_continue)

    p_clean = sub.add_parser(
        "clean",
        help="Smaž staré runy v target repu (ponech posledních N nebo mladší X dní).",
    )
    p_clean.add_argument(
        "--keep-last",
        type=int,
        default=10,
        help="Zachovej posledních N runů (default 10).",
    )
    p_clean.add_argument(
        "--older-than",
        type=int,
        default=None,
        help="Zachovej runy mladší než N dní. Kombinuje se s --keep-last (union).",
    )
    p_clean.add_argument(
        "--yes",
        action="store_true",
        help="Neptej se na potvrzení.",
    )
    p_clean.set_defaults(func=cmd_clean)

    p_promote = sub.add_parser(
        "promote",
        help="Zkopíruj schválené dokumenty z runu do <target>/docs/.",
    )
    p_promote.add_argument("run_id", help="ID runu (z `agentic list`).")
    p_promote.set_defaults(func=cmd_promote)

    p_web = sub.add_parser("web", help="Spusť lokální web UI pro prohlížení runů.")
    p_web.add_argument("--host", default="127.0.0.1", help="Bind host (default 127.0.0.1).")
    p_web.add_argument("--port", type=int, default=7777, help="Port (default 7777).")
    p_web.add_argument(
        "--refresh",
        type=int,
        default=5,
        help="Auto-refresh detailu runu v sekundách (default 5).",
    )
    p_web.add_argument(
        "--no-refresh",
        action="store_true",
        help="Vypni auto-refresh (statické prohlížení historie).",
    )
    p_web.add_argument(
        "--no-open",
        action="store_true",
        help="Neotvírej automaticky prohlížeč.",
    )
    p_web.set_defaults(func=cmd_web)

    return parser


def main() -> int:
    """CLI entrypoint. Vrací návratový kód procesu.

    Návratové kódy:

    * ``0`` — úspěch.
    * ``1`` — uživatel zrušil / prázdné zadání / běh zamítnut.
    * ``130`` — Ctrl-C.
    """
    load_dotenv()
    parser = _build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
