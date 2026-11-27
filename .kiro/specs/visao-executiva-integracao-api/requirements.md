# Requirements Document

## Introduction

Esta especificação cobre a integração da tela Visão Executiva (`front-end-next/features/VisaoExecutiva.tsx`) com dados reais, por três rotas somente leitura da API FastAPI: `GET /v1/dashboard/filtros`, `GET /v1/dashboard/kpis` e `GET /v1/dashboard/dotacoes-arvore`. Cobre também os ajustes em `front-end-next/lib/api.ts`, `front-end-next/lib/mappers.ts` e `front-end-next/hooks/useDotacoes.ts`. Corresponde à etapa 5 de `.agents/tasks/plano-integracao-front-end/plano-revisado.md`, e as decisões abaixo já estão implementadas.

No back-end, as rotas ficam em `src/smdhc_etl/api/rotas/dashboard.py`, as regras e os DTOs em `src/smdhc_etl/services/dashboard.py` e as consultas em `src/smdhc_etl/db/repositorios/dashboard.py`. Os três módulos são ligados em `bootstrap.criar_contexto_api`, `api/dependencias.py` e `api/app.py`. Os testes de contrato ficam em `tests/contrato/test_dashboard.py`.

Esta versão substitui as premissas da versão anterior, que previa filtro de snapshot, órgão por `sigla_orgao`, "Ver por órgão" em `/v1/execucao_orgao`, plano B em `/v1/execucao_anual`, temática vinda da API e exportação CSV obrigatória.

### Regra de fonte por ano

A fonte de cada ano vem dos dados, não de um ano fixo no código.

| Fonte | Quando se aplica | O que a tela mostra |
|---|---|---|
| `dotacao` | O ano tem linhas em `api_smdhc.vw_dotacao_atual` (dotação do PAINEL). A view guarda uma competência por ano. | Oito cartões com a quebra Atividades, Folha e Emendas; árvore PA → natureza; "Ver por órgão"; filtros de temática e de PA. Sem filtro de mês. |
| `despesa_sof` | O ano não tem linhas em `vw_dotacao_atual` e tem linhas em `api_smdhc.vw_despesa_sof` (API-SOF, totais por órgão e mês). | Seis cartões com valor, sem quebra; "Ver por órgão"; mês obrigatório. Sem árvore e sem filtros de temática e de PA. |

### Estado dos dados (banco de referência de 24 e 25/11/2026)

- `vw_dotacao_atual` tem 309 dotações, todas da competência 11/2026, extraída em 17/11/2026, nos órgãos `08`, `34`, `78` e `90`. Hoje só 2026 usa a fonte `dotacao`.
- `vw_despesa_sof` tem uma linha por órgão e mês. Os anos de 2021 a 2025 usam a fonte `despesa_sof`. A view também tem 11 meses de 2026, mas 2026 usa a fonte `dotacao`.
- `sigla_orgao` é nula em todas as views. O órgão é identificado por `cod_orgao` e exibido por `desc_orgao`. `vw_despesa_sof` não tem `desc_orgao`; o nome vem de `vw_catalogo_orgao_unidade` (`ano_exercicio`, `cod_orgao`).
- Na API-SOF, congelado e reservado têm outro significado, e não há saldo de dotação. Por isso, na fonte `despesa_sof`, os cartões Congelado e Saldo de Dotação ficam sem valor.
- Não existe temática no banco. `vw_execucao_anual` está vazia e não é usada.
- Há descrição de PA de emenda com o CPF do proponente. A API devolve esse texto com "[CPF protegido]".

### Decisões

1. A tela usa só as rotas `/v1/dashboard/*`. Não usa `/v1/execucao_orgao`, `/v1/dotacao_atual` nem `/v1/execucao_anual`.
2. Não há filtro de snapshot. Na fonte `dotacao`, a tela mostra a competência e a data de extração.
3. "Ver por órgão" usa `por_orgao` da resposta de `/v1/dashboard/kpis`, nas duas fontes.
4. A temática de cada PA é uma classificação provisória, calculada no navegador por `pautaDe` e `pautaPorNome` sobre os PAs reais. As regras de `pautaDe` que citavam siglas usam `cod_orgao`: FMID = `08`, FAASP = `78` e FUMCAD = `90`.
5. O botão "Exportar Dados" fica visível e desabilitado. A exportação CSV é polimento futuro.
6. O navegador só fala com o Next, em `/api/smdhc/*`, e o Next repassa as chamadas para a API pelos `rewrites` de `next.config.ts`. Não há CORS, e o projeto não define `NEXT_PUBLIC_API_URL`; `lib/api.ts` usa `/api/smdhc` quando ela não existe.
7. Somas e diferenças de dinheiro ficam no back-end, em `Decimal`. O navegador só formata (`null` vira "—") e calcula percentuais apenas para exibição.
8. `getSnapshots` continua exportada por `lib/api.ts`, porque `AnaliseTemporal.tsx` e `DotacaoDetalhe.tsx` a importam. Esta especificação não muda essas duas telas.

### Fora do escopo

- Exportação CSV das dotações.
- Filtro de snapshot e comparação entre competências.
- Temática gravada no banco.
- Integração de `AnaliseTemporal.tsx` e `DotacaoDetalhe.tsx`.
- Testes automatizados no front-end. O `package.json` de `front-end-next` não tem executor de testes; a verificação do front é `tsc`, `build`, `lint` e conferência manual com a API no ar (Requirement 22).

## Glossary

