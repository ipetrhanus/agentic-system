"""Agentic system — multi-agent orchestrátor pro vývoj SW.

Postaveno na Claude Agent SDK. Agentní role jsou organizovány do dvojic
*autor + kritik* napříč fázemi (požadavky, návrh, implementace, review).
Orchestrace mezi nimi je v balíčku :mod:`agentic.orchestrator`,
jednotlivé role v :mod:`agentic.agents`, system prompty v
:mod:`agentic.prompts`.

Vstupní bod pro koncového uživatele: :mod:`agentic.cli`.
"""

__version__ = "0.1.0"
