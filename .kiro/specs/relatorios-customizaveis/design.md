# Design Document

## Overview

O módulo **Relatórios Customizáveis** acrescenta duas rotas a `front-end-next/app/(dashboard)/`:

- `/relatorios` — o Construtor (edição + pré-visualização ao vivo).
- `/relatorios/ver` — o Visualizador (leitura limpa, a partir do parâmetro `r`).

Todo o estado do relatório vive num único objeto serializável, o `Relatorio_Spec`, definido em
`lib/relatorios.ts` sem nenhuma dependência de React, de `localStorage` ou da codificação de URL.
Uma camada separada (`lib/relatoriosCodec.ts`) sabe comprimir/descomprimir e codificar/decodificar
esse objeto no parâmetro `r`. O Construtor e o Visualizador são as únicas duas telas que importam
Apache ECharts, por meio de um wrapper fino (`components/EChart.tsx`) e de "builders" de opções por
tipo de bloco (`features/relatorios/opcoes/*.ts`).

Nenhuma rota nova é criada no back-end. O módulo consome só `getFiltrosDashboard`, `getKpisDashboard`,
`getArvoreDotacoes` e `getFornecedores`, todas já existentes em `lib/api.ts`, por meio do mesmo
`useApi` e do mesmo `ErroApi` usados nas telas existentes.

### Decisão: fonte do percentual de execução (Evolução Anual) e de outras razões

A orientação é preferir um campo de percentual já calculado pela API a calcular no navegador.
`front-end-next/lib/api-types.ts` foi inspecionado nos três lugares onde um percentual poderia vir
pronto:

| Onde o relatório precisa de um percentual | Campo pronto na API? | Decisão |
|---|---|---|
| `mapa_pas` (dica de cada PA) | **Sim**: `NoProjetoAtividade.percentual_execucao` e `NoNaturezaDespesa.percentual_execucao`, devolvidos por `/v1/dashboard/dotacoes-arvore` (`empenhado / orcado_atualizado × 100`, já calculado no back-end) | Usa o campo da API diretamente, convertido com `paraNumero` só para passar a `formatPercent`. Nenhum cálculo de razão no navegador. |
| `composicao_grupo` (fatia da rosca) | **Não**: `RespostaKpisDashboard` e `CartaoKpi` não têm um percentual de fatia; só há `quebra.{atividades,folha,emendas}` como valores monetários | Exceção documentada: calcula `percentual(fatia, total)` no navegador, reaproveitando `percentual()` de `lib/mappers.ts` (já usada em `VisaoExecutiva`/`Fornecedores`), só para posicionar e rotular a fatia. Nunca soma nem subtrai dinheiro; apenas divide dois valores já somados pela API. |
| `evolucao_anual` (linha de % de execução) | **Não**: `RespostaKpisDashboard` não tem uma razão `empenhado/atualizado` pronta por ano | Exceção documentada, idêntica à anterior: `percentual(empenhado, atualizado)` só para a linha do eixo secundário e para `formatPercent` na dica. Requisito 6.23 já formaliza essa exceção. |

As duas exceções (`composicao_grupo` e `evolucao_anual`) usam a mesma função pura `percentual()` já
existente em `lib/mappers.ts`, sem duplicar lógica, e são deixadas explícitas no código com um
comentário "`cálculo de exibição, não soma dinheiro`".

### Decisão: `getFornecedores` e o seletor de `pautaDe`

- O helper que chama `GET /v1/dashboard/fornecedores` é `getFornecedores(filtros: FiltrosFornecedores)`,
  em `lib/api.ts` (linha ~216). Ele aceita `q`, `cod_elemento`, `apenas_pagos`, `ano_empenho`, `limite`
  e `deslocamento` — sem `cod_orgao` nem mês, confirmando a decisão de escopo dos Requisitos 5.5–5.7 e
  5.16–5.17 (os blocos `ranking_fornecedores` e `elementos_despesa` usam só `ano_empenho` e `limite`/`q`,
  e mostram avisos de que órgão e mês não se aplicam).
- `pautaDe(pa: { cod_projeto_atividade, desc_projeto_atividade }, codOrgao: string | null): string`, em
  `lib/mappers.ts` (linha ~52), recebe um único `cod_orgao` (ou `null`) e decide a temática de três PAs
  especiais por fundo (FMID, FAASP, FUMCAD), caindo em `pautaPorNome` para os demais. O Bloco `mapa_pas`
  (Requisito 6.15) chama `pautaDe(pa, orgaos.length === 1 ? orgaos[0] : null)` — um único código quando o
  Recorte_Global tem exatamente um órgão selecionado, e `null` em qualquer outro caso (zero ou vários
  órgãos), igual ao que `VisaoExecutiva.tsx` já faz com `temasDoProjeto`.

### Catálogo de blocos (nove tipos, conforme a Introduction/Requisito 3)

| `tipo` | Nome exibido | Campos próprios |
|---|---|---|
| `resumo_executivo` | Resumo Executivo (KPIs) | nenhum |
| `texto_analise` | Bloco de Texto / Análise | `titulo`, `texto` |
| `execucao_orcamentaria` | Execução Orçamentária | `visual: 'barras' \| 'funil'` |
| `composicao_grupo` | Composição por Grupo | `metrica: Metrica` |
| `execucao_orgao` | Execução por Órgão | nenhum |
| `mapa_pas` | Mapa de PAs 2026 | nenhum |
| `ranking_fornecedores` | Top Fornecedores | `metrica: 'empenhado'\|'liquidado'\|'pago'`, `limite: 10\|20` |
| `elementos_despesa` | Elementos de Despesa | nenhum |
| `evolucao_anual` | Evolução Anual 2021–2026 | nenhum |

A regra de isolamento de falhas (item que o pedido original lista como décimo) não é um bloco: é o
`BlocoBoundary` descrito em "Isolamento de falhas", aplicado a todos os nove tipos acima.

## Architecture

```
app/(dashboard)/relatorios/
  page.tsx                  — Server Component fino; delega ao Construtor (client)
  ver/page.tsx              — Server Component fino; delega ao Visualizador, com <Suspense>

features/relatorios/
  Construtor.tsx            — 'use client'; estado do Relatorio_Spec, rascunho, geração de link
  EditorRecorte.tsx         — título, subtítulo, ano, mês e órgãos
  EditorBlocos.tsx          — adicionar, subir, descer, duplicar, remover e campos por tipo
  PainelLink.tsx            — "Gerar link compartilhável", limites, copiar e abrir em nova aba
  Visualizador.tsx          — 'use client'; lê `r`, valida, renderiza blocos, imprime/baixa PNG
  RelatorioView.tsx         — grade de blocos compartilhada entre Construtor (preview) e Visualizador
  blocos/
    BlocoBoundary.tsx        — isolamento de falha por bloco (erro de dado + erro de render)
    CartaoBloco.tsx          — cartão comum: título, carregando, ErroApi, "Baixar PNG", Tabela_Apoio dentro de <details> fechado
    ResumoExecutivoBloco.tsx
    TextoAnaliseBloco.tsx
    ExecucaoOrcamentariaBloco.tsx
    ComposicaoGrupoBloco.tsx
    ExecucaoOrgaoBloco.tsx
    MapaPasBloco.tsx
    RankingFornecedoresBloco.tsx
    ElementosDespesaBloco.tsx
    EvolucaoAnualBloco.tsx
  opcoes/
    execucaoOrcamentaria.ts  — monta EChartsOption (barras/funil)
    grade.ts                 — GRADE_CARTESIANA ({ containLabel: true, ... }) usada por todo builder cartesiano
    composicaoGrupo.ts       — monta EChartsOption (rosca)
    execucaoOrgao.ts         — monta EChartsOption (barras agrupadas)
    mapaPas.ts                — monta EChartsOption (treemap)
    rankingFornecedores.ts   — monta EChartsOption (barras horizontais)
    elementosDespesa.ts      — monta EChartsOption (barras horizontais)
    evolucaoAnual.ts         — monta EChartsOption (barras + linha, eixo secundário)
  dados/
    useDadosRelatorio.ts     — hook; instancia o Cache_Consultas (TTL de 5 min) e chama o Cliente_API
    cachePromessas.ts        — criarCachePromessas(agora, ttlMs): cache de promessas puro (sem React), com TTL
    filtrosDoRecorte.ts      — Recorte_Global → FiltrosDashboard (pura, testável isoladamente)

lib/
  relatorios.ts              — tipos do Relatorio_Spec, Catalogo_Blocos, validar() [Validacao_Estrita], limites()
  relatoriosCodec.ts          — encode()/decode() do parâmetro `r` (compressão + base64url)
  relatoriosRascunho.ts       — leitura/escrita do Rascunho em localStorage, por cima de validar()

components/
  EChart.tsx                  — wrapper 'use client' sobre echarts/core (import dinâmico)
```