- **API_Backend**: Aplicação FastAPI do pacote `smdhc_etl` (`src/smdhc_etl/api/app.py`), servida em `127.0.0.1:8000` por `smdhc-etl api servir`.
- **API_Dashboard**: Rotas `GET /v1/dashboard/filtros`, `GET /v1/dashboard/kpis` e `GET /v1/dashboard/dotacoes-arvore` da API_Backend, com o serviço `ServicoDashboardPadrao` e o repositório `RepositorioDashboardPsycopg`.
- **Back_End**: Pacote Python `smdhc_etl` (`src/`) e seus testes (`tests/`).
- **Front_End**: Projeto Next.js em `front-end-next/`.
- **Proxy_Next**: Reescritas (`rewrites`) de `front-end-next/next.config.ts` que repassam `/api/smdhc/v1/:path*` para a API_Backend.
- **Cliente_API**: Funções de `front-end-next/lib/api.ts` que chamam a API_Backend (`request`, `consultaDashboard`, `getFiltrosDashboard`, `getKpisDashboard` e `getArvoreDotacoes`).
- **ApiError**: Classe de erro do Cliente_API com `status`, `title`, `detail` e `erros`.
- **Mapper**: Funções de `front-end-next/lib/mappers.ts` que convertem respostas da API_Dashboard em modelos de exibição (`mapearCartoes`, `mapearArvore`, `temasDoProjeto` e `statusDaExecucao`).
- **Formatador**: Funções de `front-end-next/lib/decimal.ts` (`formatBRL`, `formatPercent` e `paraNumero`).
- **Hook_Dotacoes**: Hook `useDotacoes` em `front-end-next/hooks/useDotacoes.ts`.
- **Visao_Executiva**: Componente `VisaoExecutiva` em `front-end-next/features/VisaoExecutiva.tsx`, que compõe a tela.
- **Painel_Filtros**: Componente `FilterPanel`, com as opções de órgão, ano e mês e o resumo recolhido.
- **Painel_Tematicas**: Componente `ThematicFilterPanel`, com as opções de temática e de PA.
- **Painel_KPIs**: Componente `KpiPanel`, com os Cartao_KPI, o texto da regra de classificação e a Tabela_Orgaos.
- **Cartao_KPI**: Componente `KpiCard`, que mostra um item de `cartoes` da resposta de `/kpis`.
- **Tabela_Orgaos**: Tabela exibida por "Ver por órgão" (componente `TabelaOrgaos`).
- **Tabela_Dotacoes**: Seção "Dotações Orçamentárias" (componente `DotacoesCard`), com a árvore PA → Natureza.
- **Botao_Exportar**: Botão "Exportar Dados" da Tabela_Dotacoes.
- **Componente_Erro**: Componente `ErroApi` em `front-end-next/components/ErroApi.tsx`.
- **Fonte**: Origem dos valores de um ano: `dotacao` ou `despesa_sof` (Requirement 1).
- **Competencia**: Ano e mês (`ano_execucao`, `mes_referencia`) usados no cálculo. Na Fonte `dotacao`, inclui `data_extracao_fonte`.
- **Estado_Filtros**: Seleções mantidas em Visao_Executiva: ano (um valor), mês (um valor), órgãos, temáticas e PAs (listas). Lista vazia significa "Todos".
- **Filtros_Ativos**: Seleções efetivas do Estado_Filtros, depois de descartados os valores que não existem nas opções do ano, convertidas nos parâmetros `ano_execucao`, `mes_referencia`, `cod_orgao` e `cod_projeto_atividade`.
- **Orgao**: Órgão orçamentário, identificado por `cod_orgao` e exibido por `desc_orgao`.
- **PA**: Projeto/atividade, identificado por `cod_projeto_atividade` e descrito por `desc_projeto_atividade`.
- **Natureza**: Natureza de despesa (`cod_cta_desp_sof`, `desc_natureza`), nível filho do PA na Tabela_Dotacoes.
- **Regra_Classificacao**: Regra 2a da quebra dos cartões: Emendas se `is_emenda_parlamentar` é verdadeiro; senão Folha se `cod_grupo` é `'1'` (Pessoal e Encargos Sociais); senão Atividades.
- **Chave_Classificacao_SOF**: Colunas de classificação de `vw_despesa_sof`: `chave_comum_sof`, `cod_empresa`, `cod_unidade`, `cod_funcao`, `cod_subfuncao`, `cod_programa`, `cod_projeto_atividade`, `cod_categoria`, `cod_grupo`, `cod_modalidade`, `cod_elemento` e `cod_fonte_recurso`. Hoje vêm todas nulas.
- **Tematica_Provisoria**: Temática de um PA calculada no navegador por `pautaDe` e `pautaPorNome`, exibida com o rótulo "classificação provisória".
- **Valor_Monetario**: Valor `NUMERIC` serializado como texto decimal com 2 casas (`"1234.50"`) ou `null`.
- **Status_Execucao**: Classificação de uma linha da Tabela_Dotacoes: `danger` (crítico), `warn` (atenção), `ok` ou `neutro`.
- **Problema_RFC9457**: Corpo de erro `application/problem+json` (RFC 9457) com `type`, `title`, `status`, `detail`, `instance` e, nos erros de validação, `erros` com itens `{loc, msg, type}`.
- **Skeleton**: Marcador visual de carregamento no espaço do conteúdo final.
- **Estado_Vazio**: Mensagem exibida quando a consulta termina sem registros, com a ação "Limpar filtros".
- **Banco_Referencia**: Banco configurado no `.env`, com os dados de 24 e 25/11/2026 descritos na Introduction.

## Requirements

### Requirement 1: Fonte de dados de cada ano

**User Story:** Como gestor, quero que cada ano use a fonte que tem dados para ele, para que a tela mostre a dotação detalhada onde ela existe e os totais da API-SOF nos demais anos.

#### Acceptance Criteria

1. WHEN um ano tem ao menos uma linha em `api_smdhc.vw_dotacao_atual`, THE API_Dashboard SHALL atribuir a Fonte `dotacao` a esse ano.
2. WHEN um ano não tem linha em `vw_dotacao_atual` e tem ao menos uma linha em `api_smdhc.vw_despesa_sof`, THE API_Dashboard SHALL atribuir a Fonte `despesa_sof` a esse ano.
3. THE API_Dashboard SHALL determinar a Fonte de cada ano pelas linhas presentes nas duas views no momento da requisição, sem lista de anos no código.
4. WHILE a Fonte do ano é `dotacao`, THE API_Dashboard SHALL calcular os valores na Competencia do ano em `vw_dotacao_atual` e, se houver mais de uma, na de maior `mes_referencia`.
5. WHILE a Fonte do ano é `despesa_sof`, THE API_Dashboard SHALL calcular os valores no mês informado em `mes_referencia`.
6. THE API_Dashboard SHALL identificar cada Orgao por `cod_orgao` e devolver o nome do Orgao em `desc_orgao`.
7. WHILE a Fonte do ano é `despesa_sof`, THE API_Dashboard SHALL obter `desc_orgao` em `api_smdhc.vw_catalogo_orgao_unidade`, na linha com `ano_exercicio` igual ao ano e o mesmo `cod_orgao`.

### Requirement 2: Opções de filtro em GET /v1/dashboard/filtros

**User Story:** Como analista, quero receber da API os anos e as opções de filtro de cada ano, para que eu só selecione valores que existem nos dados.

#### Acceptance Criteria

1. WHEN `GET /v1/dashboard/filtros` é chamado sem parâmetros, THE API_Dashboard SHALL devolver em `anos` um item por ano com linhas em `vw_dotacao_atual` ou em `vw_despesa_sof`, do ano mais recente para o mais antigo.
2. THE API_Dashboard SHALL devolver em cada item de `anos` os campos `ano_execucao`, `fonte`, `meses_disponiveis`, `competencia`, `orgaos` e `projetos_atividades`.
3. THE API_Dashboard SHALL devolver em `orgaos` um item por Orgao do ano, com `cod_orgao` e `desc_orgao`, em ordem de `cod_orgao`.
4. WHILE a Fonte do ano é `dotacao`, THE API_Dashboard SHALL devolver `competencia` com `ano_execucao`, `mes_referencia` e `data_extracao_fonte`, e `meses_disponiveis` nulo.
5. WHILE a Fonte do ano é `dotacao`, THE API_Dashboard SHALL devolver em `projetos_atividades` um item por PA com dotação no ano, com `cod_projeto_atividade`, `desc_projeto_atividade` e `cod_orgaos`, em ordem de `cod_projeto_atividade`.
6. THE API_Dashboard SHALL devolver em `cod_orgaos` os `cod_orgao` em que o PA tem dotação no ano, em ordem crescente.
7. WHILE a Fonte do ano é `despesa_sof`, THE API_Dashboard SHALL devolver em `meses_disponiveis` os meses do ano com linhas em `vw_despesa_sof`, em ordem crescente, e `competencia` e `projetos_atividades` nulos.

### Requirement 3: Resposta de GET /v1/dashboard/kpis

**User Story:** Como desenvolvedor do front-end, quero uma resposta de KPIs com a mesma estrutura nas duas Fontes, para que a tela monte os cartões e a tabela por órgão sem somar valores.

#### Acceptance Criteria

