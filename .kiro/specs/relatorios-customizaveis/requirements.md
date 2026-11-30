# Requirements Document

## Introduction

Esta funcionalidade acrescenta ao front-end `/home/ubuntu/painel_orcamentario/front-end-next` a área **Relatórios Customizáveis**. O usuário monta um relatório com título, subtítulo, recorte global e blocos de texto, cartões e gráficos Apache ECharts, e gera um link próprio que reproduz o mesmo relatório em outro navegador. O módulo consome só rotas GET que já existem (`/v1/dashboard/filtros`, `/v1/dashboard/kpis`, `/v1/dashboard/dotacoes-arvore` e `/v1/dashboard/fornecedores`). Nenhum código do back-end Python é criado ou alterado.

O módulo tem duas rotas: `/relatorios` (construtor interativo com pré-visualização ao vivo) e `/relatorios/ver` (visualização limpa, aberta pelo link compartilhável). O relatório inteiro é descrito por um `Relatorio_Spec` tipado e versionado (`v: 1`), definido em módulo isolado (`lib/relatorios.ts`) e serializado no parâmetro `r` da URL por uma camada de codificação separada. Não há armazenamento no servidor, e o formato fica pronto para uma migração futura para banco de dados.

As regras da seção "Regras comuns" de `/home/ubuntu/painel_orcamentario/.agents/tasks/plano-integracao-front-end/plano-revisado.md` valem para todos os requisitos. As que mais pesam aqui:

- o navegador só fala com o Next, em `/api/smdhc/*`;
- a API só tem GET;
- dinheiro chega como string ou `null` e nunca é somado nem subtraído no front;
- nenhum CPF é exibido;
- o front reutiliza `ErroApi`, `useApi`, `pautaDe`, `formatBRL`, `formatPercent` e `paraNumero`.

Decisões de escopo que valem para todos os requisitos:

- **Catálogo de blocos:** exatamente os blocos do pedido original, com os nomes e comportamentos do Requirement 3 e do Requirement 6. O pedido chama a lista de "10 blocos", mas descreve nove blocos; o décimo item da lista do pedido é a regra de isolamento de falhas, tratada no Requirement 7. O catálogo tem, portanto, nove tipos.
- **Recorte global:** ano, mês e órgãos (opcional). O `Relatorio_Spec` tem o campo `recorte.orgaos`, lista de `cod_orgao`, aplicado onde o endpoint aceita o filtro.
- **Fornecedores e elementos de despesa:** o contrato OpenAPI atual de `GET /v1/dashboard/fornecedores` (`schema.openapi.json`) aceita `q`, `cod_elemento`, `apenas_pagos`, `ano_empenho`, `limite` e `deslocamento`, e não aceita `cod_orgao` nem mês. Os dois blocos que usam essa rota usam só o ano e exibem aviso de que órgão e mês não se aplicam.
- **Mês:** a fonte `dotacao` recusa `mes_referencia` (422) e a fonte `despesa_sof` o exige. O mês vale só para anos da fonte `despesa_sof` e é enviado como `null` (parâmetro omitido) nos demais.
- **Persistência:** o construtor grava o último `Relatorio_Spec` como rascunho em `localStorage`. O parâmetro `r` tem prioridade sobre o rascunho, e o rascunho passa pela mesma validação do link.
- **Limites:** no máximo 12 blocos e 4.000 caracteres na URL completa; título do relatório até 120, subtítulo até 200 e texto de bloco até 2.000 caracteres. Acima disso o construtor bloqueia "Gerar link compartilhável" e avisa; na leitura o link vira Link_Invalido.
- **Dependência nova:** somente `echarts`. O `recharts` já instalado permanece.
- **Fora do pedido original:** o Requirement 16 (bloqueio de CPF digitado em textos, com 11 dígitos seguidos ou no formato pontuado) é **obrigatório** nesta entrega. A ação "Imprimir" existe uma única vez, com o nome "Imprimir / Salvar PDF".
- **Tabela de apoio dos gráficos:** a tabela com os valores de cada gráfico fica dentro de um `<details>` nativo, fechado por padrão, para não alongar a tela nem a impressão em PDF (o Treemap tem até 59 PAs e o Top Fornecedores até 20 itens).
- **Eixos de valor:** todo gráfico cartesiano (barras e linha) usa `grid: { containLabel: true }`, para que rótulos longos como "R$ 800.000.000,00" não sejam cortados na borda.
- **Cache de consultas:** a deduplicação de requisições guarda respostas resolvidas por 5 minutos, para que uma aba aberta por muito tempo não fique presa a dados antigos.
- **Verificação com a API real:** a leitura somente leitura (GET) da API real está autorizada. O Teste_Manual divide-se em Teste_HTTP (automatizável) e Conferencia_Visual (feita pelo usuário no navegador, antes do commit).

## Glossary

