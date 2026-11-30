# Implementation Plan: Relatórios Customizáveis

## Overview

O módulo é implementado só em `/home/ubuntu/painel_orcamentario/front-end-next/`, em TypeScript (Next 16.4.0, React 19.3.0, Tailwind 4). A ordem é: dependência `echarts`, modelo e validação (`lib/relatorios.ts`), codec da URL, rascunho, mapeamento de recorte para filtros e hook de dados, wrapper `EChart`, builders de opções, componentes de bloco, Construtor, Visualizador, rotas e menu. A verificação final roda `tsc`, `lint` e `build`, um de cada vez, e termina com o teste manual.

Restrições operacionais que valem para todas as tarefas:

- Instalar somente `echarts`. Não instalar `vitest`, `fast-check`, `tsx`, `echarts-for-react` nem qualquer outro pacote.
- Não alterar `src/`, `tests/`, `front-end-next/schema.openapi.json` nem `front-end-next/lib/api-types.ts`.
- Não criar branch, commit nem push. O trabalho fica na branch `dev`.
- Nunca executar `npm run dev`.
- Executar `npx tsc --noEmit`, `npm run lint` e `npm run build` um de cada vez, cada um com `NODE_OPTIONS=--max-old-space-size=700` (EC2 com 912 MB de RAM). Não rodar nenhum deles enquanto a API ou o Next estiverem de pé.
- Reutilizar `ErroApi`, `useApi`, `pautaDe`, `percentual`, `formatBRL`, `formatPercent` e `paraNumero`. Somente requisições GET a `/api/smdhc/*`, via `lib/api.ts`.
- Como não há framework de teste, as propriedades do design são verificadas por scripts TypeScript comuns em `front-end-next/scripts/verificar/`. O `node` instalado (v22.22.1) **não executa `.ts`**: sem flag dá `SyntaxError`, e com `--experimental-strip-types` dá `ERR_NO_TYPESCRIPT` (Node compilado sem suporte a TypeScript; testado em `/tmp`). Os scripts rodam com `node --import ./scripts/verificar/registrar.mjs <script>.ts`, sem flag experimental, por um hook `module.registerHooks` que usa o `typescript` já instalado (`ts.transpileModule`). Esses scripts não adicionam dependência.
- A leitura somente leitura (GET) da API real está autorizada para o Teste_HTTP da tarefa 13. A conferência visual no navegador (13.6) fica PENDENTE do usuário e nenhuma automação a marca como concluída.

## Tasks

- [x] 1. Preparar a dependência e ler as convenções do Next
  - Ler `front-end-next/AGENTS.md` e os guias de `front-end-next/node_modules/next/dist/docs/` sobre `useSearchParams` com `Suspense` e `cacheComponents` antes de escrever código.
  - Conferir com `git status` que a branch é `dev` e que só existem alterações esperadas.
  - Em `front-end-next/`, executar `NODE_OPTIONS=--max-old-space-size=700 npm install echarts` e conferir em `package.json` que `echarts` é a única dependência nova e que `recharts` continua declarado.
  - Conferir que `node_modules/echarts/features.d.ts` exporta `LegacyGridContainLabel` (ECharts 6.x; sem ele, `grid.containLabel` só gera aviso em desenvolvimento e cai em outro cálculo).
  - Não instalar nenhum outro pacote.
  - _Requirements: 8.1, 8.2, 8.18, 14.2, 14.4, 14.5, 14.6, 14.7_