1. THE API_Dashboard SHALL aceitar em `GET /v1/dashboard/kpis` os parâmetros de consulta `ano_execucao` (obrigatório), `mes_referencia`, `cod_orgao` e `cod_projeto_atividade`.
2. WHEN `cod_orgao` ou `cod_projeto_atividade` aparece mais de uma vez na consulta, THE API_Dashboard SHALL filtrar pelo conjunto dos valores informados (`IN`).
3. WHEN `/kpis` recebe filtros válidos, THE API_Dashboard SHALL devolver os campos `fonte`, `competencia`, `regra_classificacao`, `motivo_sem_quebra`, `quantidade_registros`, `cartoes` e `por_orgao`.
4. THE API_Dashboard SHALL devolver em `cartoes` oito itens, com `chave` nesta ordem: `orcamento_inicial`, `congelado`, `disponivel`, `atualizado`, `empenhado`, `liquidado`, `pago` e `saldo`.
5. THE API_Dashboard SHALL devolver em `titulo`, na ordem dos cartões, "Orçamento Inicial", "Congelado", "Orçamento Disponível", "Orçamento Atualizado", "Empenhado", "Liquidado", "Pago" e "Saldo de Dotação".
6. THE API_Dashboard SHALL devolver em cada cartão os campos `chave`, `titulo`, `coluna_origem`, `total`, `quebra` e `motivo_indisponivel`.
7. THE API_Dashboard SHALL devolver em `por_orgao` uma linha por Orgao do recorte, em ordem de `cod_orgao` e com `cod_orgao` nulo no fim, com `cod_orgao`, `desc_orgao`, `quantidade_registros` e as métricas `orcamento_inicial`, `congelado`, `disponivel`, `atualizado`, `empenhado`, `liquidado`, `pago` e `saldo`.
8. FOR ALL respostas de `/kpis`, a soma de cada métrica com valor nas linhas de `por_orgao` SHALL ser igual ao `total` do cartão de mesma `chave`, no centavo, e a soma de `quantidade_registros` das linhas SHALL ser igual ao `quantidade_registros` da resposta (invariante).

### Requirement 4: KPIs na Fonte dotacao

**User Story:** Como gestor, quero os oito cartões do ano com dotação, com a quebra em Atividades, Folha e Emendas, para que eu veja quanto do orçamento vai para atividades, folha de pagamento e emendas parlamentares.

#### Acceptance Criteria

1. WHILE a Fonte do ano é `dotacao`, THE API_Dashboard SHALL calcular cada cartão pela soma de uma coluna de `vw_dotacao_atual`: `orcamento_inicial` de `vl_orcado_ano`, `congelado` de `vl_congelado_liquido`, `disponivel` de `vl_disponivel`, `atualizado` de `vl_orcado_atualizado`, `empenhado` de `vl_empenhado_liquido`, `liquidado` de `vl_liquidado`, `pago` de `vl_pago_exercicio` e `saldo` de `vl_saldo_dotacao`.
2. WHILE a Fonte do ano é `dotacao`, THE API_Dashboard SHALL devolver em `coluna_origem` de cada cartão o nome da coluna somada.
3. WHILE a Fonte do ano é `dotacao`, THE API_Dashboard SHALL classificar cada dotação em um único grupo pela Regra_Classificacao.
4. WHEN uma dotação tem `is_emenda_parlamentar` verdadeiro e `cod_grupo` igual a `'1'`, THE API_Dashboard SHALL classificar essa dotação como Emendas.
5. WHILE a Fonte do ano é `dotacao`, THE API_Dashboard SHALL devolver em cada cartão a `quebra` com `atividades`, `folha` e `emendas`.
6. FOR ALL recortes da Fonte `dotacao`, `atividades + folha + emendas` de cada cartão SHALL ser igual ao `total` do cartão, no centavo (invariante).
7. WHILE a Fonte do ano é `dotacao`, THE API_Dashboard SHALL devolver o texto da Regra_Classificacao em `regra_classificacao`, `motivo_sem_quebra` nulo e `motivo_indisponivel` nulo em todos os cartões.
8. WHILE a Fonte do ano é `dotacao`, THE API_Dashboard SHALL devolver em `quantidade_registros` o número de dotações somadas.
9. WHILE a Fonte do ano é `dotacao`, THE API_Dashboard SHALL devolver em `competencia` o ano, o mês e a `data_extracao_fonte` da Competencia de `vw_dotacao_atual`.
10. WHEN o recorte da Fonte `dotacao` não tem dotação, THE API_Dashboard SHALL devolver os oito cartões com `total` e quebra iguais a `"0.00"`, `quantidade_registros` igual a 0 e `por_orgao` vazio.
11. IF `mes_referencia` é informado para um ano da Fonte `dotacao`, THEN THE API_Dashboard SHALL responder HTTP 422 com Problema_RFC9457 e um item em `erros` com `loc` igual a `["query", "mes_referencia"]`.

### Requirement 5: KPIs na Fonte despesa_sof

**User Story:** Como gestor, quero os totais mensais da API-SOF nos anos sem dotação, para que eu acompanhe a execução dos anos anteriores.

#### Acceptance Criteria

1. WHILE a Fonte do ano é `despesa_sof`, THE API_Dashboard SHALL somar, por Orgao, as linhas de `vw_despesa_sof` do ano e do mês informados.
2. WHILE a Fonte do ano é `despesa_sof`, THE API_Dashboard SHALL calcular os cartões com valor pelas colunas de `vw_despesa_sof`: `orcamento_inicial` de `val_orcado_inicial`, `disponivel` de `val_disponivel`, `atualizado` de `val_orcado_atualizado`, `empenhado` de `val_empenhado_liquido`, `liquidado` de `val_liquidado` e `pago` de `val_pago_exercicio`.
3. WHILE a Fonte do ano é `despesa_sof`, THE API_Dashboard SHALL devolver os cartões `congelado` e `saldo` com `total` nulo, `coluna_origem` nula e `motivo_indisponivel` preenchido.
4. WHILE a Fonte do ano é `despesa_sof`, THE API_Dashboard SHALL informar em `motivo_indisponivel` do cartão `congelado` que, na API-SOF, congelado e reservado têm outro significado e não se comparam aos valores do PAINEL.
5. WHILE a Fonte do ano é `despesa_sof`, THE API_Dashboard SHALL informar em `motivo_indisponivel` do cartão `saldo` que a API-SOF não publica saldo de dotação.
6. WHILE a Fonte do ano é `despesa_sof`, THE API_Dashboard SHALL devolver `quebra` nula em todos os cartões, `regra_classificacao` nula e `motivo_sem_quebra` preenchido.
7. WHILE a Fonte do ano é `despesa_sof`, THE API_Dashboard SHALL devolver `congelado` e `saldo` nulos em cada linha de `por_orgao`.
8. WHILE a Fonte do ano é `despesa_sof`, THE API_Dashboard SHALL devolver em `quantidade_registros` o número de linhas de `vw_despesa_sof` somadas.
9. WHILE a Fonte do ano é `despesa_sof`, THE API_Dashboard SHALL devolver em `competencia` o ano, o mês informado e `data_extracao_fonte` nula.
10. WHEN o recorte tem mais de uma linha do mesmo Orgao no mesmo ano e mês, THE API_Dashboard SHALL somar essas linhas somente se todas têm as mesmas colunas da Chave_Classificacao_SOF preenchidas e valores distintos de Chave_Classificacao_SOF.
11. IF linhas do mesmo Orgao, ano e mês são repetidas ou têm colunas preenchidas diferentes na Chave_Classificacao_SOF, THEN THE API_Dashboard SHALL responder HTTP 500 com Problema_RFC9457 de `title` "Dados inconsistentes na fonte".
12. IF `mes_referencia` está ausente para um ano da Fonte `despesa_sof`, THEN THE API_Dashboard SHALL responder HTTP 422 com Problema_RFC9457 e os meses com dados no `msg` do item de `erros`.
13. IF `mes_referencia` indica um mês sem linhas de `vw_despesa_sof` no ano, THEN THE API_Dashboard SHALL responder HTTP 422 com Problema_RFC9457 e os meses com dados no `msg` do item de `erros`.
14. IF `cod_projeto_atividade` é informado para um ano da Fonte `despesa_sof`, THEN THE API_Dashboard SHALL responder HTTP 422 com Problema_RFC9457.