- **Modulo_Relatorios**: Conjunto das rotas `/relatorios` e `/relatorios/ver` e dos componentes, hooks e utilitários do módulo, dentro de `front-end-next/`.
- **Construtor**: Tela da rota `/relatorios`, onde o usuário edita o Relatorio_Spec e vê a pré-visualização ao vivo.
- **Visualizador**: Tela da rota `/relatorios/ver`, que renderiza um Relatorio_Spec lido do parâmetro `r` da URL, sem controles de edição.
- **Relatorio_Spec**: Objeto JSON tipado e versionado, definido em `lib/relatorios.ts`, com os campos `v` (versão do formato, inteiro), `titulo` (texto), `subtitulo` (texto), `recorte` (Recorte_Global) e `blocos` (lista de Bloco). Não tem outros campos.
- **Recorte_Global**: Objeto `recorte` do Relatorio_Spec, com `ano` (inteiro), `mes` (inteiro de 1 a 12 ou `null`) e `orgaos` (lista de `cod_orgao`, vazia quando não há filtro de órgão).
- **Bloco**: Elemento de `blocos`, com `tipo` e os parâmetros do tipo.
- **Catalogo_Blocos**: Os nove tipos de Bloco definidos no Requirement 3.
- **Metrica**: Uma entre `orcamento_inicial`, `congelado`, `disponivel`, `atualizado`, `empenhado`, `liquidado`, `pago` e `saldo`, os mesmos valores de `ChaveCartaoKpi` e os mesmos nomes de `MetricasOrgao` em `lib/api.ts`.
- **Cartao_Kpi**: Item de `cartoes` da resposta de `/v1/dashboard/kpis`, com `chave`, `titulo`, `total`, `quebra`, `motivo_indisponivel` e `coluna_origem`.
- **Codec_Url**: Camada de codificação do Relatorio_Spec no parâmetro `r`, separada de `lib/relatorios.ts`.
- **Link_Compartilhavel**: URL absoluta de `/relatorios/ver` com o Relatorio_Spec serializado, comprimido e codificado no parâmetro `r`.
- **Link_Invalido**: Link cujo parâmetro `r` falha na Validacao_Estrita, excede os Limites_Relatorio ou não pode ser decodificado.
- **Validacao_Estrita**: Validação do Relatorio_Spec que verifica a versão, os tipos de campo, os intervalos, o tamanho dos textos, os valores permitidos de `tipo` e dos parâmetros de cada tipo, a quantidade de blocos e a ausência de campos desconhecidos. Qualquer desvio faz a validação falhar.
- **Limites_Relatorio**: Máximo de 12 Blocos; URL completa do Link_Compartilhavel com no máximo 4.000 caracteres; `titulo` do Relatorio_Spec e do Bloco `texto_analise` com no máximo 120 caracteres; `subtitulo` com no máximo 200 caracteres; `texto` do Bloco `texto_analise` com no máximo 2.000 caracteres; `orgaos` com no máximo 20 itens; JSON decodificado com no máximo 32.768 bytes.
- **Rascunho**: Último Relatorio_Spec gravado pelo Construtor em `localStorage`, na chave `relatorios:rascunho`.
- **Edicao_Copia**: Ação "Editar uma cópia" do Visualizador, que abre o Construtor com o mesmo estado do link.
- **Fonte_Dados**: Valor `dotacao` ou `despesa_sof` devolvido por `/v1/dashboard/filtros` para cada ano.
- **Selo_Competencia**: Elemento do cabeçalho do Visualizador que mostra a competência (mês e ano), a Fonte_Dados e a data de extração da fonte.
- **Cliente_API**: Módulo `lib/api.ts`, com `getFiltrosDashboard`, `getKpisDashboard`, `getArvoreDotacoes`, `getFornecedores` e `consultaDashboard`.
- **Hook_Api**: Hook `useApi` de `hooks/useApi.ts`.
- **Componente_Erro**: Componente `components/ErroApi.tsx`, que mostra `title` e `detail` de um problema RFC 9457.
- **Componente_EChart**: Componente `components/EChart.tsx` ('use client'), wrapper fino sobre o Apache ECharts modular.
- **Tema_Provisorio**: Classificação por temática obtida de `pautaDe` em `lib/mappers.ts`, marcada como "classificação provisória".
- **Menu_Principal**: O componente `components/Header.tsx`, cuja constante `TABS` define as abas.
- **Regras_Comuns**: Seção "Regras comuns" do arquivo `plano-revisado.md`, citado na Introduction.
- **Verificacao_Front**: Execução, uma por vez, de `npx tsc --noEmit`, `npm run lint` e `npm run build`, cada uma com `NODE_OPTIONS=--max-old-space-size=700`, em `front-end-next/`.
- **Teste_Manual**: Conjunto formado pelo Teste_HTTP e pela Conferencia_Visual, feito com a API em `127.0.0.1:8000` (`.venv/bin/smdhc-etl api servir`) e o Next em `127.0.0.1:3000` (`npm run start -- -p 3000`, depois de `npm run build`), com os dois processos encerrados ao final de cada etapa.
- **Teste_HTTP**: Parte automatizável do Teste_Manual, feita pelo Executor com `curl` e comandos de shell, somente com requisições GET: status das rotas `/relatorios` e `/relatorios/ver` (sem `r`, com `r` válido e com `r` inválido) e das quatro rotas de API consumidas pelo módulo, por meio do proxy `/api/smdhc/*`.
- **Conferencia_Visual**: Parte do Teste_Manual que exige navegador (DevTools, diálogo de impressão, download de PNG, cliques e leitura da tela), feita pelo usuário antes do commit. Nenhuma automação a registra como concluída.
- **Tabela_Apoio**: Tabela HTML com os mesmos valores de um gráfico, dentro de um elemento `<details>` nativo com `<summary>Ver dados em tabela</summary>`, fechado por padrão.
- **Cache_Consultas**: Mapa de promessas em escopo de módulo, indexado pela chave estável da chamada, definido em `useDadosRelatorio.ts`, que deduplica requisições iguais. Cada entrada tem estado pendente, resolvida (com o instante da resolução) ou removida.
- **TTL_Cache**: Tempo de vida de 5 minutos (300.000 ms) de uma entrada resolvida do Cache_Consultas, contado a partir do instante da resolução.
- **Executor**: Pessoa ou agente que realiza a Verificacao_Front e o Teste_Manual.
- **Projeto**: Repositório `/home/ubuntu/painel_orcamentario`, branch `dev`.

## Requirements

### Requirement 1: Rotas e navegação do módulo

**User Story:** As a analista da SMDHC, I want acessar Relatórios pelo menu principal e abrir links de relatório, so that eu monte e consulte relatórios sem sair do painel.

#### Acceptance Criteria

1. THE Menu_Principal SHALL exibir o item "Relatórios", com destino `/relatorios`, na constante `TABS` de `components/Header.tsx`.
2. WHILE o caminho atual começa com `/relatorios`, THE Menu_Principal SHALL marcar o item "Relatórios" como ativo.
3. WHEN o usuário abre `/relatorios`, THE Construtor SHALL ser exibido.
4. WHEN o usuário abre `/relatorios/ver`, THE Visualizador SHALL ser exibido.
5. THE Visualizador SHALL ler o parâmetro `r` com `useSearchParams` dentro de um limite `Suspense`.
6. WHILE o parâmetro `r` ainda não foi lido ou decodificado, THE Visualizador SHALL exibir um indicador de carregamento como alternativa do `Suspense`.
7. WHEN `npm run build` é executado, THE Projeto SHALL gerar as rotas `/relatorios` e `/relatorios/ver` sem erro de pré-renderização.

### Requirement 2: Modelo do Relatorio_Spec e recorte global

**User Story:** As a analista, I want definir título, subtítulo, ano, mês e órgãos uma vez para o relatório inteiro, so that todos os blocos mostrem o mesmo recorte.

#### Acceptance Criteria

