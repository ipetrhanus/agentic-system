"""Spouštění a sledování CLI runů jako subprocess z web UI.

Web UI nepouští workflow přímo v Python procesu serveru — místo toho
spouští samostatný ``agentic run --auto-approve`` subprocess. Důvody:

* Crash izolace (výjimka v agentu shodí jen subprocess, ne celý server).
* Více souběžných runů.
* CLI binary je už hotová cesta — webový spouštěč je tenký wrapper.

Stav každého runu se trackuje v souboru ``<run>/.web_run.json``. Polling
detail page čte tento soubor a kontroluje, jestli PID stále žije.
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

from agentic.config import RepoConfig
from agentic.web.runs import RunInfo


WebStatus = Literal["running", "done", "failed", "cancelled"]


@dataclass
class WebRunMeta:
    """Metadata o web-spuštěném runu, perzistovaná v ``.web_run.json``."""

    pid: int
    started_at: datetime
    task_file: str
    log_path: str
    status: WebStatus
    finished_at: datetime | None = None
    exit_code: int | None = None

    def to_dict(self) -> dict:
        return {
            "pid": self.pid,
            "started_at": self.started_at.isoformat(),
            "task_file": self.task_file,
            "log_path": self.log_path,
            "status": self.status,
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
            "exit_code": self.exit_code,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "WebRunMeta":
        return cls(
            pid=int(data["pid"]),
            started_at=datetime.fromisoformat(data["started_at"]),
            task_file=data["task_file"],
            log_path=data["log_path"],
            status=data["status"],
            finished_at=(
                datetime.fromisoformat(data["finished_at"]) if data.get("finished_at") else None
            ),
            exit_code=data.get("exit_code"),
        )


def _meta_path(run_dir: Path) -> Path:
    return run_dir / ".web_run.json"


def load_meta(run_dir: Path) -> WebRunMeta | None:
    """Načti web-run metadata, pokud existují."""
    p = _meta_path(run_dir)
    if not p.exists():
        return None
    try:
        return WebRunMeta.from_dict(json.loads(p.read_text(encoding="utf-8")))
    except (json.JSONDecodeError, KeyError, ValueError):
        return None


def save_meta(run_dir: Path, meta: WebRunMeta) -> None:
    _meta_path(run_dir).write_text(json.dumps(meta.to_dict(), indent=2), encoding="utf-8")


def is_pid_alive(pid: int) -> bool:
    """True, pokud proces s daným PID stále existuje."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def reconcile_status(run_dir: Path, run: RunInfo | None = None) -> WebStatus | None:
    """Aktualizuj status v ``.web_run.json`` na základě skutečnosti.

    Pokud meta říká "running", ale PID je mrtvý:
    * pokud existuje očekávaný terminální artefakt → done
    * jinak failed

    Vrací aktualizovaný status (nebo None, pokud meta neexistuje).
    """
    meta = load_meta(run_dir)
    if meta is None:
        return None

    if meta.status != "running":
        return meta.status

    if is_pid_alive(meta.pid):
        return "running"

    # PID mrtvý — určíme done vs failed podle terminálního artefaktu.
    # Heuristika: pokud existuje 04_design_critique.md (fáze 2 doběhla),
    # považujeme to za "done" pro účely web UI. (Ne nutně "approved".)
    has_phase2 = (run_dir / "04_design_critique.md").exists()
    has_phase3 = (run_dir / "06_code_review.md").exists()
    new_status: WebStatus = "done" if (has_phase2 or has_phase3) else "failed"
    meta.status = new_status
    meta.finished_at = datetime.now()
    save_meta(run_dir, meta)
    return new_status


def spawn_run(
    config: RepoConfig,
    task: str,
    *,
    max_iterations: int | None = None,
) -> tuple[Path, WebRunMeta]:
    """Spusť ``agentic run --auto-approve`` jako subprocess.

    Vrací ``(run_dir, meta)``. ``run_dir`` je ``.agentic/runs/<id>/``,
    který se v rámci pre-spawn fáze (``Workspace.create``) vytvoří
    samostatným voláním Python API — pak se subprocess spouští s
    ``--task-file`` a běží v rámci toho workspace.
    """
    # Importujeme až tady, ať web modul není zatížen agent SDK importem
    # už při startu.
    from agentic.config import ensure_agentic_dir, load_config
    from agentic.detect import detect_stacks
    from agentic.orchestrator.workspace import Workspace

    fresh = load_config(config.target_repo)
    fresh.stacks = detect_stacks(fresh.target_repo)
    if max_iterations is not None:
        fresh.max_iterations = max_iterations
    ensure_agentic_dir(fresh)

    workspace = Workspace.create(fresh, task)
    run_dir = workspace.root

    # Pro CLI subprocess uložíme task do dočasného souboru — workspace.user_task
    # je už zapsaný, ale CLI z něj sám nečte přes --task-file (čte CLI arg).
    task_fd, task_path = tempfile.mkstemp(prefix="agentic-task-", suffix=".md", text=True)
    with os.fdopen(task_fd, "w", encoding="utf-8") as fh:
        fh.write(task)

    log_path = run_dir / ".web_run.log"
    log_fh = open(log_path, "w", encoding="utf-8")

    cmd = [
        sys.executable,
        "-m",
        "agentic.cli",
        "--repo",
        str(fresh.target_repo),
        "run",
        "--task-file",
        task_path,
        "--auto-approve",
    ]
    if max_iterations is not None:
        cmd.extend(["--max-iterations", str(max_iterations)])

    proc = subprocess.Popen(  # noqa: S603 — řízený příkaz, ne user input shell.
        cmd,
        stdout=log_fh,
        stderr=subprocess.STDOUT,
        cwd=str(fresh.target_repo),
        start_new_session=True,
    )

    # Subprocess spustí svůj vlastní Workspace.create (jiný run_id), takže ten,
    # co jsme vytvořili tady, mu nepodáme. Ale my potřebujeme znát run_id,
    # který zaregistrujeme do UI. Řešení: smažeme náš pre-vytvořený workspace
    # a spawn-spouštěný subprocess se bude o nový run starat sám. Pak po krátké
    # chvíli zjistíme nový run.
    # Jednodušší: necháme subprocess vytvořit svůj run a my si ho pak najdeme.
    # Alternativně: použijeme náš workspace + subprocess s flag --reuse-run-id,
    # což zatím není implementováno.
    # Pragmaticky: smažeme pre-vytvořený run a budeme polovat podle časové
    # blízkosti nového runu.
    shutil.rmtree(run_dir, ignore_errors=True)

    # Najdi nově vzniklý run (vznikne během prvních ~2-3 sekund).
    new_run_dir = _wait_for_new_run(fresh.runs_dir, timeout_seconds=10.0)
    if new_run_dir is None:
        # Subprocess se nezdařil nastartovat dostatečně rychle — uložíme
        # alespoň meta do staré cesty, ať user vidí "failed".
        new_run_dir = run_dir
        new_run_dir.mkdir(parents=True, exist_ok=True)
        (new_run_dir / "task.txt").write_text(task, encoding="utf-8")

    meta = WebRunMeta(
        pid=proc.pid,
        started_at=datetime.now(),
        task_file=task_path,
        log_path=str(log_path),
        status="running",
    )
    # Přesuneme log do nového run_dir, ať je u svých artefaktů.
    new_log = new_run_dir / ".web_run.log"
    if str(log_path) != str(new_log):
        try:
            shutil.move(str(log_path), str(new_log))
            meta.log_path = str(new_log)
        except FileNotFoundError:
            pass
    save_meta(new_run_dir, meta)
    return new_run_dir, meta