- [x] 2. Implementar o modelo e a validação do Relatorio_Spec
  - [x] 2.1 Criar `lib/relatorios.ts` com tipos, constantes e operações puras
    - Declarar `CATALOGO_BLOCOS`, `TipoBloco`, `Metrica`, `Bloco` (união discriminada por `tipo`), `RecorteGlobal`, `RelatorioSpec` e `LIMITES`, conforme o design.
    - Implementar `relatorioInicial(ano)` (título "Novo relatório", subtítulo vazio, `blocos` e `orgaos` vazios, `mes` `null`).
    - Implementar `blocoInicial(tipo)` com os valores iniciais do Requirement 3.12.
    - Implementar as operações de lista `adicionarBloco`, `duplicarBloco`, `removerBloco` e `moverBloco`, que respeitam o máximo de 12 blocos e devolvem uma nova lista.
    - Implementar `validarLimites(spec, urlCompleta?)` com os limites de blocos, URL, título, subtítulo, texto de bloco e órgãos.
    - O arquivo não importa React, `localStorage` nem o codec.
    - _Requirements: 2.1, 2.2, 2.4, 2.5, 3.1, 3.3, 3.4, 3.5, 3.6, 3.7, 3.8, 3.9, 3.10, 3.11, 3.12, 4.1, 4.3, 4.4, 4.5, 9.9, 9.10, 9.11_

  - [x] 2.2 Implementar `validarRelatorioSpec` em `lib/relatorios.ts`
    - Escrever a Validacao_Estrita à mão (sem biblioteca): rejeitar chave desconhecida em qualquer nível, `v` diferente de 1, `tipo` fora do catálogo, `visual`, `metrica` ou `limite` fora dos valores do tipo, `ano` fora de 2000–2100, `mes` fora de `null` ou 1–12, `orgaos` que não seja lista de textos de 1 a 20 caracteres ou que repita código.
    - Aplicar os limites de tamanho de texto e de quantidade de blocos e de órgãos.
    - Devolver `RelatorioSpec | null`, e permitir que o chamador distinga `v` diferente de 1 para a mensagem "Versão do link não suportada" (por exemplo, com uma função auxiliar `versaoDoSpec`).
    - _Requirements: 3.1, 10.1, 10.5, 10.6, 10.8, 10.10, 10.11, 10.12_

  - [x] 2.3 Criar a infraestrutura dos scripts de verificação (obrigatória)
    - **Resultado do teste do Node (feito antes de escrever o código, em `/tmp`, sem tocar no repositório):** `node --version` é v22.22.1 (`/usr/bin/node`), compilado sem TypeScript (`process.config.variables.node_use_amaro` é `false`). Um `.ts` trivial (`const x: number = 1`) falha com `SyntaxError: Missing initializer in const declaration` sem flag, e falha com `ERR_NO_TYPESCRIPT: Node.js is not compiled with TypeScript support` com `--experimental-strip-types`. **Conclusão: a flag não resolve e não deve ser usada; é preciso transpilar.**
    - Criar `scripts/verificar/registrar.mjs`: um hook de módulos que usa `registerHooks` de `node:module` (síncrono, existe no v22.22.1) e o `typescript` já instalado (`createRequire(import.meta.url)('typescript')`, v5.9.3, devDependency existente). O hook `resolve` mapeia `@/...` para a raiz de `front-end-next/` e completa `.ts`, `.tsx` e `/index.ts` em imports relativos sem extensão, devolvendo `format: 'module'`. O hook `load` transpila com `ts.transpileModule` (`module: ESNext`, `target: ES2022`) cada `.ts` ou `.tsx` fora de `node_modules`. Um protótipo equivalente já foi executado em `/tmp` e funcionou (alias `@/`, import relativo sem extensão, `import type`).
    - Comando de cada script, executado em `front-end-next/` e **sem** `--experimental-strip-types`: `node --import ./scripts/verificar/registrar.mjs scripts/verificar/<arquivo>.ts`. Sem dependência nova (nada de `tsx`, `esbuild` nem `vitest`) e sem alterar `tsconfig.json`.
    - Criar `scripts/verificar/_comum.ts` com helpers pequenos (`registrarCaso`, `falhar`, `finalizar`): contam os casos, imprimem o total e cada entrada que falhou, e `finalizar()` termina o processo com código diferente de zero se houve falha. Os scripts usam `async function main()`.
    - Criar `scripts/verificar/00-fumaca.ts`, que importa `@/lib/relatorios` (alias e extensão implícita) e `./_comum`, confere que `CATALOGO_BLOCOS` tem 9 itens e que `CompressionStream` existe em `globalThis`, e imprime o total de casos. Executá-lo com o comando acima e confirmar código de saída 0.
    - Os módulos verificados pelos scripts (`lib/relatorios.ts`, `lib/relatoriosCodec.ts`, `filtrosDoRecorte.ts`, `cachePromessas.ts` e os builders de `opcoes/`) usam `import type` para tipos e não importam React nem o ECharts em tempo de execução, para o Node conseguir carregá-los.
    - Se `registerHooks` não existir ou o hook não carregar um `.ts`, não instalar `tsx`, não alterar `tsconfig.json` e não concluir a tarefa: reportar o bloqueio ao usuário com a mensagem de erro.
    - _Requirements: 8.1, 14.2, 15.15_

  - [ ]* 2.4 Escrever a verificação da Property 3 em `scripts/verificar/p03-lista-blocos.ts`
    - **Property 3: Operações sobre a lista de blocos preservam o restante da lista**
    - Casos de borda: 0, 1, 11, 12 e 13 blocos; primeiro, último e índices adjacentes.
    - **Validates: Requirements 4.1, 4.3, 4.4, 4.5**

  - [ ]* 2.5 Escrever a verificação da Property 4 em `scripts/verificar/p04-catalogo.ts`
    - **Property 4: O catálogo de blocos tem exatamente nove tipos com os campos do seu tipo**
    - Para cada tipo, `blocoInicial` tem as chaves exatas e é aceito. Mutações (chave a mais, chave a menos, valor fora do conjunto) são rejeitadas.
    - **Validates: Requirements 3.1, 3.3, 3.4, 3.5, 3.6, 3.7, 3.8, 3.9, 3.10, 3.11, 10.5, 10.10**

  - [x] 2.6 Escrever a verificação da Property 5 em `scripts/verificar/p05-validacao.ts` (obrigatória; depende de 2.2 e 2.3)
    - **Property 5: Validação estrita aceita todo spec bem formado e rejeita toda violação isolada de regra**
    - Casos de borda: `ano` 1999, 2000, 2100, 2101; `mes` `null`, 0, 1, 12, 13; `orgaos` com 0, 1, 20 e 21 itens, item de 0, 1, 20 e 21 caracteres, código repetido; `v` 0, 1, 2; campo desconhecido em cada nível.
    - Executar com `node --import ./scripts/verificar/registrar.mjs scripts/verificar/p05-validacao.ts` e confirmar código de saída 0.
    - **Validates: Requirements 10.1, 10.5, 10.6, 10.10, 10.11, 10.12**

  - [ ]* 2.7 Escrever a verificação da Property 8 em `scripts/verificar/p08-limites.ts`
    - **Property 8: Bloqueio de limites é consistente com as contagens e tamanhos reais**
    - Casos de borda: 12 e 13 blocos; título do relatório e de bloco de 120 e 121, subtítulo de 200 e 201, texto de 2.000 e 2.001 caracteres; URL de 4.000 e 4.001 caracteres.
    - **Validates: Requirements 9.9, 9.10, 9.11**

- [x] 3. Implementar o Codec_Url
  - [x] 3.1 Criar `lib/relatoriosCodec.ts`
    - Implementar `codificarRelatorio(spec)`: serialização com ordem fixa de chaves, compressão com `CompressionStream('deflate-raw')` quando existir, base64url sem padding, e primeiro caractere de `r` indicando o modo (`z` comprimido, `r` puro).
    - Implementar `decodificarRelatorio(r)`: lê o modo, decodifica, descomprime com `DecompressionStream('deflate-raw')` interrompendo ao passar de 32.768 bytes, aplica o mesmo limite ao modo puro e faz `JSON.parse`. Qualquer falha lança erro para o chamador tratar como Link_Invalido. Não chama `validarRelatorioSpec`.
    - Sem biblioteca externa de compressão.
    - _Requirements: 9.1, 9.2, 9.3, 9.4, 9.13, 9.14, 10.3, 10.9, 10.15_

  - [x] 3.2 Escrever a verificação da Property 6 em `scripts/verificar/p06-ida-e-volta.ts` (obrigatória; depende de 2.2, 2.3 e 3.1)
    - **Property 6: Ida e volta do Relatorio_Spec pela URL, com e sem compressão**
    - Rodar cada spec com `CompressionStream` disponível e depois com `CompressionStream` e `DecompressionStream` removidos de `globalThis` (restaurá-los ao final de cada caso). `CompressionStream` é global no Node 22, então os dois caminhos são exercitados.
    - Executar com `node --import ./scripts/verificar/registrar.mjs scripts/verificar/p06-ida-e-volta.ts` e confirmar código de saída 0.
    - **Validates: Requirements 9.2, 9.3, 9.4, 10.15**

  - [ ]* 3.3 Escrever a verificação da Property 7 em `scripts/verificar/p07-determinismo.ts`
    - **Property 7: A codificação é determinística**
    - Codificar o mesmo spec duas vezes, incluindo specs com chaves construídas em ordem diferente, e comparar as strings.
    - **Validates: Requirements 9.13**