1. THE Relatorio_Spec SHALL ter os campos `v`, `titulo`, `subtitulo`, `recorte` e `blocos`, e `v` SHALL ser igual a 1.
2. THE Relatorio_Spec SHALL ser definido em `lib/relatorios.ts`, sem dependência da codificação em URL, de `localStorage` nem de componentes React.
3. THE Construtor SHALL oferecer campos para `titulo` (1 a 120 caracteres) e `subtitulo` (0 a 200 caracteres, usado para subtítulo ou responsável).
4. THE Recorte_Global SHALL conter os campos `ano`, `mes` e `orgaos`.
5. WHEN o Construtor é aberto sem Relatorio_Spec de link nem Rascunho válido, THE Construtor SHALL criar um Relatorio_Spec com `v` igual a 1, `titulo` igual a "Novo relatório", `subtitulo` vazio, `blocos` vazio e `orgaos` vazio.
6. WHEN o Construtor é aberto sem Relatorio_Spec de link nem Rascunho válido e `/v1/dashboard/filtros` responde, THE Construtor SHALL definir `ano` como o ano mais recente devolvido por `/v1/dashboard/filtros`.
7. THE Construtor SHALL oferecer o seletor de ano com os anos devolvidos por `/v1/dashboard/filtros`.
8. WHILE o ano selecionado tem Fonte_Dados `despesa_sof`, THE Construtor SHALL exibir o seletor de mês com os `meses_disponiveis` do ano e exigir um mês.
9. WHILE o ano selecionado tem Fonte_Dados `dotacao`, THE Construtor SHALL ocultar o seletor de mês e gravar `mes` como `null`.
10. WHEN o usuário troca o ano, THE Construtor SHALL ajustar `mes` para `null` quando a nova Fonte_Dados é `dotacao`, ou para o último mês de `meses_disponiveis` quando a nova Fonte_Dados é `despesa_sof` e o mês atual não está disponível nesse ano.
11. THE Construtor SHALL oferecer a seleção múltipla opcional de órgãos com os `cod_orgao` e `desc_orgao` do ano selecionado.
12. WHEN o usuário troca o ano, THE Construtor SHALL remover de `orgaos` os `cod_orgao` que não existem no novo ano.
13. THE Modulo_Relatorios SHALL tratar `orgaos` vazio como "todos os órgãos" e omitir o parâmetro `cod_orgao` das chamadas.
14. WHEN `orgaos` tem um ou mais códigos, THE Modulo_Relatorios SHALL enviar cada código como um parâmetro `cod_orgao` repetido, por meio de `consultaDashboard` de `lib/api.ts`, nas chamadas a `/v1/dashboard/kpis` e `/v1/dashboard/dotacoes-arvore`.
15. IF o `ano` de um Relatorio_Spec não consta em `/v1/dashboard/filtros`, THEN THE Modulo_Relatorios SHALL exibir a mensagem "O ano do relatório não está disponível" e não consultar os blocos de dados.
16. IF o `mes` de um Relatorio_Spec com ano da Fonte_Dados `despesa_sof` é `null` ou não consta em `meses_disponiveis`, THEN THE Modulo_Relatorios SHALL exibir a mensagem "O mês do relatório não está disponível" e não consultar os blocos de dados.
17. WHEN o `ano` de um Relatorio_Spec tem Fonte_Dados `dotacao` e `mes` não é `null`, THE Modulo_Relatorios SHALL omitir `mes_referencia` das chamadas desse recorte.
18. IF a chamada a `/v1/dashboard/filtros` falha, THEN THE Modulo_Relatorios SHALL exibir o Componente_Erro no lugar dos blocos de dados e manter os blocos do tipo `texto_analise` visíveis.

### Requirement 3: Catálogo de blocos

**User Story:** As a analista, I want escolher entre os blocos do catálogo oficial, so that eu componha o relatório com texto, números e gráficos.

#### Acceptance Criteria

1. THE Catalogo_Blocos SHALL conter exatamente os nove tipos desta lista, com o nome exibido e o identificador `tipo` indicados: "Resumo Executivo (KPIs)" (`resumo_executivo`), "Bloco de Texto / Análise" (`texto_analise`), "Execução Orçamentária" (`execucao_orcamentaria`), "Composição por Grupo" (`composicao_grupo`), "Execução por Órgão" (`execucao_orgao`), "Mapa de PAs 2026" (`mapa_pas`), "Top Fornecedores" (`ranking_fornecedores`), "Elementos de Despesa" (`elementos_despesa`) e "Evolução Anual 2021–2026" (`evolucao_anual`).
2. THE Construtor SHALL oferecer no seletor de blocos somente os tipos do Catalogo_Blocos, identificados pelos nomes exibidos do critério 1.
3. THE Bloco `resumo_executivo` SHALL ter somente o campo `tipo`.
4. THE Bloco `texto_analise` SHALL ter os campos `titulo` (1 a 120 caracteres) e `texto` (1 a 2.000 caracteres).
5. THE Bloco `execucao_orcamentaria` SHALL ter o campo `visual` com o valor `barras` ou `funil`.
6. THE Bloco `composicao_grupo` SHALL ter o campo `metrica` com um valor entre as oito Metricas.
7. THE Bloco `execucao_orgao` SHALL ter somente o campo `tipo`.
8. THE Bloco `mapa_pas` SHALL ter somente o campo `tipo`.
9. THE Bloco `ranking_fornecedores` SHALL ter o campo `metrica` com um valor entre `empenhado`, `liquidado` e `pago`, e o campo `limite` com o valor 10 ou 20.
10. THE Bloco `elementos_despesa` SHALL ter somente o campo `tipo`.
11. THE Bloco `evolucao_anual` SHALL ter somente o campo `tipo`.
12. WHEN o usuário escolhe um tipo do Catalogo_Blocos, THE Construtor SHALL criar o Bloco com estes valores iniciais: `visual` igual a `barras`, `metrica` de `composicao_grupo` igual a `empenhado`, `metrica` de `ranking_fornecedores` igual a `empenhado`, `limite` igual a 10, `titulo` de `texto_analise` igual a "Análise" e `texto` de `texto_analise` igual a "Escreva aqui o contexto da análise.".

### Requirement 4: Edição de blocos no Construtor

**User Story:** As a analista, I want adicionar, reordenar, duplicar, editar e remover blocos com pré-visualização ao vivo, so that eu monte o relatório na ordem que quero apresentar.

#### Acceptance Criteria

1. WHEN o usuário escolhe um tipo do Catalogo_Blocos e a lista tem menos de 12 Blocos, THE Construtor SHALL acrescentar um Bloco desse tipo ao fim de `blocos`, com os valores iniciais do Requirement 3, critério 12.
2. WHILE a lista tem 12 Blocos, THE Construtor SHALL desabilitar as ações "Adicionar bloco" e "Duplicar" e exibir a mensagem "Limite de 12 blocos atingido".
3. WHEN o usuário aciona "Subir" ou "Descer" em um Bloco, THE Construtor SHALL trocar a posição do Bloco com a do vizinho correspondente.
4. WHEN o usuário aciona "Duplicar" em um Bloco e a lista tem menos de 12 Blocos, THE Construtor SHALL inserir uma cópia idêntica do Bloco logo depois dele.
5. WHEN o usuário aciona "Remover" em um Bloco, THE Construtor SHALL excluir o Bloco da lista.
6. WHEN o usuário altera um campo do Relatorio_Spec ou de um Bloco, THE Construtor SHALL atualizar a pré-visualização.
7. WHILE o usuário digita em um campo de texto, THE Construtor SHALL exibir o número de caracteres usados e o máximo permitido do campo.
8. IF um campo de texto excede o máximo do campo, THEN THE Construtor SHALL marcar o campo como inválido e exibir a mensagem com o máximo permitido.
9. WHILE existir um campo inválido, THE Construtor SHALL manter o Relatorio_Spec editável e bloquear a ação "Gerar link compartilhável".
10. THE Construtor SHALL exibir a pré-visualização dos Blocos na mesma ordem e com os mesmos componentes de bloco do Visualizador.
11. THE Construtor SHALL oferecer a ação "Novo relatório", que substitui o Relatorio_Spec pelo valor inicial do Requirement 2, critério 5, depois de uma confirmação do usuário.

### Requirement 5: Consulta de dados dos blocos

**User Story:** As a analista, I want que cada bloco busque seus dados nas rotas existentes, so that o relatório mostre os números oficiais do painel.

#### Acceptance Criteria