### Fluxo de dados

```mermaid
flowchart LR
  subgraph Construtor
    A[Edição de campos] --> B[Relatorio_Spec em memória]
    B --> C[validar + limites]
    C -->|ok| D[Gerar link: encode r]
    C -->|ok| E[Rascunho: localStorage]
    B --> F[RelatorioView preview]
  end
  subgraph Visualizador
    G[useSearchParams r] --> H[decode r]
    H --> I[validar + limites]
    I -->|ok| F2[RelatorioView]
    I -->|falha| J[Link inválido]
  end
  F --> K[useDadosRelatorio]
  F2 --> K
  K --> L[getKpisDashboard / getArvoreDotacoes / getFornecedores / getFiltrosDashboard]
```

### Por que carregar o ECharts só em `/relatorios`

`components/EChart.tsx` importa `echarts/core` e os módulos específicos dentro de um
`useEffect`/dynamic `import()`, nunca no topo do arquivo de forma estática fora de uma função de
efeito. Como só `features/relatorios/**` importa `EChart.tsx`, e nenhuma outra rota importa esse
diretório, o Next não inclui o código do ECharts no bundle de `/`, `/fornecedores`, `/sei` etc.
(Requisito 8.8). Isso também ajuda com os 912 MB de RAM da EC2: o `npm run build` só compila o grafo
de módulos do ECharts para as duas rotas novas.

### Next 16 — `useSearchParams` + `Suspense`, e `cacheComponents`

`next.config.ts` já tem `cacheComponents: true` e `partialPrefetching: true` (Partial Prerendering
é o padrão nesse modo — ver `node_modules/next/dist/docs/01-app/03-api-reference/05-config/01-next-config-js/cacheComponents.md`).
A doc de `useSearchParams` (`node_modules/next/dist/docs/.../use-search-params.md`) é explícita: em uma
rota pré-renderizada, chamar `useSearchParams` força renderização no cliente da árvore até o
`<Suspense>` mais próximo, e o build falha sem esse limite. Por isso:

- `app/(dashboard)/relatorios/ver/page.tsx` é um Server Component que renderiza
  `<Suspense fallback={<VisualizadorCarregando />}><Visualizador /></Suspense>`.
- `Visualizador.tsx` ('use client') é quem chama `useSearchParams()` e lê `r`.
- O restante do shell da página (cabeçalho fixo, se houver) pode ficar fora do `Suspense` e ser
  pré-renderizado estaticamente; só a leitura de `r` e o que depende dela ficam dinâmicos — exatamente
  o comportamento pedido pelo Requisito 1.5–1.6.
- `/relatorios` (Construtor) não lê `useSearchParams` na primeira renderização de forma incondicional:
  ele também lê `r` (para "Editar uma cópia" e para o caso do link de edição), então usa o mesmo padrão
  Server Component + `<Suspense>` por segurança e consistência, mesmo sem a obrigação explícita do
  Requisito 1.5 (que é só do Visualizador).

## Components and Interfaces

### `lib/relatorios.ts` — modelo e validação (sem React, sem URL, sem storage)

```ts
export const CATALOGO_BLOCOS = [
  'resumo_executivo', 'texto_analise', 'execucao_orcamentaria', 'composicao_grupo',
  'execucao_orgao', 'mapa_pas', 'ranking_fornecedores', 'elementos_despesa', 'evolucao_anual',
] as const
export type TipoBloco = (typeof CATALOGO_BLOCOS)[number]

export type Metrica = 'orcamento_inicial' | 'congelado' | 'disponivel' | 'atualizado'
  | 'empenhado' | 'liquidado' | 'pago' | 'saldo'

export type Bloco =
  | { tipo: 'resumo_executivo' }
  | { tipo: 'texto_analise'; titulo: string; texto: string }
  | { tipo: 'execucao_orcamentaria'; visual: 'barras' | 'funil' }
  | { tipo: 'composicao_grupo'; metrica: Metrica }
  | { tipo: 'execucao_orgao' }
  | { tipo: 'mapa_pas' }
  | { tipo: 'ranking_fornecedores'; metrica: 'empenhado' | 'liquidado' | 'pago'; limite: 10 | 20 }
  | { tipo: 'elementos_despesa' }
  | { tipo: 'evolucao_anual' }

export type RecorteGlobal = { ano: number; mes: number | null; orgaos: readonly string[] }

export type RelatorioSpec = {
  v: 1
  titulo: string
  subtitulo: string
  recorte: RecorteGlobal
  blocos: readonly Bloco[]
}

export const LIMITES = {
  MAX_BLOCOS: 12,
  MAX_URL: 4000,
  MAX_TITULO: 120,
  MAX_SUBTITULO: 200,
  MAX_TEXTO_BLOCO: 2000,
  MAX_ORGAOS: 20,
  MAX_COD_ORGAO: 20,
  MAX_JSON_BYTES: 32768,
} as const

export function relatorioInicial(ano: number): RelatorioSpec { /* Req 2.5 */ }
export function blocoInicial(tipo: TipoBloco): Bloco { /* Req 3.12 */ }

/** Validacao_Estrita. Rejeita qualquer campo desconhecido em qualquer nível. */
export function validarRelatorioSpec(valor: unknown): RelatorioSpec | null { /* Req 10 */ }

/** Checa só os limites de tamanho/contagem (usado depois de validar, e com o link já montado). */
export function validarLimites(spec: RelatorioSpec, urlCompleta?: string): { ok: true } | { ok: false; motivo: string } { /* Req 9.9-9.12 */ }

/** Requirement 16 (obrigatório): detecta CPF em texto livre. Verdadeiro para 11 dígitos seguidos ou CPF pontuado. */
const RE_CPF_11_DIGITOS = /\d{11}/
const RE_CPF_PONTUADO = /\d{3}\.\d{3}\.\d{3}-\d{2}/
export function contemCpf(texto: string): boolean { return RE_CPF_11_DIGITOS.test(texto) || RE_CPF_PONTUADO.test(texto) }

/** Campos de texto livre verificados por contemCpf: titulo, subtitulo e, em cada texto_analise, titulo e texto. */
export function camposComCpf(spec: RelatorioSpec): string[] { /* Req 16.1-16.3; devolve os nomes dos campos com CPF */ }
```

`contemCpf` não faz parte de `validarRelatorioSpec` nem de `validarLimites`: um link recebido não é
rejeitado por conter CPF (o Visualizador só exibe texto como texto React). O bloqueio vale na
geração do link, em `PainelLink.tsx`, que consulta `camposComCpf` junto de `validarLimites`. A regra
de "11 dígitos seguidos" também dispara em números maiores (por exemplo, um CNPJ digitado sem
pontuação): o falso positivo é aceito em favor da proteção, e o aviso manda remover o trecho.