- [x] 4. Implementar o mapeamento de recorte e o hook de dados
  - [x] 4.1 Criar `features/relatorios/dados/filtrosDoRecorte.ts`
    - Implementar `filtrosDoRecorte(recorte, anos)`: devolve `FiltrosDashboard` com `cod_orgao` igual a `orgaos` e `mes_referencia` somente quando a fonte do ano é `despesa_sof`. Devolve `{ indisponivel: 'ano' }` ou `{ indisponivel: 'mes' }` nos casos dos Requirements 2.15 e 2.16.
    - Implementar `filtrosDaEvolucaoAnual(anos, orgaos)`: um filtro por ano, com o último mês de `meses_disponiveis` para `despesa_sof` e sem mês para `dotacao`, ignorando `ano` e `mes` do recorte.
    - Funções puras, sem React nem `fetch`, usando `FiltrosDashboard` e `AnoDashboard` de `lib/api.ts`.
    - _Requirements: 2.13, 2.14, 2.15, 2.16, 2.17, 5.3, 5.4, 5.8, 5.10, 5.11, 5.12, 5.13_

  - [ ]* 4.2 Escrever a verificação da Property 1 em `scripts/verificar/p01-recorte-filtros.ts`
    - **Property 1: Recorte → filtros preserva órgãos e respeita a fonte de dados**
    - Casos de borda: fonte `dotacao` com `mes` não nulo, `despesa_sof` com `mes` `null` ou fora de `meses_disponiveis`, ano ausente, `orgaos` vazio, com 1 e com 20 itens.
    - **Validates: Requirements 2.13, 2.14, 2.17, 5.8**

  - [ ]* 4.3 Escrever a verificação da Property 2 em `scripts/verificar/p02-evolucao-filtros.ts`
    - **Property 2: Evolução anual ignora o recorte de ano/mes e segue a regra de mês por fonte**
    - Casos de borda: lista de anos vazia, um ano, anos mistos `despesa_sof` e `dotacao`, `meses_disponiveis` desordenado.
    - **Validates: Requirements 5.10, 5.11, 5.12, 5.13**

  - [x] 4.4 Criar `features/relatorios/dados/cachePromessas.ts` e `features/relatorios/dados/useDadosRelatorio.ts`
    - Definir `ChamadaDados`, `chaveDaChamada` (chave estável, com chaves e listas ordenadas) e o hook que serve as chamadas a `getFiltrosDashboard`, `getKpisDashboard`, `getArvoreDotacoes` e `getFornecedores`.
    - Em `cachePromessas.ts` (sem importar React, `hooks/useApi` nem `lib/api`), exportar `TTL_CACHE_MS = 5 * 60 * 1000` e `criarCachePromessas(agora = Date.now, ttlMs = TTL_CACHE_MS)`, que devolve `{ obter(chave, buscar) }` sobre um `Map<string, { promessa, resolvidaEm: number | null }>`, conforme o design.
    - Regras do TTL: entrada **pendente** nunca expira (`resolvidaEm` é `null`); ao resolver, gravar `resolvidaEm = agora()`; entrada **resolvida** com idade menor que `ttlMs` é reaproveitada, e com idade de `ttlMs` ou mais é apagada e refeita no `obter` seguinte (expiração preguiçosa, sem `setTimeout` nem `setInterval`); promessa **rejeitada** sai do `Map` imediatamente, sem esperar o TTL. Antes de gravar `resolvidaEm` ou apagar, conferir que `mapa.get(chave)` ainda é a mesma entrada.
    - Em `useDadosRelatorio.ts`, instanciar um único `criarCachePromessas()` em escopo de módulo e usá-lo para deduplicar por `chaveDaChamada`: dois blocos com a mesma chave, dentro da validade da entrada, emitem uma única requisição e recebem o mesmo resultado ou o mesmo erro. Cada bloco consome o cache por meio de `useApi`, sem chamar hooks em laço.
    - Para `evolucao_anual`, expor uma chamada composta que resolve todos os anos com `Promise.all` e falha inteira se um ano falhar, sem pontos parciais.
    - Não consultar `vw_empenho_mensal` nem `vw_despesa_credor`. Somente GET por meio de `lib/api.ts`.
    - _Requirements: 5.1, 5.2, 5.3, 5.4, 5.5, 5.6, 5.7, 5.9, 5.10, 5.14, 5.19, 5.20, 5.21, 7.1, 7.2, 7.3, 13.1, 13.2, 13.4, 13.5, 13.8, 13.9_

  - [ ]* 4.5 Escrever a verificação da Property 14 em `scripts/verificar/p14-cache-ttl.ts`
    - **Property 14: O cache de promessas expira só entradas resolvidas e descarta as rejeitadas**
    - Usar `criarCachePromessas` com relógio falso e `buscar` que conta chamadas. Casos de borda: idade de 299.999, 300.000 e 300.001 ms; entrada pendente com 10 minutos de relógio; rejeição seguida de nova chamada; duas chaves independentes; rejeição de uma promessa antiga depois de a mesma chave ter sido refeita.
    - **Validates: Requirements 5.9, 5.19, 5.20, 5.21**

- [x] 5. Implementar o Rascunho e o wrapper do ECharts
  - [x] 5.1 Criar `lib/relatoriosRascunho.ts`
    - Implementar `lerRascunho`, `salvarRascunho` e `limparRascunho` sobre a chave `relatorios:rascunho`.
    - `lerRascunho` aplica `validarRelatorioSpec` e `validarLimites`. Se falhar, remove o valor de `localStorage` e devolve `null`.
    - `salvarRascunho` devolve `false` quando `localStorage` está indisponível ou a gravação falha. Nenhuma chamada a `localStorage` ocorre fora de funções executadas no navegador.
    - O Rascunho guarda só o `RelatorioSpec`.
    - _Requirements: 12.1, 12.2, 12.3, 12.6, 12.8, 12.9_

  - [x] 5.2 Criar `components/EChart.tsx`
    - Componente `'use client'` que carrega `echarts/core` com `import()` dentro de um `useEffect`, registra uma única vez `BarChart`, `PieChart`, `LineChart`, `TreemapChart`, `TooltipComponent`, `LegendComponent`, `GridComponent`, `TitleComponent` e `CanvasRenderer` (de `echarts/core`, `echarts/charts`, `echarts/components` e `echarts/renderers`), mais `LegacyGridContainLabel` de `echarts/features` (necessário ao `grid.containLabel` dos gráficos cartesianos na versão 6), e nunca importa o pacote `echarts` completo.
    - Criar a instância só depois da montagem. Redimensionar com `ResizeObserver`. Aplicar mudanças com `setOption(option, { notMerge: true })` na instância existente. No cleanup, chamar `dispose()` e `disconnect()`.
    - Expor `onReady({ baixarPng })`, que usa `getDataURL({ type: 'png', pixelRatio: 2, backgroundColor: '#fff' })` e dispara o download.
    - Desabilitar a animação quando `prefers-reduced-motion: reduce` está ativo. O contêiner recebe `role="img"` e `aria-label`.
    - Exportar o tipo de opção usado pelos builders.
    - _Requirements: 8.2, 8.3, 8.4, 8.5, 8.6, 8.7, 8.8, 8.13, 8.15, 11.7_

