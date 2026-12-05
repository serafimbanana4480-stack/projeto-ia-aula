# INTEGRATION-STATUS — NEXUS IDE

Atualizado: 2026-12-05 02:45 (worktree `feat/integration-platform`).

## Evidência desta ronda

| Verificação | Comando | Resultado |
|---|---|---|
| Testes MCP | `pytest backend/tests/mcp -q` | **34 passed** |
| Testes skills | `pytest backend/tests/skills -q` | **22 passed** |
| Auth + skills + tasks, sem `.env` | `pytest ... -q` | **74 passed** |
| API + middleware | `pytest backend/tests/api backend/tests/middleware -q` | **98 passed** |
| Observability | `pytest backend/tests/observability -q` | **70 passed** |
| Frontend type-check | `pnpm run type-check` | **OK** |
| Frontend testes | `pnpm run test` | **113 ficheiros / 1312 testes passed** |
| Frontend build | `pnpm run build` | **OK**, 38 rotas |
| Quality ratchet (branch) | `python tools/ci/check_quality_ratchet.py` | **OK** — ruff 141/141, mypy 2031/2031 |
| Quality ratchet (main) | idem | **OK** — ruff 137/137, mypy 2165/2165 |
| MCP real (stdio) | FastMCP + runtime NEXUS | `echo`/`add`; `ECHO:NEXUS_OK`; `add` → `42`; atividade `ok` |
| LM Studio real | provider em `127.0.0.1:1235` | `NEXUS_OK`; streaming `STREAM_OK`; tool call `get_weather(Lisbon)` |
| Secret scan | 2023 ficheiros rastreados | 0 segredos reais; 14 matches são fixtures; 0 ficheiros >5 MB |

Limitações: a suite backend completa não terminou nesta ronda; a suite
`backend/tests/integration` do CI falhou e está a ser reproduzida; não há
chaves cloud; a UI completa não foi percorrida manualmente.

## Estado da main

- `main` = `e686bc1` (publicada). Pipeline CI correu com:
  - **PASS**: lint (Ubuntu/Windows), typecheck-ratchet, schema-check,
    frontend, mission-smoke, recovery-smoke, cache, config, contracts,
    knowledge, observabilidade.
  - **FAIL**: `integration` (em diagnóstico).
  - Em progresso: orchestrator, runtime, security, tools e restantes unit shards.
- Correções publicadas na main nesta ronda:
  1. Ratchet re-baselinado e `mypy platform=linux`; relatório no job summary e
     annotations públicas.
  2. Migration 011: tabelas bot/auth/subagent + coluna/índices do whiteboard
     (parity 41 tabelas / 97 índices).
  3. Removida a entrada `models` da matriz (diretório inexistente).
  4. `conftest` fixa `LLM_PROVIDER=ollama` para testes que sobem a app.
  5. Testes auto/swarm/agent fornecem projeto temporário e modelo concreto;
     testes de migrations/schema fazem skip sem Alembic.
- Branch de integração tem `main` merged (`e69b6f1`) e baseline próprio
  (`141/2031`).

## Gates

| Gate | Estado | Evidência / razão |
|---|---|---|
| G01 Git | PASS | `main` publicada; `fsck` limpo; logs de runtime fora do índice; worktrees preservadas |
| G02 Trabalho de agentes | PASS | checkpoint `6ee567f` intacto; branch ativa não foi tocada |
| G03 Estrutura | PARTIAL | inventário; sem reorganização destrutiva |
| G04 Dependências | PARTIAL | lock reproduzido com `uv sync`; auditoria CVE não executada |
| G05 Ferramentas | PARTIAL | MCP real + tool calling real; bateria completa não executada |
| G06 MCP | PASS | import/reconnect/TTL; 34 testes; stdio real |
| G07 Modelos locais | PASS | LM Studio 1235: completion, streaming e tool call reais |
| G08 Modelos cloud | NOT TESTED | sem chaves |
| G09 Agentes individuais | PARTIAL | testes de chat/agente verdes; execução real completa não feita |
| G10 Grupos de agentes | NOT TESTED | área do Agente 1 |
| G11 Concorrência/delegação | NOT TESTED | sem carga |
| G12 Frontend/backend | PARTIAL | import UI + API; 1312 testes; build OK |
| G13 Persistência/recuperação | PARTIAL | import atómico, migration, resume tests; reinício real não testado |
| G14 Segurança | FAIL | F-01/F-02/F-05 continuam abertos na branch IA AULA |
| G15 Performance | NOT TESTED | sem medições |
| G16 Testes | PARTIAL | suites alvo verdes; backend completo pendente |
| G17 Build produção | PASS | `next build` OK, 38 rotas |
| G18 CI/CD | PARTIAL | main quase verde; `integration` falha; branch sem trigger de CI |
| G19 Documentação | PARTIAL | coordenação, estado e comandos registados |
| G20 GitHub | PARTIAL | main `e686bc1` e branch de integração publicadas; falta merge final |

## Bloqueios externos

- Agente 1 mantém alterações não commitadas em `feat/ia-aula-platform`; a
  integração final depende do handoff.
- `gh` sem sessão; logs privados do GitHub devolvem 403 (annotations públicas
  resolvem o diagnóstico).
- `LMSTUDIO_HOST` aponta para 1234; o servidor local responde em 1235.
- O CI só dispara em `main`/`develop` ou PR; a branch de integração não tem
  execução remota própria.
