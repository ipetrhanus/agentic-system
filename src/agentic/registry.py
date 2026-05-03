"""Repository registry — globální seznam target repů sledovaných ve web UI.

Soubor: ``~/.agentic/repos.json`` (per-uživatel). Jednoduchý JSON s polem
absolutních cest:

```json
{
  "repos": [
    "/Users/petr/projects/my-app",
    "/Users/petr/projects/legacy-system"
  ]
}
```

Web UI tento seznam čte při startu (a při každém požadavku, ať nemusíš
restartovat server po přidání repa) a používá ho jako zdroj výběru
v dropdownu. CLI registry sice nevyžaduje (běží jednorepový), ale dá se
do něj přidávat přes web POST `/repos/add`.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


REGISTRY_DIR = Path.home() / ".agentic"
REGISTRY_FILE = REGISTRY_DIR / "repos.json"


@dataclass
class RegistryError(Exception):
    """Chyba při práci s registry (např. neexistující cesta)."""

    message: str

    def __str__(self) -> str:
        return self.message


def _ensure_registry() -> None:
    REGISTRY_DIR.mkdir(parents=True, exist_ok=True)
    if not REGISTRY_FILE.exists():
        REGISTRY_FILE.write_text(json.dumps({"repos": []}, indent=2), encoding="utf-8")


def load_repos() -> list[Path]:
    """Vrať seznam registrovaných absolutních cest k target repům.

    Cesty, které už neexistují na disku, se silently přeskočí (registry
    se zachová, ale do UI se nedostanou — uživatel si může unregistrovat
    sám).
    """
    _ensure_registry()
    try:
        data = json.loads(REGISTRY_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    paths = [Path(p) for p in data.get("repos", [])]
    return [p for p in paths if p.exists() and p.is_dir()]


def register_repo(path: Path | str) -> Path:
    """Přidej repo do registry.

    Vrací výslednou absolutní cestu. Vyhodí ``RegistryError``, pokud
    cesta neexistuje.
    """
    p = Path(path).expanduser().resolve()
    if not p.exists():
        raise RegistryError(f"Cesta neexistuje: {p}")
    if not p.is_dir():
        raise RegistryError(f"Cesta není adresář: {p}")
    _ensure_registry()
    data = json.loads(REGISTRY_FILE.read_text(encoding="utf-8") or '{"repos": []}')
    repos: list[str] = data.get("repos", [])
    if str(p) not in repos:
        repos.append(str(p))
        data["repos"] = repos
        REGISTRY_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return p


def unregister_repo(path: Path | str) -> bool:
    """Odeber repo z registry. Vrátí True, pokud byl odebrán."""
    p = Path(path).expanduser().resolve()
    _ensure_registry()
    data = json.loads(REGISTRY_FILE.read_text(encoding="utf-8") or '{"repos": []}')
    repos: list[str] = data.get("repos", [])
    if str(p) in repos:
        repos.remove(str(p))
        data["repos"] = repos
        REGISTRY_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return True
    return False