- [x] 6. Implementar os builders de opções dos gráficos
  - [x] 6.1 Criar `features/relatorios/opcoes/execucaoOrcamentaria.ts`
    - Exportar `etapasVisiveis(cartoes, fonte)`, que devolve as etapas na ordem fixa Orçado Inicial, Atualizado, Congelado, Disponível, Empenhado, Liquidado, Pago, Saldo, omitindo as de `total` `null` e devolvendo as notas com `motivo_indisponivel`.
    - Criar `features/relatorios/opcoes/grade.ts` com `export const GRADE_CARTESIANA = { containLabel: true, left: 8, right: 16, top: 24, bottom: 8 } as const`, reutilizada por todos os builders cartesianos.
    - Exportar o builder da opção para `visual` `barras` e `funil` (barras horizontais de cima para baixo, usando só `BarChart`), com `grid: GRADE_CARTESIANA` nos dois visuais, tooltip e eixos formatados por `formatBRL`, e os dados da Tabela_Apoio.
    - _Requirements: 6.4, 6.5, 6.6, 6.7, 6.8, 8.9, 8.10, 8.14, 8.16, 8.18_

  - [ ]* 6.2 Escrever a verificação da Property 9 em `scripts/verificar/p09-etapas.ts`
    - **Property 9: Etapas da Execução Orçamentária seguem a ordem fixa e omitem totais ausentes**
    - Casos de borda: nenhum cartão, todos os cartões, cartões repetidos ou fora de ordem, totais `null`.
    - **Validates: Requirements 6.4, 6.5, 6.6**

  - [x] 6.3 Criar `features/relatorios/opcoes/composicaoGrupo.ts`
    - Montar a rosca com `atividades`, `folha` e `emendas` da `quebra` do cartão da `metrica`. O percentual de cada fatia usa `percentual(fatia, total)` de `lib/mappers.ts`, com o comentário "cálculo de exibição, não soma dinheiro".
    - Devolver também o texto de `motivo_sem_quebra` para fonte `despesa_sof`, e a tabela equivalente.
    - _Requirements: 6.9, 6.10, 8.9, 8.10, 8.11, 8.12, 8.14, 8.16_

  - [x] 6.4 Criar `features/relatorios/opcoes/execucaoOrgao.ts`
    - Barras agrupadas de `atualizado`, `empenhado` e `pago` por item de `por_orgao`, com rótulo `desc_orgao` ou `cod_orgao` na ausência, tooltip por `formatBRL`, `grid: GRADE_CARTESIANA` (de `./grade`) e os dados da Tabela_Apoio.
    - _Requirements: 6.11, 8.9, 8.10, 8.14, 8.16, 8.18_

  - [x] 6.5 Criar `features/relatorios/opcoes/mapaPas.ts`
    - Treemap de `projetos_atividades` com área proporcional a `orcado_atualizado` (via `paraNumero`) e cor pela temática de `pautaDe(pa, orgaos.length === 1 ? orgaos[0] : null)`.
    - Tooltip com `desc_projeto_atividade`, `orcado_atualizado`, `empenhado`, `liquidado`, `pago` por `formatBRL` e `percentual_execucao` por `formatPercent`. Legenda de temáticas com o rótulo "classificação provisória". Tabela equivalente.
    - _Requirements: 6.12, 6.13, 6.14, 6.15, 8.9, 8.10, 8.11, 8.14, 8.16_

  - [x] 6.6 Criar `features/relatorios/opcoes/rankingFornecedores.ts`
    - Exportar `ordenarRanking(itens, metrica, limite)`: para `liquidado` e `pago`, ordena de forma decrescente por `paraNumero` (não numéricos ao fim) e corta no `limite`. Para `empenhado`, preserva a ordem da API.
    - Exportar o builder de barras horizontais com `nome` e valor da métrica, e a tabela com o selo "Folha de pagamento" quando `folha_pagamento` for verdadeiro. Para `pessoa_fisica`, usar só o `nome` da API e omitir o CNPJ. Nunca montar CPF.
    - O builder define `grid: GRADE_CARTESIANA` (de `./grade`), para o rótulo do eixo de valor não ser cortado.
    - _Requirements: 5.5, 5.6, 6.17, 6.18, 6.19, 8.9, 8.10, 8.14, 8.16, 8.18, 13.6_

  - [ ]* 6.7 Escrever a verificação da Property 11 em `scripts/verificar/p11-ranking.ts`
    - **Property 11: Ranking de fornecedores por liquidado/pago ordena de forma decrescente e corta no limite**
    - Casos de borda: lista vazia, menos itens que o limite, valores `null` ou não numéricos, empates, `limite` 10 e 20.
    - **Validates: Requirements 5.6**

  - [x] 6.8 Criar `features/relatorios/opcoes/elementosDespesa.ts`
    - Exportar `todosSemElemento(tags)` (verdadeiro quando todo item tem `cod_elemento` igual a "-1" e a lista não é vazia).
    - Exportar o builder de barras horizontais com `desc_elemento` e `quantidade_empenhos` dos 20 primeiros itens na ordem da API, com `grid: GRADE_CARTESIANA` (de `./grade`), e os dados da Tabela_Apoio.
    - _Requirements: 5.7, 6.20, 6.21, 8.14, 8.16, 8.18_

  - [ ]* 6.9 Escrever a verificação da Property 12 em `scripts/verificar/p12-elemento-nao-informado.ts`
    - **Property 12: Aviso de elemento de despesa não informado**
    - Casos de borda: um item "-1", todos "-1", mistura de "-1" e outros, mais de 20 itens.
    - **Validates: Requirements 6.21**

  - [x] 6.10 Criar `features/relatorios/opcoes/evolucaoAnual.ts`
    - Barras de `atualizado` e `empenhado` por ano em ordem crescente e linha de percentual de execução em eixo secundário, calculada por `percentual(empenhado, atualizado)` e exibida com `formatPercent`.
    - Ponto de ano com total `null` fica sem barra e sem linha, com "—" na tabela.
    - Tooltip com Fonte_Dados e competência (mês e ano) do ano. Exportar o aviso da mudança de fonte `despesa_sof` para `dotacao`.
    - O builder define `grid: GRADE_CARTESIANA` (de `./grade`) e dá ao eixo de valor primário o formato de `formatBRL` e ao secundário o de `formatPercent`.
    - _Requirements: 6.22, 6.23, 6.24, 6.25, 6.26, 8.9, 8.10, 8.11, 8.14, 8.16, 8.18_

  - [ ]* 6.11 Escrever a verificação da Property 10 em `scripts/verificar/p10-razoes.ts`
    - **Property 10: Razões de exibição (rosca e evolução anual) seguem a mesma fórmula pura**
    - Casos de borda: base zero, base `null`, valores não numéricos, valores decimais grandes. Compara o percentual de `composicaoGrupo.ts` e de `evolucaoAnual.ts` com `percentual(parte, base)`.
    - **Validates: Requirements 6.23, 8.12**

  - [ ]* 6.12 Escrever a verificação da Property 13 em `scripts/verificar/p13-grade-cartesiana.ts`
    - **Property 13: Todo gráfico cartesiano contém os rótulos do eixo**
    - Para `execucaoOrcamentaria` (`barras` e `funil`), `execucaoOrgao`, `rankingFornecedores`, `elementosDespesa` e `evolucaoAnual`, gerar entradas (inclusive totais de 12 dígitos inteiros, valores `null` e listas vazias) e conferir `grid.containLabel === true` na opção devolvida (em todos os elementos, se `grid` for lista). Conferir também que `composicaoGrupo` e `mapaPas` não definem `grid`.
    - **Validates: Requirements 8.10, 8.18**