`validarRelatorioSpec` é escrito à mão (sem `zod` nem outra biblioteca nova, conforme Requisito 14.2):
um conjunto de funções `isString`, `isIntInRange`, `isObjetoExato(valor, chavesPermitidas)` que
comparam `Object.keys(valor)` contra a lista exata de chaves esperadas para rejeitar chave
desconhecida em qualquer nível (Requisito 10.5), seguido de um `switch (bloco.tipo)` que valida cada
tipo de Bloco com suas próprias chaves e valores permitidos (Requisito 10.10).

### `lib/relatoriosCodec.ts` — Codec_Url

```ts
export type Modo = 'z' | 'r' // 'z' = deflate-raw comprimido; 'r' = base64url puro (raw)

/** Serializa, comprime (quando possível) e codifica em base64url. O 1º caractere de `r` é o modo. */
export async function codificarRelatorio(spec: RelatorioSpec): Promise<string> { /* Req 9.1-9.4 */ }

/**
 * Decodifica, descomprime (se o modo indicar) e faz JSON.parse. Interrompe e lança se o JSON
 * descomprimido passar de LIMITES.MAX_JSON_BYTES (Req 10.9). Nunca chama validarRelatorioSpec:
 * quem chama decide o que fazer com o `unknown` resultante.
 */
export async function decodificarRelatorio(r: string): Promise<unknown> { /* Req 9.2-9.4, 10.3 */ }
```

Implementação de `codificarRelatorio`:
1. `const json = JSON.stringify(spec)` com uma função auxiliar `ordenarChaves` que serializa sempre na
   mesma ordem de campos do tipo (evita que a ordem de `Object.keys` no runtime afete o resultado —
   necessário para a determinismo do Requisito 9.13).
2. Se `typeof CompressionStream !== 'undefined'`: comprime com
   `new CompressionStream('deflate-raw')`, lê os bytes resultantes, codifica em base64url, e prefixa
   com `'z'`.
3. Senão: codifica `json` direto (via `TextEncoder` + base64url), prefixado com `'r'`.
4. Base64url usa o alfabeto `A-Za-z0-9-_` sem padding (substituição de `+`/`/` e remoção de `=`), para
   não precisar de `encodeURIComponent` nem quebrar em `URLSearchParams`.

Implementação de `decodificarRelatorio`:
1. Lê o primeiro caractere como modo; o restante é o payload base64url.
2. Decodifica base64url → bytes.
3. Se modo `'z'`: descomprime com `DecompressionStream('deflate-raw')`, acumulando os chunks e
   abortando (lançando) assim que o total passar de `MAX_JSON_BYTES`, sem terminar de descomprimir o
   resto (Requisito 10.9). Se `DecompressionStream` não existir no navegador que abre o link (caso raro
   de navegador que comprime mas não descomprime, ou vice-versa), trata como Link_Invalido.
4. Se modo `'r'`: os bytes já são o JSON; ainda aplica o limite de `MAX_JSON_BYTES` antes do `JSON.parse`.
5. `JSON.parse` dentro de um `try/catch`; qualquer exceção (JSON malformado, bytes inválidos) propaga
   como erro para quem chamou tratar como Link_Invalido (Requisito 10.3).

### `components/EChart.tsx` — Componente_EChart

```ts
'use client'

export type EChartHandle = { baixarPng: (nomeArquivo: string) => void }

export function EChart({
  option,
  ariaLabel,
  className,
  onReady,
}: {
  option: echarts.ComposeOption<BarSeriesOption | PieSeriesOption | LineSeriesOption | TreemapSeriesOption>
  ariaLabel: string
  className?: string
  onReady?: (handle: EChartHandle) => void
}): JSX.Element
```

- Importa, uma única vez no módulo (dentro de um `let echartsCorePromise` carregado via
  `import('echarts/core')` dentro do primeiro `useEffect` de montagem — nunca no corpo do componente
  nem em nível de módulo síncrono), somente:
  `BarChart, PieChart, LineChart, TreemapChart, TooltipComponent, LegendComponent, GridComponent,
  TitleComponent, CanvasRenderer`, mais `LegacyGridContainLabel` de `echarts/features` (necessário
  para o `grid.containLabel` dos gráficos cartesianos na versão 6; ver "builders"), e chama
  `echarts.use([...])` uma vez (idempotente via um `let registrado = false` no módulo).
- Cria a instância (`echarts.init`) só depois da montagem (`useEffect`), nunca durante SSR.
- Um `ResizeObserver` no contêiner chama `chart.resize()` (Requisito 8.4).
- Um segundo `useEffect`, disparado quando `option` muda (por identidade/deep-compare rasa feita por
  quem constrói `option` com `useMemo`), chama `chart.setOption(option, { notMerge: true })` sem
  recriar a instância (Requisito 8.5).
- No cleanup do efeito de montagem: `chart.dispose()` e `resizeObserver.disconnect()` (Requisito 8.6).
- `onReady` expõe `{ baixarPng }`, que chama
  `chart.getDataURL({ type: 'png', pixelRatio: 2, backgroundColor: '#fff' })` e dispara o download
  (Requisito 8.7, 11.7).
- `option.animation = false` quando `window.matchMedia('(prefers-reduced-motion: reduce)').matches`
  (Requisito 8.15).
- O `<div>` do gráfico recebe `role="img"` e `aria-label={ariaLabel}` (Requisito 8.13).
- A Tabela_Apoio (Requisito 8.14) não é responsabilidade do `EChart`: é do `CartaoBloco` (abaixo), que
  recebe os mesmos dados usados para montar `option`.

### `features/relatorios/blocos/CartaoBloco.tsx` — cartão comum e Tabela_Apoio

```tsx
export function CartaoBloco(props: {
  titulo: string
  carregando: boolean
  erro: ErroApiProblema | null
  tabela?: { colunas: readonly string[]; linhas: readonly (readonly string[])[] } // já formatadas
  onBaixarPng?: () => void // presente só em modo leitura e com gráfico com dados
  children: ReactNode // gráfico, avisos
}): JSX.Element
```

A Tabela_Apoio é renderizada **dentro de um `<details>` nativo, sem o atributo `open`** (fechado por
padrão), com `<summary>Ver dados em tabela</summary>` e a `<table>` com os mesmos valores do gráfico
logo abaixo (Requisitos 8.14 e 8.17):

```tsx
{tabela && (
  <details className="mt-3"> {/* sem `open`: fechado por padrão, na tela e na impressão */}
    <summary className="cursor-pointer text-sm text-slate-600">Ver dados em tabela</summary>
    <table className="mt-2 w-full text-sm">{/* <thead> com colunas; <tbody> com linhas */}</table>
  </details>
)}
```

Motivo da decisão: um Treemap de 59 PAs e um Top 20 Fornecedores gerariam tabelas longas que
alongariam a tela e a página impressa; fechada por padrão, só o `<summary>` ocupa espaço. O elemento
nativo já dá acesso por teclado (Enter/Espaço no `<summary>`) e leitura por leitor de tela sem
JavaScript nem ARIA extra. O `<details>` não é forçado a abrir na impressão (nenhum `beforeprint`
nem regra de CSS que o expanda), e como o `CartaoBloco` mantém `break-inside-avoid`, o cartão com a
tabela fechada cabe numa só página. Se o usuário abrir a tabela antes de imprimir, ela sai aberta
por ser decisão dele. Os componentes de bloco passam `tabela` já formatada por `formatBRL`,
`formatPercent` ou "—" para `null` (Requisito 6.26); o `CartaoBloco` não calcula nem soma valores.