### Requirement 6: Árvore de dotações em GET /v1/dashboard/dotacoes-arvore

**User Story:** Como gestor, quero as dotações agrupadas por PA e detalhadas por Natureza, para que eu localize onde a execução está mais avançada.

#### Acceptance Criteria

1. THE API_Dashboard SHALL aceitar em `GET /v1/dashboard/dotacoes-arvore` os mesmos parâmetros de `/kpis`, com as mesmas validações e respostas de erro.
2. WHEN `/dotacoes-arvore` recebe filtros válidos, THE API_Dashboard SHALL devolver os campos `fonte`, `competencia`, `disponivel`, `motivo` e `projetos_atividades`.
3. WHILE a Fonte do ano é `dotacao`, THE API_Dashboard SHALL devolver `disponivel` verdadeiro, `motivo` nulo e, em `projetos_atividades`, um nó por PA do recorte, em ordem de `cod_projeto_atividade`.
4. WHILE a Fonte do ano é `dotacao`, THE API_Dashboard SHALL devolver em cada nó de PA os campos `cod_projeto_atividade`, `desc_projeto_atividade`, `quantidade_dotacoes`, `orcado_atualizado`, `empenhado`, `liquidado`, `pago`, `saldo`, `percentual_execucao` e `naturezas`.
5. WHILE a Fonte do ano é `dotacao`, THE API_Dashboard SHALL devolver em `naturezas` um nó por Natureza do PA, em ordem de `cod_cta_desp_sof`, com `cod_cta_desp_sof`, `desc_natureza`, `quantidade_dotacoes` e os campos de valor do nó de PA.
6. THE API_Dashboard SHALL calcular `orcado_atualizado`, `empenhado`, `liquidado`, `pago` e `saldo` pela soma de `vl_orcado_atualizado`, `vl_empenhado_liquido`, `vl_liquidado`, `vl_pago_exercicio` e `vl_saldo_dotacao`, respectivamente.
7. FOR ALL nós de PA, cada campo de valor e a `quantidade_dotacoes` do PA SHALL ser iguais à soma dos mesmos campos nas Naturezas do PA (invariante).
8. THE API_Dashboard SHALL calcular `percentual_execucao` como `empenhado / orcado_atualizado x 100`, em texto com 2 casas decimais, arredondado com meio para cima.
9. IF o `orcado_atualizado` de um nó é zero, THEN THE API_Dashboard SHALL devolver `percentual_execucao` nulo nesse nó.
10. WHILE a Fonte do ano é `despesa_sof`, THE API_Dashboard SHALL devolver `disponivel` falso, `motivo` preenchido e `projetos_atividades` vazio.

### Requirement 7: Validação de parâmetros e respostas de erro da API

**User Story:** Como desenvolvedor do front-end, quero erros padronizados que indiquem o parâmetro inválido, para que a tela mostre ao usuário o que corrigir.

#### Acceptance Criteria

1. IF uma rota `/v1/dashboard/*` recebe um parâmetro de consulta que a rota não define, THEN THE API_Dashboard SHALL responder HTTP 422 com Problema_RFC9457 e um item em `erros` com `loc` igual a `["query", <nome do parâmetro>]`.
2. IF `GET /v1/dashboard/filtros` recebe qualquer parâmetro de consulta, THEN THE API_Dashboard SHALL responder HTTP 422 com Problema_RFC9457.
3. IF `ano_execucao` ou `mes_referencia` aparece mais de uma vez na consulta, THEN THE API_Dashboard SHALL responder HTTP 422 com Problema_RFC9457.
4. IF `/kpis` ou `/dotacoes-arvore` recebe `ano_execucao` ausente, não inteiro ou fora do intervalo de 2000 a 2100, THEN THE API_Dashboard SHALL responder HTTP 422 com Problema_RFC9457.
5. IF `mes_referencia` não é um inteiro de 1 a 12, THEN THE API_Dashboard SHALL responder HTTP 422 com Problema_RFC9457.
6. IF um valor de `cod_orgao` ou de `cod_projeto_atividade` não segue o padrão `^[0-9A-Za-z]{1,20}$` (de 1 a 20 letras ou dígitos), THEN THE API_Dashboard SHALL responder HTTP 422 com Problema_RFC9457.
7. IF o ano informado não tem linhas em `vw_dotacao_atual` nem em `vw_despesa_sof`, THEN THE API_Dashboard SHALL responder HTTP 422 com Problema_RFC9457 e um item em `erros` com `loc` igual a `["query", "ano_execucao"]`.
8. THE API_Dashboard SHALL incluir em cada item de `erros` os campos `loc`, `msg` e `type`.
9. IF a credencial de leitura do banco não está configurada, THEN THE API_Dashboard SHALL responder HTTP 503 com Problema_RFC9457.
10. IF a fonte devolve um valor monetário não finito (NaN ou Infinity), THEN THE API_Dashboard SHALL responder HTTP 500 com Problema_RFC9457 de `title` "Dados inconsistentes na fonte".
11. THE API_Dashboard SHALL responder cada erro com `Content-Type` `application/problem+json` e com os campos `type`, `title`, `status`, `detail` e `instance`.

### Requirement 8: Somente leitura, dinheiro e LGPD na API

**User Story:** Como responsável pelos dados, quero que o dashboard só leia as views públicas, some valores sem perda de precisão e não exponha CPF, para cumprir a arquitetura somente leitura e a LGPD.

#### Acceptance Criteria

1. THE API_Dashboard SHALL expor `/v1/dashboard/filtros`, `/v1/dashboard/kpis` e `/v1/dashboard/dotacoes-arvore` somente com o método GET.
2. THE API_Dashboard SHALL aplicar a dependência `obter_operador` a todas as rotas `/v1/dashboard/*`.
3. THE API_Dashboard SHALL ler somente `vw_dotacao_atual`, `vw_despesa_sof` e `vw_catalogo_orgao_unidade`, do esquema `api_smdhc`, pelo pool de leitura.
4. THE API_Dashboard SHALL enviar os valores de filtro ao banco como parâmetros da consulta SQL.
5. THE API_Dashboard SHALL somar os valores monetários em `Decimal`, com `SUM` sobre `NUMERIC` no banco ou com `Decimal` no serviço.
6. THE API_Dashboard SHALL serializar cada Valor_Monetario e cada `percentual_execucao` das três rotas como texto no padrão `^-?\d+\.\d{2}$`, sem notação científica e sem `-0.00`, ou como `null`.
7. THE API_Dashboard SHALL passar `desc_projeto_atividade`, `desc_natureza` e `desc_orgao` por `mascarar_json` antes de devolver esses textos.
8. WHEN um texto de fonte contém CPF, THE API_Dashboard SHALL devolver o texto com o CPF substituído por "[CPF protegido]".
9. THE Back_End SHALL manter `services/dashboard.py` e `db/repositorios/dashboard.py` no contrato "caminho de leitura sem schema_dw" do import-linter, sem importar `smdhc_etl.db.schema_dw`.
10. THE Back_End SHALL manter `api/rotas/dashboard.py` sem import direto de `smdhc_etl.db`, `psycopg` ou `sqlalchemy`, conforme o contrato "api.rotas sem import direto do banco".