- [x] 7. Checkpoint - Ensure all tests pass
  - Em `front-end-next/`, executar `NODE_OPTIONS=--max-old-space-size=700 npx tsc --noEmit`, depois `node --import ./scripts/verificar/registrar.mjs scripts/verificar/00-fumaca.ts`, `.../p05-validacao.ts` e `.../p06-ida-e-volta.ts` (obrigatórios) e, em seguida, cada script opcional de `scripts/verificar/` que existir. Corrigir qualquer falha.
  - Ensure all tests pass, ask the user if questions arise.

- [x] 8. Implementar os componentes de bloco
  - [x] 8.1 Criar `features/relatorios/blocos/BlocoBoundary.tsx` e o cartão comum do bloco
    - `BlocoBoundary`: Error Boundary de classe por bloco, que mostra uma mensagem de falha só no cartão do bloco quando a renderização lança exceção.
    - Cartão comum (`CartaoBloco`): título, indicador de carregamento, `ErroApi` no lugar do conteúdo em erro, botão "Baixar PNG" apenas no modo de leitura e somente quando há gráfico com dados (omitido em erro), e classe `break-inside-avoid` para impressão.
    - Tabela_Apoio dentro do `CartaoBloco`: receber `tabela` (`colunas` e `linhas` já formatadas por `formatBRL`, `formatPercent` ou "—") e renderizá-la dentro de um `<details>` nativo **sem o atributo `open`** (fechado por padrão), com `<summary>Ver dados em tabela</summary>` e a `<table>` abaixo. Não forçar a abertura na impressão (sem `beforeprint` nem CSS que expanda). Omitir a Tabela_Apoio em erro e em "Sem dados para exibir".
    - _Requirements: 5.14, 7.1, 7.3, 7.4, 7.5, 8.14, 8.16, 8.17, 11.6, 11.11_

  - [x] 8.2 Criar `ResumoExecutivoBloco.tsx` e `TextoAnaliseBloco.tsx`
    - `ResumoExecutivoBloco`: todos os `cartoes` na ordem da API, `titulo` e `total` por `formatBRL`, e "—" com `motivo_indisponivel` quando `total` é `null`.
    - `TextoAnaliseBloco`: `titulo` e `texto` como texto React, sem consulta à API e sem `dangerouslySetInnerHTML`.
    - _Requirements: 6.1, 6.2, 6.3, 10.13, 13.3, 13.7_

  - [x] 8.3 Criar `ExecucaoOrcamentariaBloco.tsx` e `ComposicaoGrupoBloco.tsx`
    - Consomem `getKpisDashboard` por `useDadosRelatorio` e usam os builders 6.1 e 6.3, com `Componente_EChart`, `aria-label` descritivo, Tabela_Apoio (via `CartaoBloco`), notas de etapas indisponíveis e `motivo_sem_quebra`.
    - _Requirements: 5.3, 6.4, 6.5, 6.6, 6.7, 6.8, 6.9, 6.10, 8.13, 8.14, 8.16_

  - [x] 8.4 Criar `ExecucaoOrgaoBloco.tsx` e `MapaPasBloco.tsx`
    - `ExecucaoOrgaoBloco` usa `getKpisDashboard` e o builder 6.4.
    - `MapaPasBloco` usa `getArvoreDotacoes`, o builder 6.5, o rótulo "classificação provisória" e, com `disponivel` igual a `false`, o aviso "O ano selecionado não tem dotação detalhada" com o `motivo` da API no lugar do treemap.
    - _Requirements: 5.3, 5.4, 6.11, 6.12, 6.13, 6.14, 6.15, 6.16, 8.13, 8.14, 8.16_

  - [x] 8.5 Criar `RankingFornecedoresBloco.tsx` e `ElementosDespesaBloco.tsx`
    - Ambos usam `getFornecedores` só com `ano_empenho` e `limite` (100 para `liquidado` e `pago`, o `limite` do bloco para `empenhado`; `elementos_despesa` usa `tags`).
    - Avisos: "Sem fornecedores no recorte", "O filtro de órgão não se aplica a este bloco" (com órgãos selecionados), "O mês não se aplica a este bloco" (mês não `null` e fonte `despesa_sof`), "Ranking entre os 100 maiores fornecedores por empenhado" (para `liquidado` e `pago`) e o aviso de elemento não informado.
    - _Requirements: 5.5, 5.6, 5.7, 5.15, 5.16, 5.17, 5.18, 6.17, 6.18, 6.19, 6.20, 6.21, 8.13, 8.14, 13.6_

  - [x] 8.6 Criar `EvolucaoAnualBloco.tsx`
    - Usa a chamada composta de 4.4 (um `getKpisDashboard` por ano de `/v1/dashboard/filtros`, sem usar `ano` nem `mes` do recorte) e o builder 6.10.
    - Em falha de qualquer ano, mostra `ErroApi` no bloco sem desenhar pontos parciais. Exibe o aviso de mudança de fonte e a Tabela_Apoio por ano.
    - _Requirements: 5.10, 5.11, 5.12, 5.13, 6.22, 6.23, 6.24, 6.25, 6.26, 7.2, 8.13, 8.14_

  - [x] 8.7 Criar `features/relatorios/RelatorioView.tsx`
    - Grade compartilhada entre a pré-visualização do Construtor e o Visualizador, com a prop `modo` (`edicao` ou `leitura`).
    - Chama `getFiltrosDashboard`, resolve o recorte com `filtrosDoRecorte` e renderiza um `BlocoBoundary` por bloco, na ordem de `blocos`.
    - Mostra "O ano do relatório não está disponível" ou "O mês do relatório não está disponível" sem consultar blocos de dados. Se `/v1/dashboard/filtros` falhar, mostra `ErroApi` no lugar dos blocos de dados e mantém os blocos `texto_analise`.
    - _Requirements: 2.15, 2.16, 2.18, 4.10, 5.8, 7.1, 10.14, 11.4_