Quando `erro` está presente, o cartão exibe `<ErroApi/>` e omite o gráfico, a Tabela_Apoio e o botão
"Baixar PNG" (Requisito 7.5). Em "Sem dados para exibir" (Requisito 8.16), omite a Tabela_Apoio.

### `features/relatorios/opcoes/*.ts` — builders de opções

Cada builder é uma função pura `(dados, contexto) => { option, tabela, ... }`, sem React.

**Grid dos gráficos cartesianos (Requisito 8.18).** Todo builder que emite `BarChart` ou `LineChart`
(`execucaoOrcamentaria` nos dois visuais, `execucaoOrgao`, `rankingFornecedores`, `elementosDespesa`
e `evolucaoAnual`) define na opção `grid: { containLabel: true }`, para que um rótulo de eixo como
"R$ 800.000.000,00" (saída de `formatBRL` no eixo de valor) não seja cortado na borda do contêiner.
Para não repetir o literal, `features/relatorios/opcoes/grade.ts` exporta
`export const GRADE_CARTESIANA = { containLabel: true, left: 8, right: 16, top: 24, bottom: 8 } as const`,
e cada builder cartesiano faz `grid: GRADE_CARTESIANA` (a margem de 8–16 px deixa espaço para a linha
do eixo, e o `containLabel` desloca a área do gráfico para dentro conforme a largura real do rótulo).
`composicaoGrupo` (rosca) e `mapaPas` (treemap) não têm eixos cartesianos e não definem `grid`.

**ECharts 6 e `containLabel`.** A versão do `echarts` instalada é a 6.x. Nela, `grid.containLabel` é
um recurso legado: sem `use(LegacyGridContainLabel)` o ECharts emite um aviso em desenvolvimento e
cai no cálculo por `outerBounds`. Para obter o comportamento pedido de forma explícita,
`EChart.tsx` registra também `LegacyGridContainLabel`, importado de `echarts/features` (Requisito 8.2).
A tarefa 1 confere, depois do `npm install echarts`, que `node_modules/echarts/features.d.ts` exporta
esse símbolo.

### `features/relatorios/blocos/BlocoBoundary.tsx` — isolamento de falhas

```tsx
'use client'

export function BlocoBoundary({ titulo, children }: { titulo: string; children: ReactNode }) {
  // usa um Error Boundary de classe local (getDerivedStateFromError) para capturar exceção de
  // renderização (Req 7.4), e cada bloco internamente usa useApi/useDadosRelatorio, cujo estado de
  // erro é renderizado como <ErroApi/> dentro do próprio cartão do bloco (Req 7.1, 7.3).
}
```

Cada componente de bloco (`ResumoExecutivoBloco`, `MapaPasBloco` etc.) é responsável por:
1. Ler seus dados de `useDadosRelatorio` (que devolve `{ dado, carregando, erro }` por chamada).
2. Se `erro`, renderizar `<ErroApi erro={erro} />` **dentro do próprio cartão**, sem relançar.
3. Se `carregando`, renderizar um indicador de carregamento (Requisito 5.14).
4. Omitir o botão "Baixar PNG" quando está em erro (Requisito 7.5) — controlado pelo próprio bloco, que
   só passa `onReady` ao `EChart` quando há dado.

`BlocoBoundary` cobre a camada de exceção de renderização (Requisito 7.4); o próprio bloco cobre a
camada de erro de dados (Requisito 7.1–7.3). As duas camadas são compostas no `RelatorioView`, que
envolve cada item de `blocos` num `<BlocoBoundary>` individual — garantindo que uma exceção de um
bloco não derruba os irmãos (eles estão em `BlocoBoundary` separados, não um único boundary para a
lista inteira).

### `features/relatorios/dados/useDadosRelatorio.ts` — dedupe de requisições

```ts
export type ChamadaDados =
  | { endpoint: 'kpis'; filtros: FiltrosDashboard }
  | { endpoint: 'arvore'; filtros: FiltrosDashboard }
  | { endpoint: 'fornecedores'; filtros: FiltrosFornecedores }
  | { endpoint: 'filtros' }

export function chaveDaChamada(chamada: ChamadaDados): string // ordena chaves/arrays antes de montar a string

export function useDadosRelatorio<T>(chamada: ChamadaDados): UseApiResult<T> // compartilha a promessa por chave
```

A deduplicação usa um **cache de promessas em escopo de módulo, indexado por `chaveDaChamada`**: a
primeira chamada com uma chave dispara o `Cliente_API` certo (`getKpisDashboard`, `getArvoreDotacoes`,
`getFornecedores` ou `getFiltrosDashboard`) e guarda a promessa; as seguintes com a mesma chave
reaproveitam a mesma promessa. Cada bloco consome o cache por meio de **um** `useApi` próprio (um hook
por componente de bloco, nunca hooks em laço), cuja função de busca devolve a promessa do cache. Assim,
dois blocos com a mesma chave emitem uma única requisição e recebem o mesmo resultado ou o mesmo erro
(Requisito 5.9), cada um exibindo o erro no seu próprio cartão (Requisito 7.3).

**TTL simples de 5 minutos (Requisitos 5.19–5.21).** Para uma aba aberta por horas não ficar presa a
dados antigos, cada entrada do `Cache_Consultas` guarda o instante em que a promessa foi **resolvida**:

```ts
export const TTL_CACHE_MS = 5 * 60 * 1000 // 300.000 ms

type Entrada = { promessa: Promise<unknown>; resolvidaEm: number | null } // null = pendente

// features/relatorios/dados/cachePromessas.ts (sem React, para o Node carregar o arquivo nos scripts)
/** Fábrica pura, com relógio injetável, para o cache poder ser verificado sem React nem rede. */
export function criarCachePromessas(agora: () => number = Date.now, ttlMs: number = TTL_CACHE_MS) {
  const mapa = new Map<string, Entrada>()
  return {
    obter<T>(chave: string, buscar: () => Promise<T>): Promise<T> {
      const existente = mapa.get(chave)
      if (existente) {
        const pendente = existente.resolvidaEm === null
        if (pendente || agora() - existente.resolvidaEm! < ttlMs) return existente.promessa as Promise<T>
        mapa.delete(chave) // resolvida há 5 min ou mais: expira e refaz a requisição (Req 5.19)
      }
      const entrada: Entrada = { promessa: buscar(), resolvidaEm: null }
      entrada.promessa.then(
        () => { if (mapa.get(chave) === entrada) entrada.resolvidaEm = agora() },
        () => { if (mapa.get(chave) === entrada) mapa.delete(chave) }, // rejeitada sai na hora (Req 5.20)
      )
      mapa.set(chave, entrada)
      return entrada.promessa as Promise<T>
    },
  }
}
```

Regras: (1) entrada **pendente** nunca expira por TTL, mesmo que a requisição demore mais de 5 minutos
(Requisito 5.21); a contagem só começa na resolução. (2) Entrada **resolvida** com idade menor que
`TTL_CACHE_MS` é reaproveitada; com idade igual ou maior, é descartada e a chamada é refeita (a nova
promessa entra como pendente). (3) Entrada **rejeitada** é removida imediatamente, sem aguardar o TTL;
a comparação `mapa.get(chave) === entrada` impede que o `.then` de uma promessa antiga apague ou
marque uma entrada mais nova da mesma chave. (4) A expiração é verificada de forma preguiçosa, no
`obter`; não há `setTimeout` nem `setInterval`, portanto nada a limpar na desmontagem. (5) Na
Evolução Anual, cada ano passa por `obter` com a sua chave, e cada um expira por conta própria.
`useDadosRelatorio.ts` instancia um único `criarCachePromessas()` em escopo de módulo e é o único
ponto que chama `obter` (o `Map` do cache continua sendo de `useDadosRelatorio`, só que agora com TTL).
A fábrica fica em `cachePromessas.ts`, sem importar React, `hooks/useApi` nem `lib/api`, para o
script da Property 14 carregá-la no Node.