### Requirement 9: Remoção de dados fixos e código morto

**User Story:** Como mantenedor, quero remover os dados fixos e o código morto da tela, para que a Visão Executiva exiba somente dados vindos da API.

#### Acceptance Criteria

1. THE Visao_Executiva SHALL operar sem os arrays fixos `KPI_CARDS`, `projetosAtividades` e `tematicas`.
2. THE Visao_Executiva SHALL operar sem as três chamadas `console.log` iniciadas por `DEBUG`.
3. THE Visao_Executiva SHALL operar sem o componente `ThematicPanel`, o tipo `TagStyle` e a constante `tagStyles`.
4. THE Visao_Executiva SHALL obter as opções de Orgao, ano e mês somente da resposta de `/v1/dashboard/filtros`.
5. THE Visao_Executiva SHALL operar sem valores de exemplo e sem leitura de `data/mock.ts` ou de `data/*.json`.
6. THE Visao_Executiva SHALL operar sem estado, seletor ou parâmetro de snapshot e sem o indicador "Visão histórica".
7. THE Cliente_API SHALL operar sem as funções provisórias `getDotacoesAtuais`, `getVwExecucaoOrgao`, `getDotacoesTree` e `getKpis`.
8. THE Visao_Executiva SHALL manter importados somente os símbolos que o código usa.

### Requirement 10: Caminho das chamadas e cliente tipado

**User Story:** Como desenvolvedor, quero um cliente HTTP único e tipado que fale com a API pelo Next, para que as chamadas sejam consistentes e dispensem CORS.

#### Acceptance Criteria

1. WHILE a variável `NEXT_PUBLIC_API_URL` não está definida (o projeto não a define), THE Cliente_API SHALL usar `/api/smdhc` como URL base de todas as requisições da Visao_Executiva.
2. WHILE a variável de ambiente `SMDHC_API_URL` não está definida no servidor do Next, THE Proxy_Next SHALL repassar `/api/smdhc/v1/:path*` para `http://127.0.0.1:8000/v1/:path*`.
3. WHERE a variável de ambiente `SMDHC_API_URL` está definida no servidor do Next, THE Proxy_Next SHALL repassar `/api/smdhc/v1/:path*` para `<SMDHC_API_URL>/v1/:path*`.
4. THE Front_End SHALL alcançar a API_Backend sem CORS na API_Backend e sem que o projeto defina a variável `NEXT_PUBLIC_API_URL`.
5. THE Cliente_API SHALL expor `getFiltrosDashboard`, `getKpisDashboard` e `getArvoreDotacoes`, com os tipos de resposta de `lib/api-types.ts` e sem `any`.
6. THE Cliente_API SHALL montar a consulta de `/kpis` e de `/dotacoes-arvore` com `URLSearchParams`, com `ano_execucao`, com `mes_referencia` quando há mês e com um parâmetro `cod_orgao` ou `cod_projeto_atividade` por código selecionado.
7. WHILE a lista de `cod_orgao` ou de `cod_projeto_atividade` está vazia, THE Cliente_API SHALL omitir o parâmetro correspondente da consulta.
8. THE Cliente_API SHALL ordenar os códigos de `cod_orgao` e de `cod_projeto_atividade` na consulta.
9. FOR ALL Filtros_Ativos, `consultaDashboard` aplicado aos mesmos códigos em qualquer ordem SHALL produzir o mesmo texto de consulta (confluência).
10. FOR ALL Filtros_Ativos, ler com `URLSearchParams` a consulta gerada por `consultaDashboard` SHALL devolver o mesmo `ano_execucao`, o mesmo `mes_referencia` e os mesmos conjuntos de `cod_orgao` e de `cod_projeto_atividade` (round-trip).
11. THE Cliente_API SHALL manter exportada a função `getSnapshots` com a assinatura que `AnaliseTemporal.tsx` e `DotacaoDetalhe.tsx` usam.

### Requirement 11: Estado dos filtros

**User Story:** Como analista, quero que os filtros valham para a tela inteira, para que cartões, tabela por órgão e dotações mostrem o mesmo recorte.

#### Acceptance Criteria

1. THE Visao_Executiva SHALL manter o Estado_Filtros com o ano (um valor), o mês (um valor, usado só na Fonte `despesa_sof`), os Orgaos (lista), as temáticas (lista) e os PAs (lista).
2. THE Painel_Filtros SHALL receber por props os valores e os setters de ano, mês e Orgaos, sem estado próprio para esses valores.
3. THE Painel_Tematicas SHALL receber por props os valores e os setters de temáticas e PAs, sem estado próprio para esses valores.
4. WHILE o ano escolhido é nulo ou não existe em `anos`, THE Visao_Executiva SHALL usar o primeiro item de `anos`, que é o ano mais recente.
5. WHILE a Fonte do ano é `despesa_sof` e o mês escolhido é nulo ou não está em `meses_disponiveis`, THE Visao_Executiva SHALL usar o último mês de `meses_disponiveis`.
6. WHILE a Fonte do ano é `dotacao`, THE Visao_Executiva SHALL omitir `mes_referencia` das requisições.
7. IF um Orgao, uma temática ou um PA selecionado não existe nas opções do ano, THEN THE Visao_Executiva SHALL excluir esse valor dos Filtros_Ativos.
8. WHILE nenhum valor selecionado de um grupo de seleção múltipla existe nas opções do ano, THE Visao_Executiva SHALL tratar esse grupo como "Todos".
9. WHEN o usuário marca todas as opções individuais de um grupo de seleção múltipla, THE Visao_Executiva SHALL tratar a seleção desse grupo como "Todos".
10. WHEN o usuário desmarca a última opção individual de um grupo de seleção múltipla, THE Visao_Executiva SHALL tratar a seleção desse grupo como "Todos".
11. WHEN o usuário troca o ano, THE Visao_Executiva SHALL limpar as seleções de mês, temáticas e PAs.
12. WHEN os Filtros_Ativos são definidos ou mudam, THE Visao_Executiva SHALL solicitar `/kpis` e `/dotacoes-arvore` com os mesmos Filtros_Ativos, nas duas Fontes, salvo no caso do Requirement 20, critério 3.
13. WHEN o usuário aciona "Limpar filtros", THE Visao_Executiva SHALL redefinir o Estado_Filtros para os valores iniciais: ano mais recente, último mês disponível, todos os Orgaos, todas as temáticas e todos os PAs.
14. THE Painel_Filtros SHALL exibir no resumo recolhido os Orgaos selecionados por `desc_orgao` (ou "Todos"), o exercício e o período: a Competencia na Fonte `dotacao`; o mês e "Fonte: API-SOF, totais por órgão" na Fonte `despesa_sof`.

### Requirement 12: Opções de filtro e exibição por Fonte

**User Story:** Como analista, quero ver só as opções que existem no ano escolhido e saber qual fonte o ano usa, para que eu monte recortes válidos e interprete os números.

#### Acceptance Criteria