- [x] 9. Implementar o Construtor
  - [x] 9.1 Criar `features/relatorios/EditorRecorte.tsx`
    - Campos `titulo` (1–120) e `subtitulo` (0–200) com contador de caracteres e mensagem de campo inválido.
    - Seletor de ano com os anos de `/v1/dashboard/filtros`; seletor de mês só quando a fonte é `despesa_sof` (obrigatório); seleção múltipla opcional de órgãos do ano.
    - Ao trocar o ano: `mes` vira `null` para `dotacao`, ou o último mês disponível para `despesa_sof` quando o mês atual não existe; remover de `orgaos` os códigos ausentes no novo ano.
    - _Requirements: 2.3, 2.4, 2.7, 2.8, 2.9, 2.10, 2.11, 2.12, 4.6, 4.7, 4.8_

  - [x] 9.2 Criar `features/relatorios/EditorBlocos.tsx`
    - Seletor com os nove nomes do catálogo e ação "Adicionar bloco".
    - Por bloco: "Subir", "Descer", "Duplicar", "Remover" e os campos próprios do tipo (`visual`, `metrica`, `limite`, `titulo` e `texto` com contador e mensagem de máximo).
    - Com 12 blocos, desabilitar "Adicionar bloco" e "Duplicar" e exibir "Limite de 12 blocos atingido". Usar as operações de lista de `lib/relatorios.ts`.
    - _Requirements: 3.2, 4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7, 4.8, 4.9_

  - [x] 9.3 Criar `features/relatorios/PainelLink.tsx`
    - Botão "Gerar link compartilhável", bloqueado quando há campo inválido, mais de 12 blocos ou URL acima de 4.000 caracteres, com a mensagem que identifica o campo ou mostra o tamanho gerado e o máximo.
    - Exibir o uso atual e o máximo de blocos e de caracteres a partir de 10 blocos ou 3.600 caracteres.
    - Link em campo somente leitura, ação "Copiar link" (confirmação, ou "Não foi possível copiar. Selecione o link e copie manualmente") e "Abrir em nova aba" com `noopener`.
    - _Requirements: 4.9, 9.1, 9.5, 9.6, 9.7, 9.8, 9.9, 9.10, 9.11, 9.12, 9.14_

  - [x] 9.4 Criar `features/relatorios/Construtor.tsx`
    - `'use client'`. Mantém o `RelatorioSpec` em estado e compõe `EditorRecorte`, `EditorBlocos`, `PainelLink` e a pré-visualização `RelatorioView` em modo `edicao`.
    - Estado inicial: usa `r` válido de `useSearchParams` (mesmo que exista Rascunho); com `r` inválido exibe "Link inválido" e abre com o relatório inicial, sem restaurar o Rascunho; sem `r`, restaura o Rascunho; sem nenhum, usa `relatorioInicial` com o ano mais recente de `/v1/dashboard/filtros`.
    - Lê `localStorage` só no navegador, depois da montagem. Grava o Rascunho na primeira edição e nas seguintes (mantendo o anterior intacto até lá) e avisa "Não foi possível salvar o rascunho neste navegador" quando a gravação falhar.
    - Ação "Novo relatório" com confirmação, que substitui o relatório e o Rascunho pelo valor inicial.
    - _Requirements: 2.5, 2.6, 4.6, 4.10, 4.11, 11.14, 11.15, 12.1, 12.2, 12.3, 12.4, 12.5, 12.6, 12.7, 12.8_

  - [x] 9.5 Implementar o bloqueio de CPF em textos (Requirement 16, obrigatório)
    - Em `lib/relatorios.ts`, criar `contemCpf(texto)`, verdadeiro quando o texto casa `/\d{11}/` (11 dígitos seguidos) **ou** `/\d{3}\.\d{3}\.\d{3}-\d{2}/` (CPF pontuado), e `camposComCpf(spec)`, que devolve os campos com CPF entre `titulo`, `subtitulo` e, em cada Bloco `texto_analise`, `titulo` e `texto`. Não alterar `validarRelatorioSpec` nem `validarLimites`.
    - Em `PainelLink.tsx`, consultar `camposComCpf`: se houver campo com CPF, bloquear "Gerar link compartilhável" e exibir "O texto parece conter um CPF. Remova antes de compartilhar", identificando o campo. Sem CPF, o botão segue as demais regras de 9.3.
    - Criar `scripts/verificar/ex16-cpf.ts` (exemplos, sem propriedade) que confere: `contemCpf("12345678901")` e `contemCpf("123.456.789-01")` verdadeiros; `contemCpf("1234567890")`, `contemCpf("123.456.789")` e `contemCpf("")` falsos; e `camposComCpf` para os quatro campos. Executar com `node --import ./scripts/verificar/registrar.mjs scripts/verificar/ex16-cpf.ts` e confirmar código de saída 0.
    - _Requirements: 16.1, 16.2, 16.3, 16.4_