1. THE Modulo_Relatorios SHALL obter dados exclusivamente por requisições GET a caminhos `/api/smdhc/*`, por meio do Cliente_API.
2. THE Modulo_Relatorios SHALL consultar somente `/v1/dashboard/filtros`, `/v1/dashboard/kpis`, `/v1/dashboard/dotacoes-arvore` e `/v1/dashboard/fornecedores`, sem consultar `vw_empenho_mensal` (timeout de 30 s) nem `vw_despesa_credor` (divergência de valores).
3. WHEN um Bloco `resumo_executivo`, `execucao_orcamentaria`, `composicao_grupo` ou `execucao_orgao` é exibido, THE Modulo_Relatorios SHALL chamar `getKpisDashboard` com `ano_execucao`, `mes_referencia` e `cod_orgao` do Recorte_Global.
4. WHEN um Bloco `mapa_pas` é exibido, THE Modulo_Relatorios SHALL chamar `getArvoreDotacoes` com `ano_execucao`, `mes_referencia` e `cod_orgao` do Recorte_Global.
5. WHEN um Bloco `ranking_fornecedores` é exibido com `metrica` igual a `empenhado`, THE Modulo_Relatorios SHALL chamar `getFornecedores` com `ano_empenho` igual ao `ano` do Recorte_Global e `limite` igual ao `limite` do Bloco.
6. WHEN um Bloco `ranking_fornecedores` é exibido com `metrica` igual a `liquidado` ou `pago`, THE Modulo_Relatorios SHALL chamar `getFornecedores` com `ano_empenho` igual ao `ano` do Recorte_Global e `limite` igual a 100, ordenar os itens devolvidos de forma decrescente pela Metrica escolhida e exibir os primeiros itens até o `limite` do Bloco.
7. WHEN um Bloco `elementos_despesa` é exibido, THE Modulo_Relatorios SHALL chamar `getFornecedores` com `ano_empenho` igual ao `ano` do Recorte_Global e usar o campo `tags` da resposta.
8. THE Modulo_Relatorios SHALL omitir `mes_referencia` das chamadas quando `mes` é `null` ou quando a Fonte_Dados do ano é `dotacao`.
9. WHEN dois ou mais Blocos usam a mesma chamada com os mesmos parâmetros, e a entrada correspondente do Cache_Consultas está pendente ou foi resolvida há menos de 5 minutos, THE Modulo_Relatorios SHALL emitir uma única requisição e compartilhar a resposta entre os Blocos.
10. WHEN um Bloco `evolucao_anual` é exibido, THE Modulo_Relatorios SHALL chamar `getKpisDashboard` uma vez para cada ano devolvido por `/v1/dashboard/filtros`, com `ano_execucao` igual a esse ano e `cod_orgao` igual a `orgaos` do Recorte_Global.
11. WHEN o ano consultado pela Evolução Anual tem Fonte_Dados `despesa_sof`, THE Modulo_Relatorios SHALL enviar o último mês de `meses_disponiveis` desse ano em `mes_referencia`.
12. WHEN o ano consultado pela Evolução Anual tem Fonte_Dados `dotacao`, THE Modulo_Relatorios SHALL omitir `mes_referencia` dessa chamada.
13. THE Modulo_Relatorios SHALL desconsiderar `ano` e `mes` do Recorte_Global nas chamadas do Bloco `evolucao_anual`.
14. WHILE uma consulta de um Bloco está em andamento, THE Modulo_Relatorios SHALL exibir um indicador de carregamento nesse Bloco.
15. IF a consulta de um Bloco `ranking_fornecedores` devolve uma lista vazia, THEN THE Modulo_Relatorios SHALL exibir a mensagem "Sem fornecedores no recorte".
16. WHILE `orgaos` tem um ou mais códigos, THE Blocos `ranking_fornecedores` e `elementos_despesa` SHALL exibir o aviso "O filtro de órgão não se aplica a este bloco".
17. WHILE `mes` não é `null` e a Fonte_Dados do ano é `despesa_sof`, THE Blocos `ranking_fornecedores` e `elementos_despesa` SHALL exibir o aviso "O mês não se aplica a este bloco".
18. WHEN um Bloco `ranking_fornecedores` tem `metrica` igual a `liquidado` ou `pago`, THE Bloco SHALL exibir o aviso "Ranking entre os 100 maiores fornecedores por empenhado".
19. WHEN um Bloco solicita uma chamada cuja entrada resolvida do Cache_Consultas tem 5 minutos ou mais desde a resolução, THE Modulo_Relatorios SHALL descartar a entrada, emitir uma nova requisição e armazenar a nova promessa.
20. IF uma requisição do Cache_Consultas é rejeitada, THEN THE Modulo_Relatorios SHALL remover a entrada do Cache_Consultas imediatamente, sem aguardar o TTL_Cache.
21. WHILE uma entrada do Cache_Consultas está pendente, THE Modulo_Relatorios SHALL manter a entrada, independentemente do tempo decorrido desde a requisição.

### Requirement 6: Comportamento de cada bloco

**User Story:** As a analista, I want que cada bloco mostre os campos oficiais da API com os avisos de qualidade dos dados, so that o relatório não induza a leitura errada.

#### Acceptance Criteria

