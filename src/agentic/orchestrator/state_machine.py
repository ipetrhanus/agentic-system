"""State machine pro fáze workflow.

Fáze workflow:

1. **REQUIREMENTS** — Requirements Analyst → ``01_requirements.md``
2. **REQUIREMENTS_REVIEW** — Requirements Critic → ``02_requirements_critique.md``
3. **DESIGN** — Architect → ``03_design.md`` (zatím nehotovo)
4. **DESIGN_REVIEW** — Architecture Critic → ``04_design_critique.md``
5. **IMPLEMENTATION** — Implementer (C#/React) → kód
6. **CODE_REVIEW** — Code Reviewer → ``06_code_review.md``
7. **DONE** — terminální stav

Mezi autorem (REQUIREMENTS, DESIGN, IMPLEMENTATION) a kritikem
(\\*_REVIEW) může proběhnout max ``N`` iterací (default 2); pokud kritik
i po ``N`` iteracích hlásí blockery, orchestrátor eskaluje na uživatele
přes :func:`agentic.orchestrator.checkpoints.ask_user`.

Smyčka samotná není v této state machine — drží ji volající
(:func:`agentic.cli.run_phase_1`). Tady jen definujeme **slovník**
fází a přechodu mezi nimi, abychom se na ně mohli odkazovat odjinud
(logy, telemetrie, případná persistence stavu).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Phase(str, Enum):
    """Fáze workflow (lineární pořadí)."""

    REQUIREMENTS = "requirements"
    REQUIREMENTS_REVIEW = "requirements_review"
    DESIGN = "design"
    DESIGN_REVIEW = "design_review"
    IMPLEMENTATION = "implementation"
    CODE_REVIEW = "code_review"
    DONE = "done"


PHASE_ORDER: list[Phase] = [
    Phase.REQUIREMENTS,
    Phase.REQUIREMENTS_REVIEW,
    Phase.DESIGN,
    Phase.DESIGN_REVIEW,
    Phase.IMPLEMENTATION,
    Phase.CODE_REVIEW,
    Phase.DONE,
]
"""Globální pořadí fází. ``next_phase()`` se na něj spoléhá."""


@dataclass
class CheckpointDecision:
    """Rozhodnutí uživatele v human-in-the-loop checkpointu.

    Atributy:
        action: ``"approve"`` (pokračuj dál), ``"iterate"`` (autor opraví
            podle oponentury) nebo ``"reject"`` (zruš celý běh).
        feedback: Volitelný dodatečný text, který uživatel přidá ke
            kritikově oponentuře. Použije se jako vstup pro autora
            v další iteraci (nepovinné).
    """

    action: str
    feedback: str = ""


def next_phase(current: Phase) -> Phase:
    """Vrať následující fázi v pořadí, nebo ``Phase.DONE`` pokud jsme na konci."""
    idx = PHASE_ORDER.index(current)
    if idx + 1 >= len(PHASE_ORDER):
        return Phase.DONE
    return PHASE_ORDER[idx + 1]