- [x] 10. Implementar o Visualizador e os estilos de impressão
  - [x] 10.1 Criar `features/relatorios/Visualizador.tsx`
    - `'use client'`. Lê `r` com `useSearchParams`, decodifica, valida e aplica os limites (inclusive URL acima de 4.000 caracteres) antes de qualquer chamada à API.
    - Mensagens: "Link inválido" com a ação "Abrir o construtor" para `r` ausente, vazio, truncado, adulterado, JSON inválido, campo desconhecido, limites excedidos; "Versão do link não suportada" para `v` diferente de 1. Nenhuma chamada à API nesses casos.
    - Cabeçalho com `titulo`, `subtitulo`, Selo_Competencia (mês e ano, fonte e `data_extracao_fonte` para `dotacao`) e o recorte (ano, mês e órgãos). Sem controles de edição.
    - Ações "Imprimir / Salvar PDF" (`window.print()`, uma única ação de impressão) e "Editar uma cópia" (abre `/relatorios` com o mesmo `r`). "Baixar PNG" por bloco com gráfico e dados.
    - Renderiza `RelatorioView` em modo `leitura`.
    - _Requirements: 1.5, 1.6, 10.1, 10.2, 10.3, 10.4, 10.6, 10.7, 10.8, 10.9, 10.13, 10.14, 11.1, 11.2, 11.3, 11.5, 11.6, 11.7, 11.8, 11.9, 11.12, 11.13_

  - [x] 10.2 Adicionar os estilos de impressão
    - Em `app/globals.css`, regras `@media print` que removem sombra e fundo desnecessários e evitam quebra de página dentro do cartão do gráfico.
    - Em `components/Header.tsx` e `components/Footer.tsx`, ocultar o menu e o rodapé na impressão (`print:hidden`) sem mudar o comportamento atual das demais telas. Os botões de ação do Visualizador também usam `print:hidden`.
    - _Requirements: 11.10, 11.11, 14.6_

- [x] 11. Ligar menu e rotas
  - [x] 11.1 Adicionar "Relatórios" ao Menu_Principal
    - Em `components/Header.tsx`, incluir `'relatorios'` em `TabKey` e `{ key: 'relatorios', label: 'Relatórios', href: '/relatorios' }` em `TABS`. A marcação de aba ativa existente (`pathname.startsWith`) cobre `/relatorios/ver`.
    - _Requirements: 1.1, 1.2_

  - [x] 11.2 Criar as páginas `app/(dashboard)/relatorios/page.tsx` e `app/(dashboard)/relatorios/ver/page.tsx`
    - Server Components finos. `page.tsx` renderiza `<Suspense fallback=...><Construtor /></Suspense>` e `ver/page.tsx` renderiza `<Suspense fallback=...><Visualizador /></Suspense>`, cada um com um indicador de carregamento como alternativa.
    - Não importar `features/relatorios` nem `EChart` fora dessas duas rotas, para o ECharts ficar fora dos pacotes das demais rotas.
    - _Requirements: 1.3, 1.4, 1.5, 1.6, 1.7, 8.8_

- [x] 12. Checkpoint - Ensure all tests pass
  - Em `front-end-next/`, executar `NODE_OPTIONS=--max-old-space-size=700 npx tsc --noEmit` e os scripts obrigatórios `00-fumaca.ts`, `p05-validacao.ts` e `p06-ida-e-volta.ts` (com `node --import ./scripts/verificar/registrar.mjs`), mais os scripts opcionais que existirem. Corrigir qualquer falha antes da verificação final.
  - Ensure all tests pass, ask the user if questions arise.

- [x] 13. Verificação final
  - [x] 13.1 Executar `tsc`
    - Em `front-end-next/`: `NODE_OPTIONS=--max-old-space-size=700 npx tsc --noEmit`. Deve terminar sem erros de tipo. Nenhum outro comando pesado roda ao mesmo tempo.
    - _Requirements: 15.1, 15.4_

  - [x] 13.2 Executar `lint`
    - Em `front-end-next/`: `NODE_OPTIONS=--max-old-space-size=700 npm run lint`. Deve terminar com 0 erros. Corrigir os avisos que o módulo introduziu.
    - _Requirements: 15.2, 15.4_

  - [x] 13.3 Executar `build` e conferir as rotas
    - Em `front-end-next/`: `NODE_OPTIONS=--max-old-space-size=700 npm run build`. A saída deve listar `/relatorios` e `/relatorios/ver` sem erro de pré-renderização. Nunca executar `npm run dev`.
    - _Requirements: 1.7, 15.3, 15.4, 15.5_

  - [x] 13.4 Conferir o escopo das alterações
    - Com `git status` e `git diff --stat`, confirmar que não há alteração em `src/`, `tests/`, `front-end-next/schema.openapi.json` nem `front-end-next/lib/api-types.ts`, que `package.json` ganhou somente `echarts` e que nenhum commit, branch nem push foi criado.
    - _Requirements: 14.1, 14.2, 14.3, 14.4_

  - [x] 13.5 Subir a API e o Next e executar o Teste_HTTP (automatizável)
    - A leitura somente leitura (GET) da API real está autorizada. Só emitir requisições GET. Nunca usar `npm run dev`. Não rodar `tsc`, `lint` nem `build` enquanto a API ou o Next estiverem de pé.
    - Depois do build, iniciar a API em `127.0.0.1:8000` (`.venv/bin/smdhc-etl api servir`, na raiz do repositório) e o Next em `front-end-next/` com `npm run start -- -p 3000`, ambos como processos em segundo plano (`control_bash_process`), e esperar as duas portas responderem.
    - Pelo proxy, com `curl -s -o /dev/null -w "%{http_code}"`, conferir status 200 e JSON válido em `GET /api/smdhc/v1/dashboard/filtros`, `/kpis?ano_execucao=<ano>` (com `mes_referencia` quando a fonte do ano for `despesa_sof`), `/dotacoes-arvore?ano_execucao=<ano>` e `/fornecedores?ano_empenho=<ano>&limite=10`, usando um `<ano>` devolvido por `filtros`. Registrar cada status.
    - Criar `scripts/verificar/gerar-link.ts`, que recebe `<ano>` e `<mes|null>`, monta um `RelatorioSpec` com um bloco de cada um dos nove tipos, valida com `validarRelatorioSpec` e imprime o `r` de `codificarRelatorio`. Executar com `node --import ./scripts/verificar/registrar.mjs scripts/verificar/gerar-link.ts <ano> <mes|null>`.
    - Com `curl`, conferir status 200 e ausência de "Application error" no corpo em: `/relatorios`; `/relatorios/ver` sem `r`; `/relatorios/ver?r=<válido>` (link válido, com a URL abaixo de 4.000 caracteres); `/relatorios/ver?r=<válido truncado pela metade>` e `/relatorios/ver?r=abc` (links inválidos). O aviso "Link inválido" é decidido no cliente e não aparece no HTML do servidor; ele fica para 13.6.
    - Checagem das chamadas à API no código: `grep` em `features/relatorios`, `lib/relatorios*.ts` e `components/EChart.tsx` por `fetch(` (permitido só em `lib/api.ts`), `dangerouslySetInnerHTML`, `NEXT_PUBLIC_API_URL`, `localhost:8000`, `vw_empenho_mensal` e `vw_despesa_credor`, e por `method:` diferente de `GET`. O resultado esperado é nenhuma ocorrência fora do permitido.
    - Se algum status ou checagem falhar, corrigir a causa, refazer o `build` (com os processos encerrados) e repetir esta tarefa.
    - _Requirements: 13.1, 13.2, 13.7, 15.6, 15.7, 15.16_

  - [ ]* 13.6 Conferência visual no navegador (PENDENTE do usuário; não bloqueante)
    - **Esta sub-tarefa é opcional e não bloqueia a conclusão da tarefa 13. É feita pelo usuário, no navegador, antes do commit. Nenhuma automação a marca como concluída: o orquestrador a deixa PENDENTE e informa isso no relatório final.**
    - O usuário inicia a API e o Next (`.venv/bin/smdhc-etl api servir` e, em `front-end-next/`, `npm run start -- -p 3000` depois do build) e, ao terminar, os encerra.
    - Montar um relatório com ao menos um bloco de cada um dos nove tipos, gerar o link, abrir em `/relatorios/ver` e comparar os valores com `/` e `/fornecedores`.
    - Conferir no Visualizador "Baixar PNG", "Imprimir / Salvar PDF" (visualização de impressão sem menu, rodapé e botões, sem quebra dentro de gráficos e com as Tabelas_Apoio fechadas) e "Editar uma cópia".
    - Conferir a Tabela_Apoio: cada gráfico mostra "Ver dados em tabela" com a tabela **fechada** ao abrir a página (inclusive o Treemap de 59 PAs e o Top 20 Fornecedores), Enter ou Espaço no `<summary>` a abre, e o conteúdo fica acessível ao expandir.
    - Conferir os rótulos de eixo: valores longos como "R$ 800.000.000,00" aparecem inteiros, sem corte na borda, em "Execução por Órgão" e "Evolução Anual".
    - Conferir o isolamento de falhas bloqueando no DevTools a URL `/api/smdhc/v1/dashboard/fornecedores`, sem alterar código nem refazer o build, e confirmando que só os blocos de fornecedores mostram o erro.
    - Conferir os casos de Link_Invalido: `r` ausente, truncado, adulterado, JSON com campo desconhecido, `v` diferente de 1, mais de 12 blocos e URL acima de 4.000 caracteres.
    - Conferir o Rascunho: restaurar sem `r`, preferir `r` válido e descartar valor inválido de `localStorage`.
    - Conferir a ida e volta com `CompressionStream` e com o caminho de base64url puro (removendo `window.CompressionStream` antes de gerar o link).
    - Conferir o bloqueio de CPF: um texto com `12345678901` e outro com `123.456.789-01` bloqueiam "Gerar link compartilhável" e mostram o aviso.
    - _Requirements: 8.14, 8.17, 8.18, 15.8, 15.9, 15.10, 15.11, 15.12, 15.13, 15.17, 15.18_

  - [x] 13.7 Encerrar os processos e registrar o resultado
    - Encerrar os processos da API e do Next iniciados em 13.5 (`control_bash_process` com `stop`) e confirmar com `ss -ltn` (ou equivalente) que as portas 8000 e 3000 ficaram livres.
    - Registrar no relatório final: o resultado de `tsc`, `lint` e `build`; os status do Teste_HTTP; os scripts de verificação executados; qualquer verificação que não pôde ser executada e o motivo; e a linha explícita "Conferência visual (13.6): PENDENTE, a ser feita pelo usuário no navegador antes do commit".
    - A tarefa 13 pode ser concluída com 13.1 a 13.5 e 13.7 feitas, sem a 13.6.
    - _Requirements: 15.14, 15.15, 15.17_