def _wait_for_new_run(runs_dir: Path, *, timeout_seconds: float = 10.0) -> Path | None:
    """Polling: vrať nově vzniklý run dir (nejnovější mtime), nebo None na timeout."""
    import time

    deadline = time.monotonic() + timeout_seconds
    seen_before: set[str] = (
        {p.name for p in runs_dir.iterdir() if p.is_dir()} if runs_dir.exists() else set()
    )
    while time.monotonic() < deadline:
        if runs_dir.exists():
            current = {p.name for p in runs_dir.iterdir() if p.is_dir()}
            new_ids = current - seen_before
            if new_ids:
                # Vrať nejnovější (chronologicky podle ID, které je timestamp).
                newest = max(new_ids)
                return runs_dir / newest
        time.sleep(0.2)
    return None


def spawn_continue(
    config: RepoConfig,
    run_dir: Path,
    *,
    max_iterations: int | None = None,
) -> WebRunMeta:
    """Spusť ``agentic continue <run-id> --auto-approve`` jako subprocess.

    Vyžaduje, aby ``run_dir`` obsahoval ``06_code_review.md``. Po dokončení
    bude code review aktualizovaný (nebo nový) a ``proposed_changes/{backend,frontend}/``
    obsahují opravené verze.

    Aktualizuje (přepíše) ``.web_run.json`` v ``run_dir`` na nový PID a status.
    """
    log_path = run_dir / ".web_run.log"
    # Append, ne write — chceme zachovat historii předchozího runu.
    log_fh = open(log_path, "a", encoding="utf-8")
    log_fh.write(f"\n\n=== CONTINUE @ {datetime.now().isoformat()} ===\n")
    log_fh.flush()

    cmd = [
        sys.executable,
        "-m",
        "agentic.cli",
        "--repo",
        str(config.target_repo),
        "continue",
        run_dir.name,
        "--auto-approve",
    ]
    if max_iterations is not None:
        cmd.extend(["--max-iterations", str(max_iterations)])

    proc = subprocess.Popen(  # noqa: S603
        cmd,
        stdout=log_fh,
        stderr=subprocess.STDOUT,
        cwd=str(config.target_repo),
        start_new_session=True,
    )

    meta = WebRunMeta(
        pid=proc.pid,
        started_at=datetime.now(),
        task_file="(continue from review)",
        log_path=str(log_path),
        status="running",
    )
    save_meta(run_dir, meta)
    return meta


def cancel_run(run_dir: Path) -> bool:
    """Zabije běžící subprocess. Vrátí True při úspěchu."""
    meta = load_meta(run_dir)
    if meta is None or meta.status != "running":
        return False
    if not is_pid_alive(meta.pid):
        meta.status = "failed"
        meta.finished_at = datetime.now()
        save_meta(run_dir, meta)
        return False
    try:
        # Zabijeme celou process group (start_new_session=True nám to umožňuje).
        os.killpg(os.getpgid(meta.pid), signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        return False
    meta.status = "cancelled"
    meta.finished_at = datetime.now()
    save_meta(run_dir, meta)
    return True


def delete_run(run_dir: Path) -> bool:
    """Smaž run dir, pokud nejede. Vrátí True při úspěchu."""
    meta = load_meta(run_dir)
    if meta is not None and meta.status == "running" and is_pid_alive(meta.pid):
        return False
    shutil.rmtree(run_dir, ignore_errors=True)
    return not run_dir.exists()


def tail_log(run_dir: Path, max_lines: int = 30) -> str:
    """Vrať posledních N řádek z ``.web_run.log`` (pokud existuje)."""
    log = run_dir / ".web_run.log"
    if not log.exists():
        return ""
    try:
        text = log.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    lines = text.splitlines()
    return "\n".join(lines[-max_lines:])
