# Architektura — Agentic System

Tento dokument popisuje, jak je systém poskládaný uvnitř a proč.
Pro rychlé použití viz [`README.md`](../README.md).

## Klíčové principy

1. **Symetrie autor + kritik napříč fázemi.** Každý kritik má **explicitní
   úkol najít problémy**, ne jen "review". Pokud nic nenajde, pravděpodobně
   se dostatečně nesnažil. Tato adversariální dynamika je hlavní zdroj kvality.
2. **Filesystem-first komunikace.** Agenti nemají sdílenou paměť — vyměňují
   si informace **soubory ve workspace** uvnitř target repa. Výhody:
   auditovatelnost, možnost resume / re-run, jednoduché logování, SDK má
   nativní Read/Write tooly.
3. **Tool jako obecný runner nad libovolným repem.** Systém **se neinstaluje
   per projekt** — pouští se z této instalace s flag `--repo <cesta>`. Stejný
   binární tool může obsluhovat N target projektů, každý s vlastní historií
   v `<target>/.agentic/runs/`.
4. **Brownfield jako first-class.** `Repo Scout` jako read-only pre-step
   přečte existující target repo a vyrobí kontext-dokument, který používají
   všechny následující agenty. Greenfield = scout se přeskočí.
5. **Human-in-the-loop checkpointy** po každé fázi. Plně autonomní pipeline
   se rychle odpojí od reality — uživatel rozhoduje, kdy pokračovat.
