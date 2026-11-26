# Design Document

## Overview

Este design integra `features/Contratos.tsx` e `features/Cadastros.tsx` à API real somente leitura, substituindo o estado local fictício (`data/mock.ts`, array `dimensions`) por chamadas a `listarView` (`lib/api.ts`) contra `/v1/contrato_atual`, `/v1/contrato_evento` e as seis views `catalogo_*`. Não há back-end novo: toda paginação, ordenação e filtro de igualdade usam os parâmetros já suportados por `GET /v1/<recurso>` (`limite`, `deslocamento`, `incluir_total`, `ordenar_por`, e filtros de coluna por igualdade), documentados em `src/smdhc_etl/services/leitura.py` e refletidos em `lib/api-types.ts`.

O ponto de design em aberto — de onde vem a lista de anos do `Filtro_Exercicio` e do `Filtro_Ano` — é resolvido na seção [Derivação do ano de exercício](#derivação-do-ano-de-exercício-sem-back-end-novo). A lista de órgãos do `Filtro_Orgao` é resolvida em [Opções do Filtro_Orgao](#opções-do-filtro_orgao-agrupadas-por-cod_orgao).

Restrições desta etapa:

- `data/mock.ts` **não é apagado**: outras telas ainda dependem dele até a etapa 9a. Apenas `features/Contratos.tsx` e `features/Cadastros.tsx` deixam de importá-lo (incluindo `CONTRATO_COORDENACOES`, `createContrato`, `updateContrato`, `deleteContrato` e o array `dimensions`).
- Testes automatizados (vitest, fast-check, testing-library) **não são instalados** nesta etapa. A verificação é `npx tsc --noEmit`, `npm run lint`, `npm run build` e teste manual. As propriedades de corretude abaixo permanecem documentadas como especificação, e as funções puras são escritas sem dependência de React, `fetch` ou DOM para que possam ser testadas depois sem refatoração.

## Architecture

```
features/Contratos.tsx          features/Cadastros.tsx
        │                               │
        ▼                               ▼
hooks/useContratos.ts          hooks/useCatalogo.ts
hooks/useContratoEventos.ts    hooks/useAnoExercicioDisponivel.ts
hooks/useOrgaosContrato.ts     (também usado por Contratos para ano_contrato)
        │                               │
        └───────────────┬───────────────┘
                         ▼
                lib/api.ts (listarView, request, ApiError)
                         │
                         ▼
                /api/smdhc/v1/*  (rewrite do Next)
                         │
                         ▼
                 API FastAPI (/v1/contrato_atual, /v1/contrato_evento,
                 /v1/catalogo_orgao_unidade, /v1/catalogo_programatico,
                 /v1/catalogo_natureza_despesa, /v1/catalogo_fonte_recurso,
                 /v1/catalogo_conta_receita, /v1/catalogo_credor)
```

Camadas:

- **Funções puras** (`lib/paginacao.ts`, `lib/buscaLocal.ts`, `lib/filtrosView.ts`, `lib/opcoesFiltro.ts`, novos): calculam `deslocamento`, o intervalo exibido, o estado habilitado/desabilitado dos botões de página, os filtros de igualdade a enviar e o resultado da busca local. Não dependem de React nem de `fetch`, o que as torna testáveis isoladamente (ver [Correctness Properties](#correctness-properties)).
- **Hooks** (`hooks/useContratos.ts`, `hooks/useContratoEventos.ts`, `hooks/useCatalogo.ts`, `hooks/useAnoExercicioDisponivel.ts`): encapsulam `listarView` + `useApi` existente, expondo `{ pagina, loading, error, refetch }`.
- **Componentes de tela** (`features/Contratos.tsx`, `features/Cadastros.tsx`): compõem os hooks, mantêm estado de UI (filtros selecionados, texto de busca, aba ativa) e renderizam `ErroApi` em caso de falha.

## Components and Interfaces

### `lib/paginacao.ts` (novo)

```ts
export type EstadoPagina = { deslocamento: number; limite: number; total: number | null }

/** deslocamento para a N-ésima página (1-based). */
export function deslocamentoDaPagina(numeroPagina: number, limite: number): number

/** Número da página (1-based) correspondente a um deslocamento. */
export function paginaDoDeslocamento(deslocamento: number, limite: number): number

/** "101–200 de 4964" (ou "101–200" se total ainda não chegou). */
export function formatarIntervalo(estado: EstadoPagina, itensNaPagina: number): string

/** Página anterior habilitada apenas quando deslocamento > 0. */
export function podeVoltarPagina(estado: EstadoPagina): boolean

/** Página seguinte habilitada apenas quando total é desconhecido ou deslocamento + limite < total. */
export function podeAvancarPagina(estado: EstadoPagina): boolean
```

Reutilizada por `Contratos.tsx` e `Cadastros.tsx` — resolve a combinação das Requirements 1.2, 1.3, 8.1, 8.2, 8.3, 8.5, 8.6 numa única implementação.

### `lib/buscaLocal.ts` (novo)

```ts
/** Concatena os campos de texto relevantes de um Contrato em uma única string de busca. */
export function textoBuscavel(contrato: LinhaContratoAtual): string

/** Filtra `itens` cujo `textoBuscavel` contém `termo`, sem diferenciar maiúsculas/minúsculas (localeCompare pt-BR). */
export function filtrarPorBusca<T>(itens: T[], termo: string, textoDe: (item: T) => string): T[]
```

Usada tanto para calcular a lista filtrada quanto a contagem exibida (Requirements 3.1, 3.4, 3.5 — a contagem é `filtrarPorBusca(...).length`, não uma função separada).

### `lib/filtrosView.ts` (novo)

```ts
export type SelecaoFiltro = string | number | 'Todos' | null

/** Converte a seleção de um filtro (ano, órgão, exercício) em um objeto de filtros de igualdade para listarView. 'Todos' e null não geram chave. */
export function filtroDeSelecao<K extends string>(coluna: K, selecao: SelecaoFiltro): Record<K, string | number> | Record<string, never>

/** Combina múltiplos filtros de igualdade (ex.: ano_contrato + cod_orgao) em um único objeto. */
export function combinarFiltros(...filtros: Record<string, string | number>[]): Record<string, string | number>
```

Resolve as Requirements 2.2, 2.3, 2.4, 9.5, 9.6 com uma função única e genérica.

### `lib/opcoesFiltro.ts` (novo)

```ts
export type OpcaoOrgao = { cod_orgao: string; desc_orgao: string }

/**
 * Agrupa linhas de catalogo_orgao_unidade por cod_orgao, devolvendo uma opção por órgão.
 * desc_orgao é a do primeiro registro não nulo encontrado para o cod_orgao; linhas sem cod_orgao são ignoradas.
 * Ordena por desc_orgao (localeCompare pt-BR). Função pura.
 */
export function agruparOrgaos(linhas: { cod_orgao: string | null; desc_orgao: string | null }[]): OpcaoOrgao[]
```

### Opções do Filtro_Orgao (agrupadas por `cod_orgao`)

`catalogo_orgao_unidade` devolve várias linhas por órgão (uma por exercício e unidade), então uma linha não equivale a uma opção. A API não tem `DISTINCT`, e `limite` aceita no máximo 1000 por chamada. Estratégia:

1. `useOrgaosContrato` chama `listarView('catalogo_orgao_unidade', {}, { limite: 1000, deslocamento: 0, incluir_total: true, ordenar_por: ['desc_orgao'] })`. Hoje a view tem cerca de 36 linhas, então uma única chamada cobre tudo.
2. `agruparOrgaos` reduz as linhas a uma opção por `cod_orgao`, exibindo `desc_orgao` como rótulo (Requirement 2.5).
3. Se `total > itens.length` (view cresceu além de 1000), o hook busca páginas adicionais (`deslocamento` += 1000) até cobrir `total`, com teto de 5 páginas (5000 linhas) para evitar paginação excessiva. Passado o teto, usa o que foi obtido e a lista fica parcial.
4. Fallback: se a chamada falhar ou devolver zero linhas, o `Filtro_Orgao` mostra só "Todos" e a listagem de contratos segue funcionando sem filtro de órgão. A falha não bloqueia a tela nem substitui o `Componente_Erro` da lista de contratos.

### Derivação do ano de exercício (sem back-end novo)

A API não expõe um endpoint de valores distintos. A única operação disponível em `/v1/<recurso>` é listar linhas com `ordenar_por`, `limite`, `deslocamento` e `incluir_total` (ver `OpcoesListagem` em `lib/api.ts` e `ConsultaView` em `src/smdhc_etl/services/leitura.py`). A coluna `ano_exercicio` é filtrável por igualdade, mas não há `DISTINCT` nem `GROUP BY` na API.

Decisão de design: **descobrir apenas o ano mais recente, por chamada mínima, e derivar o restante da lista localmente.**

```ts
// hooks/useAnoExercicioDisponivel.ts
/** Quantidade de anos anteriores ao mais recente oferecidos no filtro (fixo, sem nova consulta por ano). */
export const JANELA_ANOS_EXERCICIO = 5

/** Busca o maior valor de `coluna` (ano_exercicio ou ano_contrato) via listarView(recurso, {}, { ordenar_por: [`-${coluna}`], limite: 1 }). */
export async function buscarAnoMaisRecente(recurso: RecursoView, coluna: 'ano_exercicio' | 'ano_contrato'): Promise<number | null>

/** Gera [anoMaisRecente, anoMaisRecente - 1, ..., anoMaisRecente - (JANELA_ANOS_EXERCICIO - 1)]. */
export function gerarAnosDisponiveis(anoMaisRecente: number): number[]
```

Fluxo ao abrir uma `Aba_Catalogo` com `ano_exercicio` (Requirement 9.1, 9.3):

1. `listarView(recurso, {}, { ordenar_por: ['-ano_exercicio'], limite: 1 })` devolve a linha com o maior `ano_exercicio` (1 linha, custo mínimo).
2. `gerarAnosDisponiveis(anoMaisRecente)` monta a lista de opções exibidas no `Filtro_Exercicio` (ano mais recente + 4 anos anteriores, mais "Todos").
3. O valor inicial selecionado é `anoMaisRecente` (Requirement 9.3). O usuário pode trocar para qualquer ano da lista ou "Todos" (Requirement 9.4).
4. Se a chamada do passo 1 falhar ou devolver zero linhas, o `Filtro_Exercicio` é exibido apenas com a opção "Todos" selecionada — a tela nunca trava por falta de anos.

O hook devolve `{ anoMaisRecente, anos, pronto }`. `pronto` vira `true` quando a descoberta termina, com sucesso ou falha. As telas usam `pronto` para evitar requisição dupla (ver `useCatalogo` abaixo).

**Filtro_Ano em Contratos.tsx** usa a mesma estratégia, com `listarView('contrato_atual', {}, { ordenar_por: ['-ano_contrato'], limite: 1 })` e `gerarAnosDisponiveis(maiorAno)` (mesma janela de `JANELA_ANOS_EXERCICIO`). A diferença é a seleção inicial: em Contratos a seleção inicial é **"Todos"** e a primeira carga não envia `ano_contrato`. A lista de anos só alimenta as opções. Como a seleção inicial não depende do resultado, a listagem de contratos não espera a descoberta do ano (sem dupla requisição). Em falha, o `Filtro_Ano` fica só com "Todos".

Por que uma janela fixa de 5 anos e não "todos os anos existentes": listar todos os anos distintos exigiria paginar a view inteira no navegador (até decenas de milhares de linhas em `catalogo_fonte_recurso`/`catalogo_natureza_despesa`) só para montar um filtro, o que viola o objetivo de paginação no servidor (Requirement 8) e não tem suporte na API (não há `DISTINCT`). A janela de 5 anos cobre o uso real do painel (exercício corrente e os anteriores) e é ajustável em um único ponto (`JANELA_ANOS_EXERCICIO`). `catalogo_credor` não tem `ano_exercicio` e nunca chama esse fluxo (Requirement 9.2).

### Hooks de dados

```ts
// hooks/useContratos.ts
export function useContratos(filtros: { ano_contrato?: number; cod_orgao?: string }, pagina: number, limite = 100)
// -> useApi(() => listarView('contrato_atual', filtros, { limite, deslocamento: deslocamentoDaPagina(pagina, limite), incluir_total: true }), [chaveDependencias])

// hooks/useContratoEventos.ts
export function useContratoEventos(nkContrato: string | null)
// -> useApi(() => nkContrato ? listarView('contrato_evento', { nk_contrato: nkContrato }) : Promise.resolve(null), [nkContrato])

// hooks/useCatalogo.ts
export function useCatalogo<R extends RecursoCatalogo>(recurso: R, filtros: FiltrosView<LinhaView<R>>, pagina: number, opcoes: { limite?: number; habilitado?: boolean } = {})
// -> useApi(() => habilitado === false ? Promise.resolve(null) : listarView(recurso, filtros, { limite, deslocamento: deslocamentoDaPagina(pagina, limite), incluir_total: true }), [chaveDependencias, habilitado])
// habilitado === false: nenhuma requisição é emitida; loading permanece true para a UI não exibir "Nenhum registro encontrado" prematuramente.

// hooks/useOrgaosContrato.ts
export function useOrgaosContrato(): { orgaos: OpcaoOrgao[]; pronto: boolean }
// -> listarView('catalogo_orgao_unidade', ...) + agruparOrgaos, com paginação limitada e fallback (ver "Opções do Filtro_Orgao")
```

Todos usam o `useApi` existente (`hooks/useApi.ts`), preservando o padrão `{ data, loading, error, refetch }` e a renderização de `ErroApi` já usada em outras telas (Requirements 1.4, 1.5, 7.5, 7.6, 5.2, 5.5).

### `features/Contratos.tsx` (reescrita)

- Estado: `ano` (`SelecaoFiltro`, inicial `'Todos'`), `orgao` (`SelecaoFiltro`, inicial `'Todos'`), `pagina` (`number`), `busca` (`string`), `contratoAbertoNk` (`string | null`).
- Opções do `Filtro_Ano`: janela de anos derivada de `buscarAnoMaisRecente('contrato_atual', 'ano_contrato')`, mais "Todos", que é a seleção inicial (primeira carga sem filtro de ano).
- Opções do `Filtro_Orgao`: `useOrgaosContrato`, que agrupa `catalogo_orgao_unidade` por `cod_orgao` em uma opção por órgão (rótulo `desc_orgao`, valor `cod_orgao` — Requirement 2.5), com paginação limitada e fallback descritos em [Opções do Filtro_Orgao](#opções-do-filtro_orgao-agrupadas-por-cod_orgao).
- Remove o import de `data/mock.ts` (`CONTRATO_COORDENACOES`, `createContrato`, `updateContrato`, `deleteContrato`). O arquivo `data/mock.ts` permanece.
- Ao trocar `ano` ou `orgao`, `pagina` volta a `1` (Requirement 2.2, 2.3, 2.4).
- `busca` é aplicado com `filtrarPorBusca` sobre `pagina.itens` recebidos (Requirements 3.1, 3.3, 3.4, 3.5); nunca entra nos filtros de `listarView` (Requirement 3.6).
- Linha da tabela usa `formatBRL` para todo campo `valor_*` e `'—'` para qualquer campo `null` (Requirements 4.2, 4.3); `cod_origem_dado` renderiza o `Selo_Origem` (Requirement 4.4); `credores_pessoa_juridica` é renderizado como string recebida, sem transformação (Requirement 4.5).
- Abrir um contrato dispara `useContratoEventos(nk_contrato)`; erro nessa chamada não afeta o restante dos dados do contrato, já presentes em outro estado (Requirement 5.5).
- Botões "Novo contrato" e "Salvar" ficam `disabled`, ao lado do `Aviso_Somente_Leitura`; botões de excluir contrato/aditamento são removidos do JSX; `createContrato`, `updateContrato`, `deleteContrato` e `CONTRATO_COORDENACOES` deixam de ser importados (Requirements 6.1–6.5, 2.6).

### `features/Cadastros.tsx` (reescrita)

- Define as 6 `Aba_Catalogo` como uma tabela estática `{ recurso: RecursoCatalogo; label: string; temAnoExercicio: boolean; colunas: {key; label}[] }[]`, sem o array `dimensions` fictício atual (Requirement 7.4).
- Estado: `abaSelecionada` (`0..5`), `anoExercicio` (`SelecaoFiltro`), `pagina`.
- Ao trocar de aba, `useAnoExercicioDisponivel` é chamado para a nova view (se `temAnoExercicio`), `anoExercicio` é redefinido para o ano mais recente e `pagina` volta a `1` (Requirements 7.2, 9.3, 8.4).
- Sem dupla requisição: nas abas com `ano_exercicio`, `useCatalogo` recebe `habilitado: pronto` do `useAnoExercicioDisponivel`. A primeira requisição da aba só sai depois que o ano mais recente é resolvido (ou a descoberta falha e o filtro cai em "Todos"), e já sai com `ano_exercicio` correto. Em `catalogo_credor`, `habilitado` é sempre `true`. Ao trocar de aba, `anoExercicio` e `pronto` são reiniciados junto com a aba, de modo que a aba nova nunca dispara uma requisição com o ano da aba anterior.
- Remove o import de `data/mock.ts` e o array `dimensions`; o arquivo `data/mock.ts` permanece.
- `catalogo_credor` nunca exibe `Filtro_Exercicio` (Requirement 9.2) e exibe apenas `credor_exibicao` e `cnpj_credor`, nunca um campo de CPF (Requirement 10.3).
- Cada aba renderiza a tabela somente leitura (sem colunas de ação, sem `ProcessSlideOver` de edição) e usa `podeVoltarPagina`/`podeAvancarPagina` para os botões de paginação (Requirements 7.3, 8.5, 8.6).

## Data Models

Modelos já existem em `lib/api-types.ts` (gerado de `schema.openapi.json`) e são reaproveitados sem alteração:

- `LinhaContratoAtual`, `LinhaContratoEvento` — linhas de `/v1/contrato_atual` e `/v1/contrato_evento`.
- `LinhaCatalogoOrgaoUnidade`, `LinhaCatalogoProgramatico`, `LinhaCatalogoNaturezaDespesa`, `LinhaCatalogoFonteRecurso`, `LinhaCatalogoContaReceita`, `LinhaCatalogoCredor` — linhas das 6 `View_Catalogo`.
- `PaginaView<L>` (`lib/api.ts`) — envelope `{ recurso, limite, deslocamento, total, itens }` devolvido por `listarView`.

Novo tipo de configuração estática em `Cadastros.tsx`:

```ts
type AbaCatalogoConfig = {
  recurso: Extract<RecursoView, `catalogo_${string}`>
  label: string
  temAnoExercicio: boolean
  colunas: { key: string; label: string }[]
}
```

## Error Handling

- Toda chamada via `listarView`/`request` que recebe status não-2xx lança `ApiError` (já implementado em `lib/api.ts`), com `title`/`detail` no formato RFC 9457.
- `useApi` captura a exceção e expõe `error`; as telas renderizam `<ErroApi erro={error} />` nos pontos definidos pelas Requirements 1.5 (lista de contratos), 5.5 (eventos, sem ocultar o restante do contrato) e 7.6 (aba de catálogo ativa).
- Falha ao buscar o ano mais recente (`buscarAnoMaisRecente`) não é tratada como erro bloqueante: a tela degrada para `Filtro_Exercicio` (ou `Filtro_Ano`) com apenas "Todos", e a listagem principal continua sendo solicitada sem o filtro de ano. Em Cadastros, `pronto` vira `true` também na falha, para a listagem não ficar bloqueada.
- Falha ao carregar os órgãos (`useOrgaosContrato`) degrada o `Filtro_Orgao` para apenas "Todos" sem afetar a lista de contratos.
- Zero itens devolvidos (sem erro) é um estado de sucesso vazio, distinto de erro: "Nenhum contrato encontrado" (Requirement 1.6) e "Nenhum registro encontrado" (Requirement 7.7), "Nenhum evento carregado" (Requirement 5.3).

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system — essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Deslocamento da página

For any page number N ≥ 1 and any limite L ≥ 1, `deslocamentoDaPagina(N, L)` equals `(N - 1) * L`, and `paginaDoDeslocamento(deslocamentoDaPagina(N, L), L)` equals N.

**Validates: Requirements 1.2, 8.1, 8.2**

### Property 2: Intervalo exibido é consistente com a página

For any `EstadoPagina` (deslocamento, limite, total) and any número de itens na página, `formatarIntervalo` produces a range whose start is `deslocamento + 1` (when there is at least one item) and whose end is `deslocamento + itensNaPagina`, never exceeding `total` when `total` is known.

**Validates: Requirements 1.3, 8.3**

### Property 3: Botões de paginação refletem os limites da página

For any `EstadoPagina`, `podeVoltarPagina` is true if and only if `deslocamento > 0`, and `podeAvancarPagina` is true if and only if `total` is unknown or `deslocamento + limite < total`.

**Validates: Requirements 8.5, 8.6**

### Property 4: Alterar um filtro ou trocar de aba reinicia a paginação

For any sequence of changes to `Filtro_Ano`, `Filtro_Orgao`, `Filtro_Exercicio` or the active `Aba_Catalogo`, the resulting page state has `deslocamento = 0` immediately after the change.

**Validates: Requirements 2.2, 2.3, 8.4**

### Property 5: Filtros combinados preservam todas as seleções

For any combination of a selected year and a selected órgão (each either a concrete value or absent/"Todos"), the object produced by `combinarFiltros`/`filtroDeSelecao` contains the key `ano_contrato` if and only if a year was selected, and the key `cod_orgao` if and only if an órgão was selected, with the selected values unchanged.

**Validates: Requirements 2.4, 9.5, 9.6**

### Property 6: Busca local é uma correspondência de substring sem diferenciar caixa

For any list of Contratos and any search term, `filtrarPorBusca(itens, termo, textoBuscavel)` returns exactly the subset of `itens` whose `textoBuscavel` result contains `termo` under a case-insensitive, locale-aware (pt-BR) comparison, and the displayed count equals the length of that subset.

**Validates: Requirements 3.1, 3.4, 3.5**

### Property 7: Busca local nunca entra nos parâmetros da API

For any search term typed into `Busca_Local` and any sequence of page or filter changes, the query parameters sent to `/v1/contrato_atual` never contain the search term.

**Validates: Requirements 3.6**

### Property 8: Texto da busca local sobrevive a trocas de página e filtro

For any search term and any subsequent change of page, `Filtro_Ano` or `Filtro_Orgao`, the value held by `Busca_Local` after the change equals the value before the change.

**Validates: Requirements 3.3**

### Property 9: Valores monetários nunca aparecem como texto bruto

For any `valor_*` field of a Contrato (a decimal string or null), the rendered cell equals `formatBRL(valor)`, which is either a `R$`-prefixed pt-BR currency string or `"—"` when the value is null.

**Validates: Requirements 4.2**

### Property 10: Campos nulos são exibidos como travessão

For any field of a Contrato or de uma linha de catálogo whose value is null, the rendered cell equals `"—"`.

**Validates: Requirements 4.3**

### Property 11: Selo de origem reflete o dado recebido

For any Contrato, the `Selo_Origem` displayed equals that Contrato's `cod_origem_dado` field, unmodified.

**Validates: Requirements 4.4**

### Property 12: Credores pessoa jurídica não são reconstruídos

For any Contrato, the text rendered for `credores_pessoa_juridica` is identical (byte-for-byte) to the value received from the API for that field.

**Validates: Requirements 4.5**

### Property 13: Eventos do contrato aberto usam o filtro correto

For any Contrato opened in the detail view, the request issued to `/v1/contrato_evento` includes the equality filter `nk_contrato` equal to that Contrato's `nk_contrato`, and no other value of `nk_contrato`.

**Validates: Requirements 5.1**

### Property 14: Lista de eventos reflete exatamente a resposta da API

For any non-empty list of Eventos_Contrato returned by the API, the rendered list contains exactly those events, in the same order and with the same count.

**Validates: Requirements 5.4**

### Property 15: Falha ao carregar eventos não afeta os dados do contrato já exibidos

For any error raised while fetching `/v1/contrato_evento`, the Contrato's own fields (loaded independently) remain rendered and unchanged after the error is shown.

**Validates: Requirements 5.5**

### Property 16: Tela de contratos nunca emite requisições de escrita

For any sequence of user interactions with `Tela_Contratos` (including opening, filtering, searching and paging), `createContrato`, `updateContrato` and `deleteContrato` are never invoked, and every HTTP request issued uses the GET method.

**Validates: Requirements 6.4, 6.5**

### Property 17: Seleção de aba solicita a primeira página do recurso correspondente

For any of the six `Aba_Catalogo`, selecting it issues a request to that aba's `View_Catalogo` resource with `deslocamento = 0`, and to no other resource.

**Validates: Requirements 7.2**

### Property 18: Nenhuma aba de catálogo expõe ações de escrita

For all six `Aba_Catalogo`, the rendered table contains no create, edit or delete action.

**Validates: Requirements 7.3**

### Property 19: Erro em uma aba de catálogo é isolado a essa aba

For any error raised while fetching a `View_Catalogo`, the `Componente_Erro` is shown within the currently active `Aba_Catalogo` only.

**Validates: Requirements 7.6**

### Property 20: Filtro de exercício aparece exatamente nas views com ano_exercicio

For all six `View_Catalogo`, `Filtro_Exercicio` is shown if and only if that view's row type has an `ano_exercicio` field; in particular it is never shown for `catalogo_credor`.

**Validates: Requirements 9.1, 9.2**

### Property 21: Ano inicial selecionado é o mais recente disponível

For any non-empty list of years produced by `gerarAnosDisponiveis(anoMaisRecente)`, the initially selected year equals `anoMaisRecente`, the maximum of that list.

**Validates: Requirements 9.3**

### Property 22: Lista de anos disponíveis é uma janela decrescente a partir do mais recente

For any `anoMaisRecente`, `gerarAnosDisponiveis(anoMaisRecente)` equals `[anoMaisRecente, anoMaisRecente - 1, ..., anoMaisRecente - (JANELA_ANOS_EXERCICIO - 1)]`, with length `JANELA_ANOS_EXERCICIO` and no duplicates.

**Validates: Requirements 9.3, 9.4**

### Property 23: Catálogo de credor nunca exibe um campo de CPF

For any row rendered from `catalogo_credor`, the only credor-related fields shown are `credor_exibicao` and `cnpj_credor`; no field named or formatted as a CPF is rendered.

**Validates: Requirements 10.3**

### Property 24: Órgãos agrupados têm uma opção por cod_orgao

For any list of rows of `catalogo_orgao_unidade` (including several rows per `cod_orgao`), `agruparOrgaos` returns a list in which each non-null `cod_orgao` of the input appears exactly once, with a non-null `desc_orgao` taken from one of its rows, and no `cod_orgao` absent from the input appears.

**Validates: Requirements 2.1, 2.5**

### Property 25: Seleção inicial do Filtro_Ano é "Todos" e não gera filtro

For any list of years offered in `Filtro_Ano`, the initial selection is "Todos", and the first request to `/v1/contrato_atual` does not contain the `ano_contrato` filter.

**Validates: Requirements 1.1, 2.1**

### Property 26: Aba com ano_exercicio não emite requisição antes do ano resolver

For any `Aba_Catalogo` with `ano_exercicio`, no request to its `View_Catalogo` is issued while `useAnoExercicioDisponivel` has `pronto = false`, and the first request issued afterwards contains the resolved `ano_exercicio` (or none, if discovery failed and "Todos" is selected).

**Validates: Requirements 7.2, 9.3, 9.5, 9.6**

## Testing Strategy

**Decisão desta etapa:** vitest, fast-check e testing-library **não serão instalados**. A verificação é `npx tsc --noEmit`, `npm run lint`, `npm run build` e teste manual das duas telas (paginação, filtros, busca local, eventos, abas, ausência de requisição dupla na aba com `ano_exercicio`, fallbacks de ano e órgão). As propriedades abaixo e acima ficam como especificação documentada. As funções puras (`lib/paginacao.ts`, `lib/buscaLocal.ts`, `lib/filtrosView.ts`, `lib/opcoesFiltro.ts`, `gerarAnosDisponiveis`) não dependem de React, `fetch` ou DOM, de modo que testes de propriedade possam ser adicionados depois sem refatoração.

**Plano para quando houver ferramenta de teste** (fora do escopo desta etapa):

**Testes unitários** (exemplos e casos de borda):
- Requisição inicial de `/v1/contrato_atual` com `limite=100, deslocamento=0, incluir_total=true` (1.1).
- Mensagens fixas de lista vazia: "Nenhum contrato encontrado" (1.6), "Nenhum evento carregado" (5.3), "Nenhum registro encontrado" (7.7).
- Presença da opção "Todos" em `Filtro_Ano`, `Filtro_Orgao` e `Filtro_Exercicio` (2.1, 9.4).
- Aviso de busca somente na página atual (3.2) e campos exibidos por Contrato (4.1).
- Botões "Novo contrato"/"Salvar" desabilitados e ausência dos botões de excluir (6.1, 6.2, 6.3).
- As 6 abas presentes em `Tela_Cadastros` (7.1).
- Fallback do `Filtro_Exercicio` e do `Filtro_Ano` para apenas "Todos" quando `buscarAnoMaisRecente` falha ou devolve vazio.
- Fallback do `Filtro_Orgao` para apenas "Todos" quando `catalogo_orgao_unidade` falha ou devolve vazio, e paginação limitada quando `total > 1000`.

**Testes de propriedade** (mínimo 100 iterações cada, ex. `fast-check` com `vitest`), um por propriedade listada acima, incluindo as Properties 24 a 26 (agrupamento de órgãos, "Todos" inicial no `Filtro_Ano`, sem requisição antes do ano resolver). Cada teste deve referenciar a propriedade do design:

**Feature: contratos-cadastros-dados-reais, Property N: {título da propriedade}**

As propriedades sobre chamadas HTTP (7, 13, 16, 17, 25, 26) usam um `listarView`/`fetch` mockado para capturar os parâmetros e métodos efetivamente enviados, sem depender da API real. As propriedades puramente funcionais (1, 2, 3, 5, 6, 8, 9, 10, 22, 24) testam diretamente as funções de `lib/paginacao.ts`, `lib/buscaLocal.ts` e `lib/filtrosView.ts` com geradores de números, strings e arrays arbitrários.