1. THE Bloco `resumo_executivo` SHALL exibir todos os Cartao_Kpi de `/v1/dashboard/kpis` na ordem devolvida pela API, cada um com `titulo` e `total` formatado por `formatBRL`.
2. IF o `total` de um Cartao_Kpi é `null`, THEN THE Modulo_Relatorios SHALL exibir "—" e o `motivo_indisponivel`, quando existir.
3. THE Bloco `texto_analise` SHALL exibir `titulo` e `texto` sem consultar a API.
4. THE Bloco `execucao_orcamentaria` SHALL exibir as etapas na ordem Orçado Inicial, Atualizado, Congelado, Disponível, Empenhado, Liquidado, Pago e Saldo, usando o `total` do Cartao_Kpi de `chave` correspondente.
5. IF o `total` do Cartao_Kpi de uma etapa é `null`, THEN THE Bloco `execucao_orcamentaria` SHALL omitir a etapa do gráfico e exibir uma nota com o título da etapa e o `motivo_indisponivel`.
6. WHILE a Fonte_Dados do ano é `despesa_sof`, THE Bloco `execucao_orcamentaria` SHALL omitir as etapas Congelado e Saldo quando o `total` dessas etapas é `null`.
7. WHERE `visual` é `barras`, THE Bloco `execucao_orcamentaria` SHALL exibir as etapas em um Componente_EChart de barras.
8. WHERE `visual` é `funil`, THE Bloco `execucao_orcamentaria` SHALL exibir as etapas como barras horizontais dispostas de cima para baixo na ordem do critério 4, desenhadas com `BarChart`, sem módulo ECharts além dos listados no Requirement 8, critério 2.
9. WHILE a Fonte_Dados do ano é `dotacao`, THE Bloco `composicao_grupo` SHALL exibir, em um Componente_EChart de rosca, os valores `atividades`, `folha` e `emendas` da `quebra` do Cartao_Kpi correspondente à `metrica`.
10. WHILE a Fonte_Dados do ano é `despesa_sof`, THE Bloco `composicao_grupo` SHALL exibir o `motivo_sem_quebra` devolvido por `/v1/dashboard/kpis` no lugar do gráfico.
11. THE Bloco `execucao_orgao` SHALL exibir, em um Componente_EChart de barras agrupadas, os valores `atualizado`, `empenhado` e `pago` de cada item de `por_orgao` de `/v1/dashboard/kpis`, identificando o órgão por `desc_orgao` ou, na ausência, por `cod_orgao`.
12. THE Bloco `mapa_pas` SHALL exibir, em um Componente_EChart de treemap, os itens de `projetos_atividades` de `/v1/dashboard/dotacoes-arvore`, um retângulo por projeto/atividade (PA), com área proporcional ao `orcado_atualizado` e cor definida pela temática de `pautaDe`.
13. THE Bloco `mapa_pas` SHALL exibir o rótulo "classificação provisória" junto da legenda de temáticas.
14. THE Bloco `mapa_pas` SHALL exibir, na dica de cada PA, `desc_projeto_atividade`, `orcado_atualizado`, `empenhado`, `liquidado`, `pago` e `percentual_execucao`, formatados por `formatBRL` e `formatPercent`.
15. WHEN `orgaos` tem exatamente um código, THE Bloco `mapa_pas` SHALL passar esse código como órgão a `pautaDe`, e WHEN `orgaos` não tem exatamente um código, THE Bloco `mapa_pas` SHALL passar `null`.
16. WHEN a resposta de `/v1/dashboard/dotacoes-arvore` tem `disponivel` igual a `false`, THE Bloco `mapa_pas` SHALL exibir o aviso "O ano selecionado não tem dotação detalhada" e o `motivo` devolvido pela API no lugar do treemap.
17. THE Bloco `ranking_fornecedores` SHALL exibir, em um Componente_EChart de barras horizontais, o `nome` e o valor da Metrica de cada fornecedor.
18. WHEN um item de fornecedor tem `folha_pagamento` verdadeiro, THE Bloco `ranking_fornecedores` SHALL exibir o selo "Folha de pagamento" junto do `nome`.
19. WHEN um item de fornecedor tem `pessoa_fisica` verdadeiro, THE Bloco `ranking_fornecedores` SHALL exibir o `nome` devolvido pela API, que identifica o grupo único "CPF protegido (LGPD)", e omitir o CNPJ.
20. THE Bloco `elementos_despesa` SHALL exibir, em um Componente_EChart de barras horizontais, a `desc_elemento` e a `quantidade_empenhos` dos 20 primeiros itens de `tags`, na ordem devolvida pela API.
21. IF todos os itens de `tags` têm `cod_elemento` igual a "-1", THEN THE Bloco `elementos_despesa` SHALL exibir o aviso "Elemento de despesa não informado nos empenhos deste ano (caso comum em 2021–2025)".
22. THE Bloco `evolucao_anual` SHALL exibir, em um Componente_EChart, uma barra de `atualizado` e uma barra de `empenhado` por ano, em ordem crescente de ano, e uma linha de percentual de execução em eixo secundário.
23. THE Bloco `evolucao_anual` SHALL calcular o percentual de execução de cada ano como a razão entre o `empenhado` e o `atualizado` devolvidos pela API para esse ano, convertidos por `paraNumero`, apenas para exibição com `formatPercent`.
24. WHEN a Evolução Anual inclui anos com Fonte_Dados `despesa_sof` e anos com Fonte_Dados `dotacao`, THE Bloco `evolucao_anual` SHALL exibir o aviso "A fonte muda de despesa_sof (2021–2025) para dotacao (2026): os valores podem não ser diretamente comparáveis".
25. THE Bloco `evolucao_anual` SHALL exibir, na dica de cada ano, a Fonte_Dados e a competência (mês e ano) consultada.
26. IF o `total` de `atualizado` ou `empenhado` de um ano é `null`, THEN THE Bloco `evolucao_anual` SHALL deixar o ponto desse ano sem barra e sem linha e exibir "—" na tabela do ano.

### Requirement 7: Isolamento de falhas

**User Story:** As a analista, I want que o erro de um bloco não derrube o relatório, so that os demais gráficos continuem visíveis.

#### Acceptance Criteria

1. IF a consulta de um Bloco falha, THEN THE Modulo_Relatorios SHALL exibir o Componente_Erro somente no cartão desse Bloco e manter os demais Blocos exibidos.
2. IF a consulta de um ano da Evolução Anual falha, THEN THE Modulo_Relatorios SHALL exibir o Componente_Erro no Bloco `evolucao_anual` e não desenhar pontos parciais.
3. IF uma requisição compartilhada por dois ou mais Blocos falha, THEN THE Modulo_Relatorios SHALL exibir o Componente_Erro em cada Bloco que depende dessa requisição e manter exibidos os Blocos que não dependem dela.
4. IF a renderização de um Bloco lança uma exceção, THEN THE Modulo_Relatorios SHALL exibir uma mensagem de falha somente no cartão desse Bloco e manter os demais Blocos exibidos.
5. WHILE um Bloco exibe o Componente_Erro, THE Visualizador SHALL omitir o botão "Baixar PNG" desse Bloco.

### Requirement 8: Gráficos com Apache ECharts modular

**User Story:** As a analista, I want gráficos legíveis, consistentes e leves, so that eu apresente os dados do relatório com clareza e sem sobrecarregar a máquina.

#### Acceptance Criteria