6. **Stack-specific implementeři.** Místo jednoho univerzálního "coder"
   agenta budeme mít specializace per stack (C# / React), každý se svým
   tooling-aware promptem (`dotnet build`, `npm test`, …).
7. **Konzervativní iterace.** Mezi autorem a kritikem default 2 iterace,
   pak eskalace na uživatele. Brání se tím nekonečné debatě.

## Komponenty

### `RepoConfig` (`config.py`)

Per-target-repo nastavení (cesta k cílovému repu, runs dir, ADR dir, model,
max iterací, detekované stacky). Načítá se přes `load_config(repo_path)`,
který zhlédne `.agentic/config.toml` v target repu a fallback je na
zero-config defaulty.

`ensure_agentic_dir(config)` idempotentně vytvoří `<target>/.agentic/runs/`
a `.gitignore` šablonu na začátku každého runu.

`is_brownfield(target)` rozezná greenfield (prázdné repo / jen `.git/` a
`.agentic/`) od brownfield (existují netriviální soubory). Použijí to
orchestrátor a CLI.

### Stack autodetekce (`detect.py`)

Heuristika nad jmény manifest souborů: `.csproj`/`*.sln` → `dotnet`,
`package.json` s React závislostí → `react`, jinak `node`, `pyproject.toml` →
`python`, atd. Skenuje target repo do hloubky 2 (zachytí monorepo).
Výsledek se vkládá do system promptů agentů.

### Workspace (`orchestrator/workspace.py`)

Per-run adresář pod `<target>/.agentic/runs/<run-id>/` s artefakty
očíslovanými podle pořadí fází:

```
my-app/                                     # target repo
└── .agentic/
    ├── .gitignore
    ├── config.toml                         # volitelný
    └── runs/
        └── 20260429-100101-bc1e67/
            ├── task.txt                    # zadání + případně historie iterací
            ├── 00_repo_context.md          # (brownfield) výstup Repo Scout
            ├── 01_requirements.md          # výstup Requirements Analyst
            ├── 02_requirements_critique.md # výstup Requirements Critic
            ├── 03_design.md                # výstup Architect
            ├── 04_design_critique.md       # výstup Architecture Critic
            ├── proposed_changes/           # výstupy Implementerů (fáze 3)
            │   ├── backend/                # C# kód + IMPLEMENTATION_NOTES.md
            │   └── frontend/               # React kód + IMPLEMENTATION_NOTES.md
            ├── 06_code_review.md           # výstup Code Reviewer
            ├── .repo_scout.log             # raw SDK zprávy (debug)
            ├── .analyst.log
            └── .critic.log
```

`run_id` má formát `YYYYMMDD-HHMMSS-<6 hex>` — chronologicky řaditelný a
prakticky bez kolizí.

Workspace je **inside target repo**, takže se artefakty:

- mohou commitnout / sdílet v týmu;
- jsou vidět v IDE target repa;
- nesplývají mezi projekty (každé repo má vlastní historii);
- se gitignore-ují selektivně (`.log` v `.gitignore` šabloně, `.md` se může
  commitnout).

### State machine (`orchestrator/state_machine.py`)

Lineární výčet fází:

```
(REPO_SCOUT — jen brownfield, není v PHASE_ORDER)
   ↓
REQUIREMENTS → REQUIREMENTS_REVIEW
            → DESIGN → DESIGN_REVIEW
            → IMPLEMENTATION → CODE_REVIEW
            → DONE
```

Smyčka mezi autor↔kritik je **uvnitř jedné fáze**. Mezi fázemi se postupuje
vždy lineárně po user-approve.

### Generický runner (`orchestrator/runner.py`)

`run_author_critic_phase()` implementuje smyčku:

1. autor.run(workspace, revision_context=None | <oponentura>)
2. kritik.run(workspace) → (text, verdict)
3. show_artifact + ask_user → CheckpointDecision
4. approve → return True; reject → return False; iterate → goto 1

Konkrétní fáze do něj jen propíchnou dvojici callablů. Fáze 1 i 2 ho
používají; fáze 3 (Implementer) má vlastní runner (`parallel_phase.py`)
kvůli paralelnímu spouštění C# a React implementeru.

### Checkpoints (`orchestrator/checkpoints.py`)

Tenká vrstva nad `rich`, která:

- Vyrenderuje markdown artefakt v rámečku.
- Zeptá se uživatele s 4 volbami (`a` / `i` / `r` / `e`).
- Default volba je odvozená z verdiktu kritika
  (`NEEDS_REVISION` → default `i`, jinak `a`).
- Vrátí `CheckpointDecision`, který orchestrator zpracuje.

### Editor flow (`editor.py`)

Když uživatel pustí `agentic --repo <path> run` **bez argumentu**, otevře se
editor s šablonou `AGENTIC_TASK_EDITMSG`. Resolution order:

1. `AGENTIC_EDITOR` env var (override).
2. **VS Code** (`code --wait`) — default na macOS / Linuxu, pokud je
   `code` na PATH.
3. `$VISUAL` / `$EDITOR`.
4. `nano` (fallback).

Řádky začínající `#` se ignorují (jako v `git commit`). Prázdný obsah →
běh se zruší.

### Agenti (`agents/<role>.py`)

Stejná kostra pro všechny:

```python
async def run(workspace: Workspace, *, revision_context: str | None = None) -> ...:
    options = build_options(
        system_prompt=load_prompt("<role>"),
        cwd=workspace.root,           # nebo target_repo pro Repo Scout
        allowed_tools=[...],
    )
    user_message = "..."  # může zahrnout 00_repo_context.md hint v brownfield módu
    await run_agent(options, user_message, log_path=workspace.root / ".<role>.log")
    if not workspace.has_artifact(ARTIFACT):
        raise RuntimeError(...)
    return workspace.read_artifact(ARTIFACT)
```

Klíčové vlastnosti:

- **Stateless funkce** — všechen stav je v `Workspace`.
- **Specifické allowed_tools per role**:
  - Repo Scout: `Read`, `Grep`, `Glob`, `Write` (jen vlastní výstup), cwd = target_repo.
  - Analyst / Architect / Critic: `Read`, `Write`, `Edit`, cwd = workspace.root.
  - Implementer: `Read`, `Write`, `Edit`, `Bash` (dotnet/npm), cwd = `proposed_changes/<sub>/`.
  - Code Reviewer: `Read`, `Grep`, `Glob`, `Write` (Write jen pro vlastní výstup `06_code_review.md`, ne na zdrojový kód), cwd = `proposed_changes/`.
- **Brownfield handoff** — pokud existuje `00_repo_context.md`, autor i kritik
  dostanou v user message hint, aby ho přečetli.
- **Log raw SDK zpráv** — pro debug.

### System prompty (`prompts/<role>.md`)

Markdown soubory s konvencí:

```
# Role: <Název>
<co je agent zač>

## Co máš vyprodukovat
<formát výstupu>

## Pravidla
<co dělat / co nedělat>

(...závěrečná instrukce, jakou formou agent skončí)
```

Důvody pro oddělení od kódu:

- Iterace na promptu nevyžaduje úpravu Pythonu.
- Prompty jsou součástí balíčku (`importlib.resources`).
- Diff na promptu je čitelný v PR review.

### CLI (`cli.py`)

Subkomandy:

| Příkaz | Akce |
|---|---|
| `agentic --repo <path> run [task] [--task-file f] [--max-iterations N]` | Spustí nový run. |
| `agentic --repo <path> init` | Vytvoří `.agentic/config.toml` s detekovaným stackem. |
| `agentic --repo <path> list` | Vypíše runy v target repu. |
| `agentic --repo <path> show <run-id>` | Vyrenderuje artefakty zadaného runu. |

`--repo` je volitelný; default = `cwd`. Editor flow se aktivuje, když `run`
nemá argument ani `--task-file`.

### Auth a SDK

Auth je řešen na úrovni Claude Agent SDK:

1. Pokud je nastavený `ANTHROPIC_API_KEY`, SDK použije API.
2. Jinak SDK fallbackne na **přihlášenou Claude Code session**
   (`claude /login` s Pro/Max subscription).

Pozor: prázdný / placeholder `ANTHROPIC_API_KEY` (např. `sk-ant-...`)
NEBUDE ignorován — SDK ho zkusí použít a selže s `Invalid API key`.
Buď klíč zcela odstraň/zakomentuj, nebo vyplň skutečný.

`permission_mode="acceptEdits"` v `build_options()` je nutný pro headless
běh — bez něj by agent čekal na interaktivní povolení Write/Edit a běh by
visel.

## Tok jednoho runu (greenfield + brownfield)

```
agentic --repo /path/to/my-app run [task]
        │
        ▼
┌───────────────────────────────────────────────────────────────┐
│ load_config(target) → RepoConfig                              │
│ detect_stacks(target) → ["dotnet", "react"]                   │
│ Workspace.create(config, task) → .agentic/runs/<id>/task.txt  │
└───────────────────────────────────────────────────────────────┘
        │
        ▼
┌───────────────────────────────────────────────────────────────┐
│ if is_brownfield(target):                                     │
│     repo_scout.run() → 00_repo_context.md                     │
└───────────────────────────────────────────────────────────────┘
        │
        ▼
┌───────────────────────────────────────────────────────────────┐
│ run_author_critic_phase(Fáze 1):                              │
│     analyst → 01_requirements.md                              │
│     critic  → 02_requirements_critique.md, verdict            │
│     ask_user → approve / iterate / reject / edit              │
└───────────────────────────────────────────────────────────────┘
        │  approve
        ▼
┌───────────────────────────────────────────────────────────────┐
│ run_author_critic_phase(Fáze 2):                              │
│     architect → 03_design.md                                  │
│     critic    → 04_design_critique.md, verdict                │
│     ask_user                                                  │
└───────────────────────────────────────────────────────────────┘
        │  approve
        ▼
┌───────────────────────────────────────────────────────────────┐
│ Fáze 3: Implementer C# + Implementer React (paralelně)        │
│     → proposed_changes/{backend,frontend}/                    │
│ Code Reviewer → 06_code_review.md                             │
│ ask_user                                                      │
└───────────────────────────────────────────────────────────────┘
        │  approve
        ▼
[DONE — uživatel si artefakty z proposed_changes/ smerguje sám.]
```

## Roadmap

### Hotovo — Fáze 3: Implementer (C#) + Implementer (React) + Code Reviewer

Implementováno (viz `agents/implementer_csharp.py`, `agents/implementer_react.py`,
`agents/code_reviewer.py`, `orchestrator/parallel_phase.py`):

- **Implementer C#**: cwd = `<run>/proposed_changes/backend/`, allowed tools
  `Read`, `Write`, `Edit`, `Bash` (dotnet). Čte `03_design.md` (a v brownfield i
  `00_repo_context.md`), generuje backend kód + `IMPLEMENTATION_NOTES.md`.
- **Implementer React**: cwd = `<run>/proposed_changes/frontend/`, allowed
  tools `Read`, `Write`, `Edit`, `Bash` (npm/pnpm). Generuje TS komponenty +
  `IMPLEMENTATION_NOTES.md`.
- **Paralelní spuštění** přes `asyncio.gather` — implementeři běží zároveň
  v různých podsložkách workspace.
- **Code Reviewer**: cwd = `<run>/proposed_changes/`, allowed tools `Read`,
  `Grep`, `Glob`, `Write` (Write jen pro vlastní výstup). Prochází oba balíčky
  se zaměřením na konvence, bezpečnost a testovací pokrytí.
- **Iterativní re-run**: při `NEEDS_REVISION` se implementeři pustí znovu
  s Code Review jako revision_context.

### Zbývá

- HITL checkpointy ve web UI (zatím jen v CLI; web jede s `--auto-approve`).
- Sledování nákladů (in/out tokeny per agent).
- `agentic --live` flag pro streamování mezi-zpráv SDK během běhu agenta.
- Generalizace orchestrace (deklarativní pipeline `Phase` enum → autor + kritik).

### Generalizace orchestrace

`run_all_phases()` v `cli.py` se rozdělí na deklarativní pipeline
(`Phase` enum + mapping fáze → autor + kritik), aby se přidání fáze
omezilo na jedno místo.

## Známé designové kompromisy

- **Filesystem komunikace** je pomalejší než in-memory předávání kontextu,
  ale výrazně lepší pro debug/audit. Pro náš case (jednotky až desítky
  KB textu) je rozdíl zanedbatelný.
- **Hardcoded artefakt názvy** (`01_requirements.md`, …) místo dynamicky
  registrovaných slotů. Jednodušší, čitelnější.
- **`acceptEdits` permission mode** je liberální. V brownfield módu by
  Repo Scout neměl mít Edit — má Read+Grep+Glob a Write jen pro vlastní
  výstup, takže nemůže měnit existující soubory.
- **Verdict parsing přes regex** je křehký vůči formátu výstupu kritika.
  Mitigace: prompt vynucuje sekci `## Verdikt`, parser má fallback,
  `UNKNOWN` eskaluje na uživatele místo falešného `APPROVE`.
- **Stack autodetekce nečte obsah souborů (kromě package.json kvůli React)**
  — je to **hint**, ne **detail**. Hloubkovou znalost dodá Repo Scout v
  brownfield módu.
- **Implementer píše jen do `<run>/proposed_changes/`**, ne
  přímo do `<target>/src/`. To je explicitně zvolené pro bezpečnost —
  uživatel si schválené změny smerguje sám (rozhodnutí 6 v redesign
  diskuzi).
