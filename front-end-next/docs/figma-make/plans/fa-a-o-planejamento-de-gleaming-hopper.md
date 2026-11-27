# Plano — Painel Execução Orçamentária (São Paulo)

## Contexto

O projeto é um scaffold vazio (React 19 + Vite + Tailwind v4). O `src/App.tsx` renderiza apenas um `div` vazio.
O usuário anexou 9 frames do Figma (fileKey `JvDMUz9uh0DWiMySJh5PLn`) que compõem um **painel de execução
orçamentária** da Prefeitura de São Paulo (SMDHC · FAASP · FUMCAD · FMID). O objetivo é implementar esses
designs como um app React navegável, fiel ao Figma, dentro do stack existente.

### Mapa dos frames

Todos compartilham o mesmo **header sticky** (logo brasão + título "Painel Execução Orçamentária", 3 dropdowns
de filtro Órgão/Exercício/Mês + botão "Filtrar") e o mesmo **footer** ("Última atualização…" + status "Operacional"
+ "Versão Executiva 2.4.0"). Navegação por 4 tabs.

| Tab | Frame(s) | Conteúdo |
|-----|----------|----------|
| **Visão Executiva** | `2:1153` (principal), `2:1977` (variante) | 8 KPI cards; gráficos (barras, Sankey de fluxo, treemap de empenhos); tabela "Dotações Orçamentárias" com linhas expansíveis, barra de % execução, badges temáticos e ícones de status. A variante `2:1977` troca os gráficos por um **construtor de filtros** (pílulas de órgãos, anos e temáticas com "agrupamento por 1 clique"). |
| **Processo SEI** | `2:2779` (vazio), `2:2584` (resultado) | Busca de processo SEI/contrato; card de detalhe do processo (dados + resumo financeiro) e tabela "Notas de Empenho Vinculadas" com badges de situação (Pago Total/Parcial, Liquidado, Apenas Empenhado). |
| **Fornecedores** | `2:2846` | Busca com autocomplete de credor; card de resumo (empenhado/liquidado/pago/contratos); **donut** de modalidade de licitação; **barras** de empenhos por órgão; alertas (restos a liquidar/pagar); tabela de contratos. |
| **Emendas** | `2:3112` (lista), `2:3327` (detalhe PA) | Consulta por código PA; consolidado (KPIs + barra de execução segmentada); listagem de emendas; detalhe com **linha do tempo** de execução + notas de empenho + card "Auditoria Compass". |
| **Emendas Recebidas** | `2:3577`, `2:3897` (variantes) | Sub-view verde: KPIs de recebimento, barra consolidada, detalhamento por parlamentar (tabelas por deputado) e **mosaico/treemap** de recebimentos por unidade orçamentária. |

## Decisões de implementação

- **Escopo**: construir um app navegável cobrindo os 4 tabs. Para tabs com variantes, usar a versão mais completa
  como estado principal e as demais como estados/sub-views: Visão Executiva → frame `2:1153`; Emendas Recebidas →
  `2:3577` (com detalhamento por parlamentar completo). O construtor de filtros de `2:1977` será um estado alternativo
  de filtro da Visão Executiva; `2:3897` é sub-caso de `2:3577`.
- **Gráficos**: adicionar `recharts` para donut (Pie), barras horizontais e treemap (mosaico). O **Sankey** de fluxo
  orçamentário e as barras da Visão Executiva aparecem como PNGs miniatura no design — reproduzir com recharts
  (`Sankey`, `BarChart`) usando dados mock; se a fidelidade do Sankey ficar aquém, usar o PNG do arquivo como fallback.
- **Interatividade**: tabs, dropdowns de filtro, linhas expansíveis da tabela de Dotações, busca (SEI/Fornecedor/PA)
  e troca de estados vazio↔resultado implementados com estado React local + dados mock (o design mostra dados fixos).
- **Fonts**: o manifesto exige **Archivo** (Bold/Medium/SemiBold), **IBM Plex Sans** (Regular/Medium/SemiBold/Bold)
  e **Inter** (Regular/Medium/SemiBold). São Google Fonts — wirar via `@import` do Google Fonts CSS2 no topo de
  `src/index.css` (antes de `@import 'tailwindcss';` não é permitido — o `@import` do Google deve vir **primeiro**,
  então a ordem será: Google `@import` → `@import 'tailwindcss'`). Preservar `fontVariationSettings: '"wdth" 100'` e
  os tamanhos/pesos exatos por nó. (Se o wiring via `@font-face`/`figma fonts resolve` for preferido na execução,
  seguir o procedimento do bloco `<figma_imported_fonts>`.)

## Estrutura de arquivos