1. THE Projeto SHALL declarar `echarts` como única dependência nova em `front-end-next/package.json`, sem `echarts-for-react`, `vitest` nem `fast-check`, e manter `recharts`.
2. THE Componente_EChart SHALL importar de `echarts/core` somente `BarChart`, `PieChart`, `LineChart`, `TreemapChart`, `TooltipComponent`, `LegendComponent`, `GridComponent`, `TitleComponent` e `CanvasRenderer`, e de `echarts/features` somente `LegacyGridContainLabel` (necessário para o `grid.containLabel` do critério 18 na versão 6 do ECharts), sem importar o pacote `echarts` completo.
3. THE Componente_EChart SHALL ser um componente cliente ('use client') em `components/EChart.tsx` e criar a instância ECharts somente no navegador, depois da montagem.
4. WHEN o tamanho do contêiner do gráfico muda, THE Componente_EChart SHALL redimensionar a instância ECharts por meio de `ResizeObserver`.
5. WHEN as opções de um Componente_EChart mudam, THE Componente_EChart SHALL aplicar as opções à instância existente com `setOption(..., { notMerge: true })`, sem criar outra instância.
6. WHEN o Componente_EChart é desmontado, THE Componente_EChart SHALL chamar `dispose()` na instância e desconectar o `ResizeObserver`.
7. THE Componente_EChart SHALL expor um método ou callback que exporta o gráfico como PNG com fundo branco e `pixelRatio` igual a 2.
8. THE Modulo_Relatorios SHALL carregar o código do ECharts somente nas rotas `/relatorios` e `/relatorios/ver`, sem incluí-lo nos pacotes das demais rotas.
9. THE Modulo_Relatorios SHALL converter strings de dinheiro em número com `paraNumero`, somente para posicionar elementos do gráfico.
10. THE Modulo_Relatorios SHALL exibir nas dicas (tooltips) o valor original da API formatado por `formatBRL`, e nos eixos de valor o valor formatado por `formatBRL` a partir do número do eixo convertido em texto.
11. THE Modulo_Relatorios SHALL exibir percentuais com `formatPercent`, recebendo pontos percentuais.
12. THE Modulo_Relatorios SHALL calcular o percentual de cada fatia da rosca como a razão entre o valor da fatia e o `total` do mesmo Cartao_Kpi, ambos convertidos por `paraNumero`, sem somar dinheiro para formar o total exibido.
13. THE Componente_EChart SHALL ter um nome acessível (`aria-label`) que descreve o tipo do gráfico e a Metrica exibida.
14. THE Modulo_Relatorios SHALL fornecer, junto de cada gráfico, uma Tabela_Apoio com os mesmos valores, dentro de um elemento `<details>` nativo com `<summary>Ver dados em tabela</summary>`, sem o atributo `open` (fechado por padrão), para leitura sem o gráfico.
15. WHERE o `prefers-reduced-motion` do navegador está ativo, THE Componente_EChart SHALL desabilitar a animação.
16. WHEN a série de um gráfico não tem valores numéricos, THE Modulo_Relatorios SHALL exibir a mensagem "Sem dados para exibir" no lugar do gráfico.
17. WHEN o usuário expande o `<details>` da Tabela_Apoio, THE Modulo_Relatorios SHALL exibir a tabela completa, acessível por teclado (tecla Enter ou Espaço no `<summary>`) e por leitor de tela, sem expandi-la durante a impressão da página.
18. THE Modulo_Relatorios SHALL definir `grid: { containLabel: true }` na opção de todo gráfico cartesiano (`BarChart` e `LineChart`), de modo que rótulos de eixo formatados por `formatBRL`, como "R$ 800.000.000,00", não sejam cortados na borda do contêiner.

### Requirement 9: Geração do link compartilhável

**User Story:** As a analista, I want gerar um link próprio que reproduz meu relatório, so that eu o envie a colegas sem criar arquivos.

#### Acceptance Criteria

1. WHEN o usuário aciona "Gerar link compartilhável" e o Relatorio_Spec é válido, THE Construtor SHALL serializar o Relatorio_Spec em JSON, comprimi-lo, codificá-lo em base64url e montar o Link_Compartilhavel com o parâmetro `r`.
2. THE Codec_Url SHALL comprimir o JSON com `CompressionStream('deflate-raw')` do navegador, sem biblioteca externa de compressão.
3. IF `CompressionStream` não está disponível no navegador, THEN THE Codec_Url SHALL codificar o JSON em base64url sem compressão.
4. THE Codec_Url SHALL identificar no próprio valor de `r` se o conteúdo está comprimido ou em base64url puro, para que a leitura escolha a decodificação correta.
5. WHEN o Link_Compartilhavel é gerado, THE Construtor SHALL exibir o link em um campo somente leitura e oferecer as ações "Copiar link" e "Abrir em nova aba".
6. WHEN o usuário aciona "Copiar link", THE Construtor SHALL copiar o link para a área de transferência e confirmar a cópia com uma mensagem.
7. IF a cópia para a área de transferência falha, THEN THE Construtor SHALL manter o link selecionável no campo e exibir a mensagem "Não foi possível copiar. Selecione o link e copie manualmente".
8. WHEN o usuário aciona "Abrir em nova aba", THE Construtor SHALL abrir o Link_Compartilhavel em uma nova aba sem acesso da nova aba ao `window.opener`.
9. IF o Relatorio_Spec tem mais de 12 Blocos, THEN THE Construtor SHALL bloquear "Gerar link compartilhável" e avisar que o máximo é 12 Blocos.
10. IF a URL completa do Link_Compartilhavel excede 4.000 caracteres, THEN THE Construtor SHALL bloquear "Gerar link compartilhável" e avisar o tamanho gerado e o máximo de 4.000 caracteres.
11. IF o `titulo` do relatório ou de um Bloco, o `subtitulo` ou o `texto` de um Bloco excede 120, 120, 200 ou 2.000 caracteres, respectivamente, THEN THE Construtor SHALL bloquear "Gerar link compartilhável" e identificar o campo com o excesso.
12. WHILE o Relatorio_Spec tem 10 ou mais Blocos ou a URL completa do Link_Compartilhavel tem 3.600 ou mais caracteres, THE Construtor SHALL exibir o uso atual e o máximo de Blocos e de caracteres.
13. WHEN o mesmo Relatorio_Spec é serializado duas vezes, THE Codec_Url SHALL produzir o mesmo valor de `r`.
14. THE Link_Compartilhavel SHALL conter somente o Relatorio_Spec, sem token, credencial, CPF nem dado devolvido pela API.

### Requirement 10: Leitura e validação estrita do link

**User Story:** As a destinatário do link, I want ver o relatório fielmente ou receber um aviso claro de que o link não vale, so that eu não veja dados corrompidos ou adulterados.

#### Acceptance Criteria

1. WHEN o Visualizador recebe o parâmetro `r`, THE Visualizador SHALL decodificar o valor, interpretar o JSON e aplicar a Validacao_Estrita antes de qualquer chamada à API.
2. IF o parâmetro `r` está ausente ou vazio, THEN THE Visualizador SHALL exibir o aviso "Link inválido" e a ação "Abrir o construtor", sem chamar a API.
3. IF o valor de `r` está truncado, adulterado, não pode ser decodificado ou descomprimido, ou não é JSON válido, THEN THE Visualizador SHALL exibir o aviso "Link inválido" sem chamar a API e sem quebrar a página.
4. IF o Relatorio_Spec do link falha na Validacao_Estrita, THEN THE Visualizador SHALL exibir o aviso "Link inválido" sem chamar a API.
5. IF o Relatorio_Spec do link tem campo desconhecido em qualquer nível, THEN THE Validacao_Estrita SHALL rejeitar o Relatorio_Spec.
6. IF o Relatorio_Spec do link tem `v` diferente de 1, THEN THE Visualizador SHALL exibir o aviso "Versão do link não suportada" sem chamar a API.
7. IF a URL completa do link excede 4.000 caracteres, THEN THE Visualizador SHALL tratar o link como Link_Invalido.
8. IF o Relatorio_Spec do link excede qualquer um dos Limites_Relatorio, THEN THE Visualizador SHALL tratar o link como Link_Invalido.
9. IF o JSON descomprimido excede 32.768 bytes, THEN THE Codec_Url SHALL interromper a descompressão e o Visualizador SHALL tratar o link como Link_Invalido.
10. IF um Bloco do link tem `tipo` fora do Catalogo_Blocos, ou `visual`, `metrica` ou `limite` fora dos valores permitidos do tipo, THEN THE Validacao_Estrita SHALL rejeitar o Relatorio_Spec.
11. IF `ano` não é inteiro entre 2000 e 2100, `mes` não é `null` nem inteiro de 1 a 12, ou `orgaos` não é lista de textos, THEN THE Validacao_Estrita SHALL rejeitar o Relatorio_Spec.
12. IF um elemento de `orgaos` não é um texto de 1 a 20 caracteres, ou `orgaos` repete um `cod_orgao`, THEN THE Validacao_Estrita SHALL rejeitar o Relatorio_Spec.
13. THE Visualizador SHALL exibir `titulo`, `subtitulo` e os textos dos Blocos como texto React, sem `dangerouslySetInnerHTML` e sem interpretar HTML ou Markdown.
14. WHEN o Relatorio_Spec do link passa na Validacao_Estrita, THE Visualizador SHALL renderizar os Blocos na ordem de `blocos`.
15. FOR ALL Relatorio_Spec válidos, THE Modulo_Relatorios SHALL produzir um Relatorio_Spec igual ao original ao serializar, comprimir, codificar, decodificar, descomprimir e validar (propriedade de ida e volta), com e sem `CompressionStream`.

