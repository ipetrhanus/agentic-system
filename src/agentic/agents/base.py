"""Základní helpery pro agenty postavené na Claude Agent SDK.

Každý agent v :mod:`agentic.agents` má stejný tvar:

1. načte svůj system prompt z ``agentic/prompts/<name>.md``;
2. sestaví :class:`ClaudeAgentOptions` (cwd, povolené tooly, model, ...);
3. spustí jeden turn klienta a počká na všechny odpovědi;
4. zkontroluje, že vznikl očekávaný artefakt v workspace.

Tento modul implementuje kroky 1–3, role-specifická logika je
v jednotlivých submodulech (``requirements_analyst``, ...).

Konfigurace přes env:

* ``AGENTIC_MODEL`` — model ID, default ``claude-opus-4-7``.
"""

from __future__ import annotations

import asyncio
import os
from importlib import resources
from pathlib import Path

from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient


def load_prompt(name: str) -> str:
    """Načti markdown system prompt z ``src/agentic/prompts/<name>.md``.

    Používá ``importlib.resources``, aby fungovalo i když je balíček
    nainstalovaný (zip/wheel) bez plochého adresářového layoutu.
    """
    return resources.files("agentic.prompts").joinpath(f"{name}.md").read_text(encoding="utf-8")


def build_options(
    *,
    system_prompt: str,
    cwd: Path,
    allowed_tools: list[str],
    max_turns: int = 20,
    permission_mode: str = "acceptEdits",
    model: str | None = None,
    thinking: dict | None = None,
) -> ClaudeAgentOptions:
    """Sestav konfiguraci pro :class:`ClaudeSDKClient`.

    Argumenty:
        system_prompt: Plný text system promptu (typicky z :func:`load_prompt`).
        cwd: Pracovní adresář agenta — typicky ``Workspace.root``, nebo
            ``RepoConfig.target_repo`` u Repo Scout.
        allowed_tools: Whitelist toolů (např. ``["Read", "Write", "Edit"]``).
        max_turns: Limit na počet zpráv jednoho běhu — pojistka proti zacyklení.
        permission_mode: ``"acceptEdits"`` umožňuje SDK auto-schvalovat
            Edit/Write/MultiEdit. Pro headless běh je to nezbytné — bez něj
            by agent čekal na interaktivní povolení a běh by visel.
        model: Volitelný explicitní model. Default = ``AGENTIC_MODEL`` env
            nebo ``claude-opus-4-7``.
        thinking: Volitelná konfigurace extended thinking. Pro Opus 4.7 použij
            ``{"type": "adaptive"}`` — model si sám vybere, kdy/kolik přemýšlet.
            Thinking tokeny se neúčtují do ``max_turns`` ale jsou účtovány jako
            output tokeny. Doporučeno pro **kritiky a architekta**, kde záleží
            na hloubce reasoning. Implementeři ho mít nemusí (jsou action-oriented).
    """
    if model is None:
        model = os.environ.get("AGENTIC_MODEL", "claude-opus-4-7")
    kwargs: dict = dict(
        system_prompt=system_prompt,
        cwd=str(cwd),
        allowed_tools=allowed_tools,
        max_turns=max_turns,
        model=model,
        permission_mode=permission_mode,
    )
    if thinking is not None:
        kwargs["thinking"] = thinking
    return ClaudeAgentOptions(**kwargs)


async def run_agent(
    options: ClaudeAgentOptions,
    user_message: str,
    *,
    log_path: Path | None = None,
    timeout_seconds: float | None = 1800.0,
) -> list:
    """Spusť jeden turn agenta a vrať všechny obdržené zprávy.

    Argumenty:
        options: Konfigurace klienta z :func:`build_options`.
        user_message: Zpráva uživatele, kterou agent dostane jako vstup.
        log_path: Volitelná cesta, kam uložit raw repr SDK zpráv. Slouží
            čistě pro ladění.
        timeout_seconds: Tvrdý timeout (default 30 min). Pojistka proti
            zaseknutému SDK clientu — pokud agent nezareaguje déle, vyhodí
            ``asyncio.TimeoutError`` a běh skončí (místo nekonečného čekání).
            ``None`` vypne timeout.

    Vrací seznam SDK zpráv (``SystemMessage``, ``AssistantMessage``,
    ``ResultMessage``, ...) v pořadí, jak přišly.
    """

    async def _runner() -> list:
        messages: list = []
        log_lines: list[str] = []
        async with ClaudeSDKClient(options=options) as client:
            await client.query(user_message)
            async for msg in client.receive_response():
                messages.append(msg)
                if log_path is not None:
                    log_lines.append(f"--- {type(msg).__name__} ---\n{msg!r}\n")
        if log_path is not None:
            log_path.write_text("\n".join(log_lines), encoding="utf-8")
        return messages

    if timeout_seconds is None:
        return await _runner()
    try:
        return await asyncio.wait_for(_runner(), timeout=timeout_seconds)
    except asyncio.TimeoutError as exc:
        if log_path is not None:
            try:
                log_path.write_text(
                    f"TIMEOUT after {timeout_seconds}s\n",
                    encoding="utf-8",
                )
            except OSError:
                pass
        raise RuntimeError(
            f"Agent zaseknutý déle než {timeout_seconds:.0f}s — timeout."
        ) from exc
