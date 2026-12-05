# INTEGRATION-STATUS — NEXUS IDE

Atualizado: 2026-12-05 01:40 (worktree `feat/integration-platform`, base `6ee567f`).

## Evidência desta ronda

| Verificação | Comando | Resultado |
|---|---|---|
| Testes MCP | `pytest backend/tests/mcp -q` | **34 passed** (18 baseline + 16 novos) |
| Testes skills | `pytest backend/tests/skills -q` | **22 passed** (antes: 9 errors de lifespan) |
| Auth + skills + tasks, sem `.env` | `pytest backend/tests/auth backend/tests/skills backend/tests/tasks -q` | **74 passed** (simula checkout limpo) |
| Frontend type-check | `pnpm run type-check` | **OK** |
| Frontend testes | `pnpm run test` | **113 ficheiros / 1312 testes passed** |
| ESLint (ficheiros alterados) | `eslint components/mcp/MCPWizard.tsx lib/api.ts` | **0 erros/warnings** |
| Ruff (ficheiros alterados) | `ruff check backend/mcp backend/orchestrator/routes/mcp.py backend/tests/mcp ...` | **OK** |
| YAML CI | `yaml.safe_load(.github/workflows/ci.yml)` | **12 jobs**, `mcp` na matriz, `skills` no chunk |
| Git objects | `git fsck --no-progress` | sem erros reportados |

Limitações: não houve chamada MCP real a um servidor stdio nesta ronda (os testes
usam sessões falsas); não houve inferência com modelo local/cloud; o build de
produção Next não foi executado.

## Alterações integradas nesta branch

1. **MCP import** (`POST /api/mcp/import`): aceita um bloco `mcpServers`
   padrão, valida tudo antes de escrever, recusa URLs privadas e transportes não
   suportados, cifra credenciais e cria conectores desativados por omissão.
2. **MCP reconnect** (`POST /api/mcp/connectors/{id}/reconnect`): fecha a sessão
   em cache e força um handshake + `tools/list` novo.
3. **TTL de sessão MCP robusto**: `NEXUS_MCP_SESSION_TTL` inválido/negativo/infinito
   já não impede o arranque do backend; valores são limitados a 24 h.
4. **UI de importação** no MCP Control Center, com validação de JSON e opção de
   ativação explícita; usa os endpoints reais.
5. **Isolamento dos testes de skills**: o fixture fixa `LLM_PROVIDER=lmstudio` e
   limpa a cache de settings, em vez de depender do `.env` do developer.
6. **CI**: passam a correr `backend/tests/mcp`, `auth`, `skills` e `tasks`.

## Gates

| Gate | Estado | Evidência / razão |
|---|---|---|
| G01 Git | PARTIAL | `fsck` limpo; worktrees preservadas; `main` local e `origin/main` têm a mesma árvore mas SHAs diferentes (3 commits duplicados) — reconciliação pendente |
| G02 Trabalho de agentes | PASS | `6ee567f` preserva o checkpoint; branch ativa não foi tocada |
| G03 Estrutura | PARTIAL | inventário feito; sem reorganização destrutiva |
| G04 Dependências | PARTIAL | `pnpm install --frozen-lockfile` OK; auditoria completa de dependências não executada |
| G05 Ferramentas | PARTIAL | registo e MCP auditados; bateria end-to-end de tools não executada |
| G06 MCP | PARTIAL | import/reconnect/TTL + 34 testes; falta chamada real a servidor externo |
| G07 Modelos locais | NOT TESTED | LM Studio/Ollama não estavam a escutar nesta ronda |
| G08 Modelos cloud | NOT TESTED | sem chaves cloud; `.env` local aponta para openrouter sem key |
| G09 Agentes individuais | NOT TESTED | sem execução de agente real nesta ronda |
| G10 Grupos de agentes | NOT TESTED | área do Agente 1, em edição |
| G11 Concorrência/delegação | NOT TESTED | sem teste de carga |
| G12 Frontend/backend | PARTIAL | import UI + API reais; 1312 testes frontend; build não executado |
| G13 Persistência/recuperação | PARTIAL | atomicidade de import e TTL testados; reinício real não testado |
| G14 Segurança | FAIL | achados F-01/F-02/F-05 da revisão independente continuam abertos na branch IA AULA |
| G15 Performance | NOT TESTED | sem medições |
| G16 Testes | PARTIAL | suites alvo verdes; suite backend completa não executada |
| G17 Build produção | NOT TESTED | `next build` ainda não correu |
| G18 CI/CD | PARTIAL | pipeline corrigido e validado localmente; sem execução no GitHub |
| G19 Documentação | PARTIAL | coordenação e estado registados |
| G20 GitHub | BLOCKED | `gh` sem sessão; `git ls-remote` funciona; push da branch ainda não feito |

## Bloqueios externos

- O Agente 1 mantém alterações não commitadas na branch `feat/ia-aula-platform`;
  a integração final depende do commit/handoff dessa área.
- `gh` não está autenticado (`gh auth status`); o remoto Git responde, mas não há
  confirmação de permissões de escrita até ao primeiro push.
- O `.env` local tem `LLM_PROVIDER` sem credencial em alguns arranques; testes
  que sobem a app têm de fixar um provider local (corrigido em skills).