Para o Bloco `evolucao_anual`, o hook expõe uma chamada composta: resolve `filtrosDaEvolucaoAnual` com
`Promise.all` sobre um `getKpisDashboard` por ano de `/v1/dashboard/filtros` (cada um passando pelo
mesmo cache). Se qualquer ano falha, a chamada composta inteira falha e o bloco mostra `<ErroApi/>` no
lugar do gráfico, sem pontos parciais (Requisito 7.2); enquanto isso, mostra o indicador de carregamento.

### `features/relatorios/dados/filtrosDoRecorte.ts` — mapeamento puro Recorte → Filtros

```ts
/** Mapeia o Recorte_Global para FiltrosDashboard, aplicando a regra de fonte de dados (Req 2.17, 5.8). */
export function filtrosDoRecorte(
  recorte: RecorteGlobal,
  anos: readonly AnoDashboard[],
): FiltrosDashboard | { indisponivel: 'ano' | 'mes' } { /* Req 2.15-2.17 */ }

/** Uma FiltrosDashboard por ano de /v1/dashboard/filtros, ignorando o ano/mês do Recorte_Global (Req 5.10-5.13). */
export function filtrosDaEvolucaoAnual(
  anos: readonly AnoDashboard[],
  orgaos: readonly string[],
): FiltrosDashboard[]
```

Essas duas funções são o núcleo testável do "cérebro de consulta" do módulo: toda a lógica condicional
de fonte de dados (`dotacao` vs `despesa_sof`) fica concentrada aqui, em funções puras sem React nem
`fetch`, o que também é o que torna essa lógica verificável por teste de propriedade manual (ver
"Testing Strategy").

### `lib/relatoriosRascunho.ts` — Rascunho

```ts
const CHAVE_RASCUNHO = 'relatorios:rascunho'

export function lerRascunho(): RelatorioSpec | null { /* valida com validarRelatorioSpec + validarLimites; descarta e limpa se inválido (Req 12.3) */ }
export function salvarRascunho(spec: RelatorioSpec): boolean { /* false se localStorage indisponível/falhar (Req 12.6) */ }
export function limparRascunho(): void
```

### Rotas

```
app/(dashboard)/relatorios/page.tsx       — export default function Page() { return <Suspense fallback={<ConstrutorCarregando/>}><Construtor/></Suspense> }
app/(dashboard)/relatorios/ver/page.tsx   — export default function Page() { return <Suspense fallback={<VisualizadorCarregando/>}><Visualizador/></Suspense> }
```

`components/Header.tsx`: acrescenta `{ key: 'relatorios', label: 'Relatórios', href: '/relatorios' }`
em `TABS` (Requisito 1.1), o que já ativa a marcação "ativo" existente para qualquer caminho que
comece com `/relatorios` (a lógica `pathname.startsWith(t.href)` do próprio `Header.tsx` cobre
`/relatorios/ver` automaticamente — Requisito 1.2).

## Data Models

### `Relatorio_Spec` (contrato serializado em `r`)

```json
{
  "v": 1,
  "titulo": "Execução do primeiro semestre",
  "subtitulo": "SMDHC — Diretoria de Planejamento",
  "recorte": { "ano": 2025, "mes": 6, "orgaos": ["16"] },
  "blocos": [
    { "tipo": "resumo_executivo" },
    { "tipo": "texto_analise", "titulo": "Contexto", "texto": "..." },
    { "tipo": "execucao_orcamentaria", "visual": "barras" },
    { "tipo": "ranking_fornecedores", "metrica": "pago", "limite": 10 }
  ]
}
```

### Mapeamento Bloco → chamadas → campos da API consumidos

| Bloco | Chamada(s) | Campos de `api-types.ts` usados |
|---|---|---|
| `resumo_executivo` | `getKpisDashboard` | `RespostaKpisDashboard.cartoes[].{chave,titulo,total,motivo_indisponivel}` |
| `texto_analise` | nenhuma | — |
| `execucao_orcamentaria` | `getKpisDashboard` | `cartoes[].{chave,total,motivo_indisponivel}` (as 8 `ChaveCartaoKpi`) |
| `composicao_grupo` | `getKpisDashboard` | `cartoes[].{chave,total,quebra.{atividades,folha,emendas}}`, `motivo_sem_quebra`, `fonte` |
| `execucao_orgao` | `getKpisDashboard` | `por_orgao[].{cod_orgao,desc_orgao,atualizado,empenhado,pago}` (`MetricasOrgao`) |
| `mapa_pas` | `getArvoreDotacoes` | `disponivel`, `motivo`, `projetos_atividades[].{cod_projeto_atividade,desc_projeto_atividade,orcado_atualizado,empenhado,liquidado,pago,percentual_execucao}` (`NoProjetoAtividade`) |
| `ranking_fornecedores` | `getFornecedores` | `itens[].{nome,cnpj,empenhado,liquidado,pago,folha_pagamento,pessoa_fisica}` (`ItemFornecedor`) |
| `elementos_despesa` | `getFornecedores` | `tags[].{cod_elemento,desc_elemento,quantidade_empenhos}` (`TagElemento`) |
| `evolucao_anual` | `getKpisDashboard` × N anos + `getFiltrosDashboard` | `cartoes[chave=atualizado\|empenhado].total`, `fonte`, `competencia`; `AnoDashboard.{ano_execucao,fonte,meses_disponiveis,competencia}` |

Nenhum desses campos é somado ou subtraído no navegador: todos chegam já somados pela API. O único
uso de `paraNumero` fora de `formatBRL`/`formatPercent` é para (a) ordenar/posicionar barras e fatias
e (b) as duas razões documentadas na seção "Decisão" acima.

## Error Handling

| Situação | Tratamento |
|---|---|
| `GET /v1/dashboard/filtros` falha | `<ErroApi/>` no lugar de todos os blocos de dado; blocos `texto_analise` continuam visíveis (Req 2.18) |
| Ano do Relatorio_Spec fora de `/v1/dashboard/filtros` | Mensagem "O ano do relatório não está disponível"; nenhuma chamada de bloco de dado é feita (Req 2.15) |
| Mês inválido para ano `despesa_sof` | Mensagem "O mês do relatório não está disponível"; mesma suspensão de chamadas (Req 2.16) |
| Consulta de um bloco falha | `<ErroApi/>` só no cartão daquele bloco (Req 7.1) |
| Consulta de um ano da Evolução Anual falha | `<ErroApi/>` no bloco `evolucao_anual`; nenhum ponto parcial desenhado (Req 7.2) |
| Chamada compartilhada por 2+ blocos falha | `<ErroApi/>` em cada bloco dependente; os demais blocos continuam (Req 7.3) |
| Exceção durante a renderização de um bloco | `BlocoBoundary` mostra mensagem de falha só naquele cartão (Req 7.4) |
| `r` ausente/vazio | "Link inválido" + ação "Abrir o construtor", sem chamar a API (Req 10.2) |
| `r` corrompido/não decodificável/não-JSON | "Link inválido", sem chamar a API, sem quebrar a página (Req 10.3) |
| `Relatorio_Spec` falha na Validacao_Estrita | "Link inválido" (Req 10.4) |
| `v !== 1` | "Versão do link não suportada" (Req 10.6) |
| JSON descomprimido > 32.768 bytes | Descompressão interrompida; tratado como Link_Invalido (Req 10.9) |
| `localStorage` indisponível/gravação falha | Segue sem Rascunho; mensagem "Não foi possível salvar o rascunho neste navegador" (Req 12.6) |
| Cópia para a área de transferência falha | Mantém o link selecionável; mensagem "Não foi possível copiar..." (Req 9.7) |
| Requisição do cache rejeitada | Entrada removida do `Cache_Consultas` na hora; a próxima renderização tenta de novo (Req 5.20) |
| Entrada resolvida do cache com 5 min ou mais | Descartada e refeita na próxima consulta; entrada pendente não expira (Req 5.19, 5.21) |
| Texto do relatório com CPF (11 dígitos seguidos ou pontuado) | Aviso "O texto parece conter um CPF. Remova antes de compartilhar" e "Gerar link compartilhável" bloqueado (Req 16) |
| Lista de fornecedores vazia | "Sem fornecedores no recorte" (Req 5.15) |
| Árvore de dotações indisponível (`disponivel: false`) | Aviso + `motivo` da API no lugar do treemap (Req 6.16) |
| Série sem valores numéricos | "Sem dados para exibir" no lugar do gráfico (Req 8.16) |

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a
system — essentially, a formal statement about what the system should do.*

