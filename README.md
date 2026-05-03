# Agentic System

Multi-agent orchestrátor pro **analýzu a vývoj SW produktů**, postavený na
**Claude Agent SDK**. Pouští se nad **libovolným target repozitářem**
(greenfield = nový projekt, brownfield = existující kód).

Cílem systému je rozdělit vývoj na fáze (analýza, návrh, implementace,
review) a v každé fázi mít **dvojici autor + kritik**, kteří si navzájem
oponují. Po každé dvojici následuje **human-in-the-loop checkpoint**, kde
uživatel rozhoduje, jestli pokračovat dál nebo nechat autora opravit.

> Aktuální stav: hotová **Repo Scout** (brownfield pre-step), **Fáze 1**
> (požadavky + oponentura), **Fáze 2** (architektura + oponentura),
> **Fáze 3** (Implementer C# + Implementer React paralelně + Code Reviewer
> s iterativním re-runem). Plus **lokální web UI** s folder browserem,
> spouštěním runů a multi-repo dashboardem.

## Architektura ve zkratce

```
   ┌─────────────────┐
   │ Repo Scout      │  ← jen v brownfield módu
   │ (read-only sken)│
   └─────────────────┘
        ↓ 00_repo_context.md
   ┌─────────────────┐    ┌─────────────────┐    ┌──────────────────┐
   │ Requirements    │───▶│ Requirements    │───▶│ Checkpoint       │
   │ Analyst         │    │ Critic          │    │ (a/i/r/e)        │
   └─────────────────┘    └─────────────────┘    └──────────────────┘
        ↓ 01_requirements.md   ↓ 02_critique.md          │
                                                         ▼
   ┌─────────────────┐    ┌─────────────────┐    ┌──────────────────┐
   │ Architect       │───▶│ Architecture    │───▶│ Checkpoint       │
   │                 │    │ Critic          │    │                  │
   └─────────────────┘    └─────────────────┘    └──────────────────┘
        ↓ 03_design.md         ↓ 04_design_critique.md   │
                                                         ▼
   ┌─────────────────┐    ┌─────────────────┐    ┌──────────────────┐
   │ Implementer     │───▶│ Code Reviewer   │───▶│ Checkpoint       │  ← TODO
   │ C# / React      │    │                 │    │                  │
   └─────────────────┘    └─────────────────┘    └──────────────────┘
```