1. WHEN a Visao_Executiva é montada, THE Cliente_API SHALL solicitar `GET /v1/dashboard/filtros`.
2. WHEN o Estado_Filtros muda, THE Visao_Executiva SHALL reutilizar a resposta de `filtros` já recebida, sem nova requisição a `filtros`.
3. THE Painel_Filtros SHALL exibir uma opção de seleção única por item de `anos`, na ordem recebida.
4. THE Painel_Filtros SHALL exibir as opções de Orgao do ano selecionado com o valor `cod_orgao` e o rótulo `desc_orgao`, ou "Órgão <cod_orgao>" quando `desc_orgao` é nulo.
5. WHILE a Fonte do ano é `despesa_sof`, THE Painel_Filtros SHALL exibir o seletor "Mês da execução (obrigatório)" com uma opção por mês de `meses_disponiveis`, nomeada de "Jan" a "Dez".
6. WHILE a Fonte do ano é `dotacao`, THE Painel_Filtros SHALL exibir, no lugar do seletor de mês, o texto "Competência MM/AAAA · extraída em DD/MM/AAAA" com os dados de `competencia`.
7. THE Visao_Executiva SHALL exibir ao lado do título "Visão Executiva" o texto "Competência MM/AAAA · extraída em DD/MM/AAAA" na Fonte `dotacao` ou "<Mês>/<AAAA> · Fonte: API-SOF, totais por órgão" na Fonte `despesa_sof`.
8. WHILE a Fonte do ano é `despesa_sof`, THE Painel_KPIs SHALL exibir o rótulo "Fonte: API-SOF, totais por órgão".
9. WHILE a Fonte do ano é `dotacao`, THE Visao_Executiva SHALL exibir o Painel_Tematicas.
10. WHILE a Fonte do ano é `despesa_sof`, THE Visao_Executiva SHALL ocultar o Painel_Tematicas e omitir `cod_projeto_atividade` das requisições.
11. THE Painel_Tematicas SHALL exibir cada PA no formato `<cod_projeto_atividade> · <desc_projeto_atividade>`, com "sem descrição" quando a descrição é nula.

### Requirement 13: Temática provisória dos PAs

**User Story:** Como analista, quero filtrar os PAs por temática mesmo sem temática no banco, para que eu agrupe projetos por política pública sabendo que a classificação é provisória.

#### Acceptance Criteria

1. THE Mapper SHALL calcular a Tematica_Provisoria de cada PA do ano no navegador, com `pautaDe` e `pautaPorNome`, a partir de `cod_projeto_atividade`, `desc_projeto_atividade` e `cod_orgaos` recebidos em `filtros`.
2. WHEN o PA é `2803`, THE Mapper SHALL atribuir "Pessoa Idosa" no Orgao `08` (FMID) e "Criança e Adolescente" nos demais Orgaos.
3. WHEN o PA é `3002`, THE Mapper SHALL atribuir "Segurança Alimentar e Nutricional" no Orgao `78` (FAASP) e "Gestão e Suporte Administrativo" nos demais Orgaos.
4. WHEN o PA é `1220`, THE Mapper SHALL atribuir "Criança e Adolescente" no Orgao `90` (FUMCAD) e "Gestão e Suporte Administrativo" nos demais Orgaos.
5. WHEN o PA não é `1220`, `2803` nem `3002`, THE Mapper SHALL atribuir a temática de `pautaPorNome` pelos termos de `desc_projeto_atividade`, ou "Outras" quando nenhum termo corresponde.
6. THE Mapper SHALL calcular as temáticas de um PA, sem repetição, nos Orgaos selecionados em que o PA tem dotação ou, sem Orgao selecionado, em todos os Orgaos de `cod_orgaos`.
7. IF há Orgaos selecionados e o PA não tem dotação em nenhum dos Orgaos selecionados, THEN THE Painel_Tematicas SHALL omitir esse PA das opções de PA.
8. THE Painel_Tematicas SHALL exibir como opções de temática as temáticas dos PAs disponíveis, sem repetição, em ordem alfabética `pt-BR`.
9. THE Painel_Tematicas SHALL exibir o rótulo "classificação provisória" junto ao título e o aviso de que a temática é deduzida do nome do PA e, nos PAs `1220`, `2803` e `3002`, do fundo.
10. THE Tabela_Dotacoes SHALL exibir as temáticas de cada PA como etiquetas com o título "classificação provisória".
11. WHEN há temáticas ou PAs selecionados, THE Visao_Executiva SHALL enviar em `cod_projeto_atividade` a interseção entre os PAs com ao menos uma das temáticas selecionadas (todos os PAs disponíveis, sem temática selecionada) e os PAs selecionados (todos os PAs disponíveis, sem PA selecionado).
12. FOR ALL seleções de temáticas e de PAs, a ordem em que o usuário marca as opções SHALL deixar inalterado o conjunto enviado em `cod_projeto_atividade` (confluência).

### Requirement 14: Cartões de KPI na tela

**User Story:** Como gestor, quero ver os indicadores do recorte com proporções de apoio, para que eu avalie a execução do orçamento.

#### Acceptance Criteria

1. THE Painel_KPIs SHALL exibir um Cartao_KPI por item de `cartoes` da resposta de `/kpis`, na ordem e com o `titulo` recebidos.
2. THE Cartao_KPI SHALL exibir o `total` formatado pelo Formatador.
3. WHILE a Fonte do ano é `dotacao`, THE Painel_KPIs SHALL exibir os oito Cartao_KPI com total e com as linhas Atividades, Folha e Emendas da `quebra`.
4. WHILE a Fonte do ano é `despesa_sof`, THE Painel_KPIs SHALL exibir seis Cartao_KPI com total e sem quebra, e os Cartao_KPI "Congelado" e "Saldo de Dotação" com o texto "Indisponível para anos anteriores".
5. IF o `total` de um cartão é nulo, THEN THE Cartao_KPI SHALL exibir "Indisponível para anos anteriores" no lugar do valor e o `motivo_indisponivel` recebido no lugar das proporções.
6. THE Painel_KPIs SHALL exibir abaixo dos cartões o texto de `regra_classificacao` na Fonte `dotacao` ou o texto de `motivo_sem_quebra` na Fonte `despesa_sof`.
7. THE Cartao_KPI "Orçamento Inicial" SHALL exibir "Proporção base", igual a Orçamento Inicial / Orçamento Inicial.
8. THE Cartao_KPI "Congelado" SHALL exibir "Proporção vs Atualizado", igual a Congelado / Orçamento Atualizado.
9. THE Cartao_KPI "Orçamento Disponível" SHALL exibir "Proporção em relação ao Inicial", igual a Orçamento Disponível / Orçamento Inicial.
10. THE Cartao_KPI "Orçamento Atualizado" SHALL exibir "Proporção em relação ao Inicial", igual a Orçamento Atualizado / Orçamento Inicial.
11. THE Cartao_KPI "Empenhado" SHALL exibir "Executado vs Atualizado", igual a Empenhado / Orçamento Atualizado.
12. THE Cartao_KPI "Liquidado" SHALL exibir "Proporção vs Empenhado", igual a Liquidado / Empenhado.
13. THE Cartao_KPI "Pago" SHALL exibir "Proporção vs Atualizado", igual a Pago / Orçamento Atualizado.
14. THE Cartao_KPI "Saldo de Dotação" SHALL exibir "vs Inicial", igual a Saldo de Dotação / Orçamento Inicial, e "vs Atualizado", igual a Saldo de Dotação / Orçamento Atualizado.
15. THE Mapper SHALL exibir cada proporção em pontos percentuais, com uma casa decimal, vírgula decimal e o sinal `%` (por exemplo, "93,4%").
16. IF o denominador de uma proporção é zero ou nulo, THEN THE Cartao_KPI SHALL exibir "—" no lugar da proporção.
17. WHEN uma resposta de `/kpis` chega depois que os Filtros_Ativos mudaram, THE Visao_Executiva SHALL descartar essa resposta.

