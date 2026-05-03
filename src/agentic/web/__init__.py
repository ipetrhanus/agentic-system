"""Lokální web UI pro prohlížení runů.

Spouští se přes ``agentic --repo <path> web``. Server běží na
``http://127.0.0.1:7777`` a poskytuje:

* Dashboard — seznam runů v target repu, status (počet artefaktů, kdy
  běžel naposled).
* Detail runu — vyrenderované markdown artefakty (Repo Scout, požadavky,
  kritika, návrh, …) přes ``markdown-it-py`` s automatickým refreshem.

MVP je **read-only**. Spouštění nových runů s interaktivními checkpointy
zatím zůstává v CLI — ve web UI by vyžadovalo refaktor orchestrátoru
(input přes WebSocket/HTTP místo terminal Prompt).
"""