### Property 1: Recorte → filtros preserva órgãos e respeita a fonte de dados

Para todo Recorte_Global e toda lista de `AnoDashboard`, `filtrosDoRecorte` produz um
`FiltrosDashboard` cujo `cod_orgao` é exatamente `recorte.orgaos` (vazio quando `recorte.orgaos` é
vazio) e cujo `mes_referencia` está presente se e somente se o ano do recorte tem `fonte ===
'despesa_sof'` e `recorte.mes` não é `null` — nunca quando a fonte é `dotacao`, mesmo que `recorte.mes`
não seja `null`.

**Validates: Requirements 2.13, 2.14, 2.17, 5.8**

### Property 2: Evolução anual ignora o recorte de ano/mês e segue a regra de mês por fonte

Para toda lista de `AnoDashboard` e toda lista de `orgaos`, `filtrosDaEvolucaoAnual` produz exatamente
um `FiltrosDashboard` por ano da lista, cada um com `cod_orgao` igual a `orgaos`; para os anos com
`fonte === 'despesa_sof'`, `mes_referencia` é igual ao maior valor de `meses_disponiveis` desse ano;
para os anos com `fonte === 'dotacao'`, `mes_referencia` está ausente — independentemente do `ano` e do
`mes` do Recorte_Global.

**Validates: Requirements 5.10, 5.11, 5.12, 5.13**

### Property 3: Operações sobre a lista de blocos preservam o restante da lista

Para toda lista de Blocos com menos de 12 itens, acrescentar um Bloco resulta numa lista cujo
comprimento cresce em exatamente 1 e cujos primeiros N itens são iguais aos da lista original. Para
toda lista de Blocos e todo índice válido, duplicar o Bloco desse índice (quando o comprimento é menor
que 12) insere uma cópia estruturalmente idêntica imediatamente depois dele, sem alterar os demais
itens. Para toda lista de Blocos e todo índice válido, remover o Bloco desse índice resulta numa lista
cujo comprimento diminui em exatamente 1 e que é igual à lista original com aquele índice excluído.
Para toda lista de Blocos com dois ou mais itens e todo par de índices adjacentes, mover um Bloco para
cima ou para baixo troca exatamente os dois itens adjacentes e preserva o multiconjunto da lista.

**Validates: Requirements 4.1, 4.3, 4.4, 4.5**

### Property 4: O catálogo de blocos tem exatamente nove tipos com os campos do seu tipo

Para todo valor de `tipo` do Catalogo_Blocos, `blocoInicial(tipo)` produz um objeto cujas chaves são
exatamente `{tipo}` mais as chaves próprias daquele tipo (nenhuma chave extra, nenhuma faltando), e
`validarRelatorioSpec` aceita esse objeto. Para qualquer objeto igual a um desses, mas com uma chave
acrescentada, removida, ou com um valor fora do conjunto permitido do campo (`visual`, `metrica` ou
`limite` fora dos valores do Requisito 3), `validarRelatorioSpec` rejeita o `Relatorio_Spec` inteiro.

**Validates: Requirements 3.1, 3.3, 3.4, 3.5, 3.6, 3.7, 3.8, 3.9, 3.10, 3.11, 10.5, 10.10**

### Property 5: Validação estrita aceita todo spec bem formado e rejeita toda violação isolada de regra

Para todo `Relatorio_Spec` construído respeitando todas as regras do Requisito 10 (campos conhecidos
em todos os níveis, `v === 1`, tipos do Catalogo_Blocos, `ano` inteiro entre 2000 e 2100, `mes` nulo ou
inteiro de 1 a 12, `orgaos` lista de textos de 1 a 20 caracteres sem repetição), `validarRelatorioSpec`
aceita o valor e devolve um objeto estruturalmente igual ao original. Para todo `Relatorio_Spec` válido
nesse sentido, mutar exatamente um campo para violar exatamente uma dessas regras (campo desconhecido
em qualquer nível, `v` diferente de 1, `tipo` fora do catálogo, `ano`/`mes` fora do intervalo, item de
`orgaos` fora de 1–20 caracteres, ou `orgaos` com código repetido) faz `validarRelatorioSpec` rejeitar
o valor inteiro.

**Validates: Requirements 10.1, 10.5, 10.6, 10.10, 10.11, 10.12**

### Property 6: Ida e volta do Relatorio_Spec pela URL, com e sem compressão

Para todo `Relatorio_Spec` válido e dentro dos Limites_Relatorio,
`validarRelatorioSpec(await decodificarRelatorio(await codificarRelatorio(spec)))` produz um objeto
estruturalmente igual a `spec` (`decodificarRelatorio` já descomprime e faz o `JSON.parse`),
tanto quando `CompressionStream`/`DecompressionStream` estão disponíveis quanto quando são simulados
como indisponíveis (caminho de base64url puro).

**Validates: Requirements 9.2, 9.3, 9.4, 10.15**

### Property 7: A codificação é determinística

Para todo `Relatorio_Spec` válido, codificar o mesmo valor duas vezes (no mesmo modo de compressão)
produz exatamente a mesma string `r`.

**Validates: Requirements 9.13**

### Property 8: Bloqueio de limites é consistente com as contagens e tamanhos reais

Para todo `Relatorio_Spec`, `validarLimites` devolve "inválido" se e somente se `blocos.length > 12`,
ou o comprimento da URL codificada excede 4000 caracteres, ou `titulo`/`subtitulo` do relatório, ou
`titulo`/`texto` de algum bloco `texto_analise`, excede, respectivamente, 120, 200, 120 ou 2000
caracteres. Para todo `Relatorio_Spec`
que respeita todos esses limites, `validarLimites` devolve "válido".

**Validates: Requirements 9.9, 9.10, 9.11**

### Property 9: Etapas da Execução Orçamentária seguem a ordem fixa e omitem totais ausentes

Para todo conjunto de `CartaoKpi` (um subconjunto aleatório das 8 `ChaveCartaoKpi`, cada `total` sendo
uma string numérica ou `null`), a lista de etapas visíveis do Bloco `execucao_orcamentaria` contém
exatamente as chaves cujo `total` não é `null`, na ordem fixa Orçado Inicial, Atualizado, Congelado,
Disponível, Empenhado, Liquidado, Pago, Saldo, sem duplicatas e sem chaves fora dessas oito.

**Validates: Requirements 6.4, 6.5, 6.6**

### Property 10: Razões de exibição (rosca e evolução anual) seguem a mesma fórmula pura