### Requirement 11: Visualizador limpo e edição de cópia

**User Story:** As a destinatário do link, I want ler o relatório de forma limpa, baixar gráficos, imprimir e editar uma cópia, so that eu use o relatório sem alterar o original.

#### Acceptance Criteria

1. THE Visualizador SHALL exibir um cabeçalho com `titulo`, `subtitulo` e o Selo_Competencia acima dos Blocos.
2. THE Selo_Competencia SHALL exibir o mês e o ano da competência, a Fonte_Dados e, quando a fonte é `dotacao`, a data de extração da fonte (`data_extracao_fonte`), obtidos de `/v1/dashboard/filtros`.
3. THE Visualizador SHALL exibir o Recorte_Global (ano, mês quando existir e órgãos selecionados) no cabeçalho.
4. THE Visualizador SHALL exibir os Blocos de gráfico em uma grade de gráficos interativos (dicas, legenda e destaque ao passar o mouse).
5. THE Visualizador SHALL omitir controles de edição de Blocos e do Recorte_Global.
6. THE Visualizador SHALL exibir o botão "Baixar PNG" em cada Bloco que contém um Componente_EChart com dados.
7. WHEN o usuário aciona "Baixar PNG", THE Visualizador SHALL baixar um arquivo PNG do gráfico do Bloco, com fundo branco e `pixelRatio` igual a 2.
8. THE Visualizador SHALL exibir o botão "Imprimir / Salvar PDF" e nenhuma outra ação de impressão.
9. WHEN o usuário aciona "Imprimir / Salvar PDF", THE Visualizador SHALL abrir o diálogo de impressão do navegador.
10. WHILE o navegador imprime a página, THE Visualizador SHALL ocultar o Menu_Principal, o rodapé e os botões de ação por meio de `@media print`.
11. WHILE o navegador imprime a página, THE Visualizador SHALL evitar quebra de página dentro do cartão de cada gráfico.
12. THE Visualizador SHALL exibir o botão "Editar uma cópia" quando o Relatorio_Spec do link é válido.
13. WHEN o usuário aciona "Editar uma cópia", THE Visualizador SHALL abrir `/relatorios` com o mesmo parâmetro `r`, e THE Construtor SHALL abrir com o mesmo estado do relatório.
14. WHEN o Construtor é aberto com o parâmetro `r` válido, THE Construtor SHALL carregar o Relatorio_Spec do link, mesmo que exista um Rascunho.
15. IF o parâmetro `r` do Construtor é inválido, THEN THE Construtor SHALL exibir o aviso "Link inválido" e abrir com o Relatorio_Spec inicial do Requirement 2, critério 5, sem restaurar o Rascunho.

### Requirement 12: Rascunho em localStorage

**User Story:** As a analista, I want que o construtor lembre meu último relatório, so that eu retome o trabalho depois de fechar a página.

#### Acceptance Criteria

1. WHEN o usuário edita o Relatorio_Spec no Construtor, THE Construtor SHALL gravar o Relatorio_Spec serializado como Rascunho em `localStorage`.
2. WHEN o Construtor é aberto sem o parâmetro `r`, THE Construtor SHALL restaurar o Rascunho depois de aplicar a Validacao_Estrita e os Limites_Relatorio.
3. IF o Rascunho falha na Validacao_Estrita ou excede qualquer um dos Limites_Relatorio, THEN THE Construtor SHALL descartar o Rascunho, removê-lo de `localStorage` e abrir com o Relatorio_Spec inicial do Requirement 2, critério 5.
4. WHEN o Construtor é aberto com o parâmetro `r` válido, THE Construtor SHALL manter o Rascunho anterior intacto até a primeira edição do usuário.
5. WHEN o usuário faz a primeira edição depois de o Construtor carregar o Relatorio_Spec de `r`, THE Construtor SHALL substituir o Rascunho pelo Relatorio_Spec editado.
6. IF o `localStorage` está indisponível ou a gravação falha, THEN THE Construtor SHALL continuar funcionando sem Rascunho e exibir a mensagem "Não foi possível salvar o rascunho neste navegador".
7. WHEN o usuário aciona "Novo relatório" e confirma, THE Construtor SHALL substituir o Rascunho pelo Relatorio_Spec inicial.
8. THE Construtor SHALL ler o `localStorage` somente no navegador, depois da montagem, sem causar divergência de hidratação.
9. THE Rascunho SHALL conter somente o Relatorio_Spec, sem dado devolvido pela API.

### Requirement 13: Restrições de dados, segurança e privacidade

**User Story:** As a responsável pelo painel, I want que os relatórios respeitem as regras de dinheiro e LGPD, so that o módulo não exponha dados pessoais nem calcule valores indevidamente.

#### Acceptance Criteria

1. THE Modulo_Relatorios SHALL emitir somente requisições com o método GET.
2. THE Modulo_Relatorios SHALL chamar somente caminhos sob `/api/smdhc/*`, sem usar `NEXT_PUBLIC_API_URL` nem URL absoluta da API.
3. THE Modulo_Relatorios SHALL exibir valores monetários com `formatBRL`, mostrando "—" para `null`.
4. THE Modulo_Relatorios SHALL manter os valores monetários como string até a formatação e a conversão por `paraNumero`, e nunca somar nem subtrair valores monetários no navegador.
5. THE Modulo_Relatorios SHALL usar somente os campos exatos de `lib/api-types.ts` e `schema.openapi.json` para ler as respostas da API.
6. THE Modulo_Relatorios SHALL exibir o credor pelo campo `nome` devolvido pela API e o CNPJ pelo campo `cnpj`, sem montar nem exibir CPF.
7. THE Modulo_Relatorios SHALL inserir `titulo`, `subtitulo`, textos dos Blocos e textos da API no DOM como texto React, sem `dangerouslySetInnerHTML`.
8. THE Modulo_Relatorios SHALL omitir do Link_Compartilhavel e do Rascunho qualquer valor devolvido pela API.
9. THE Modulo_Relatorios SHALL reutilizar `ErroApi`, `useApi`, `pautaDe`, `formatBRL`, `formatPercent` e `paraNumero` existentes, sem duplicar a lógica.

