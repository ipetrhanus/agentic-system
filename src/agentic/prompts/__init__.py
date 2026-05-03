"""System prompty pro jednotlivé agenty.

Každý ``<role>.md`` soubor obsahuje system prompt pro odpovídající agentní
roli (např. ``requirements_analyst.md`` ↔ :mod:`agentic.agents.requirements_analyst`).
Prompty se načítají přes :func:`agentic.agents.base.load_prompt`.

Struktura promptu (konvence):

* nadpis "Role: ..." — kdo agent je;
* sekce "Co máš vyprodukovat" — formát výstupu (typicky markdown soubor);
* sekce "Pravidla" — co dělat a co ne;
* závěrečná instrukce, jakým artefaktem agent končí.
"""
