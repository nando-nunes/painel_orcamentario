# Sessão Kiro Restaurada

**ID da Sessão:** `sess_bd07b411-47f6-461a-8f18-0822f95deebe`  
**Data:** 24 de Novembro de 2026  
**Título:** Remover Dependências do Supabase  
**Modelos:** Claude Sonnet 5.5 (turnos 1 e 2) e Claude Opus 5.5 (turnos 3 a 5)  
**Modo do Agente:** Vibe (turnos 1 e 2) e Plan (turnos 3 a 5)  

---

## Contexto do Projeto

O projeto **Painel Orcamentário** consiste em:

- **Frontend:** Next.js 16 (`front-end-next`) - Aplicação web do dashboard
- **Backend:** Python/FastAPI (`src/smdhc_etl`) - API de leitura e ETL
- **Banco de Dados:** PostgreSQL EC2 com schemas `dw_smdhc` (privado) e `api_smdhc` (público)

### Arquitetura Anterior (com Supabase)

O frontend estava conectado diretamente ao Supabase, acessando tabelas no schema `dw_smdhc`:
- `fato_dotacao_snapshot`
- `fato_empenho`
- `d_credor`
- `raw_execucao`, `raw_empenhos`, `raw_contratos`
- `stg_raw_json`, `vw_stg_json_fazenda`

### Problemas Identificados

1. **Desalinhamento de arquitetura:** Tentava consultar tabelas privadas do DW, violando a Regra 1
2. **Dependência do Supabase:** Não seria mais utilizado (substituído por EC2 PostgreSQL)
3. **Login desnecessário:** Sistema será integrado a outro com autenticação existente

---

## Tarefas Executadas

### 1. Remoção das Dependências do Supabase

#### Arquivos Removidos/Delegateados

| Pasta/Arquivo | Destino |
|---------------|---------|
| `lib/supabase/` (client.ts, server.ts) | Removido |
| `supabase/functions/` (edge functions) | Removido |
| `scratch/probe.mjs` | Excluído |
| `scratch/upload_rest.mjs` | Excluído |
| `scratch/schema.sql` | Atualizado ("no PostgreSQL") |

#### Arquivos Modificados

- **`.env.local`:** Removidas variáveis `SUPABASE_*`, adicionadas `PG*` (PostgreSQL EC2)
- **`package.json`:** Removidos `@supabase/ssr` e `@supabase/supabase-js`
- **`tsconfig.json`:** Removida exclusão de `"supabase"`
- **`scratch/analyze.mjs` e `upload.mjs`:** Conectados via variáveis `PGHOST`, `PGPORT`, `PGUSER`, `PGPASSWORD`, `PGDATABASE`

#### Novos Arquivos Criados

```typescript
// lib/db.ts
import 'server-only'
import { Pool, types } from 'pg'

// Conversão automática de NUMERIC(18,2) e BIGINT para number
export function getPool(): Pool { ... }
```

```typescript
// app/api/dw/[resource]/route.ts
// Proxy BFF para as views do api_smdhc (whitelist de recursos)
export async function GET(req: Request, { params }) { ... }
```

#### Migrations Movidas

```
supabase/migrations/* → db/migrations/
```

> **Revertido na revisão do turno 5:** `lib/db.ts`, `app/api/dw/[resource]/route.ts`, `pg`, `@types/pg`, as variáveis `PG*`, `scratch/` e `db/migrations/` leem o `dw_smdhc` direto e contrariam o plano de integração (o navegador só fala com a API Python via proxy). A própria sessão recomendou removê-los na etapa 2.1. A cópia de `/home/ubuntu` já não os tem e eles não foram recriados.

---

### 2. Remoção do Sistema de Login

O sistema de autenticação foi movido para `feature_login/` para reutilização futura.

#### Arquivos Movidos para `feature_login/`

- `lib/AuthContext.tsx` - Provider de autenticação + modo desenvolvimento
- `lib/api.auth.ts` - Funções de organização, membros, convites, sessões
- `components/Can.tsx` - Controle de acesso por papéis
- `components/OrgSwitcher.tsx` - Troca de organização + logout
- `features/Perfil.tsx` - Página de perfil e segurança
- `features/Organizacao.tsx` - Administração de organização
- `app/perfil/page.tsx`
- `app/admin/organizacao/page.tsx`
- `README.md` - Documentação para reativação