## Notes

- Sub-tarefas marcadas com `*` são opcionais e podem ser puladas para um MVP mais rápido: os scripts de verificação das Properties 1 a 4 e 7 a 14 e a conferência visual 13.6.
- São **obrigatórias** (sem `*`): 2.3 (infraestrutura dos scripts de verificação, com `registrar.mjs`), 2.6 (Property 5), 3.2 (Property 6) e 9.5 (Requirement 16, bloqueio de CPF), mais o que elas exigem para funcionar (2.1, 2.2 e 3.1).
- O `node` instalado (v22.22.1) não executa `.ts`, nem com `--experimental-strip-types`. Todos os scripts rodam com `node --import ./scripts/verificar/registrar.mjs scripts/verificar/<arquivo>.ts`, sem flag experimental.
- Cada tarefa referencia requisitos específicos para rastreabilidade.
- Os checkpoints e a tarefa 13 executam `tsc`, `lint` e `build` um de cada vez, com `NODE_OPTIONS=--max-old-space-size=700`.
- Os scripts de `scripts/verificar/` entram na checagem de tipos do `tsc` (o `tsconfig.json` inclui `**/*.ts`) e devem compilar sem erro.
- A leitura GET da API real está autorizada para o Teste_HTTP (13.5). A conferência visual (13.6) é do usuário e fica PENDENTE; a tarefa 13 pode ser concluída sem ela.
- Property tests validam propriedades universais; os exemplos (por exemplo, `ex16-cpf.ts`) validam casos específicos.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1"] },
    { "id": 1, "tasks": ["2.1"] },
    { "id": 2, "tasks": ["2.2"] },
    { "id": 3, "tasks": ["2.3", "3.1", "4.1", "5.1", "5.2"] },
    { "id": 4, "tasks": ["2.4", "2.5", "2.6", "2.7", "3.2", "3.3", "4.2", "4.3", "4.4", "6.1", "6.3", "6.5"] },
    { "id": 5, "tasks": ["4.5", "6.2", "6.4", "6.6", "6.8", "6.10"] },
    { "id": 6, "tasks": ["6.7", "6.9", "6.11", "6.12"] },
    { "id": 7, "tasks": ["7"] },
    { "id": 8, "tasks": ["8.1"] },
    { "id": 9, "tasks": ["8.2", "8.3", "8.4", "8.5", "8.6"] },
    { "id": 10, "tasks": ["8.7"] },
    { "id": 11, "tasks": ["9.1", "9.2", "9.3", "10.1", "10.2"] },
    { "id": 12, "tasks": ["9.4", "11.1"] },
    { "id": 13, "tasks": ["9.5", "11.2"] },
    { "id": 14, "tasks": ["12"] },
    { "id": 15, "tasks": ["13.1"] },
    { "id": 16, "tasks": ["13.2"] },
    { "id": 17, "tasks": ["13.3"] },
    { "id": 18, "tasks": ["13.4"] },
    { "id": 19, "tasks": ["13.5"] },
    { "id": 20, "tasks": ["13.7"] },
    { "id": 21, "tasks": ["13.6"] }
  ]
}
```
