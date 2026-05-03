"""Agentní role.

Každý submodul obsahuje jednu roli (např. :mod:`requirements_analyst`,
:mod:`requirements_critic`). Role jsou stateless – volají se přes
``await role.run(workspace)`` a komunikují přes soubory ve workspace.

Společná infrastruktura (sestavení :class:`ClaudeAgentOptions`, načtení
system promptu z balíčku, spuštění SDK klienta) je v :mod:`agentic.agents.base`.
"""
