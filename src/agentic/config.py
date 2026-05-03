"""Konfigurace per target repo.

Tento modul abstrahuje "kde běží agent vůči target repu":

* :class:`RepoConfig` drží cestu k target repu + cesty k podadresářům
  (``runs_dir``, ``adr_dir``, ``proposed_changes_dir``), model a iterace.
* :func:`load_config` najde ``.agentic/config.toml`` v target repu a načte
  override hodnot. Pokud konfigurák není, vrátí defaulty (zero-config
  first-run).
* :func:`ensure_agentic_dir` vytvoří ``.agentic/`` adresář v target repu
  při prvním běhu, včetně ``.gitignore`` šablony.

Layout v target repu (po prvním běhu)::

    <target-repo>/
    └── .agentic/
        ├── .gitignore               # ignoruje .log, ponechává *.md
        ├── config.toml              # volitelný override (po `agentic init`)
        └── runs/
            └── <run-id>/
                ├── task.txt
                ├── 01_requirements.md
                ├── ...
                └── proposed_changes/   # výstup Implementeru (později)
"""

from __future__ import annotations

import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path


DEFAULT_AGENTIC_DIR = ".agentic"
DEFAULT_RUNS_SUBDIR = "runs"
DEFAULT_ADR_DIR = "docs/adr"
"""Default cesty (lze přepsat v ``.agentic/config.toml``)."""

DEFAULT_MODEL = "claude-opus-4-7"
DEFAULT_MAX_ITERATIONS = 3

GITIGNORE_TEMPLATE = """\
# Logy raw SDK zpráv (debug, neukládat do gitu).
*.log

# Pokud chceš drživit jen schválené dokumenty, můžeš přidat:
# runs/*/proposed_changes/
"""


@dataclass
class RepoConfig:
    """Per-target-repo nastavení.

    Atributy:
        target_repo: Absolutní cesta k cílovému repozitáři, kde běží agentní
            workflow.
        agentic_dir: Adresář pro artefakty, default ``<target>/.agentic``.
        runs_dir: Adresář pro jednotlivé runy, default ``<agentic>/runs``.
        adr_dir: (Volitelný) adresář pro promotnuté ADRs, default ``docs/adr``
            relativně k target repu. Vznikne až po explicitním promote.
        model: ID modelu pro všechny agenty.
        max_iterations: Max iterací autor↔kritik před eskalací na uživatele.
        stacks: Seznam detekovaných stacků (např. ``["dotnet", "react"]``).
            Doplňuje :func:`agentic.detect.detect_stacks`.
    """

    target_repo: Path
    agentic_dir: Path
    runs_dir: Path
    adr_dir: Path
    model: str = DEFAULT_MODEL
    max_iterations: int = DEFAULT_MAX_ITERATIONS
    stacks: list[str] = field(default_factory=list)

    @property
    def proposed_changes_subdir(self) -> str:
        """Jméno podadresáře v rámci runu, kam Implementer píše návrhy změn."""
        return "proposed_changes"


def _resolve_repo(repo_path: Path | str | None) -> Path:
    """Spočti absolutní cestu k target repu (default = cwd)."""
    if repo_path is None:
        return Path.cwd().resolve()
    p = Path(repo_path).expanduser().resolve()
    if not p.exists():
        raise FileNotFoundError(f"Target repo path neexistuje: {p}")
    if not p.is_dir():
        raise NotADirectoryError(f"Target repo cesta není adresář: {p}")
    return p