```
src/
  App.tsx                      # shell: header + tabs + footer + roteamento de tab por estado
  index.css                    # @import Google Fonts, tokens de cor via @theme (Tailwind v4)
  components/
    layout/Header.tsx          # brasão, título, dropdowns de filtro, botão Filtrar
    layout/Tabs.tsx            # navegação entre os 4 tabs
    layout/Footer.tsx
    ui/                        # primitivos reutilizados: Card, KpiCard, Badge, ProgressBar,
                               #   Dropdown, SearchInput, Table, StatusDot, Pill
    charts/                    # BarChart, DonutChart, TreemapChart, SankeyChart (recharts)
  pages/
    VisaoExecutiva.tsx         # KPIs + charts + tabela Dotações expansível (+ estado filtro-builder)
    ProcessoSei.tsx            # busca + detalhe + notas de empenho (estados vazio/resultado)
    Fornecedores.tsx           # busca + resumo + donut + barras + alertas + contratos
    Emendas.tsx                # lista consolidada + detalhe PA (timeline) + Emendas Recebidas
  data/mock.ts                 # dados fixos extraídos do design (KPIs, tabelas, séries de gráfico)
public/assets/                 # brasão/logo (08c4d.png) e ícones SVG do design_context
public/fonts/                  # (apenas se optar por @font-face self-hosted)
```

## Passos

1. **Setup**: `npm i recharts`. Copiar assets estáticos do design (brasão `08c4d.png`, ícones SVG usados) para
   `public/assets/`. Wirar fonts em `src/index.css` e definir tokens de cor no bloco `@theme` (azul institucional
   `#1e3a8a`, `#0042ff`/50%, verde de emendas, cinzas `#f8fafc`/`#e2e8f0`/`#475569`/`#0f172a`, laranja/vermelho de status).
2. **Shell** (`App.tsx` + `layout/`): Header sticky, Tabs controladas por estado, Footer. Header e Footer idênticos
   em todos os tabs.
3. **Primitivos `ui/`**: Card (sombra em camadas em vez de borda quando for elevação), KpiCard, Badge/Pill temáticos,
   ProgressBar de % execução (verde/laranja/vermelho por faixa), Dropdown acessível, SearchInput, Table genérica,
   StatusDot. Números que mudam usam `tabular-nums`.
4. **Visão Executiva**: 8 KPI cards; charts (barras + Sankey + treemap); tabela Dotações com linhas-mãe expansíveis
   revelando sub-dotações; badges temáticos (SAÚDE, TECNOLOGIA, EDUCAÇÃO…). Estado alternativo: construtor de filtros
   com pílulas (`2:1977`).
5. **Processo SEI**: input de busca; alternar entre estado vazio (`2:2779`) e resultado (`2:2584`) ao pesquisar;
   card de detalhe + resumo financeiro + tabela de notas de empenho com badges de situação.
6. **Fornecedores**: busca com dropdown de resultados; card de resumo; DonutChart (modalidade) + BarChart (por órgão);
   dois cards de alerta (restos a liquidar/pagar); tabela de contratos com status.
7. **Emendas**: consulta por PA; consolidado com barra segmentada (Pago/Empenhado/Saldo); listagem; detalhe com
   timeline vertical de execução + card "Auditoria Compass"; sub-view "Emendas Recebidas" (tema verde) com
   detalhamento por parlamentar e mosaico/treemap.
8. **Acessibilidade & polish** (aplicar em todos os tabs): elementos interativos como `<button>`/`<a>`, `:focus-visible`
   visível, `aria-label` em botões só-ícone, labels em inputs, hit-area ≥ 24px, cor nunca sozinha (badges têm texto),
   raios concêntricos em cards aninhados, `scale-[0.96]` no press, respeitar `prefers-reduced-motion`.

## Arquivos críticos

- `src/App.tsx` — shell/roteamento (reescrita do scaffold vazio, autorizada por ser placeholder).
- `src/index.css` — fonts + tokens `@theme`.
- `src/data/mock.ts` — fonte única dos dados do design.
- Fonte primária de fidelidade: `design_context.tsx` de cada frame (baixar via `get_design_context` na execução;
  o do frame principal já está em `/tmp/figma-design-context/main/`). Reusar cores/tamanhos/fontVariationSettings verbatim.

## Verificação

- `npm run build` deve passar sem erros de tipo.
- Rodar o dev server (já ativo na porta `$PORT`) e comparar cada tab com os screenshots dos frames correspondentes.
- Percorrer os 4 tabs; testar: expandir linha de Dotações, buscar no SEI (vazio→resultado), autocomplete de fornecedor,
  detalhe de emenda por PA, e sub-view Emendas Recebidas.
- Navegação só-teclado completa (Tab/Enter/Escape); focus ring visível; nenhum `<div onClick>`.
- Confirmar que nenhum asset referencia URL temporária do Figma e que as fonts carregam (Archivo/IBM Plex Sans/Inter).
```
