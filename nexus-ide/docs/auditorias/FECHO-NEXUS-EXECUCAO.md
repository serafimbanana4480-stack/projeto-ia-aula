# Fecho de execução NEXUS IDE

**Missão:** 20 rondas, três subagentes reais por ronda, sem commits/push/deploy.
**Início:** 2026-11-28.
**Estado global:** `EM CURSO` — R01.

## Snapshot inicial revalidado

| Item | Valor |
| --- | --- |
| Repositório | `C:\Users\rodri\Desktop\projeto-ia-aula` |
| Branch | `main` |
| HEAD | `00da80e` |
| `origin/main...HEAD` | 0 atrás / 3 à frente |
| Alterações rastreadas | 57 |
| Entradas por rastrear | 25 |
| Python do projeto | 3.12.10 (`nexus-ide/.venv/Scripts/python.exe`) |
| pnpm global | 11.25.0; `frontend/package.json` fixa `pnpm@10.34.9` |
| Node | v26.13.1 |
| Porta 8000 | sem listener observado no arranque |
| `codex/phase3-fixes` | ausente das refs visíveis |
| `_fixes/` / `_fixes2/` | ausentes da árvore visível |
| Processos Python/Node existentes | preservados; nenhum processo do utilizador foi terminado |

## Regra de prova

Cada verificação usa: `VERIFICADO`, `FALHOU`, `BLOQUEADO`, `NÃO EXECUTADO` ou
`NÃO APLICÁVEL`, e o tipo `DETERMINÍSTICO`, `INTEGRAÇÃO`, `E2E LOCAL` ou
`PROVIDER REAL`. Nenhum gate é promovido por documentação ou fixture.

## R01 — Inventário e baseline reproduzível

| Cartão | Prioridade | Agente | Superfície | Aceitação / prova | Estado |
| --- | --- | --- | --- | --- | --- |
| R01-A.1 | P1 | A | FastAPI, PRIMARY, legacy, Swarm, tarefas autónomas | Inventário de entradas/rotas/dependências/SQLite/processos com referências de código | `EM CURSO` |
| R01-A.2 | P1 | A | Backend | Smoke de arranque sem `--reload` e testes focados; primeiras falhas preservadas | `EM CURSO` |
| R01-A.3 | P2 | A | Testes backend | Regressão de inventário/arranque em ficheiro próprio | `EM CURSO` |
| R01-B.1 | P1 | B | IDE, Chat, Bots, Grupos, Dashboard, settings | Mapa de rotas e componentes realmente disponíveis | `EM CURSO` |
| R01-B.2 | P1 | B | Frontend/pnpm 10 | Type-check, lint e smoke inicial com resultados independentes | `EM CURSO` |
| R01-B.3 | P2 | B | Testes frontend | Regressão de baseline/rotas em ficheiro próprio | `EM CURSO` |
| R01-C.1 | P1 | C | Git/evidência | HEAD, árvore, versões e artefactos fixados | `EM CURSO` |
| R01-C.2 | P1 | C | Auditorias P1–P12, docs/runtime, provider UI | Mapeamento de cada item a código/evidência actual; incluir `MODEL_TO_TIER`/`ALLOWED_MODEL_TIERS` | `EM CURSO` |
| R01-C.3 | P1 | C | Backlog | Backlog por risco e ligação dos percursos principais a testes/reprodução | `EM CURSO` |

## Delegados R01

- **A — Backend:** implementação/inventário em paths backend e teste backend atribuído.
- **B — Frontend:** implementação/inventário em paths frontend e teste frontend atribuído.
- **C — Verificação independente:** auditoria read-only, testes/docs atribuídos e este registo.

## Decisões e achados

- A branch e o HEAD coincidem com o snapshot reportado; a árvore está mais suja do que apenas
  “três commits”: 57 ficheiros rastreados e 25 entradas por rastrear.
- A ref `codex/phase3-fixes` e os diretórios `_fixes`/`_fixes2` não estão visíveis. A auditoria
  histórica descreve essas correcções, mas a aplicabilidade actual terá de ser provada no
  código e em testes, não presumida.
- A porta 8000 não estava ocupada no arranque. Serviços futuros usarão porta/dados dedicados
  se essa condição mudar.

## Matriz de testes

| Cenário | Comando | Resultado | Evidência |
| --- | --- | --- | --- |
| R01 backend baseline | pendente A | `NÃO EXECUTADO` | pendente |
| R01 frontend baseline | pendente B | `NÃO EXECUTADO` | pendente |
| R01 verificação documental/runtime | pendente C | `NÃO EXECUTADO` | pendente |

## Cartões pendentes

R01-A.1…A.3, R01-B.1…B.3, R01-C.1…C.3.

## Primeira ação seguinte

Integrar os três relatórios R01, rever o diff, executar os comandos de baseline a partir das
entradas normais e avançar para R02 sem apagar ou commitar trabalho existente.