def load_config(repo_path: Path | str | None = None) -> RepoConfig:
    """Načti konfiguraci pro target repo.

    Zero-config: pokud ``<target>/.agentic/config.toml`` neexistuje, vrátí
    se defaulty. Konfigurák je *volitelný* — vytvoří ho ``agentic init``
    nebo ho uživatel napíše ručně.

    Argumenty:
        repo_path: Absolutní/relativní cesta k target repu. ``None`` =
            použít aktuální adresář.

    Vrací inicializovaný :class:`RepoConfig` (volající dále zavolá
    :func:`ensure_agentic_dir`, pokud chce na disku vytvořit strukturu).
    """
    target = _resolve_repo(repo_path)
    agentic_dir = target / DEFAULT_AGENTIC_DIR
    runs_dir = agentic_dir / DEFAULT_RUNS_SUBDIR
    adr_dir = target / DEFAULT_ADR_DIR
    model = DEFAULT_MODEL
    max_iterations = DEFAULT_MAX_ITERATIONS

    config_file = agentic_dir / "config.toml"
    if config_file.exists():
        with config_file.open("rb") as fh:
            data = tomllib.load(fh)
        paths = data.get("paths", {})
        if "runs_dir" in paths:
            runs_dir = (target / paths["runs_dir"]).resolve()
        if "adr_dir" in paths:
            adr_dir = (target / paths["adr_dir"]).resolve()
        run_cfg = data.get("run", {})
        model = run_cfg.get("model", model)
        max_iterations = int(run_cfg.get("max_iterations", max_iterations))

    return RepoConfig(
        target_repo=target,
        agentic_dir=agentic_dir,
        runs_dir=runs_dir,
        adr_dir=adr_dir,
        model=model,
        max_iterations=max_iterations,
    )


def ensure_agentic_dir(config: RepoConfig) -> None:
    """Vytvoř ``.agentic/`` strukturu v target repu, pokud neexistuje.

    Idempotentní: opakované volání nic nezhoršuje. Vytvoří:

    * ``<target>/.agentic/``
    * ``<target>/.agentic/runs/``
    * ``<target>/.agentic/.gitignore`` (jen pokud zatím není)

    Volá se na začátku každého runu.
    """
    config.agentic_dir.mkdir(parents=True, exist_ok=True)
    config.runs_dir.mkdir(parents=True, exist_ok=True)
    gitignore = config.agentic_dir / ".gitignore"
    if not gitignore.exists():
        gitignore.write_text(GITIGNORE_TEMPLATE, encoding="utf-8")


def write_default_config(config: RepoConfig) -> Path:
    """Napiš defaultní ``config.toml`` (volitelné — pro ``agentic init``).

    Idempotentní: pokud už existuje, nic neudělá a vrátí jeho cestu.
    """
    ensure_agentic_dir(config)
    path = config.agentic_dir / "config.toml"
    if path.exists():
        return path
    stacks_repr = ", ".join(f'"{s}"' for s in config.stacks)
    content = f"""\
# Konfigurace pro agentic — odkomentuj a uprav, co potřebuješ.

[project]
# Detekované stacky (autodetekce při init):
stacks = [{stacks_repr}]

[paths]
# Cesty jsou relativní k tomuto target repu.
runs_dir = "{DEFAULT_AGENTIC_DIR}/{DEFAULT_RUNS_SUBDIR}"
adr_dir = "{DEFAULT_ADR_DIR}"

[run]
model = "{config.model}"
max_iterations = {config.max_iterations}
"""
    path.write_text(content, encoding="utf-8")
    return path


def is_brownfield(target_repo: Path) -> bool:
    """Detekuj brownfield (existující kód) vs greenfield (prázdný / jen .git).

    Pravidlo: target repo je *brownfield*, pokud obsahuje cokoliv jiného
    než ``.git/``, ``.agentic/``, ``.DS_Store`` a podobný harmless metadata.
    Tj. greenfield = "v podstatě prázdný adresář".
    """
    ignored = {".git", ".agentic", ".DS_Store", ".gitignore"}
    try:
        for entry in target_repo.iterdir():
            if entry.name in ignored:
                continue
            return True
    except FileNotFoundError:
        pass
    return False


# Diagnostika: dovoluje `python -m agentic.config /path/to/repo`
if __name__ == "__main__":  # pragma: no cover
    target = sys.argv[1] if len(sys.argv) > 1 else "."
    cfg = load_config(target)
    print(f"target_repo: {cfg.target_repo}")
    print(f"agentic_dir: {cfg.agentic_dir}")
    print(f"runs_dir:    {cfg.runs_dir}")
    print(f"adr_dir:     {cfg.adr_dir}")
    print(f"model:       {cfg.model}")
    print(f"brownfield:  {is_brownfield(cfg.target_repo)}")
