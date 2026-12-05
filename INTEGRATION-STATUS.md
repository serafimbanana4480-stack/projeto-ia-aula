# INTEGRATION-STATUS — NEXUS IDE

Atualizado: 2026-12-05 07:30 (worktree `feat/integration-platform`).

## Evidência desta ronda

| Verificação | Comando | Resultado |
|---|---|---|
| MCP | `pytest backend/tests/mcp -q` | **34 passed** |
| Skills | `pytest backend/tests/skills -q` | **22 passed** |
| Tools | `pytest backend/tests/tools -q` | **1157 passed**, 2 skipped |
| Runtime | `pytest backend/tests/runtime -q` | **446 passed** (após fixes de relógio) |
| API + core + middleware + mocks + persistence + lint | `pytest ... -q` | **448 passed**, 18 skipped |
| Misc (experience/infrastructure/sandbox/stress/cache/token/root) | `pytest ... -q` | **2158 passed**, 15 skipped |
| Security hardening | `pytest security_hardening_*.py core/test_workspace_security.py` | **401 passed**, 6 skipped |
| Integração (gate rápido) | `pytest backend/tests/integration -q -m "not soak"` | **114 passed**, 4 skipped |
| LLM | `pytest backend/tests/llm -q` | **219 passed**, 14 skipped |
| Pipeline/swarm/evolution | `pytest ... -q` | **560 passed** |
| Orchestrator | `pytest backend/tests/orchestrator -q` | **1072 passed**, 4 falhas corrigidas |
| Frontend | `pnpm run type-check` / `test` / `build` | OK / **1312 passed** / **38 rotas** |
| Ratchet (branch) | `python tools/ci/check_quality_ratchet.py` | **OK** — ruff 141, mypy 2037 |
| Ratchet (main) | idem | **OK** — ruff 137, mypy 2165 |
| Secret scan | 2023 ficheiros | 0 segredos reais; 14 fixtures; 0 >5 MB |
| MCP real stdio | FastMCP + runtime | `echo` → `ECHO:NEXUS_OK`; `add` → `42` |
| LM Studio real (`:1235`) | provider | completion `NEXUS_OK`; streaming `STREAM_OK`; tool call real |
| **CI completo (main)** | run `47491943003` @ `fec210f` | **23/23 jobs success** (lint, ratchet, schema, unit shards, orchestrator, runtime, security, integration, frontend, build, mission/recovery) |

## Estado publicado

- `main` = `fec210f`; CI run `47491943003` **23/23 success** (2026-12-05
  07:01–07:25 UTC).
- `feat/integration-platform` = `4588b8d` (main `fec210f` merged).
- O teste de autonomia de 20 min foi marcado `soak`: sai do gate por push e
  continua no soak semanal/full suite.
- O subprocesso dos testes de integração usa `sys.executable` (Linux/Windows).

## Gates

| Gate | Estado | Evidência / razão |
|---|---|---|
| G01 Git | PASS | main/branch publicadas; fsck limpo; journals fora do índice |
| G02 Trabalho de agentes | PASS | checkpoint + branch ativa preservados |
| G03 Estrutura | PARTIAL | inventário; sem reorganização destrutiva |
| G04 Dependências | PARTIAL | lock reproduzido; CVE não auditado |
| G05 Ferramentas | PASS | 1157 testes tools; MCP/tool calling reais |
| G06 MCP | PASS | import/reconnect/TTL; 34 testes; stdio real |
| G07 Modelos locais | PASS | LM Studio completion/streaming/tool call |
| G08 Modelos cloud | NOT TESTED | sem chaves |
| G09 Agentes individuais | PARTIAL | suites verdes; execução real completa pendente |
| G10 Grupos de agentes | PARTIAL | independência corrigida/testada; missão completa pendente |
| G11 Concorrência/delegação | NOT TESTED | sem carga |
| G12 Frontend/backend | PARTIAL | import UI + API; 1312 testes; build OK |
| G13 Persistência/recuperação | PARTIAL | migration 011, import atómico, resume; reinício real pendente |
| G14 Segurança | FAIL | F-02/F-05 abertos na branch IA AULA; F-01 corrigido na main |
| G15 Performance | NOT TESTED | sem medições |
| G16 Testes | PASS | CI 23/23 verde: unit shards, orchestrator, runtime, security, integration, frontend/build |
| G17 Build produção | PASS | `next build` OK |
| G18 CI/CD | PASS | pipeline completo verde em `fec210f` (run 47491943003) |
| G19 Documentação | PASS | coordenação + relatório de integração |
| G20 GitHub | PARTIAL | main/branch publicadas; merge final pendente |

## Bloqueios

- Agente 1 mantém trabalho não commitado em `feat/ia-aula-platform`
  (último commit `141019d`); falta handoff.
- F-02/F-05 continuam na área IA AULA.
- CI Linux ainda pode revelar diferenças específicas de plataforma; as
  annotations públicas do pytest estão ativas para as identificar.
- `LMSTUDIO_HOST` aponta para 1234; servidor real em 1235.
