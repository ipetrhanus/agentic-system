"""Autodetekce technologického stacku v target repu.

Sken kořenu target repa hledá manifest soubory a vrací seznam detekovaných
stacků (např. ``["dotnet", "react"]``). Výsledek se vkládá do system promptů
agentů, aby věděli, co stavějí.

Není to kompletní introspekce repa (to dělá pozdější Repo Scout) — jen
rychlá heuristika nad jmény souborů, aby zero-config first-run věděl,
co je to za projekt.
"""

from __future__ import annotations

import json
from pathlib import Path


# Mapování: jméno indikátoru → název stacku (lowercase, kanonický).
_FILENAME_INDICATORS: dict[str, str] = {
    "*.csproj": "dotnet",
    "*.sln": "dotnet",
    "global.json": "dotnet",
    "pyproject.toml": "python",
    "requirements.txt": "python",
    "go.mod": "go",
    "Cargo.toml": "rust",
    "pom.xml": "java",
    "build.gradle": "java",
    "build.gradle.kts": "java",
    "composer.json": "php",
    "Gemfile": "ruby",
}


def detect_stacks(target_repo: Path, max_depth: int = 2) -> list[str]:
    """Detekuj stacky v target repu na základě indikačních souborů.

    Argumenty:
        target_repo: Cesta ke kořenu target repa.
        max_depth: Hloubka rekurze (default 2 = root + 1 podadresář, aby
            se chytly monorepo struktury jako ``backend/*.csproj``).

    Vrací deduplikovaný, abecedně setříděný seznam stacků. Prázdný seznam
    znamená, že nic známého nebylo detekováno (typicky greenfield repo).
    """
    found: set[str] = set()
    for path in _iter_files(target_repo, max_depth):
        for pattern, stack in _FILENAME_INDICATORS.items():
            if path.match(pattern):
                found.add(stack)

    if "react" not in found and _has_react(target_repo, max_depth):
        found.add("react")
    if "react" in found and "node" not in found:
        # React předpokládá Node toolchain — ale "node" nepřidávám zvlášť,
        # aby seznam zůstal kompaktní a zaměřený na frameworky.
        pass

    # Pokud našel package.json bez Reactu, přidej generický "node".
    if _has_package_json(target_repo, max_depth) and "react" not in found:
        found.add("node")

    return sorted(found)


def _iter_files(root: Path, max_depth: int) -> list[Path]:
    """Iteruj soubory v repu do dané hloubky, ignoruj typické noise adresáře."""
    skip = {".git", ".agentic", "node_modules", "bin", "obj", "dist", "build", ".venv", "venv"}
    out: list[Path] = []

    def walk(p: Path, depth: int) -> None:
        if depth > max_depth:
            return
        try:
            for entry in p.iterdir():
                if entry.name in skip:
                    continue
                if entry.is_dir():
                    walk(entry, depth + 1)
                else:
                    out.append(entry)
        except (PermissionError, FileNotFoundError):
            return

    walk(root, 0)
    return out


def _has_package_json(target_repo: Path, max_depth: int) -> bool:
    return any(p.name == "package.json" for p in _iter_files(target_repo, max_depth))


def _has_react(target_repo: Path, max_depth: int) -> bool:
    """True, pokud kdekoli v repu (do dané hloubky) ``package.json`` deklaruje React."""
    for path in _iter_files(target_repo, max_depth):
        if path.name != "package.json":
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
        if "react" in deps:
            return True
    return False


if __name__ == "__main__":  # pragma: no cover
    import sys

    target = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    print(f"target: {target}")
    print(f"stacks: {detect_stacks(target)}")