Detail je v [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Předpoklady

- macOS / Linux
- Python **3.10+** (testováno s 3.12)
- Přihlášený `claude` CLI (Pro/Max subscription) **nebo** `ANTHROPIC_API_KEY`
- Volitelně VS Code s `code` na PATH (default editor pro psaní zadání)

## Setup (jednou v tomto repu)

```bash
cd "Agentic system"
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e .
```

Není potřeba nic globálně instalovat — tool poběží z tohoto venv a target
repo dáš jako cestu na disku.

## Použití — CLI

```bash
# 1) Plný workflow (Repo Scout → fáze 1 → fáze 2 → fáze 3) v target repu:
.venv/bin/agentic --repo /path/to/my-app run "Přidej OAuth login přes Google"

# 2) Bez argumentu se otevře editor (default VS Code, fallback $EDITOR / nano):
.venv/bin/agentic --repo /path/to/my-app run

# 3) Zadání ze souboru:
.venv/bin/agentic --repo /path/to/my-app run --task-file task.md

# 4) Bez interaktivních checkpointů (pro CI / web mode):
.venv/bin/agentic --repo /path/to/my-app run "..." --auto-approve

# 5) Volitelná inicializace .agentic/config.toml v target repu:
.venv/bin/agentic --repo /path/to/my-app init

# 6) Vypsat / vyrenderovat / smazat / promotovat:
.venv/bin/agentic --repo /path/to/my-app list
.venv/bin/agentic --repo /path/to/my-app show <run-id>
.venv/bin/agentic --repo /path/to/my-app clean --keep-last 5 --yes
.venv/bin/agentic --repo /path/to/my-app promote <run-id>   # → docs/{requirements,architecture,code_review}.md
```

`--repo` je volitelný; default je aktuální adresář.

## Použití — Web UI

```bash
# Multi-repo dashboard (čte ~/.agentic/repos.json):
.venv/bin/agentic web

# Single-repo (jen jeden konkrétní target):
.venv/bin/agentic --repo /path/to/my-app web --port 7777
```

Web UI nabízí:

- **Folder browser** s navigací po filesystem + možností **vytvořit novou složku** (pro greenfield repa)
- **Registrace target repů** do `~/.agentic/repos.json` (perzistentní mezi spuštěními)
- **Spuštění runu z formuláře** (běží na pozadí s `--auto-approve`)
- **Auto-refresh** detail stránky během běhu, log tail z `.web_run.log`
- **Akce na runech**: zrušit běžící, smazat hotový
- **Status badges**: running / done / failed / cancelled

> **Poznámka:** Web spouští runy **bez interaktivních checkpointů**
> (`--auto-approve`). Pokud potřebuješ HITL kontrolu (rozhodovat po každé
> fázi), použij CLI run.

## Co systém v target repu vytvoří

```
my-app/                                 # libovolný target repo
├── .agentic/                           # vytvoří se při prvním runu
│   ├── .gitignore                      # ignoruje *.log
│   ├── config.toml                     # (volitelné) vznikne přes `init`
│   └── runs/
│       └── 20260429-100101-bc1e67/
│           ├── task.txt                # tvé zadání
│           ├── 00_repo_context.md      # (jen brownfield) Repo Scout
│           ├── 01_requirements.md      # výstup Requirements Analyst
│           ├── 02_requirements_critique.md
│           ├── 03_design.md            # výstup Architect
│           ├── 04_design_critique.md
│           ├── proposed_changes/       # výstup Implementerů (fáze 3)
│           │   ├── backend/             # C# kód + IMPLEMENTATION_NOTES.md
│           │   └── frontend/            # React kód + IMPLEMENTATION_NOTES.md
│           ├── 06_code_review.md        # výstup Code Reviewer
│           └── .*.log                   # raw SDK zprávy pro debug
```

Schválené dokumenty si můžeš commitnout do gitu (logy jsou ignorované).

## Konfigurace target repa (`.agentic/config.toml`, volitelná)

Bez konfiguráku jsou rozumné defaulty. Pokud chceš override:

```toml
[project]
stacks = ["dotnet", "react"]      # jinak autodetekce

[paths]
runs_dir = ".agentic/runs"        # default
adr_dir = "docs/adr"              # default

[run]
model = "claude-opus-4-7"         # default
max_iterations = 2                # default
```

## Smoke test (non-interaktivní)

```bash
.venv/bin/python scripts/smoke_test.py
```

Vytvoří dočasný greenfield target repo v `$TMPDIR`, spustí fáze 1 i 2,
vypíše artefakty.

## Layout zdrojového kódu (toto repo)

```
Agentic system/
├── pyproject.toml
├── README.md
├── docs/
│   └── ARCHITECTURE.md
├── scripts/
│   └── smoke_test.py
└── src/agentic/
    ├── cli.py                          # CLI entrypoint, subcommandy
    ├── config.py                       # RepoConfig, load/init
    ├── detect.py                       # autodetekce stacku
    ├── editor.py                       # task input flow ($EDITOR / VS Code)
    ├── orchestrator/
    │   ├── workspace.py                # filesystem layout uvnitř target repa
    │   ├── state_machine.py            # fáze + přechody
    │   ├── runner.py                   # generická smyčka autor↔kritik
    │   └── checkpoints.py              # interaktivní HITL prompt
    ├── agents/
    │   ├── base.py                     # SDK helpery
    │   ├── repo_scout.py
    │   ├── requirements_analyst.py
    │   ├── requirements_critic.py
    │   ├── architect.py
    │   └── architecture_critic.py
    └── prompts/
        ├── repo_scout.md
        ├── requirements_analyst.md
        ├── requirements_critic.md
        ├── architect.md
        └── architecture_critic.md
```

## Stav implementace

- [x] Workspace v target repu (`.agentic/runs/<id>/`)
- [x] CLI s subkomandami `run` / `init` / `list` / `show`
- [x] Editor flow (VS Code default + fallbacky)
- [x] Stack autodetekce (`.csproj`, `package.json`, ...)
- [x] Repo Scout (brownfield pre-step)
- [x] Fáze 1: Requirements Analyst + Critic
- [x] Fáze 2: Architect + Architecture Critic
- [x] Fáze 3: Implementer C# + Implementer React (paralelně) + Code Reviewer
- [x] Iterativní re-run fáze 3 (implementeři opraví dle Code Review)
- [x] Web UI: dashboard, folder browser, mkdir, multi-repo, spouštění runů
- [x] `agentic clean --keep-last N` / `agentic promote <id>` / `--auto-approve`
- [ ] `agentic resume <id>` (pokračování pozastaveného runu)
- [ ] HITL checkpointy ve web UI (Verze 2 — zatím jen v CLI)
- [ ] Cost tracking (in/out tokeny per agent)

## Konfigurace přes prostředí

| Proměnná | Default | Popis |
|---|---|---|
| `ANTHROPIC_API_KEY` | (prázdné) | Pokud nastavené, SDK použije API; jinak Claude Code session. |
| `AGENTIC_MODEL` | `claude-opus-4-7` | ID modelu pro všechny agenty. |
| `AGENTIC_MAX_ITERATIONS` | `2` | Default max iterací autor↔kritik. |
| `AGENTIC_EDITOR` | (auto) | Override editoru (např. `"vim"`). Jinak VS Code → $VISUAL → $EDITOR → nano. |

## Layout zdrojového kódu (toto repo) — finální

```
src/agentic/
├── cli.py                              # CLI entrypoint, subkomandy run/init/list/show/clean/promote/web
├── config.py                           # RepoConfig + zero-config first-run
├── detect.py                           # autodetekce stacku
├── editor.py                           # task input flow
├── registry.py                         # ~/.agentic/repos.json (multi-repo registry)
├── orchestrator/
│   ├── workspace.py                    # filesystem layout per run
│   ├── state_machine.py                # výčet fází
│   ├── runner.py                       # smyčka autor↔kritik (fáze 1, 2)
│   ├── parallel_phase.py               # paralelní implementeři + iterativní reviewer (fáze 3)
│   └── checkpoints.py                  # HITL prompt v terminálu
├── agents/
│   ├── base.py                         # SDK helpery
│   ├── repo_scout.py                   # brownfield pre-step
│   ├── requirements_analyst.py
│   ├── requirements_critic.py
│   ├── architect.py
│   ├── architecture_critic.py
│   ├── implementer_csharp.py           # paralelně
│   ├── implementer_react.py            # paralelně
│   └── code_reviewer.py
├── prompts/
│   └── *.md                            # 8 system promptů
└── web/
    ├── app.py                          # Starlette routes
    ├── render.py                       # markdown → HTML, modal, JS
    ├── runs.py                         # discovery v target repech
    └── process.py                      # subprocess runner + status tracking
```
