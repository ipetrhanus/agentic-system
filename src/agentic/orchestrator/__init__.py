"""Orchestrace fází workflow.

Modul obsahuje:

* :mod:`agentic.orchestrator.workspace` — perzistentní úložiště artefaktů per task.
* :mod:`agentic.orchestrator.state_machine` — definice fází a přechodů mezi nimi.
* :mod:`agentic.orchestrator.checkpoints` — interaktivní human-in-the-loop schvalování.

Vlastní orchestrační smyčku (která sekvenčně volá agenty a aplikuje rozhodnutí
uživatele) najdeš v :mod:`agentic.cli`. V budoucnu by se měla osamostatnit do
``orchestrator/runner.py`` pro znovupoužití mimo CLI (např. v API/CI módu).
"""