#### Alterações no Frontend

| Arquivo | Mudança |
|---------|---------|
| `app/providers.tsx` | Removido `AuthProvider` |
| `components/Header.tsx` | Removidos `OrgSwitcher`, ícone de perfil, aba "Organização" |
| `admin/etl/page.tsx` | Removido wrapper `<Can roles={['admin']}>` |
| `admin/cadastros/page.tsx` | Removido wrapper `<Can roles={['admin']}>` |
| `features/Contratos.tsx` | Botões de admin visíveis para todos |

#### Observação de Segurança

> "Como não há mais controle de acesso, qualquer pessoa que abrir o painel passa a ver tudo, e `/api/dw/*` também fica aberto. Se o painel não estiver só numa rede interna, vale proteger isso por outro meio, como VPN ou proxy."

---

### 3. Plano de Integração Backend-Frontend

Um plano abrangente foi proposto para integração completa:

#### Visão Geral do Plano

| Etapa | Tarefa | Modelo | Effort |
|-------|--------|--------|--------|
| 0.0 | Prompt Mestre - Alinhamento Arquitetural | Claude Opus 5.5 | xHigh |
| 1.1 | Baseline do Banco + OpenAPI | Claude Haiku 5.5 | Low |
| 1.2 | Filtros Múltiplos + CORS (`/v1`) | Claude Opus 5 | High |
| 1.3 | Endpoints Agregados (`/v1/dashboard/*`) | Claude Opus 5.5 | xHigh |
| 1.4 | Endpoints Admin (`/painel/api/*`) | Claude Sonnet 5.5 | High |
| 1.5 | Cadastro de Contratos | GPT 5.6 Sol | High |
| 2.1 | BFF Proxy + Novo `lib/api.ts` | Claude Sonnet 5.5 | High |
| 3.1-3.7 | Integração Tela por Tela | Múltiplos | Medium-High |
| 4.1-4.2 | Testes + Documentação | Claude Opus 5.5 | xHigh |

#### Decisões Arquiteturais Chave

1. **Namespace de Rotas:**
   - `/v1/*` → Somente leitura, pool `read-only`
   - `/painel/api/*` → Admin/ETL, pool de escrita
   - `/admin/api/*` → Mutações administrativas

2. **BFF Next.js:**
   - Proxy via `app/api/smdhc/*` ou `next.config.ts` rewrites
   - Nunca expõe credenciais do banco

3. **Serialização de Decimais:**
   - `NUMERIC(18,2)` → `"1234.50"` (string no JSON)
   - Nunca `float` no back-end

4. **LGPD:**
   - Views expõem `cnpj_credor`, `credor_exibicao` (mascarados)
   - CPF nunca exposto

#### Endpoints Planejados

```python
# Dashboard (leitura)
GET /v1/dashboard/filtros           # Órgãos, anos, meses, projetos
GET /v1/dashboard/kpis              # Konsolidados orçamentários
GET /v1/dashboard/dotacoes-arvore   # Hierarquia dotação
GET /v1/dashboard/processos         # Busca SEI
GET /v1/dashboard/fornecedores      # Credores
GET /v1/dashboard/emendas           # Emendas parlamentares

# Admin (escrita)
GET  /painel/api/cargas            # Lista cargas
GET  /painel/api/erros             # Erros de carga
PATCH /painel/api/erros/{id}       # Aprovar/ignorar erro
GET  /painel/api/staging           # JSON bruto (LGPD?)
POST /admin/api/contratos          # Cadastro (Regra 6)
```

---

## Decisões e Ressalvas

### O Plano é Bom, Mas...

1. **Scope Creep:** 16 etapas + 7 modelos diferentes é muito para um protótipo rápido
2. **Fase 1.2 (Filtros) pode ser desnecessária** se os filtros do dashboard cobrirem
3. **Contratos (1.5/3.5)** podem não ser necessários para o demo inicial
4. **Vertical Slices são melhores:** Backend + 1 tela integrada por vez, em vez de backend completo primeiro

### Riscos Identificados