### Requirement 14: Escopo de alterações e dependências

**User Story:** As a mantenedor do Projeto, I want que a entrega fique restrita ao front-end e à dependência combinada, so that o back-end, os contratos e os testes existentes permaneçam intactos.

#### Acceptance Criteria

1. THE Projeto SHALL conter as alterações do módulo somente em `front-end-next/` e em `.kiro/specs/relatorios-customizaveis/`.
2. THE Executor SHALL instalar apenas o pacote `echarts`, sem outra dependência nova em `dependencies` ou `devDependencies`.
3. THE Projeto SHALL manter inalterados o diretório `src/`, o diretório `tests/`, `front-end-next/schema.openapi.json` e `front-end-next/lib/api-types.ts`.
4. THE Executor SHALL trabalhar direto na branch `dev`, sem criar branch, sem commit e sem push.
5. THE Executor SHALL ler `front-end-next/AGENTS.md` e os guias relevantes de `front-end-next/node_modules/next/dist/docs/` antes de alterar o front-end, incluindo `useSearchParams` com `Suspense`.
6. THE Modulo_Relatorios SHALL manter o `recharts` instalado e as telas que o usam sem alteração de comportamento.
7. THE Modulo_Relatorios SHALL seguir o Next 16.4.0, o React 19.3.0, o Tailwind 4 e o TypeScript 5 do Projeto, com as convenções de `front-end-next/AGENTS.md`.

### Requirement 15: Verificação e teste manual

**User Story:** As a mantenedor do Projeto, I want critérios objetivos de conclusão, so that eu confirme que o módulo compila, passa no lint e funciona nas rotas reais.

#### Acceptance Criteria

1. WHEN a Verificacao_Front executa `npx tsc --noEmit`, THE Projeto SHALL terminar sem erros de tipo.
2. WHEN a Verificacao_Front executa `npm run lint`, THE Projeto SHALL terminar com 0 erros.
3. WHEN a Verificacao_Front executa `npm run build`, THE Projeto SHALL terminar com sucesso e gerar as rotas `/relatorios` e `/relatorios/ver` na saída do build.
4. THE Executor SHALL executar `npx tsc --noEmit`, `npm run lint` e `npm run build` um de cada vez, cada um com `NODE_OPTIONS=--max-old-space-size=700`, por causa dos 912 MB de RAM da EC2.
5. THE Executor SHALL evitar `npm run dev` em todas as etapas.
6. WHEN o Executor faz o Teste_HTTP ou a Conferencia_Visual, THE Executor SHALL iniciar a API em `127.0.0.1:8000` e o Next com `npm run start -- -p 3000` depois do build.
7. WHEN o Teste_HTTP é feito, THE Executor SHALL conferir com `curl` que `/relatorios` e `/relatorios/ver` respondem com status 200 e sem a mensagem "Application error" no corpo, e que `/relatorios/ver` também responde com status 200 sem o parâmetro `r`, com um `r` válido gerado pelo Codec_Url e com um `r` inválido.
8. WHEN a Conferencia_Visual é feita, THE Executor SHALL montar um relatório com ao menos um Bloco de cada um dos nove tipos do Catalogo_Blocos, gerar o Link_Compartilhavel, abri-lo em `/relatorios/ver` e conferir que os valores coincidem com os de `/` e `/fornecedores`.
9. WHEN a Conferencia_Visual é feita, THE Executor SHALL conferir no Visualizador o "Baixar PNG", o "Imprimir / Salvar PDF" (visualização de impressão sem navegação, sem quebra dentro de gráficos e com a Tabela_Apoio fechada), o "Editar uma cópia" e a abertura da Tabela_Apoio por teclado.
10. WHEN a Conferencia_Visual é feita, THE Executor SHALL conferir o isolamento de falhas, fazendo um Bloco falhar sem afetar os demais.
11. WHEN a Conferencia_Visual é feita, THE Executor SHALL conferir os casos de Link_Invalido: `r` ausente, `r` truncado, `r` adulterado, JSON com campo desconhecido, `v` diferente de 1, mais de 12 Blocos e URL acima de 4.000 caracteres.
12. WHEN a Conferencia_Visual é feita, THE Executor SHALL conferir o Rascunho: restaurar sem `r`, preferir `r` válido e descartar um valor inválido de `localStorage`.
13. WHEN a Conferencia_Visual é feita, THE Executor SHALL conferir a ida e volta do Relatorio_Spec com `CompressionStream` e com o caminho de base64url puro.
14. WHEN o Teste_HTTP termina, THE Executor SHALL encerrar os processos da API e do Next iniciados para o teste e confirmar que as portas 8000 e 3000 ficaram livres.
15. THE Executor SHALL registrar no relatório final qualquer verificação que não pôde ser executada e o motivo.
16. WHEN o Teste_HTTP consulta a API real, THE Executor SHALL emitir somente requisições GET, por meio do proxy `/api/smdhc/*`, às quatro rotas de `/v1/dashboard/` consumidas pelo módulo (`filtros`, `kpis`, `dotacoes-arvore` e `fornecedores`), e conferir status 200 e JSON válido em cada uma.
17. IF a Conferencia_Visual não foi feita pelo usuário no navegador, THEN THE Executor SHALL registrá-la como PENDENTE, sem marcá-la como concluída, e informar que o usuário deve fazê-la antes do commit.
18. WHEN a Conferencia_Visual é feita, THE Executor SHALL conferir que o Construtor bloqueia "Gerar link compartilhável" e exibe o aviso do Requirement 16 para um texto com 11 dígitos seguidos e para um texto com CPF pontuado.

### Requirement 16: Bloqueio de CPF em textos digitados

**User Story:** As a responsável pelo painel, I want evitar que um CPF digitado em texto livre vá para um link compartilhável, so that o relatório respeite a regra comum de nunca exibir CPF.

#### Acceptance Criteria

1. THE Construtor SHALL verificar o `titulo` e o `subtitulo` do Relatorio_Spec e o `titulo` e o `texto` de cada Bloco `texto_analise` em busca de CPF, entendido como uma sequência de 11 dígitos seguidos (`/\d{11}/`) ou um CPF pontuado no formato `/\d{3}\.\d{3}\.\d{3}-\d{2}/`.
2. IF um texto verificado contém uma sequência de 11 dígitos seguidos, THEN THE Construtor SHALL exibir o aviso "O texto parece conter um CPF. Remova antes de compartilhar" e bloquear "Gerar link compartilhável".
3. IF um texto verificado contém um CPF pontuado no formato `/\d{3}\.\d{3}\.\d{3}-\d{2}/`, THEN THE Construtor SHALL exibir o aviso "O texto parece conter um CPF. Remova antes de compartilhar" e bloquear "Gerar link compartilhável".
4. WHEN nenhum texto verificado contém CPF, THE Construtor SHALL permitir "Gerar link compartilhável", sujeito aos demais critérios do Requirement 9.
