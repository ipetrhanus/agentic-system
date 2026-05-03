"""Run discovery — čtení runů z filesystem do paměťových struktur."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from agentic.config import RepoConfig


# Známé artefakty v pořadí, ve kterém vznikají. Pomáhá UI je seřadit
# podle fáze (a zobrazit human-readable jména).
KNOWN_ARTIFACTS: list[tuple[str, str]] = [
    ("00_repo_context.md", "Repo Scout — kontext existujícího repa"),
    ("01_requirements.md", "Fáze 1 — Requirements Analyst"),
    ("02_requirements_critique.md", "Fáze 1 — Requirements Critic"),
    ("03_design.md", "Fáze 2 — Architect"),
    ("04_design_critique.md", "Fáze 2 — Architecture Critic"),
    ("06_code_review.md", "Fáze 3 — Code Reviewer"),
]
"""Seznam ``(filename, human_label)``. Implementer notes jsou v podadresářích."""


@dataclass
class ArtifactInfo:
    """Metadata o jednom artefaktu uvnitř runu."""

    name: str
    label: str
    path: Path
    size_bytes: int
    mtime: datetime

    @property
    def size_human(self) -> str:
        kb = self.size_bytes / 1024
        return f"{kb:.1f} KB" if kb >= 1 else f"{self.size_bytes} B"


@dataclass
class RunInfo:
    """Metadata o jednom runu pro listování v dashboardu."""

    run_id: str
    root: Path
    task_excerpt: str  # první řádek task.txt (max 120 znaků)
    artifacts: list[ArtifactInfo]
    created_at: datetime
    last_modified: datetime

    @property
    def status(self) -> str:
        """Heuristika stavu: posledně vyrobený artefakt → název fáze."""
        if not self.artifacts:
            return "starting"
        last = self.artifacts[-1].name
        mapping = {
            "00_repo_context.md": "after Repo Scout",
            "01_requirements.md": "after Analyst",
            "02_requirements_critique.md": "after Requirements Critic",
            "03_design.md": "after Architect",
            "04_design_critique.md": "after Architecture Critic",
            "06_code_review.md": "after Code Reviewer (done)",
        }
        return mapping.get(last, last)


def list_runs(config: RepoConfig) -> list[RunInfo]:
    """Vrať seznam všech runů v target repu, seřazený od nejnovějšího."""
    if not config.runs_dir.exists():
        return []
    runs: list[RunInfo] = []
    for entry in config.runs_dir.iterdir():
        if not entry.is_dir():
            continue
        run = _build_run_info(entry)
        if run is not None:
            runs.append(run)
    runs.sort(key=lambda r: r.created_at, reverse=True)
    return runs


def load_run(config: RepoConfig, run_id: str) -> RunInfo | None:
    """Načti detail jednoho runu podle ID."""
    root = config.runs_dir / run_id
    if not root.exists() or not root.is_dir():
        return None
    return _build_run_info(root)


def _build_run_info(root: Path) -> RunInfo | None:
    task_file = root / "task.txt"
    if not task_file.exists():
        return None
    task_excerpt = task_file.read_text(encoding="utf-8").strip().splitlines()
    excerpt = (task_excerpt[0] if task_excerpt else "").strip()
    if len(excerpt) > 120:
        excerpt = excerpt[:117] + "..."

    artifacts: list[ArtifactInfo] = []
    name_to_label = dict(KNOWN_ARTIFACTS)
    for name, label in KNOWN_ARTIFACTS:
        path = root / name
        if path.exists():
            stat = path.stat()
            artifacts.append(
                ArtifactInfo(
                    name=name,
                    label=label,
                    path=path,
                    size_bytes=stat.st_size,
                    mtime=datetime.fromtimestamp(stat.st_mtime),
                )
            )

    # Implementer IMPLEMENTATION_NOTES.md v podadresářích proposed_changes/
    pc = root / "proposed_changes"
    if pc.exists():
        for sub in sorted(pc.iterdir()):
            notes = sub / "IMPLEMENTATION_NOTES.md"
            if notes.exists():
                stat = notes.stat()
                artifacts.append(
                    ArtifactInfo(
                        name=f"proposed_changes/{sub.name}/IMPLEMENTATION_NOTES.md",
                        label=f"Fáze 3 — Implementer ({sub.name})",
                        path=notes,
                        size_bytes=stat.st_size,
                        mtime=datetime.fromtimestamp(stat.st_mtime),
                    )
                )

    created = datetime.fromtimestamp(task_file.stat().st_mtime)
    last_mod = max((a.mtime for a in artifacts), default=created)

    return RunInfo(
        run_id=root.name,
        root=root,
        task_excerpt=excerpt,
        artifacts=artifacts,
        created_at=created,
        last_modified=last_mod,
    )
