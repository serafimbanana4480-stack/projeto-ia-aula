# INTEGRATION-STATUS — NEXUS IDE

Atualizado: 2026-12-05 02:05 (worktree `feat/integration-platform`).

## Evidência desta ronda

| Verificação | Comando | Resultado |
|---|---|---|
| Testes MCP | `pytest backend/tests/mcp -q` | **34 passed** (18 baseline + 16 novos) |
| Testes skills | `pytest backend/tests/skills -q` | **22 passed** |
| Auth + skills + tasks, sem `.env` | `pytest backend/tests/auth backend/tests/skills backend/tests/tasks -q` | **74 passed** |
| API + middleware | `pytest backend/tests/api backend/tests/middleware -q` | **98 passed** |
| Frontend type-check | `pnpm run type-check` | **OK** |
| Frontend testes | `pnpm run test` | **113 ficheiros / 1312 testes passed** |
| Frontend build | `pnpm run build` | **OK**, 38 rotas, First Load JS partilhado 104 kB |
| ESLint (ficheiros alterados) | `eslint components/mcp/MCPWizard.tsx lib/api.ts` | **0 erros/warnings** |
| Ruff (ficheiros alterados) | `ruff check backend/mcp .../routes/mcp.py backend/tests/mcp` | **OK** |
| Quality ratchet | `python tools/ci/check_quality_ratchet.py` | **OK** — ruff 141/141, mypy 2018/2018 |
| YAML CI | `yaml.safe_load(.github/workflows/ci.yml)` | **12 jobs**, `mcp` na matriz, `skills` no chunk |
| Git objects | `git fsck --no-progress` | sem erros reportados |
| MCP real (stdio) | servidor FastMCP + runtime NEXUS | tools `echo`/`add`; `ECHO:NEXUS_OK`; `add` → `42`; atividade `ok` |
| LM Studio real | provider `LMStudioProvider` em `127.0.0.1:1235` | `NEXUS_OK`; streaming `STREAM_OK`; tool call `get_weather(Lisbon)` |
| Secret scan | 2023 ficheiros rastreados | 0 segredos reais; 14 matches são fixtures de teste; 0 ficheiros >5 MB |

Limitações: a suite backend completa (>50 min) não foi executada; não há chaves
cloud configuradas; o LM Studio responde em 1235 mas `LMSTUDIO_HOST` aponta para
1234 (ver abaixo); a UI completa não foi percorrida manualmente.

## Alterações integradas nesta branch

1. **MCP import** (`POST /api/mcp/import`): bloco `mcpServers` validado por
   inteiro antes de escrever; recusa URLs privadas, transportes não suportados e
   campos desconhecidos; cifra credenciais; conectores importados ficam
   desativados até validação.
2. **MCP reconnect** (`POST /api/mcp/connectors/{id}/reconnect`): fecha a sessão
   em cache e força initialize + `tools/list` novo.
3. **TTL de sessão MCP robusto**: valores inválidos/negativos/infinitos não
   impedem o arranque; limite de 24 h.
4. **UI de importação** no MCP Control Center, com validação de JSON e toggle de
   ativação explícito.
5. **Testes de skills isolados** do `.env` do developer (provider local fixo).
6. **CI**: `mcp`, `auth`, `skills` e `tasks` passam a ser executados.
7. **Task ordering**: timestamps de workflow estritamente crescentes (Windows
   tem resolução grossa; a paginação podia devolver o mais antigo primeiro).
8. **WebSocket test**: usa `websockets-sansio`, compatível com uvicorn 0.54.
9. **Git hygiene**: 171 journals `data/runs/*.jsonl` e
   `nexus-ide/roles_result2.jsonl` deixam de ser rastreados; cópias em
   `Desktop/projeto-ia-aula-runtime-archive-20261205`.
10. **Ratchet**: baseline re-registado (main estava em 219/2146; branch em
    141/2018), após tipar o cipher MCP e as dependências das rotas.

## Gates

| Gate | Estado | Evidência / razão |
|---|---|---|
| G01 Git | PASS | `fsck` limpo; `main` local = `origin/main` (`07efe75`); backup `backup/main-pre-reconcile-00da80e`; logs de runtime deixaram de ser rastreados |
| G02 Trabalho de agentes | PASS | `6ee567f` preserva o checkpoint; branch ativa não foi tocada |
| G03 Estrutura | PARTIAL | inventário feito; sem reorganização destrutiva |
| G04 Dependências | PARTIAL | `pnpm install --frozen-lockfile` OK; auditoria CVE não executada |
| G05 Ferramentas | PARTIAL | MCP real + tool calling real; bateria completa de tools não executada |
| G06 MCP | PASS | import/reconnect/TTL; 34 testes; stdio real `echo`/`add` + atividade |
| G07 Modelos locais | PASS | LM Studio 1235: modelos listados, completion, streaming e tool call reais |
| G08 Modelos cloud | NOT TESTED | todas as chaves cloud vazias no ambiente |
| G09 Agentes individuais | NOT TESTED | sem execução de agente completo nesta ronda |
| G10 Grupos de agentes | NOT TESTED | área do Agente 1, em edição |
| G11 Concorrência/delegação | NOT TESTED | sem teste de carga |
| G12 Frontend/backend | PARTIAL | import UI + API reais; 1312 testes; build OK; matriz funcional completa não percorrida |
| G13 Persistência/recuperação | PARTIAL | atomicidade de import e TTL testados; reinício real não testado |
| G14 Segurança | FAIL | F-01/F-02/F-05 da revisão independente continuam abertos na branch IA AULA |
| G15 Performance | NOT TESTED | sem medições |
| G16 Testes | PARTIAL | suites alvo verdes; backend completo não executado |
| G17 Build produção | PASS | `next build` OK, 38 rotas |
| G18 CI/CD | PARTIAL | ratchet e cobertura corrigidos localmente; execução remota desta branch pendente |
| G19 Documentação | PARTIAL | coordenação, estado e comandos registados |
| G20 GitHub | PARTIAL | branch `feat/integration-platform` publicada em `a4dffad`; commits novos por publicar; `main` reconciliada mas ainda sem merge |

## Bloqueios externos

- O Agente 1 mantém alterações não commitadas na branch `feat/ia-aula-platform`;
  a integração final depende do commit/handoff dessa área.
- `gh` não está autenticado, mas a API pública do GitHub responde e o push Git
  funciona por credencial armazenada. O log de jobs privados devolve 403.
- `LMSTUDIO_HOST` configurado para 1234; o servidor local responde em 1235.
  É configuração do operador, não um bug do provider; o teste real usou 1235.
- O CI remoto da `main` (run 45816570552) falhava no `typecheck-ratchet` antes
  desta branch; o baseline foi re-registado com totais inferiores.