Para todo par de valores monetários textuais (`parte`, `base`), o percentual calculado para a fatia da
rosca do Bloco `composicao_grupo` e para a linha de execução do Bloco `evolucao_anual` é igual ao
resultado de `percentual(parte, base)` — `(paraNumero(parte) / paraNumero(base)) × 100` quando `base`
é numérico e diferente de zero, e `null` em qualquer outro caso (valor não numérico ou base zero) —
nunca envolvendo soma ou subtração de dinheiro.

**Validates: Requirements 6.23, 8.12**

### Property 11: Ranking de fornecedores por liquidado/pago ordena de forma decrescente e corta no limite

Para toda lista de `ItemFornecedor` e para `metrica` em `{liquidado, pago}`, o resultado de aplicar o
reordenamento e corte do Bloco `ranking_fornecedores` tem comprimento no máximo igual a `limite`, está
ordenado de forma decrescente por `paraNumero(item[metrica])` (itens não numéricos ao final), e cada
item do resultado pertence à lista original.

**Validates: Requirements 5.6**

### Property 12: Aviso de elemento de despesa não informado

Para toda lista não vazia de `TagElemento`, o Bloco `elementos_despesa` exibe o aviso "Elemento de
despesa não informado..." se e somente se todo item da lista tem `cod_elemento === "-1"`.

**Validates: Requirements 6.21**

### Property 13: Todo gráfico cartesiano contém os rótulos do eixo

Para toda entrada válida de um builder cartesiano (`execucaoOrcamentaria` com `visual` `barras` e
`funil`, `execucaoOrgao`, `rankingFornecedores`, `elementosDespesa` e `evolucaoAnual`), a opção
devolvida tem `grid` com `containLabel === true` (e, se `grid` for uma lista, todos os elementos a
têm), inclusive quando os valores têm até 12 dígitos inteiros formatados por `formatBRL`.

**Validates: Requirements 8.10, 8.18**

### Property 14: O cache de promessas expira só entradas resolvidas e descarta as rejeitadas

Para toda sequência de operações `obter(chave)`, avanços do relógio, resoluções e rejeições aplicada a
`criarCachePromessas` com `ttlMs = 300000`: (a) enquanto uma entrada está pendente, qualquer número de
chamadas `obter` com a mesma chave devolve a mesma promessa e executa `buscar` uma única vez,
independentemente do tempo decorrido; (b) depois de resolvida, uma chamada `obter` com idade menor que
`ttlMs` devolve a mesma promessa, e com idade igual ou maior que `ttlMs` executa `buscar` de novo e
devolve outra promessa; (c) depois de rejeitada, a chamada `obter` seguinte com a mesma chave executa
`buscar` de novo, sem esperar o TTL.

**Validates: Requirements 5.9, 5.19, 5.20, 5.21**

## Property Reflection

- A propriedade de ida e volta completa (Property 6) **subsume** uma propriedade mais estreita que
  testaria só `decodificarRelatorio(codificarRelatorio(spec)) == JSON.stringify(spec)` sem passar pela
  validação: como o Requisito 10.15 já pede a cadeia completa (serializar → comprimir → codificar →
  decodificar → descomprimir → validar), manter as duas seria redundante. Fica só a versão composta.
- A propriedade de determinismo (Property 7) foi mantida separada da Property 6 porque testa uma
  característica diferente (duas chamadas ao mesmo `codificarRelatorio` produzem o mesmo texto) e não
  decorre logicamente da propriedade de ida e volta (um codec não-determinístico ainda pode ser
  invertível).
- A validação de "campo desconhecido rejeita" e de "tipo/valor fora do catálogo rejeita" (antes
  previstas como propriedades separadas por Requisito) foram combinadas na Property 5, que cobre as
  duas por mutação de um único campo por vez — evita duas propriedades quase idênticas que diferem só
  em qual regra é violada.
- A aceitação de cada um dos nove tipos de bloco (antes pensada como nove propriedades, uma por tipo)
  foi combinada na Property 4, universalmente quantificada sobre `tipo ∈ Catalogo_Blocos`, em vez de
  nove propriedades quase idênticas.
- As quatro operações de lista (adicionar, duplicar, remover, mover) foram combinadas na Property 3,
  porque são o mesmo padrão ("a lista toda menos uma diferença local e previsível") aplicado a quatro
  funções irmãs do mesmo módulo.
- A dedupe de requisições (Requisito 5.9) e o TTL (Requisitos 5.19–5.21) ficam na Property 14, sobre
  `criarCachePromessas`, que é pura e usa relógio injetável. Dedupe, expiração e remoção de rejeitadas
  são o mesmo mecanismo (uma máquina de estados pendente/resolvida/removida), então uma propriedade só
  cobre as quatro regras. A parte "só uma requisição de fato sai do navegador" depende dos efeitos do
  React e é conferida no Teste_HTTP/Conferencia_Visual.
- A regra do `grid.containLabel` (Property 13) vale para todos os builders cartesianos com o mesmo
  teste, em vez de uma propriedade por builder.
- A detecção de CPF (`contemCpf`, Requirement 16) tem poucos casos relevantes (11 dígitos, pontuado,
  quase-CPF) e fica em exemplos concretos, na tarefa 9.5 e na Conferencia_Visual, sem propriedade.
- Isolamento de falhas (Requisito 7) não ganhou propriedade: o espaço de entrada é discreto e pequeno
  (qual bloco falha, de dado ou de render), então exemplos concretos cobrem o comportamento melhor do
  que 100 iterações aleatórias.

## Testing Strategy

O projeto **não tem `vitest` nem `fast-check`**, e o Requisito 8.1/14.2 proíbe acrescentar qualquer
dependência nova além de `echarts`. Por isso a verificação de correção usa só as ferramentas já
presentes no projeto, mais conferência manual dirigida pelas propriedades acima — sem criar nenhuma
nova dependência de teste.

### Verificação estática (Verificacao_Front)

Executadas uma de cada vez, cada uma com `NODE_OPTIONS=--max-old-space-size=700` (Requisito 15.4):

```bash
NODE_OPTIONS=--max-old-space-size=700 npx tsc --noEmit
NODE_OPTIONS=--max-old-space-size=700 npm run lint
NODE_OPTIONS=--max-old-space-size=700 npm run build
```

