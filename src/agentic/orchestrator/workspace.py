"""Workspace — sdílený filesystem pro artefakty per run uvnitř target repa.

Workspace je jediný kanál, kterým si agenti vyměňují informace mezi sebou
a s uživatelem. Místo předávání velkých řetězců přes paměťové struktury
agenti čtou a zapisují **soubory** v adresáři
``<target-repo>/.agentic/runs/<run-id>/``.

Výhody:

* každý běh je auditovatelný — všechny kroky zůstanou na disku;
* artefakty jdou s projektem (lze commitnout, sdílet v týmu);
* SDK má přímý přístup přes built-in tooly :tool:`Read` / :tool:`Write`;
* artefakty jsou očíslované v pořadí fází, takže historie je čitelná.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from agentic.config import RepoConfig, ensure_agentic_dir


@dataclass
class Workspace:
    """Per-run úložiště versionovaných artefaktů uvnitř target repa.

    Adresářová struktura jednoho runu::

        <target-repo>/.agentic/runs/<run-id>/
            task.txt                       # původní zadání uživatele
            00_repo_context.md             # (brownfield) výstup Repo Scout
            01_requirements.md             # výstup Requirements Analyst
            02_requirements_critique.md    # výstup Requirements Critic
            03_design.md                   # výstup Architect
            04_design_critique.md          # výstup Architecture Critic
            ...
            proposed_changes/              # (později) výstup Implementeru
            .analyst.log                   # raw SDK zprávy pro debug
            .critic.log

    Atributy:
        config: Per-target-repo konfigurace.
        root: Absolutní cesta ke kořeni runu (``<target>/.agentic/runs/<id>/``).
        run_id: Identifikátor runu (timestamp + 6-hex sufix).
    """

    config: RepoConfig
    root: Path
    run_id: str

    @classmethod
    def create(cls, config: RepoConfig, user_task: str) -> "Workspace":
        """Vytvoř nový run uvnitř target repa a ulož do něj zadání.

        Idempotentně vytvoří ``.agentic/runs/`` strukturu (včetně
        ``.gitignore``), pokud zatím v target repu není.

        ``run_id`` má formát ``YYYYMMDD-HHMMSS-<6 hex>``.
        """
        ensure_agentic_dir(config)
        run_id = f"{datetime.now():%Y%m%d-%H%M%S}-{uuid4().hex[:6]}"
        root = config.runs_dir / run_id
        root.mkdir(parents=True, exist_ok=False)
        (root / "task.txt").write_text(user_task, encoding="utf-8")
        return cls(config=config, root=root, run_id=run_id)

    @classmethod
    def load(cls, config: RepoConfig, run_id: str) -> "Workspace":
        """Načti existující run podle ID. Použito při resume / show."""
        root = config.runs_dir / run_id
        if not root.exists():
            raise FileNotFoundError(f"Run {run_id} not found at {root}")
        return cls(config=config, root=root, run_id=run_id)

    def write_artifact(self, name: str, content: str) -> Path:
        """Ulož (přepiš) artefakt s daným jménem. Vrátí absolutní cestu."""
        path = self.root / name
        path.write_text(content, encoding="utf-8")
        return path

    def read_artifact(self, name: str) -> str:
        """Vrať obsah artefaktu jako text. Vyhodí ``FileNotFoundError``."""
        return (self.root / name).read_text(encoding="utf-8")

    def has_artifact(self, name: str) -> bool:
        """True pokud daný artefakt už existuje."""
        return (self.root / name).exists()

    @property
    def user_task(self) -> str:
        """Aktuální obsah ``task.txt``."""
        return (self.root / "task.txt").read_text(encoding="utf-8")

    @property
    def proposed_changes_dir(self) -> Path:
        """Adresář pro Implementer výstupy. Vytvoří se on-demand."""
        d = self.root / self.config.proposed_changes_subdir
        d.mkdir(parents=True, exist_ok=True)
        return d
