"""Editor flow pro task input — VS Code default, fallback na ``$EDITOR`` / nano.

Resolution order:

1. ``AGENTIC_EDITOR`` env var (override pro tento systém).
2. VS Code (``code --wait``), pokud je ``code`` na PATH.
3. ``$VISUAL`` env var.
4. ``$EDITOR`` env var.
5. ``nano`` (fallback, na macOS i Linuxu standardně dostupný).

``--wait`` je u VS Code kritický: bez něj se ``code`` vrátí okamžitě,
soubor se neuloží před tím, než ho přečteme.
"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


TASK_TEMPLATE = """\
# Napiš sem zadání pro agentní systém.
#
# Řádky začínající `#` se ignorují.
# Po uložení a zavření souboru spustí systém workflow.
# Pokud necháš obsah prázdný, běh se zruší.
#
# Příklad:
#   Chci jednoduchou TODO appku v C# (.NET) a Reactu s JWT autentizací.
#   Backend ukládá data do PostgreSQL.

"""


def _resolve_editor_command() -> list[str]:
    """Vrať argv pro otevření souboru v editoru."""
    override = os.environ.get("AGENTIC_EDITOR")
    if override:
        return shlex.split(override)

    if shutil.which("code"):
        return ["code", "--wait"]

    visual = os.environ.get("VISUAL")
    if visual:
        return shlex.split(visual)

    editor_env = os.environ.get("EDITOR")
    if editor_env:
        return shlex.split(editor_env)

    if shutil.which("nano"):
        return ["nano"]

    raise RuntimeError(
        "Nepodařilo se najít editor (zkoušel jsem AGENTIC_EDITOR, code, "
        "VISUAL, EDITOR, nano). Nastav $EDITOR nebo nainstaluj VS Code "
        "CLI (Cmd+Shift+P → 'Shell Command: Install \"code\" command in PATH')."
    )


def edit_task_interactively() -> str | None:
    """Otevři editor s prázdnou šablonou, vrať vyplněný text (bez komentářů).

    Vrací ``None``, pokud uživatel nechá soubor prázdný (bez non-comment
    řádek) — orchestrator pak má run zrušit.
    """
    cmd = _resolve_editor_command()

    with tempfile.NamedTemporaryFile(
        mode="w+", suffix=".md", prefix="AGENTIC_TASK_EDITMSG-", delete=False, encoding="utf-8"
    ) as fh:
        fh.write(TASK_TEMPLATE)
        tmp_path = Path(fh.name)

    try:
        print(f"Otevírám editor ({' '.join(cmd)}). Po uložení a zavření spustím workflow.")
        try:
            result = subprocess.run([*cmd, str(tmp_path)], check=False)
        except FileNotFoundError as exc:
            raise RuntimeError(
                f"Editor `{cmd[0]}` nelze spustit ({exc}). Nastav AGENTIC_EDITOR "
                f"nebo $EDITOR na funkční příkaz."
            ) from exc
        if result.returncode != 0:
            print(
                f"Editor skončil s kódem {result.returncode} — pokračuji s tím, "
                "co je v souboru.",
                file=sys.stderr,
            )

        raw = tmp_path.read_text(encoding="utf-8")
        # Odstraň komentářové řádky (začínající `#`) a okrajový whitespace.
        lines = [ln for ln in raw.splitlines() if not ln.lstrip().startswith("#")]
        text = "\n".join(lines).strip()
        return text if text else None
    finally:
        try:
            tmp_path.unlink()
        except FileNotFoundError:
            pass
