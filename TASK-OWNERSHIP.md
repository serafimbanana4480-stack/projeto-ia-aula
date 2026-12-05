# TASK-OWNERSHIP — NEXUS IDE (snapshot 2026-12-05 01:40)

Este ficheiro é um registo de coordenação. Não substitui o `AGENTS.md` nem
autoriza reescrever trabalho de outro agente.

## Repositório e worktrees

| Worktree | Branch / HEAD | Estado |
|---|---|---|
| `Desktop/projeto-ia-aula` | `feat/ia-aula-platform` @ `6ee567f` | Agente IA AULA; trabalho não commitado |
| `Desktop/projeto-ia-aula-integration` | `feat/integration-platform` @ `5546cc7` | Este agente (integração/Git/MCP/CI) |
| `Desktop/projeto-ia-aula-maincheck` | detached @ `07efe75` | Worktree temporária de medição; remover no fim |
| `Desktop/projeto-ia-aula-frente-a` | `feature/llm-platform-frente-a` @ `8e4a422` | Agente LLM; limpo |
| `Desktop/projeto-ia-aula-frente-b` | `feature/bots-frente-b` @ `d697a7a` | Snapshot Frente B; limpo |
| `Desktop/projeto-ia-aula-ui-b` | `feature/bots-ui-overview-b` @ `e79112e` | Snapshot UI B; limpo |
| `Desktop/projeto-ia-aula-base-00da80e` | detached @ `00da80e` | Base de comparação |
| `Desktop/projeto-ia-aula-cand-d697a7a` | detached @ `d697a7a` | Candidato de comparação |
| `Desktop/projeto-ia-aula-repro-d7625` | detached @ `d7625cf` | Reprodução; tem alterações locais |

## Propriedade por área

### Agente 1 — IA AULA platform (ativo)

- Branch: `feat/ia-aula-platform` (worktree principal).
- Área: `backend/aula/`, `routes/aula.py`, `persistence/aula.py`,
  `routes/bot_missions.py`, `routes/bot_groups.py`, `routes/bots.py`,
  `persistence/bot_*`, `schemas.sql`, `db.py`, `frontend/components/aula/`,
  `frontend/app/aula/`, `frontend/lib/aula/`, testes de bots/AULA.
- Estado: ~25 ficheiros modificados + dezenas de ficheiros novos por commitar.
  O checkpoint `6ee567f` preserva o estado anterior; **não** fazer reset,
  checkout ou stash destes ficheiros.
- Revisão de segurança independente em
  `nexus-ide/docs/auditorias/IA-AULA-REVISAO-SEGURANCA.md`: F-01 (chave de
  provider exposta) e F-02 (STOP de missão pausada é no-op) são High e devem
  ser corrigidos pelo dono da área.

### Agente 2 — LLM platform / Frente A

- Branch: `feature/llm-platform-frente-a`; último commit `8e4a422`.
- Área: `backend/llm/` (multi-ligação, `/providers`, catálogo, credenciais),
  testes de settings/LLM. Sem alterações por commit.

### Agente 3 — Integração (este agente)

- Branch: `feat/integration-platform` na worktree isolada.
- Área: Git, CI, MCP control plane, documentação de integração.
- Alterações desta ronda: `backend/mcp/store.py`, `backend/mcp/runtime.py`,
  `backend/orchestrator/routes/mcp.py`, testes `backend/tests/mcp/`,
  `frontend/lib/api.ts`, `frontend/components/mcp/MCPWizard.tsx`,
  `backend/tests/skills/test_skills_api_defects.py`,
  `backend/observability/workflow_tracker.py`,
  `backend/tests/middleware/test_deny_by_default_contracts.py`,
  `.github/workflows/ci.yml`, `nexus-ide/pyproject.toml`,
  `nexus-ide/tools/ci/quality_baseline.json`, `.gitignore`.
- Na `main`: migration `011_bot_auth_subagent_parity`, testes de
  orchestrator/persistence/migrations, conftest de provider e matriz CI.
  O merge `main` → integração foi feito em `e69b6f1`.
- Não editar ficheiros da área do Agente 1 sem handoff; as correções F-01/F-02
  pertencem ao dono da área.

## Regras de convivência

1. Nada se apaga: trabalho não integrado fica em branch/worktree ou `archive/`.
2. Sem `push --force`, `reset --hard`, `clean -fdx` ou reescrita de histórico
   partilhado.
3. Commits pequenos e temáticos; não incluir ficheiros de outro agente.
4. Antes de alterar um ficheiro listado noutra área, registar aqui o handoff.
5. Segredos, `.env`, `data/` e sessões nunca entram no Git.
