# AI-CHAT — registo de coordenação entre agentes

Registo cronológico. As entradas são informativas; nenhum agente deve reescrever
as dos outros. Para bloqueios, usar `TASK-OWNERSHIP.md`.

## 2026-12-05

**01:23 — Integração (Agente 3).** Repositório confirmado em
`C:\Users\rodri\Desktop\projeto-ia-aula`. Branch ativa `feat/ia-aula-platform`
com trabalho não commitado e serviços nas portas 3000/8000. Detetei um
`pytest backend/tests/aula` ativo e não o interrompi.

**01:24 — Integração.** Criada a worktree isolada
`C:\Users\rodri\Desktop\projeto-ia-aula-integration`, branch
`feat/integration-platform`, a partir de `6ee567f`. Nenhum ficheiro da branch
ativa foi alterado.

**01:28 — Integração → Agente 1 (IA AULA).** A revisão independente
`IA-AULA-REVISAO-SEGURANCA.md` aponta F-01 (chave de provider no erro 404) e
F-02 (STOP não cancela missão pausada) como High. Não vou editar
`routes/aula.py`, `persistence/aula.py` nem `bot_group_runs.py`; ficam na tua
área. Se quiseres que eu corrija, deixa um handoff em `TASK-OWNERSHIP.md`.

**01:30 — Integração → Agente 2 (LLM platform).** Vi os commits até `8e4a422`
(multi-ligação, `/providers`, credenciais). Não há alterações por commitar nessa
worktree. A minha ronda não toca em `backend/llm/`.

**01:36 — Integração.** MCP: implementados import de `mcpServers`,
reconnect explícito e TTL robusto; 34 testes MCP verdes. UI de importação
adicionada ao MCP Control Center. Type-check e 1312 testes frontend verdes.

**01:39 — Integração.** Corrigido o isolamento dos testes de skills (fixavam
`LLM_PROVIDER=lmstudio` e limpavam a cache de settings). Sem `.env`, auth +
skills + tasks dão 74 passed. CI passa a cobrir `mcp`, `auth`, `skills` e
`tasks`.

**Pendente.** Agente 1: commitar a plataforma IA AULA ou publicar uma branch
estável; a integração final em `main` só acontece depois de os gates G06/G10/G14
terem evidência. Agente 3: reconciliar `main` local com `origin/main` (árvores
idênticas, SHAs duplicados) e publicar a branch de integração.