| Risco | Mitigação |
|-------|-----------|
| Next.js 16 + `cacheComponents: true` + `force-dynamic` incompatibilidade | Verificar docs |
| Views `vw_execucao_anual`, `vw_contrato_mensal` vazias | Sem mocks falsos |
| Raw JSON staging pode conter CPF não mascarado | Verificar colunas |
| Dev server bind em todas interfaces (`0.0.0.0`) | Bind explícito em `127.0.0.1` |
| Erros TS pré-existentes em `mock.ts`, `Fornecedores.tsx`, `mappers.ts` | Corrigir antes do gate |

### Gaps Documentados

- `utils/emendas.py` é stub
- `utils/analise_temporal.py` não implementado
- Testes E2E não existem (sem framework configurado)

---

## Arquivo de Configuração da Sessão

```json
{
  "id": "sess_bd07b411-47f6-461a-8f18-0822f95deebe",
  "title": "Remover Dependências do Supabase",
  "agentMode": "plan",
  "workspacePaths": ["c:\\Users\\x397909\\Downloads\\Painel_Orcamentário2.0\\painel_orcamentario"],
  "modelId": "claude-opus-5.5",
  "autopilot": true,
  "approveForMe": true,
  "workflowLaunch": "when-asked",
  "effortLevel": "max",
  "semanticReviewEnabled": true,
  "workflowsEnabled": true,
  "status": "idle"
}
```

---

## Estado verificado nesta máquina (Linux)

Cópia: `/home/ubuntu/painel_orcamentario/front-end-next` (commit `e2851b4`, posterior à sessão). Node 22.22.1 e npm 9.2.0 instalados via apt.

| Item | Situação |
|---|---|
| Referências ao Supabase no código | Nenhuma |
| `@supabase/*` no `package.json` | Removido |
| `package-lock.json` | Limpo (`npm install`: 389 linhas removidas, nenhuma versão alterada) |
| `node_modules` | Reinstalado do zero com `npm ci` (a cópia vinda do Windows estava quebrada no Linux) |
| `tsconfig.json` sem `"supabase"` no `exclude` | Feito |
| `.env.local` | Só `GEMINI_API_KEY`, sem Supabase e sem `PG*` |
| Login movido para `feature_login/` | Feito nesta máquina: `AuthContext`, `api.auth.ts`, `Can`, `OrgSwitcher`, `Perfil`, `Organizacao`, as duas rotas e um `README.md` com o passo a passo para reativar |
| `providers.tsx`, `Header.tsx`, páginas `admin/etl` e `admin/cadastros`, `Contratos.tsx` | Sem `AuthProvider`, `OrgSwitcher`, link de perfil, aba Organização e `<Can>` |

`tsc --noEmit` depois das mudanças: sem erros novos. Continuam os 6 que já existiam (`data/mock.ts` em 4 linhas, `features/Fornecedores.tsx:182`, `lib/mappers.ts:72`) e 10 linhas em `.next/`, que são tipos gerados das rotas removidas (somem ao rodar `next dev` ou `next build`).

## Estado do plano ao fim da sessão

A sessão terminou com a revisão do plano de integração (veredito: diagnóstico certo, mas o plano está desatualizado e grande demais para um protótipo) e três perguntas sem resposta:

1. O protótipo precisa cadastrar e editar contratos? (a. só leitura; b. cadastro e edição auditados; c. outro)
2. Qual regra separa os KPIs em Atividades, Folha e Emendas? (a. `cod_grupo = '1'`; b. `ind_cota_pesl = 'S'`; c. a equipe de orçamento define)
3. Onde o protótipo vai rodar? (a. Windows com acesso ao EC2; b. Linux `/home/ubuntu/painel_orcamentario`; c. outro)

Achados da revisão que valem para a próxima fase:
- `/contratos` quebra ao carregar, porque `data/mock.ts` chama `buildKpis()` sem argumento.
- Os testes da API proíbem POST, PUT, PATCH e DELETE em qualquer rota; as etapas 1.4 e 1.5 do plano mudam esse contrato.
- O `payload` bruto de `stg_raw_json` traz CPF, o que contraria a regra de nunca expor CPF.
- `next dev` escuta em `0.0.0.0` por padrão; sem login, convém usar `-H 127.0.0.1`.
- `vw_dotacao_atual` e `vw_execucao_orgao` só guardam a competência mais recente de cada ano.
- O proxy pode ser feito com `rewrites` no `next.config.ts`.

---

*Corrigido após reler o log completo (`messages.jsonl` e os três arquivos de `sub-executions/`).*