### Requirement 15: Ver por órgão

**User Story:** Como gestor, quero ver as métricas de cada órgão no recorte escolhido, para que eu compare os órgãos.

#### Acceptance Criteria

1. WHEN o usuário aciona "Ver por órgão", THE Painel_KPIs SHALL exibir a Tabela_Orgaos com as linhas de `por_orgao` da resposta de `/kpis` já carregada, sem nova requisição.
2. WHEN o usuário aciona "Ocultar por órgão", THE Painel_KPIs SHALL ocultar a Tabela_Orgaos.
3. THE Tabela_Orgaos SHALL exibir as colunas Código (`cod_orgao`), Órgão (`desc_orgao`), Orçamento inicial, Disponível, Atualizado, Empenhado, Liquidado e Pago.
4. WHILE a Fonte do ano é `dotacao`, THE Tabela_Orgaos SHALL exibir também as colunas Congelado e Saldo de dotação.
5. WHILE a Fonte do ano é `despesa_sof`, THE Tabela_Orgaos SHALL omitir as colunas Congelado e Saldo de dotação e exibir a nota "Fonte: API-SOF, totais por órgão. Congelado e saldo não são publicados pela API-SOF."
6. IF `desc_orgao` é nulo, THEN THE Tabela_Orgaos SHALL exibir "Órgão não informado" na coluna Órgão.
7. THE Tabela_Orgaos SHALL identificar cada linha por `cod_orgao`.
8. WHILE a resposta de `/kpis` está pendente, com erro ou vazia, THE Painel_KPIs SHALL manter o botão "Ver por órgão" desabilitado.
9. WHILE a Tabela_Orgaos está aberta, WHEN chega uma nova resposta de `/kpis`, THE Tabela_Orgaos SHALL exibir as linhas de `por_orgao` da nova resposta.

### Requirement 16: Tabela de dotações

**User Story:** Como gestor, quero ver as dotações por PA e por Natureza com o status de execução, para que eu identifique onde a execução está acima do esperado.

#### Acceptance Criteria

1. WHEN os Filtros_Ativos são definidos ou mudam, THE Hook_Dotacoes SHALL solicitar `GET /v1/dashboard/dotacoes-arvore` com os Filtros_Ativos por meio do Cliente_API, nas duas Fontes.
2. IF o Hook_Dotacoes recebe filtros nulos, THEN THE Hook_Dotacoes SHALL devolver dados nulos sem fazer requisição.
3. THE Hook_Dotacoes SHALL usar como chave de dependência a consulta de `consultaDashboard`, igual para a mesma seleção em qualquer ordem.
4. THE Mapper SHALL converter cada nó de PA em uma linha da Tabela_Dotacoes, com as Naturezas como linhas filhas, sem somar nem recalcular valores.
5. THE Tabela_Dotacoes SHALL exibir as colunas Descrição, Código, Orçado Atualizado, Empenhado, Liquidado, Pago, % Execução, Saldo Restante e Status.
6. THE Tabela_Dotacoes SHALL exibir em Saldo Restante o `saldo` recebido da API_Dashboard.
7. THE Tabela_Dotacoes SHALL exibir em % Execução o `percentual_execucao` recebido, arredondado para inteiro, com o sinal `%` e uma barra de progresso.
8. IF o `percentual_execucao` de uma linha é nulo, THEN THE Tabela_Dotacoes SHALL exibir "—" em % Execução e o Status_Execucao `neutro` nessa linha.
9. WHILE o `percentual_execucao` de uma linha é maior que 90, THE Tabela_Dotacoes SHALL exibir o Status_Execucao `danger` (crítico) nessa linha.
10. WHILE o `percentual_execucao` de uma linha é maior que 70 e menor ou igual a 90, THE Tabela_Dotacoes SHALL exibir o Status_Execucao `warn` (atenção) nessa linha.
11. WHILE o `percentual_execucao` de uma linha é menor ou igual a 70, THE Tabela_Dotacoes SHALL exibir o Status_Execucao `ok` nessa linha.
12. THE Tabela_Dotacoes SHALL exibir expandidos por padrão os PAs com Status_Execucao `danger`.
13. THE Tabela_Dotacoes SHALL oferecer o controle de expandir e recolher em cada PA que tem Naturezas.
14. IF `desc_projeto_atividade` é nulo, THEN THE Tabela_Dotacoes SHALL exibir "Projeto/atividade não informado" na Descrição do PA.
15. IF `desc_natureza` é nulo, THEN THE Tabela_Dotacoes SHALL exibir "Natureza não informada" na Descrição da Natureza.
16. WHILE a Fonte do ano é `despesa_sof`, THE Tabela_Dotacoes SHALL exibir, no lugar da árvore, o aviso "Árvore de dotações indisponível para este ano" com o `motivo` devolvido pela API_Dashboard.
17. WHEN uma resposta de `/dotacoes-arvore` chega depois que os Filtros_Ativos mudaram, THE Visao_Executiva SHALL descartar essa resposta.

### Requirement 17: Exportar Dados desabilitado

**User Story:** Como analista, quero ver que a exportação ainda não está disponível, para que eu não espere um arquivo que a tela não gera.

#### Acceptance Criteria

1. THE Botao_Exportar SHALL ficar visível e desabilitado nas duas Fontes e nos estados de carregamento, vazio, erro e com dados.
2. THE Botao_Exportar SHALL exibir o aviso "Exportação CSV ainda não disponível" como título do botão (dica ao passar o cursor).

### Requirement 18: Formatação de valores no navegador

**User Story:** Como desenvolvedor, quero que o navegador só formate os valores recebidos, para que os números da tela batam no centavo com a API.

#### Acceptance Criteria

1. THE Visao_Executiva SHALL exibir os Valor_Monetario recebidos da API_Dashboard sem somar, subtrair ou recalcular valores monetários no navegador.
2. THE Formatador SHALL formatar cada Valor_Monetario em BRL no padrão `pt-BR`, com 2 casas decimais (`"1234.50"` vira "R$ 1.234,50").
3. IF um Valor_Monetario é nulo, vazio ou não numérico, THEN THE Formatador SHALL exibir "—".
4. WHEN o Valor_Monetario é `"0.00"` ou `"-0.00"`, THE Formatador SHALL exibir "R$ 0,00".
5. THE Mapper SHALL calcular percentuais no navegador somente para exibição, a partir dos Valor_Monetario recebidos.
6. FOR ALL Valor_Monetario com valor absoluto menor que 10^13 (limite de 15 dígitos significativos do `Number` do JavaScript), formatar com o Formatador e converter o texto formatado de volta SHALL produzir o mesmo valor com 2 casas (round-trip).

### Requirement 19: Estados de carregamento

**User Story:** Como usuário, quero ver indicação de carregamento em cada seção, para que eu saiba que a tela está buscando dados.

#### Acceptance Criteria