`tsc --noEmit` garante que `Relatorio_Spec`, `Bloco` (união discriminada por `tipo`) e os retornos de
`filtrosDoRecorte`/`filtrosDaEvolucaoAnual`/`validarRelatorioSpec` estão corretos no nível de tipo —
boa parte das propriedades acima (por exemplo, "cada tipo de Bloco tem exatamente os campos do seu
tipo") já é parcialmente garantida em tempo de compilação pela própria união discriminada do
TypeScript, e o `tsc` detecta qualquer `Bloco` construído fora do formato.

### Verificação das propriedades sem framework de PBT

Como não há `fast-check`, cada propriedade da seção anterior é verificada por uma rotina determinística
de casos de borda e amostragem fixa, escrita como função comum de TypeScript (sem framework de teste),
chamada durante o desenvolvimento, por um script por propriedade em
`front-end-next/scripts/verificar/` (por exemplo, `p06-ida-e-volta.ts`).

**Como executar `.ts` neste ambiente (resultado medido).** O `node` instalado é o v22.22.1
(`/usr/bin/node`), compilado **sem suporte a TypeScript**: `process.config.variables.node_use_amaro`
é `false`. Teste feito em `/tmp`, com um `.ts` trivial (`const x: number = 1`):

| Comando | Resultado |
|---|---|
| `node t.ts` | `SyntaxError: Missing initializer in const declaration` (não remove tipos) |
| `node --experimental-strip-types t.ts` | `ERR_NO_TYPESCRIPT: Node.js is not compiled with TypeScript support` |

Portanto **nem com `--experimental-strip-types`** o Node executa `.ts` aqui, e a flag **não deve ser
usada**. A alternativa sem dependência nova é um hook de carregamento escrito em
`scripts/verificar/registrar.mjs`, que usa `module.registerHooks` (síncrono, disponível a partir do
Node 22.15; no v22.22.1 `typeof registerHooks === 'function'`) e o pacote `typescript`, que **já é
`devDependency` do projeto** (v5.9.3), por meio de `ts.transpileModule`. O hook (a) resolve o alias
`@/` para a raiz de `front-end-next/`, (b) completa extensões `.ts`, `.tsx` e `/index.ts` ausentes em
imports relativos e (c) transpila cada `.ts`/`.tsx` fora de `node_modules` para ESM no `load`. Um
protótipo com esse hook foi executado em `/tmp` (alias `@/lib/a`, import relativo sem extensão e
`import type`) e imprimiu o resultado esperado, com `CompressionStream` disponível como global.
O comando, sem flag experimental, é:

```bash
node --import ./scripts/verificar/registrar.mjs scripts/verificar/<arquivo>.ts   # em front-end-next/
```

Não se instala `tsx`, `esbuild`, `vitest` nem outra dependência, e o `tsconfig.json` não muda. Para o
Node conseguir carregar os módulos verificados, eles usam `import type` para tipos e não importam
React nem o ECharts em tempo de execução (importar só tipos de `echarts` é permitido, porque o
`transpileModule` apaga `import type`). Cada rotina:

1. Gera um conjunto fixo e representativo de entradas (inclui os casos de borda explícitos do
   Requisito: 0, 1, 12 e 13 blocos; `ano` em 1999, 2000, 2100, 2101; `mes` em `null`, 0, 1, 12, 13;
   `orgaos` vazio, com 1, com 20 e com 21 itens; strings de 0, 1, 120, 121, 200, 201, 2000 e 2001
   caracteres; presença e ausência de `CompressionStream`/`DecompressionStream` simuladas apagando a
   referência global dentro do próprio script de verificação).
2. Para cada entrada, chama a função pura em questão e compara o resultado com o valor esperado pela
   propriedade (não com um valor fixo "exemplo" — a própria fórmula da propriedade, ex.:
   `pct === percentual(parte, base)`).
3. Reporta no console o total de casos e qualquer falha, com a entrada que falhou — o mesmo papel que
   um "failing example" de uma biblioteca de PBT, só que gerado manualmente.

Essa rotina roda localmente antes do build (ou dentro do Teste_Manual) e **não é incluída como
dependência de CI nova**: são só scripts TypeScript dentro de `front-end-next/scripts/verificar/`,
que também passam pelo `tsc` e pelo `lint`. As verificações das Properties 5 (`p05-validacao.ts`) e 6
(`p06-ida-e-volta.ts`) e a infraestrutura `registrar.mjs` que as executa são **obrigatórias**; os
scripts das demais propriedades são opcionais. Se `registrar.mjs` não funcionar, a tarefa 2.3 não é
concluída: o Executor reporta o bloqueio (Requisito 15.15) em vez de trocar de ferramenta ou instalar
pacote.

### Unit/example checks (manuais ou por leitura de código, sem framework)

- Valores iniciais de cada tipo de Bloco (Requisito 3.12): conferidos lendo `blocoInicial` para os
  nove tipos.
- Isolamento de falhas (Requisito 7): no Teste_Manual, bloquear no DevTools do navegador a URL
  `/api/smdhc/v1/dashboard/fornecedores` (ou outra rota de um só tipo de bloco) e confirmar que só os
  cartões que dependem dela mostram `<ErroApi/>`. Não alterar código nem refazer o build para isso (a
  EC2 tem 912 MB de RAM).
- `nome`/`cnpj` do fornecedor nunca exibem CPF (Requisito 13.6): conferência visual do Bloco
  `ranking_fornecedores` com um fornecedor pessoa física no recorte.
- Tabela_Apoio (Requisitos 8.14 e 8.17): na Conferencia_Visual, conferir que cada gráfico mostra
  "Ver dados em tabela" com a tabela **fechada** ao abrir a página, que Enter/Espaço no `<summary>` a
  abre, e que a visualização de impressão a mantém fechada (Treemap de 59 PAs e Top 20 Fornecedores
  não alongam a página).
- Rótulos de eixo (Requisito 8.18): na Conferencia_Visual, em "Execução por Órgão" ou "Evolução
  Anual", conferir que um rótulo como "R$ 800.000.000,00" aparece inteiro, sem corte na borda. A
  Property 13 cobre `containLabel` nas opções; só o navegador confirma o efeito visual.
- Detecção de CPF (Requirement 16): `contemCpf("12345678901")` e `contemCpf("123.456.789-01")` são
  verdadeiros; `contemCpf("1234567890")` (10 dígitos) e `contemCpf("123.456.789")` são falsos. Na
  Conferencia_Visual, digitar cada forma em um Bloco de texto e conferir o aviso e o bloqueio.

### Teste manual ponta a ponta (Teste_Manual): Teste_HTTP e Conferencia_Visual

A leitura somente leitura (GET) da API real está autorizada. O Teste_Manual divide-se em duas etapas
(Requisitos 15.6–15.18):

**Teste_HTTP (automatizável, feito pelo Executor).** Depois do build, iniciar a API em `127.0.0.1:8000`
(`.venv/bin/smdhc-etl api servir`) e o Next com `npm run start -- -p 3000`, ambos em segundo plano.
Então: (1) `curl` em `/relatorios` e `/relatorios/ver` (sem `r`, com um `r` válido gerado por
`codificarRelatorio` via `registrar.mjs` e com um `r` inválido, por exemplo truncado), conferindo status
200 e ausência de "Application error" no corpo; (2) `curl` GET, pelo proxy `/api/smdhc/`, às quatro
rotas consumidas (`/v1/dashboard/filtros`, `/kpis`, `/dotacoes-arvore` e `/fornecedores`), conferindo
status 200 e JSON válido; (3) busca estática no módulo por `fetch(` fora de `lib/api.ts`, por
`dangerouslySetInnerHTML` e por `method:` diferente de GET; (4) encerrar os processos das portas 8000
e 3000 e conferir que ficaram livres. O HTML do `/relatorios/ver` vem do servidor só com o limite
`Suspense`, então o aviso "Link inválido" (decisão do cliente) não é visível ao `curl`; essa parte
fica na Conferencia_Visual.

**Conferencia_Visual (feita pelo usuário no navegador, antes do commit).** Com a API e o Next
iniciados pelo usuário: montar um relatório com ao menos um bloco de cada um dos nove tipos; gerar o
Link_Compartilhável; abrir em `/relatorios/ver` e comparar com `/` e `/fornecedores`; testar "Baixar
PNG", "Imprimir / Salvar PDF" e "Editar uma cópia"; conferir a Tabela_Apoio fechada por padrão e
acessível ao expandir; conferir os rótulos de eixo inteiros; forçar um bloco a falhar (bloqueando
`/api/smdhc/v1/dashboard/fornecedores` no DevTools); testar os casos de Link_Invalido (`r` ausente,
truncado, adulterado, campo desconhecido, `v` errado, 13+ blocos, URL > 4000 caracteres); testar o
Rascunho (restaurar sem `r`, preferir `r` válido, descartar rascunho inválido); testar a ida e volta
com e sem `CompressionStream` (apagando `window.CompressionStream` antes de gerar o link); testar o
bloqueio de CPF. **Nenhuma automação marca essa etapa como concluída** (Requisito 15.17): o
relatório final a registra como PENDENTE, e a tarefa 13.6 é opcional e só o usuário a marca.