1. WHILE a requisição de `filtros` está pendente, THE Painel_Filtros SHALL exibir Skeleton no lugar do resumo e das opções.
2. WHILE a requisição de `filtros` ou de `/kpis` está pendente, THE Painel_KPIs SHALL exibir oito Skeleton no formato do Cartao_KPI.
3. WHILE a requisição de `filtros` está pendente, ou a Fonte do ano é `dotacao` e a requisição de `/dotacoes-arvore` está pendente, THE Tabela_Dotacoes SHALL exibir cinco linhas Skeleton nas nove colunas.
4. WHILE a requisição de uma seção está pendente, THE Visao_Executiva SHALL manter `aria-busy` verdadeiro no contêiner dessa seção.
5. WHEN os Filtros_Ativos mudam, THE Visao_Executiva SHALL substituir os valores da seleção anterior pelos Skeleton das seções afetadas até a nova resposta chegar.
6. WHILE a Fonte do ano é `despesa_sof` e a requisição de `/dotacoes-arvore` está pendente, THE Tabela_Dotacoes SHALL exibir o aviso "Árvore de dotações indisponível para este ano" com um Skeleton no lugar do `motivo`.

### Requirement 20: Estado vazio

**User Story:** Como usuário, quero uma mensagem clara quando não há dados para o recorte, para que eu distinga ausência de dados de falha.

#### Acceptance Criteria

1. WHEN a resposta de `/kpis` tem `quantidade_registros` igual a 0, THE Painel_KPIs SHALL exibir o Estado_Vazio "Nenhum valor de execução para os filtros selecionados".
2. WHEN a resposta de `/dotacoes-arvore` tem `disponivel` verdadeiro e `projetos_atividades` vazio, THE Tabela_Dotacoes SHALL exibir o Estado_Vazio "Nenhuma dotação encontrada para os filtros selecionados".
3. IF a interseção entre os PAs das temáticas selecionadas e os PAs selecionados é vazia, THEN THE Visao_Executiva SHALL exibir os Estado_Vazio dos critérios 1 e 2 sem enviar requisição a `/kpis` nem a `/dotacoes-arvore`.
4. THE Tabela_Dotacoes SHALL exibir o Estado_Vazio em uma linha com `colSpan` igual a 9.
5. WHEN o Estado_Vazio é exibido, THE Visao_Executiva SHALL oferecer a ação "Limpar filtros", que redefine o Estado_Filtros para os valores iniciais.
6. WHEN a resposta de `filtros` traz `anos` vazio, THE Visao_Executiva SHALL exibir "Nenhum ano com dados em vw_dotacao_atual ou vw_despesa_sof." no lugar do Painel_KPIs e da Tabela_Dotacoes.

### Requirement 21: Exibição de erros

**User Story:** Como usuário, quero uma mensagem de erro compreensível em cada seção quando a API falha, para que eu saiba o que aconteceu sem perder o resto da tela.

#### Acceptance Criteria

1. IF a resposta tem status fora da faixa 200 a 299, THEN THE Cliente_API SHALL lançar um ApiError com o status HTTP e com `title`, `detail` e `erros` do Problema_RFC9457.
2. WHEN a resposta tem `Content-Type` `application/json` ou `application/problem+json`, THE Cliente_API SHALL ler o corpo como JSON.
3. IF a resposta de erro não tem corpo JSON, THEN THE Cliente_API SHALL lançar um ApiError com o status HTTP e o título "Falha na requisição <método> <caminho> (HTTP <status>)".
4. WHEN uma seção recebe um erro, THE Visao_Executiva SHALL exibir nessa seção o Componente_Erro com `title` e `detail` e o botão "Tentar novamente".
5. IF o erro recebido não é um ApiError, THEN THE Componente_Erro SHALL exibir o título "Não foi possível carregar os dados" e a mensagem do erro.
6. WHEN o usuário aciona "Tentar novamente", THE Visao_Executiva SHALL repetir somente a requisição da seção com erro.
7. IF uma seção falha, THEN THE Visao_Executiva SHALL manter as demais seções e o cabeçalho exibidos.
8. IF uma seção falha, THEN THE Visao_Executiva SHALL exibir o erro no lugar dos dados da seção, sem valores de exemplo e sem dados de uma consulta anterior.
9. IF a requisição de `filtros` falha, THEN THE Painel_KPIs SHALL exibir o texto "Os indicadores aparecem quando os filtros carregarem." sem requisição a `/kpis`.
10. THE Componente_Erro SHALL exibir `title` e `detail` como texto, sem interpretar o conteúdo como HTML, em um elemento com `role="alert"`.
11. WHEN uma requisição é substituída por outra com Filtros_Ativos diferentes, THE Visao_Executiva SHALL ignorar o erro da requisição substituída.

### Requirement 22: Critérios de conclusão e verificação

**User Story:** Como revisor, quero critérios objetivos de aceite, para que eu confirme que a integração está concluída e que os números batem com o banco.

#### Acceptance Criteria

1. WHEN `npx tsc --noEmit` é executado em `front-end-next`, THE Front_End SHALL terminar com zero erros de tipo, inclusive em `AnaliseTemporal.tsx` e `DotacaoDetalhe.tsx`.
2. WHEN `npm run build` é executado em `front-end-next`, THE Front_End SHALL concluir o build sem erro.
3. WHEN `npm run lint` é executado em `front-end-next`, THE Front_End SHALL apresentar zero erros novos nos arquivos alterados em relação à linha de base de 24/11/2026 (35 erros e 28 avisos).
4. WHEN `.venv/bin/pytest -m "not integracao"`, `.venv/bin/ruff check`, `.venv/bin/ruff format --check`, `.venv/bin/mypy src tests` e `.venv/bin/lint-imports` são executados, THE Back_End SHALL passar nas cinco verificações.
5. THE Back_End SHALL cobrir em `tests/contrato/test_dashboard.py` as rotas só GET e com `obter_operador`, o dinheiro e o percentual como texto com 2 casas no OpenAPI, a escolha da Fonte por ano, a Regra_Classificacao com a emenda no grupo 1, a soma da API-SOF sem sobreposição, as respostas 422, 500 e 503 em `application/problem+json`, a máscara de CPF e o SQL só sobre `api_smdhc`.
6. THE Front_End SHALL manter `schema.openapi.json` igual ao OpenAPI da API_Backend e `lib/api-types.ts` gerado desse arquivo por `npm run gerar:tipos`.
7. WHEN `GET /v1/dashboard/filtros` é chamado no Banco_Referencia, THE API_Dashboard SHALL devolver 2026 com Fonte `dotacao` e Competencia 11/2026 extraída em 17/11/2026, e os anos de 2021 a 2025 com Fonte `despesa_sof`.
8. WHEN `GET /v1/dashboard/kpis?ano_execucao=2026` é chamado no Banco_Referencia, THE API_Dashboard SHALL devolver no cartão `atualizado` o `total` `"824438298.46"` e a quebra `atividades` `"772711272.81"`, `folha` `"51727025.00"` e `emendas` `"0.65"`, com `quantidade_registros` igual a 309 (286 dotações de Atividades, 5 de Folha e 18 de Emendas).
9. WHEN `GET /v1/dashboard/kpis?ano_execucao=2025&mes_referencia=12` é chamado no Banco_Referencia, THE API_Dashboard SHALL devolver, somados os 4 Orgaos, `orcamento_inicial` `"664230088.00"`, `atualizado` `"830422600.74"`, `disponivel` `"820453266.45"`, `empenhado` `"804119288.87"`, `liquidado` `"766298398.64"` e `pago` `"765460521.93"`.
10. WHEN a Visao_Executiva exibe 2026 e 12/2025 com a API_Backend e o Next no ar, THE Visao_Executiva SHALL exibir os valores dos critérios 8 e 9 em BRL, no centavo (por exemplo, "R$ 824.438.298,46" e "R$ 664.230.088,00").
