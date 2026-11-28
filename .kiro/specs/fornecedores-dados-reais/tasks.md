# Implementation Plan: Fornecedores com dados reais

## Overview

Este plano liga a tela Fornecedores (`front-end-next/features/Fornecedores.tsx`, rota `/fornecedores`) a dados reais (etapa 7 de `.agents/tasks/plano-integracao-front-end/plano-revisado.md`). O back-end ganha dois endpoints somente leitura no router `/v1/dashboard`: `GET /v1/dashboard/fornecedores` (credores agregados, tags por elemento de despesa, totais e anos disponíveis) e `GET /v1/dashboard/fornecedores/{cnpj}` (distribuição por órgão, contratos e empenhos de um CNPJ de 14 dígitos). O front troca os dados fixos por chamadas a esses endpoints, pelo caminho `/api/smdhc/*`.

As tarefas seguem `requirements.md` e `design.md` desta spec, nesta ordem:

1. Correção de LGPD: `mascarar_caminho` em `utils/lgpd.py`, aplicada em `resposta_problema` para que o handler de 422 de `api/app.py` nunca devolva no `instance` um CPF do caminho, nem contíguo (11 dígitos) nem pontuado (`123.456.789-01`).
2. Back-end: DTOs e registro do módulo nos contratos de arquitetura, repositório de contratos por `cnpjs_credores`, núcleo puro da lista e do detalhe em `services/dashboard_fornecedores.py` (reaproveitando o `CatalogoProcessos` da etapa 6, sem segunda carga), métodos no `ServicoDashboardPadrao`, rotas, handler 404 e ligação no `bootstrap`.
3. Testes: contrato (sem banco), propriedades com Hypothesis, import-linter, recusa de CPF contíguo e pontuado no caminho sem eco do documento, e as duas travas de inventário de `test_dashboard_processos_rotas.py` e `test_dashboard.py`.
4. Contrato OpenAPI: `schema.openapi.json` e `lib/api-types.ts` regenerados.
5. Front: `lib/api.ts`, `lib/mappers.ts`, `hooks/useCredores.ts` e `features/Fornecedores.tsx`, com a remoção de `EXPENSE_TAGS`, `ORGAOS_DONUT`, `ORGAOS_BAR`, `CONTRATOS_DATA`, dos KPIs fixos e de `versionsForSupplier`.
6. Checkpoints: verificações Python e do front das "Regras comuns" do `plano-revisado.md` e teste manual com a API e o Next (em modo de produção) no ar.

Regras comuns que valem para todas as tarefas:

- Só GET, sem CORS e sem `NEXT_PUBLIC_API_URL`; o navegador fala só com o Next, em `/api/smdhc/*`. Não alterar `tests/contrato/test_api.py:192`.
- SQL só em `db/repositorios/`, sobre as tabelas de `db/schema_api.py`; `api/rotas` chama só `services`; os 6 contratos do import-linter continuam valendo.
- Dinheiro como string de 2 casas (`"1234.50"`); somas em `Decimal` no back-end; o front só formata (`formatBRL`) e usa `paraNumero` para percentuais e gráficos.
- LGPD: nomes só por `credor_exibicao` (já mascarado na construção do cache); nenhuma resposta contém CPF válido.
- Sem variável de ambiente nova: o TTL do cache é `dashboard_cache_ttl_s`, e o fuso é `Configuracao.fuso`.
- Trabalho direto na branch `dev`, sem branches novas e sem push sem autorização.
- Antes de mexer no front, ler `front-end-next/AGENTS.md` e o guia relevante em `front-end-next/node_modules/next/dist/docs/` (Next 16).

Linguagem de implementação: Python 3.12 (back-end, Hypothesis para propriedades) e TypeScript (front, Next 16). O design já usa código nessas linguagens, então não há pergunta de linguagem.

## Tasks

- [x] 1. Correção de LGPD no `instance` dos erros HTTP
  - [x] 1.1 Implementar `mascarar_caminho` e aplicá-la em `resposta_problema`
    - Em `src/smdhc_etl/utils/lgpd.py`, criar a constante `DOCUMENTO_PROTEGIDO: Final = "[documento-protegido]"` e a função `mascarar_caminho(caminho: str) -> str`, que troca por `DOCUMENTO_PROTEGIDO` todo CPF_Pontuado (`\d{3}\.\d{3}\.\d{3}-\d{2}`) e toda sequência de exatamente 11 dígitos (CPF_Contiguo, `(?<!\d)\d{11}(?!\d)`), sem conferir o dígito verificador. Reutilizar as constantes que já existem no módulo, `_CPF_FORMATADO` e `_ONZE_DIGITOS`, sem regex nova, aplicando o padrão pontuado antes do contíguo, a mesma ordem de `mascarar_texto`. Acrescentar `DOCUMENTO_PROTEGIDO` e `mascarar_caminho` a `__all__`.
    - Em `src/smdhc_etl/api/esquemas.py`, fazer `resposta_problema` aplicar `mascarar_caminho` a `instance` (quando não nulo) antes de montar `ProblemaDetalhe`. É o ponto único por onde passam os `instance=str(request.url.path)` de todos os handlers de `src/smdhc_etl/api/app.py`, inclusive `_tratar_erro_validacao` (`RequestValidationError`, 422), que não muda de assinatura.
    - Reler `_tratar_erro_validacao` em `api/app.py`: `title`, `detail` e `erros` (`loc`, `msg`, `type`, sem `input`) não ecoam o valor do caminho, nem na forma contígua nem na pontuada. Se alguma leitura mostrar o contrário, corrigir o handler no mesmo ponto.
    - Conferir com `.venv/bin/lint-imports` que a camada `api` importar `utils` respeita os contratos.
    - _Requirements: 8.4, 8.5, 8.12, 12.5_

  - [x] 1.2 Escrever teste de contrato do 422 com CPF contíguo e pontuado no caminho
    - Em `tests/contrato/test_dashboard_fornecedores_lgpd_caminho.py`, com `TestClient` e contexto falso, no padrão de `test_dashboard_processos_rotas.py`.
    - Chamar a rota que já existe, `GET /v1/dashboard/processos/{11 dígitos}` (padrão `^[0-9]{16}$`, logo 422): o corpo serializado inteiro não contém os 11 dígitos e `instance` termina em `[documento-protegido]`.
    - Mesmo teste, parametrizado, com o CPF pontuado: `GET /v1/dashboard/processos/123.456.789-01` responde 422 com `Content-Type` `application/problem+json`, o corpo serializado inteiro não contém o CPF na forma pontuada nem na contígua (`12345678901`) e `instance` termina em `[documento-protegido]`.
    - Um caminho com 14 dígitos (CNPJ) e outro com 16 dígitos (processo SEI) mantêm o `instance` intacto.
    - _Requirements: 8.5, 8.12, 12.5_

  - [ ]* 1.3 Escrever testes unitários adicionais de `mascarar_caminho`
    - Em `tests/especificacao/test_lgpd.py`: 10 e 12 dígitos não mudam; 11 dígitos no meio e no fim do caminho; duas ocorrências; 14 e 16 dígitos intactos; texto vazio.
    - CPF pontuado (`\d{3}\.\d{3}\.\d{3}-\d{2}`): sozinho, no meio e no fim do caminho, com dígito verificador válido (`123.456.789-09`) e inválido (`123.456.789-01`), e junto de um CPF contíguo no mesmo caminho, tudo trocado por `[documento-protegido]`. Padrão incompleto (`123.456.789-0`) e pontuado com dígito a mais no fim (`123.456.789-012`) não mudam.
    - _Requirements: 8.5, 8.12_

- [x] 2. Módulo `services/dashboard_fornecedores.py`: constantes, DTOs e registro de arquitetura
  - [x] 2.1 Criar o módulo com constantes, tipos e DTOs
    - Criar `src/smdhc_etl/services/dashboard_fornecedores.py`, sem I/O, reaproveitando de `dashboard_processos` e `dashboard` o que o design lista (`LinhaEmpenho`, `CatalogoProcessos`, `CatalogoInfo`, `SecaoBase`, `empenhado_liquido_da_linha`, `liquidado_da_linha`, `pago_da_linha`, `normalizar_busca`, `valor_atual_contrato`, `LIMITE_VALOR_CONTRATO_PLAUSIVEL`, `Dinheiro`, `ErroConsultaDashboard`).
    - `services/dashboard.py` só importa este módulo sob `TYPE_CHECKING` e com imports locais dentro dos métodos, como já faz com `dashboard_processos`, para não criar ciclo.
    - Constantes: `CNPJ_FOLHA_PAGAMENTO` (`00000000999962`), `PREFIXO_FOLHA_PAGAMENTO` (`folha de pagamento`), `NOME_GRUPO_PESSOA_FISICA` (`Pessoa física (CPF protegido)`), `COD_ELEMENTO_NAO_INFORMADO` (`-1`), limites da lista (20 e 100), dos empenhos do fornecedor (50 e 500) e `LIMITE_CONTRATOS_FORNECEDOR` (100). Tipos `TipoConsultaFornecedor` e `SituacaoVigencia`.
    - DTOs Pydantic com `ConfigDict(strict=True, frozen=True, extra="forbid")`: `TagElemento`, `TotaisLista`, `ItemFornecedor`, `RespostaListaFornecedores`, `CabecalhoFornecedor`, `ResumoFornecedor`, `OrgaoFornecedor`, `EmpenhoFornecedor`, `PaginaEmpenhosFornecedor`, `ContratoFornecedor`, `SecaoContratosFornecedor` (herda `SecaoBase`) e `RespostaDetalheFornecedor`, com os campos da seção "Data Models" do design.
    - `ContratoFornecedor` não tem campo para `cnpjs_credores` nem `credores_pessoa_juridica`.
    - _Requirements: 1.1, 2.6, 3.3, 6.9, 8.1, 8.8, 9.5, 9.6, 10.3, 10.14_

  - [x] 2.2 Registrar o módulo nos contratos de arquitetura
    - Em `pyproject.toml`, acrescentar `smdhc_etl.services.dashboard_fornecedores` a `source_modules` do contrato "caminho de leitura sem schema_dw" do import-linter.
    - Em `tests/arquitetura/test_camadas.py`, acrescentar o mesmo módulo ao conjunto de `PROIBICOES` da regra do `schema_dw`, na mesma alteração (`test_proibicoes_seguem_o_plano` compara os dois).
    - Rodar `.venv/bin/pytest tests/arquitetura` e `.venv/bin/lint-imports` e confirmar os 6 contratos satisfeitos. `db/repositorios/dashboard.py` e `services/dashboard.py` já constam das listas e não mudam.
    - _Requirements: 11.5, 11.6_

- [x] 3. Repositório de contratos por `cnpjs_credores`
  - [x] 3.1 Criar a consulta e o repositório em `db/repositorios/dashboard.py`
    - `consulta_contratos_por_cnpj(cnpj, *, limite) -> Select`: lê `VW_CONTRATO_ATUAL` com `cnpj = ANY(string_to_array(cnpjs_credores, '; '))` (comparação do CNPJ inteiro, nunca `LIKE`), `cnpj` e `limite` como parâmetros, sem junção com outra view.
    - Colunas: `nk_contrato`, `numero_original_contrato`, `ano_contrato`, `cod_processo`, `desc_orgao`, `objeto`, `data_assinatura`, `data_inicio_vigencia`, `data_fim_vigencia`, `valor_principal`, `valor_aditamentos`, `valor_reajustes`, `valor_anulacao`, mais `count(*) OVER ()` (`total`) e `count(*) FILTER (WHERE valor_atual > teto) OVER ()` (`qtd_suspeitos`), reaproveitando `_valor_atual_contrato()` e `LIMITE_VALOR_CONTRATO_PLAUSIVEL`. `cnpjs_credores` só aparece no `WHERE`.
    - Ordem: `data_fim_vigencia DESC NULLS LAST`, depois `nk_contrato`.
    - Criar o Protocol `RepositorioFornecedores` (método `contratos_do_cnpj(cnpj, *, limite)`) e `RepositorioFornecedoresPsycopg`, no padrão de `RepositorioProcessosPsycopg` (pool de leitura, `db.sql.compilar`, `_ler_do_pool`). `RepositorioProcessos` não muda.
    - Na mesma tarefa que cria `consulta_contratos_por_cnpj` (registrado aqui, e não na tarefa 7, porque a função é criada agora e a trava passaria a falhar já neste ponto), atualizar a trava de inventário em `tests/contrato/test_dashboard_processos_rotas.py`: `test_todas_as_consultas_do_repositorio_estao_cobertas_pela_verificacao` enumera toda função `consulta_*` de `db/repositorios/dashboard.py` e compara com a união de `_consultas_da_etapa_5()` e `_consultas_de_processos(...)`. Acrescentar um terceiro dicionário, `_consultas_de_fornecedores(cnpj, limite)`, com a chave `"consulta_contratos_por_cnpj"`, e somá-lo a essa união (`set(_consultas_da_etapa_5()) | set(_consultas_de_processos(...)) | set(_consultas_de_fornecedores(...))`). Rodar `.venv/bin/pytest tests/contrato/test_dashboard_processos_rotas.py` e confirmar que o teste passa.
    - _Requirements: 10.1, 10.14, 11.4, 12.17_

  - [x] 3.2 Escrever teste de SQL da consulta de contratos
    - Em `tests/contrato/test_dashboard_fornecedores_sql.py`: o SQL compilado de `consulta_contratos_por_cnpj` só referencia `api_smdhc.vw_contrato_atual`, leva `cnpj` e `limite` como parâmetros, não tem `JOIN`, não referencia `dw_smdhc` e não seleciona `cnpjs_credores` nem `credores_pessoa_juridica`.
    - _Requirements: 10.1, 10.14, 11.4, 12.15_

  - [ ]* 3.3 Escrever teste de propriedade do SQL de contratos
    - Em `tests/contrato/test_dashboard_fornecedores_propriedades_contratos.py` (Hypothesis), com CNPJs de 14 dígitos e `limite` gerados, inclusive CNPJs com aspas e `%`, que devem ir como parâmetro.
    - **Property 26: SQL só sobre `api_smdhc`, parametrizado e sem junção indevida**
    - **Validates: Requirements 10.1, 11.4, 12.15**

- [x] 4. Núcleo puro da lista de fornecedores
  - [x] 4.1 Chaves de agrupamento, selo da folha e classificação da busca
    - Em `services/dashboard_fornecedores.py`: `chave_credor` (CNPJ com exatamente 14 dígitos numéricos, senão `None`), `chave_elemento` (`cod_elemento` ou `"-1"`), `todas_as_linhas` (`linhas_por_processo` mais `linhas_sem_processo`), `eh_folha_pagamento(cnpj, nome)` (CNPJ `00000000999962` ou nome, após `normalizar_busca`, começando com `folha de pagamento`).
    - `classificar_busca_fornecedor(q)`: `nenhuma`; `nome` quando `q` tem ao menos um caractere que não é dígito, ponto, hífen, barra ou espaço; `cnpj` quando só tem esses caracteres; `cnpj_vazio` quando os dígitos são exatamente 11 ou mais de 14 (resposta 200 vazia). Menos de 3 dígitos (busca por CNPJ) ou menos de 3 caracteres normalizados (busca por nome) levanta `ErroConsultaDashboard` (422) antes de qualquer acesso ao cache.
    - _Requirements: 3.1, 3.2, 5.1, 5.2, 5.3, 5.4, 7.1, 7.2, 7.3_

  - [x] 4.2 Agregação por credor e montagem do `ItemFornecedor`
    - `_AgregadorFornecedor`, `agregar_fornecedores` e `montar_item`: `empenhado`, `liquidado` e `pago` somados em `Decimal` pelas Regras_Dinheiro; `quantidade_empenhos` igual ao número de linhas; `nome` com a maior soma de empenhado líquido por `credor_exibicao` (empate pelo menor texto).
    - `orgao_principal`, `politica_principal`, `projeto_atividade_principal` e `objeto_principal` da mesma linha, a de maior empenhado líquido, com desempate por `cod_orgao`, `cod_projeto_atividade`, `cod_elemento`, `objeto`, `ano_empenho` e `cod_empenho`, nulos por último; `quantidade_orgaos` pelas chaves distintas (`cod_orgao`, ou `desc_orgao` quando o código é nulo).
    - Grupo_Pessoa_Fisica: linhas com `cnpj_credor` nulo, vazio ou fora de 14 dígitos, num único item com `cnpj` nulo, `nome` `Pessoa física (CPF protegido)` e `pessoa_fisica` verdadeiro; ausente quando o Recorte não tem essas linhas. `folha_pagamento` por `eh_folha_pagamento` sem alterar valores, ordem nem contagens.
    - Ordenação por `empenhado` decrescente, depois `nome` sem acento em minúsculas e `cnpj` (o `None` do grupo ordena de forma consistente).
    - _Requirements: 1.2, 1.3, 1.4, 1.5, 1.6, 1.7, 3.1, 3.2, 3.3, 3.4, 3.5, 7.4_

  - [x] 4.3 Recorte, filtros, tags, anos, totais e paginação da lista
    - Recorte_Ano por `ano_empenho`; Recorte por `cod_elemento` (pertencimento a um conjunto, aceitando valores repetidos); `apenas_pagos` mantém só itens com `pago > 0` calculado sobre o Recorte; `aplicar_busca` (nome normalizado contém `q` normalizado, inclusive no nome do Grupo_Pessoa_Fisica; CNPJ contém a sequência de dígitos de `q`).
    - `montar_tags` só a partir do Recorte_Ano (sem `q`, `cod_elemento` nem `apenas_pagos`): `cod_elemento` nulo vai para `"-1"`, `quantidade_empenhos` conta linhas, `desc_elemento` mais frequente (empate pelo menor texto), ordem por quantidade decrescente e `cod_elemento` crescente.
    - `anos_disponiveis` (anos distintos de todo o cache, decrescente, independentes dos filtros); `montar_totais` sobre a Lista_Filtrada inteira, com `quantidade_credores` igual a `total`; fatia `[deslocamento : deslocamento + limite]`; `deslocamento >= total` devolve `itens` vazio com `total` correto.
    - Expor uma função de montagem (por exemplo `montar_lista_fornecedores`) que recebe o `CatalogoProcessos` e os filtros como argumentos nomeados e devolve `RespostaListaFornecedores`, com `catalogo` igual ao `CatalogoInfo` que `buscar_processos` devolve. O serviço (tarefa 6.2) só chama essa função.
    - _Requirements: 1.8, 1.9, 1.10, 1.11, 2.1, 2.4, 2.5, 3.6, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7, 5.6, 5.7, 6.1, 6.2, 6.3, 6.4, 6.5, 6.6, 6.7, 6.8, 6.9_

  - [x] 4.4 Criar o apoio de testes de fornecedores
    - Em `tests/apoio/dashboard_fornecedores.py`: fábrica `linha_empenho(**sobrescritas)` (dicionário bruto de `vw_empenho_atual`, no padrão de `test_dashboard_processos_servico.py`), `catalogo_de(linhas)` por `construir_catalogo`, repositórios falsos (`RepositorioProcessosFalso` com contador de chamadas de `empenhos_para_catalogo`, falha injetável e gancho para `threading.Barrier`; `RepositorioFornecedoresFalso` com `contratos_do_cnpj`, contador e falha injetável).
    - Estratégias Hypothesis reutilizáveis: CNPJs de 14 dígitos, `cnpj_credor` nulo, vazio ou de tamanho errado, `Decimal` de 2 casas com colunas opcionais nulas, `cod_elemento` nulo e `"-1"`, CPFs válidos e textos com CPF (a mesma técnica de `cpfs_st` e `textos_com_cpf_st` de `test_processos_catalogo_propriedades.py`) e catálogos com e sem `linhas_sem_processo`.
    - _Requirements: 12.1, 12.7, 12.9_

  - [x] 4.5 Escrever testes de contrato da lista (núcleo puro)
    - Em `tests/contrato/test_dashboard_fornecedores_lista.py`, sem banco e fora da marca `integracao`:
    - Grupo_Pessoa_Fisica com `cnpj_credor` nulo, vazio, com 11 e com 15 dígitos, inclusive linhas de `linhas_sem_processo` (processo sentinela `000000000000`); grupo ausente quando não há linha sem credor.
    - Selo `folha_pagamento` por CNPJ e por nome (maiúsculas e acento), e o selo não altera valores, ordem nem totais.
    - Nome de MEI com CPF no fim (decisão P2 = B, máscara da etapa 2B), montado por `catalogo_de` sobre `construir_catalogo`, chega sem os 11 dígitos em `nome`.
    - Busca por nome com acento e maiúsculas, por CNPJ com e sem pontuação, `q` de 11 dígitos devolvendo `itens` vazio, `q` de 10 e de 15 dígitos sem vazio automático, `q` curta levantando `ErroConsultaDashboard`.
    - Soma de `quantidade_empenhos` das tags igual ao tamanho do Recorte_Ano e `anos_disponiveis` igual para qualquer combinação de filtros.
    - Combinação de `ano_empenho`, `cod_elemento` repetido, `apenas_pagos` e `q`; filtros sem linha restante devolvendo totais `"0.00"` e contagens 0.
    - _Requirements: 11.7, 12.1, 12.7, 12.8, 12.9, 12.10, 12.11, 12.12_

  - [ ]* 4.6 Escrever teste de propriedade do agrupamento por credor
    - Em `tests/contrato/test_dashboard_fornecedores_propriedades_agrupamento.py` (Hypothesis), com `cnpj_credor` de 14 dígitos, nulo, vazio e de tamanhos variados.
    - **Property 1: Agrupamento por credor e grupo de pessoa física**
    - **Validates: Requirements 1.2, 3.1, 3.2, 3.3, 3.4, 3.6**

  - [ ]* 4.7 Escrever teste de propriedade do nome do fornecedor
    - No mesmo arquivo de agrupamento, com várias linhas por CNPJ e `credor_exibicao` distintos, para conferir o critério e o desempate.
    - **Property 3: Nome do fornecedor por agregação de texto**
    - **Validates: Requirements 1.5**

  - [ ]* 4.8 Escrever teste de propriedade dos campos principais
    - No mesmo arquivo de agrupamento, variando `cod_orgao`, `objeto` e o empenhado líquido de cada linha.
    - **Property 4: Campos "_principal" de uma única linha**
    - **Validates: Requirements 1.6**

  - [ ]* 4.9 Escrever teste de propriedade do selo da folha de pagamento
    - No mesmo arquivo de agrupamento, com CNPJs e nomes gerados (inclusive prefixo `folha de pagamento` com maiúsculas e acento) e conferência de que valores, ordem e contagens não mudam.
    - **Property 16: Selo da folha de pagamento**
    - **Validates: Requirements 7.1, 7.2, 7.3, 7.4, 7.5**

  - [ ]* 4.10 Escrever teste de propriedade da conservação de valores da lista
    - Em `tests/contrato/test_dashboard_fornecedores_propriedades_lista.py` (Hypothesis), comparando com uma soma de referência em `Decimal` escrita no teste, com e sem `apenas_pagos` e `q`.
    - **Property 2: Conservação de valores da lista**
    - **Validates: Requirements 1.3, 1.4, 2.4, 2.5, 4.7, 6.7, 6.8**

  - [ ]* 4.11 Escrever teste de propriedade da ordenação da lista
    - No mesmo arquivo da lista, inclusive com o Grupo_Pessoa_Fisica participando da ordenação.
    - **Property 5: Ordenação determinística da lista**
    - **Validates: Requirements 1.7**

  - [ ]* 4.12 Escrever teste de propriedade da paginação da lista
    - No mesmo arquivo da lista, com `limite` de 1 a 100 e `deslocamento` inclusive maior ou igual a `total`.
    - **Property 6: Paginação da lista**
    - **Validates: Requirements 1.8, 1.9, 1.10, 1.11**

  - [ ]* 4.13 Escrever teste de propriedade da combinação de filtros
    - Em `tests/contrato/test_dashboard_fornecedores_propriedades_filtros.py` (Hypothesis): o resultado com todos os filtros é a interseção dos resultados de cada filtro sobre o mesmo Recorte_Ano.
    - **Property 9: Combinação de filtros por interseção**
    - **Validates: Requirements 4.2, 4.3, 4.4, 4.5, 4.6, 5.7**

  - [ ]* 4.14 Escrever teste de propriedade das tags
    - No mesmo arquivo de filtros, com `cod_elemento` nulo e `"-1"`, e variando `cod_elemento`, `apenas_pagos` e `q` para provar que `tags` só depende de `ano_empenho`.
    - **Property 14: Tags cobrem o Recorte_Ano e independem dos demais filtros**
    - **Validates: Requirements 6.1, 6.2, 6.3, 6.4, 6.5**

  - [ ]* 4.15 Escrever teste de propriedade dos anos disponíveis
    - No mesmo arquivo de filtros.
    - **Property 15: `anos_disponiveis` independe dos filtros**
    - **Validates: Requirements 6.6**

  - [ ]* 4.16 Escrever teste de propriedade da classificação da busca
    - Em `tests/contrato/test_dashboard_fornecedores_propriedades_busca.py` (Hypothesis), com textos só numéricos (com pontuação) contra textos com letras.
    - **Property 11: Classificação da busca**
    - **Validates: Requirements 5.1, 5.2, 5.6**

  - [ ]* 4.17 Escrever teste de propriedade da busca por documento fora do intervalo de CNPJ
    - No mesmo arquivo de busca, com quantidades de dígitos ao redor de 11 e de 14, para qualquer catálogo e quaisquer outros filtros.
    - **Property 12: Busca por documento de 11 ou mais de 14 dígitos nunca casa**
    - **Validates: Requirements 5.3**

  - [ ]* 4.18 Escrever testes unitários adicionais do núcleo da lista
    - Em `tests/contrato/test_dashboard_fornecedores_unidades.py`: bordas de `eh_folha_pagamento` (nome que contém, mas não começa com, "folha de pagamento"), `chave_credor` com letras e espaços, `classificar_busca_fornecedor` com `q` só de pontuação e com espaços colapsados.
    - _Requirements: 3.2, 5.1, 5.2, 7.2_

- [x] 5. Núcleo puro do detalhe do fornecedor
  - [x] 5.1 Resumo, distribuição por órgão e empenhos do fornecedor
    - Em `services/dashboard_fornecedores.py`: montagem de `CabecalhoFornecedor` (nome pela regra de 1.5, `folha_pagamento`, `ano_empenho` nulo sem filtro) e `ResumoFornecedor` pelas Regras_Dinheiro sobre as linhas do CNPJ no Recorte_Ano.
    - `montar_por_orgao`: um elemento por `cod_orgao`, linhas sem `cod_orgao` num único elemento `Órgão não informado`, ordem por `empenhado` decrescente e `cod_orgao` crescente; a soma dos elementos fecha com o `resumo`.
    - `montar_empenho_fornecedor` e `paginar_empenhos_fornecedor`: campos de 9.6, ordem por `data_emissao` decrescente (nulas por último), `ano_empenho` e `cod_empenho` decrescentes; `total` igual a `resumo.quantidade_empenhos`; CNPJ sem linha no ano devolve resumo zerado e listas vazias.
    - _Requirements: 7.5, 8.8, 8.9, 8.11, 9.1, 9.2, 9.3, 9.4, 9.5, 9.6, 9.7, 9.9_

  - [x] 5.2 Contratos do fornecedor: vigência, valor e seção
    - `situacao_vigencia_contrato(data_fim, data_referencia)` (`vigente` quando `data_fim >= data_referencia`, `encerrado` quando menor, `sem_data` quando nula) e `dias_restantes_contrato` (diferença em dias, negativa quando encerrado, nula em `sem_data`); a coluna `status` de `vw_contrato_atual` é ignorada.
    - `mapear_contratos_fornecedor(linhas, *, data_referencia)`: `valor_atual` por `valor_atual_contrato` (principal mais aditamentos mais reajustes menos anulação, nulo como zero), `valor_suspeito` acima de `LIMITE_VALOR_CONTRATO_PLAUSIVEL`, `quantidade_suspeitos`, `total` e `truncado` a partir de `total` da janela; `desc_orgao` por `mascarar_texto` e `objeto` sem máscara, como a etapa 6.
    - `secao_contratos_fornecedor_indisponivel(data_referencia)`: `disponivel` falso, `itens` vazio e `motivo_indisponivel` com texto fixo (`MOTIVO_SECAO_INDISPONIVEL`); CNPJ sem contrato devolve `disponivel` verdadeiro, `total` 0 e `itens` vazio.
    - _Requirements: 10.3, 10.4, 10.5, 10.6, 10.7, 10.8, 10.9, 10.11, 10.12, 10.13, 10.14, 10.15, 10.16, 11.8_

  - [x] 5.3 Escrever testes de contrato do detalhe e dos contratos (núcleo puro)
    - Em `tests/contrato/test_dashboard_fornecedores_detalhe.py`, com `data_referencia` fixa e repositório falso do apoio:
    - `por_orgao` (soma igual ao `resumo`, órgão nulo, ordem), `empenhos` (ordem, paginação, total), CNPJ sem linha no ano.
    - `cabecalho.nome` de um MEI com CPF no fim chega sem os 11 dígitos, e `cabecalho.folha_pagamento` segue as mesmas regras da lista (por CNPJ e por nome).
    - `resumo` do detalhe igual ao item do mesmo CNPJ na lista chamada sem `cod_elemento` nem `apenas_pagos`, com e sem `ano_empenho`.
    - `situacao_vigencia` e `dias_restantes` (inclusive `data_fim_vigencia` igual à `data_referencia`), `valor_atual`, `valor_suspeito` e `quantidade_suspeitos`, teto de contratos com `truncado`, seção indisponível com texto fixo, CNPJ sem contrato, `desc_orgao` mascarado e `objeto` sem máscara, ausência de `cnpjs_credores` e `credores_pessoa_juridica` no JSON serializado.
    - _Requirements: 7.5, 8.9, 8.10, 8.11, 9.1, 9.2, 9.3, 9.4, 9.5, 9.7, 10.3, 10.4, 10.5, 10.6, 10.7, 10.8, 10.9, 10.12, 10.14, 10.15, 10.16, 11.7, 12.9, 12.13_

  - [ ]* 5.4 Escrever teste de propriedade da conservação por órgão
    - Em `tests/contrato/test_dashboard_fornecedores_propriedades_detalhe.py` (Hypothesis), com linhas de um CNPJ e `cod_orgao` nulo.
    - **Property 21: Conservação por órgão no detalhe**
    - **Validates: Requirements 9.1, 9.2, 9.3, 9.4**

  - [ ]* 5.5 Escrever teste de propriedade dos empenhos do fornecedor
    - No mesmo arquivo de detalhe, com `limite_empenhos` de 1 a 500, `deslocamento_empenhos` e datas nulas.
    - **Property 22: Empenhos do fornecedor: total, ordenação e paginação**
    - **Validates: Requirements 9.5, 9.6, 9.7, 9.8, 9.9**

  - [ ]* 5.6 Escrever teste de propriedade da consistência entre lista e detalhe
    - No mesmo arquivo de detalhe, com e sem `ano_empenho`, comparando o `resumo` com o item do CNPJ na lista sem `cod_elemento` nem `apenas_pagos`.
    - **Property 20: Consistência entre a lista e o detalhe**
    - **Validates: Requirements 8.9, 8.10, 8.11**

  - [ ]* 5.7 Escrever teste de propriedade do valor e da suspeição de contrato
    - No mesmo arquivo `test_dashboard_fornecedores_propriedades_contratos.py`, com `Decimal` gerados (inclusive nulos) e `status` variando sem efeito.
    - **Property 23: Valor e suspeição de contrato**
    - **Validates: Requirements 10.4, 10.5, 10.13**

  - [ ]* 5.8 Escrever teste de propriedade da situação de vigência
    - No mesmo arquivo de contratos, com datas geradas e `data_fim_vigencia` igual à `data_referencia`.
    - **Property 24: Situação de vigência e dias restantes**
    - **Validates: Requirements 10.6, 10.7, 10.8, 10.9, 10.10**

  - [ ]* 5.9 Escrever teste de propriedade da ordenação, do teto e dos campos sensíveis dos contratos
    - No mesmo arquivo de contratos, com contratos de origem que trazem `cnpjs_credores` e `credores_pessoa_juridica` preenchidos.
    - **Property 25: Ordenação, teto e campos sensíveis dos contratos**
    - **Validates: Requirements 10.1, 10.3, 10.11, 10.12, 10.14**

  - [x] 5.10 Escrever teste de propriedade da conservação por página
    - Tarefa obrigatória (sem `*`): é o único teste de propriedade que cobre o requisito 12.16 e não deve ser pulada junto com os demais testes de propriedade opcionais.
    - Em `tests/contrato/test_dashboard_fornecedores_propriedades_lista.py` (Hypothesis, com as estratégias de `tests/apoio/dashboard_fornecedores.py` da tarefa 4.4; criar o arquivo se as tarefas opcionais 4.10 a 4.12 não tiverem sido executadas): percorrer a Lista_Filtrada e os `empenhos` de um fornecedor do começo ao fim, com `limite` e `deslocamento` quaisquer, e conferir que a soma de `empenhado`, `liquidado` e `pago` das páginas é igual a `totais` (ou a `resumo`) e à soma das Regras_Dinheiro sobre o Recorte.
    - **Property 27: Conservação por página**
    - **Validates: Requirements 12.16**

  - [ ]* 5.11 Escrever testes unitários adicionais de vigência e valor de contrato
    - Em `tests/contrato/test_dashboard_fornecedores_detalhe_extras.py`: `data_fim_vigencia` um dia antes e um dia depois da `data_referencia`, virada de ano, valores nulos em todas as parcelas, valor exatamente no teto de R$ 10 bi.
    - _Requirements: 10.4, 10.5, 10.6, 10.7, 10.9_

- [x] 6. Serviço: `services/dashboard.py`
  - [x] 6.1 Criar consultas, exceção e novos parâmetros do construtor
    - `ConsultaFornecedores` (`q` com no máximo 100 caracteres, `cod_elemento: tuple[str, ...]`, `apenas_pagos`, `ano_empenho` de 2000 a 2100, `limite` de 1 a 100, `deslocamento >= 0`) e `ConsultaDetalheFornecedor` (`cnpj` com `^[0-9]{14}$`, `ano_empenho`, `limite_empenhos` de 1 a 500, `deslocamento_empenhos >= 0`), ambas com `ConfigDict` estrito e imutável como as demais.
    - `ErroFornecedorNaoEncontrado(ErroSmdhc)`, com o CNPJ no atributo `cnpj`.
    - `ServicoDashboardPadrao.__init__` ganha `repositorio_fornecedores: RepositorioFornecedores | None = None`, `fuso: str = "America/Sao_Paulo"` e `relogio_data: Callable[[], date] | None = None` (padrão: data corrente em `ZoneInfo(fuso)`), sem tocar nos parâmetros já existentes.
    - _Requirements: 2.8, 8.6, 10.10, 11.4, 11.11_

  - [x] 6.2 Implementar `listar_fornecedores`
    - Acrescentar o método ao Protocol `ServicoDashboard` e à `ServicoDashboardPadrao`: classificar `q` antes de qualquer acesso ao cache (consulta curta responde 422 sem carregar `vw_empenho_atual`), obter o snapshot por `_obter_catalogo()` (o mesmo `CacheTtl` de `buscar_processos`, sem segunda carga) e chamar a função de montagem da tarefa 4.3.
    - Falha da carga inicial vira `ErroCatalogoProcessosIndisponivel` (503 com texto fixo, que `_obter_catalogo` já produz) e a falta de `repositorio_processos` levanta `ErroConfiguracao` (503).
    - _Requirements: 1.1, 2.1, 2.2, 2.3, 2.7, 2.8, 5.4, 6.9_

  - [x] 6.3 Implementar `obter_fornecedor`
    - Acrescentar o método ao Protocol e à `ServicoDashboardPadrao`: obter o snapshot por `_obter_catalogo()`, separar as linhas do CNPJ em todo o cache (nenhuma linha levanta `ErroFornecedorNaoEncontrado`, que a API traduz em 404), montar cabeçalho, resumo, `por_orgao` e `empenhos` do Recorte_Ano e devolver `catalogo`.
    - Contratos: uma única consulta `repositorio_fornecedores.contratos_do_cnpj(cnpj, limite=LIMITE_CONTRATOS_FORNECEDOR)`, sem cache LRU, independente de `ano_empenho`, com `data_referencia = relogio_data()`. Qualquer exceção da consulta gera `secao_contratos_fornecedor_indisponivel` (só o tipo da exceção vai ao log) e a resposta continua 200. Sem `repositorio_fornecedores`, levantar `ErroConfiguracao` (503).
    - _Requirements: 2.1, 8.1, 8.6, 8.8, 8.11, 10.1, 10.2, 10.15, 10.16_

  - [x] 6.4 Escrever testes de contrato do serviço
    - Em `tests/contrato/test_dashboard_fornecedores_servico.py`, com os repositórios falsos do apoio e `relogio_data` fixo:
    - A rota de processos e as de fornecedores compartilham uma única carga do cache, inclusive sob chamadas concorrentes (`threading.Barrier`, no padrão de `test_cache_ttl.py`), em qualquer ordem de chamada.
    - Falha da carga responde `ErroCatalogoProcessosIndisponivel` sem a mensagem da exceção; CNPJ ausente levanta `ErroFornecedorNaoEncontrado`; `q` curta não chama `empenhos_para_catalogo`.
    - Falha em `contratos_do_cnpj` devolve a seção indisponível com texto fixo e o resto da resposta intacto; sem `repositorio_fornecedores` ou sem `repositorio_processos` levanta `ErroConfiguracao`.
    - _Requirements: 2.2, 2.3, 2.7, 2.8, 5.4, 10.15, 12.6, 12.13, 12.14_

  - [ ]* 6.5 Escrever teste de propriedade do erro que nunca vaza a causa
    - Em `tests/contrato/test_dashboard_fornecedores_propriedades_servico.py` (Hypothesis), com mensagens de exceção geradas que incluem trechos de SQL.
    - **Property 8: Erro de carga ou de seção nunca vaza a causa**
    - **Validates: Requirements 2.7, 2.8, 10.15**

  - [ ]* 6.6 Escrever teste de propriedade da carga única do cache
    - No mesmo arquivo de serviço, com `N` chamadas concorrentes às duas telas e cache frio.
    - **Property 28: Uma única carga do Cache_Empenhos para as duas telas**
    - **Validates: Requirements 2.1, 2.2, 2.3**

  - [ ]* 6.7 Escrever teste de propriedade do dinheiro como texto
    - Em `tests/contrato/test_dashboard_fornecedores_propriedades_respostas.py` (Hypothesis), serializando as respostas da lista e do detalhe: todo campo monetário casa com `^-?\d+\.\d{2}$` e nunca é número JSON.
    - **Property 7: Dinheiro como texto**
    - **Validates: Requirements 2.6**

  - [ ]* 6.8 Escrever teste de propriedade da ausência de CPF nas respostas
    - No mesmo arquivo de respostas, com `credor_exibicao` e `desc_orgao` de contrato contendo CPF válido (estratégias do apoio) e `objeto` de contrato com os mesmos dígitos, que sai idêntico ao da view.
    - **Property 17: Ausência de CPF nas respostas, com a exceção documentada do objeto de contrato**
    - **Validates: Requirements 11.7, 11.8**

- [x] 7. API: rotas, handler 404 e ligação no contexto
  - [x] 7.1 Criar o handler 404 em `api/app.py`
    - `ErroFornecedorNaoEncontrado` gera 404 `Fornecedor não encontrado`, como `application/problem+json`, no mesmo padrão de `ErroProcessoNaoEncontrado`.
    - _Requirements: 8.6, 11.9_

  - [x] 7.2 Criar as rotas em `api/rotas/dashboard.py`
    - `GET /v1/dashboard/fornecedores` com `q` (máx. 100), `cod_elemento` (`list[str]`, repetível), `apenas_pagos`, `ano_empenho` (2000 a 2100), `limite` (1 a 100, padrão 20) e `deslocamento` (>= 0).
    - `GET /v1/dashboard/fornecedores/{cnpj}` com `cnpj` por `Path(pattern=r"^[0-9]{14}$")` (a validação falha antes do corpo da rota, então o cache nunca é tocado com CPF contíguo de 11 dígitos, CPF pontuado, pontuação ou letras), `ano_empenho`, `limite_empenhos` (1 a 500, padrão 50) e `deslocamento_empenhos`.
    - Usar `_conferir_parametros` com os conjuntos permitidos de cada rota (só `cod_elemento` repetível; qualquer outro parâmetro desconhecido ou repetido responde 422). Só `GET`, `Depends(obter_operador)`, `response_model` das DTOs e `responses` documentando 404 (detalhe), 422 e 503 como `application/problem+json`.
    - Chamar o serviço dentro de `try`/`except ErroConsultaDashboard as exc` e levantar `ErroParametroConsulta(exc.detalhe, erros=exc.erros) from exc`, como as rotas `/processos` já fazem; sem isso, a `q` curta responde 500 em vez de 422.
    - Um `cnpj` com barra (como o CNPJ pontuado `12.345.678/0001-95`) vira dois segmentos de caminho, não casa com a rota `/fornecedores/{cnpj}` e responde 404 como Problema_HTTP pelo handler de `StarletteHTTPException`; não criar rota nem tratamento extra para esse caso.
    - Na mesma tarefa que cria as rotas (o teste de inventário passaria a falhar já neste ponto), atualizar `tests/contrato/test_dashboard.py`: `test_rotas_do_dashboard_sao_so_get_e_dependem_de_obter_operador` compara por igualdade exata `{r.path for r in rotas_dashboard.router.routes}` com `_ROTAS`. Acrescentar a `_ROTAS` as duas rotas novas, `/v1/dashboard/fornecedores` e `/v1/dashboard/fornecedores/{cnpj}`, e rodar `.venv/bin/pytest tests/contrato/test_dashboard.py` para confirmar que o teste passa.
    - _Requirements: 1.8, 4.1, 4.8, 4.9, 4.10, 5.5, 8.2, 8.3, 8.4, 8.7, 8.12, 9.8, 11.1, 11.2, 11.3, 11.9, 12.17_

  - [x] 7.3 Ligar o repositório e o fuso em `bootstrap.criar_contexto_api`
    - Passar `RepositorioFornecedoresPsycopg` (pool de leitura) e `fuso=config.fuso` ao `ServicoDashboardPadrao`; ajustar `api/dependencias.py` apenas se necessário. Sem credencial de leitura, as duas rotas continuam respondendo 503.
    - _Requirements: 2.8, 10.10, 11.4, 11.11_

  - [x] 7.4 Escrever testes de contrato das rotas
    - Em `tests/contrato/test_dashboard_fornecedores_rotas.py`, com `TestClient` e serviço de repositórios falsos:
    - As duas rotas só têm `GET` no OpenAPI, dependem de `obter_operador` e documentam 404, 422 e 503 como `application/problem+json`; `tests/contrato/test_api.py:192` não muda.
    - Todo valor monetário das duas respostas é string com 2 casas decimais.
    - 422 para parâmetro desconhecido, parâmetro repetido (fora `cod_elemento`), `limite` e `deslocamento` inválidos, `ano_empenho` inválido, `apenas_pagos` não booleano, `q` curta e `q` longa.
    - CNPJ de 14 dígitos ausente do cache responde 404; documento com pontuação sem barra (`12.345.678-0001-95`) ou com letras (`1234567800019A`) responde 422; CNPJ pontuado com barra (`12.345.678/0001-95`) responde 404 como Problema_HTTP (`application/problem+json`), sem eco de CPF_Contiguo nem de CPF_Pontuado no corpo; falha de carga responde 503 sem vazar a causa; sem credencial responde 503 nas duas rotas.
    - _Requirements: 8.4, 11.1, 11.2, 11.3, 11.9, 12.2, 12.3, 12.4, 12.6_

  - [x] 7.5 Escrever teste de recusa de CPF contíguo e pontuado no caminho do detalhe
    - Em `tests/contrato/test_dashboard_fornecedores_lgpd.py`: `GET /v1/dashboard/fornecedores/{11 dígitos}` responde 422 como Problema_HTTP, o corpo serializado inteiro não contém os 11 dígitos em `title`, `detail`, `instance` nem `erros`, e o contador de `empenhos_para_catalogo` do repositório falso continua em zero.
    - Mesmo teste, parametrizado, com o CPF pontuado: `GET /v1/dashboard/fornecedores/123.456.789-01` responde 422 com `Content-Type` `application/problem+json`, o corpo serializado inteiro não contém o CPF nem na forma pontuada (`123.456.789-01`) nem na contígua (`12345678901`), `instance` termina em `[documento-protegido]` e o contador de `empenhos_para_catalogo` continua em zero.
    - Cobrir um CPF com dígito verificador válido e uma sequência de dígitos repetidos sem dígito verificador válido, nas duas formas, para não depender de `cpf_valido`.
    - _Requirements: 8.3, 8.4, 8.5, 8.12, 12.5_

  - [x] 7.6 Escrever teste de ligação do bootstrap
    - Em `tests/contrato/test_dashboard_fornecedores_bootstrap.py`: `criar_contexto_api` liga `RepositorioFornecedoresPsycopg` ao pool de leitura e passa `fuso` e `dashboard_cache_ttl_s` ao serviço; sem credencial de leitura, o serviço não tem repositórios e as rotas respondem 503.
    - _Requirements: 2.8, 11.4, 11.11_

  - [ ]* 7.7 Escrever teste de propriedade dos parâmetros inválidos
    - Em `tests/contrato/test_dashboard_fornecedores_propriedades_rotas.py` (Hypothesis), com nomes de parâmetro aleatórios, repetições de parâmetros de valor único e valores fora do domínio, nas duas rotas.
    - **Property 10: Parâmetro desconhecido, repetido ou fora do domínio**
    - **Validates: Requirements 4.8, 4.9, 4.10, 8.7**

  - [ ]* 7.8 Escrever teste de propriedade da busca curta
    - No mesmo arquivo de rotas, com `q` de menos de 3 dígitos ou de menos de 3 caracteres normalizados: 422 e `empenhos_para_catalogo` com zero chamadas.
    - **Property 13: Busca curta não aciona o Cache_Empenhos**
    - **Validates: Requirements 5.4**

  - [ ]* 7.9 Escrever teste de propriedade da instância do erro
    - Em `tests/contrato/test_dashboard_fornecedores_propriedades_caminho.py` (Hypothesis), com qualquer sequência de 11 dígitos, contígua ou no formato pontuado `\d{3}\.\d{3}\.\d{3}-\d{2}` (com ou sem dígito verificador válido, em nenhuma das duas formas), como `{cnpj}`: o corpo inteiro do 422 não contém o documento em nenhuma das duas formas e o cache não é carregado.
    - **Property 18: Instância do erro nunca ecoa um documento de 11 dígitos, contíguo ou pontuado**
    - **Validates: Requirements 8.3, 8.4, 8.5, 8.12, 12.5**

  - [ ]* 7.10 Escrever teste de propriedade da validação e da existência do CNPJ
    - No mesmo arquivo de caminho, com strings de um único segmento fora de `^[0-9]{14}$` (CPF contíguo, CPF pontuado, pontuação sem barra, letras, 11 dígitos) respondendo 422 e CNPJs de 14 dígitos ausentes do cache respondendo 404.
    - Acrescentar o caso do CNPJ com barra: strings com `/` no lugar de `{cnpj}`, incluindo o CNPJ pontuado `12.345.678/0001-95`, respondem 404 como Problema_HTTP (`application/problem+json`), não 422, com corpo serializado sem CPF_Contiguo nem CPF_Pontuado, e o cache não é carregado.
    - **Property 19: Validação e existência do CNPJ no caminho do detalhe**
    - **Validates: Requirements 8.2, 8.4, 8.6, 12.6**

- [x] 8. Checkpoint - Verificações Python
  - Rodar `.venv/bin/pytest -m "not integracao"`, `.venv/bin/ruff check`, `.venv/bin/ruff format --check`, `.venv/bin/mypy src tests` e `.venv/bin/lint-imports` (os 6 contratos do import-linter satisfeitos).
  - Conferir com `git diff --stat` que `tests/contrato/test_api.py` não foi alterado.
  - Ensure all tests pass, ask the user if questions arise.
  - _Requirements: 11.6, 20.1_

- [x] 9. Contrato OpenAPI do front
  - [x] 9.1 Regenerar `schema.openapi.json` e `lib/api-types.ts`
    - Gerar `front-end-next/schema.openapi.json` a partir de `create_app().openapi()` (sem banco), serializado com `json.dumps(..., sort_keys=True, ensure_ascii=False, indent=2)`, como manda `front-end-next/README.md`. Na raiz do repositório, rodar o comando exato do README: `.venv/bin/python -c "import json; from smdhc_etl.api.app import create_app; print(json.dumps(create_app().openapi(), ensure_ascii=False, indent=2, sort_keys=True))" > front-end-next/schema.openapi.json`. Em seguida, rodar `npm run gerar:tipos` em `front-end-next/`.
    - Conferir com `git diff --stat front-end-next/schema.openapi.json` que o arquivo só ganha o que vem das duas rotas e dos schemas novos (a mesma convenção reproduz o restante do arquivo versionado), e que as duas rotas e os schemas `RespostaListaFornecedores`, `ItemFornecedor` e `RespostaDetalheFornecedor` aparecem nos dois arquivos.
    - _Requirements: 11.10_

  - [x] 9.2 Escrever teste que compara o schema do front com o OpenAPI da aplicação
    - Em `tests/contrato/test_dashboard_fornecedores_openapi.py`: `front-end-next/schema.openapi.json` contém `GET /v1/dashboard/fornecedores` e `GET /v1/dashboard/fornecedores/{cnpj}` e coincide com `create_app(contexto=...).openapi()`.
    - O teste serializa os dois lados com a mesma convenção do passo 9.1, `json.dumps(..., sort_keys=True, ensure_ascii=False, indent=2)`, e compara as duas strings: o arquivo é lido (UTF-8) e passa por `json.loads` antes, para não depender do `\n` final que o `print` do comando acrescenta nem da ordem de iteração do dicionário.
    - _Requirements: 11.10_

- [x] 10. Front: cliente HTTP, mappers e hook
  - [x] 10.1 Acrescentar `getFornecedores` e `getFornecedor` em `lib/api.ts`
    - Ler `front-end-next/AGENTS.md` e o guia relevante em `front-end-next/node_modules/next/dist/docs/` antes de editar.
    - Tipos `RespostaListaFornecedores`, `ItemFornecedor` e `RespostaDetalheFornecedor` vindos de `lib/api-types.ts`, mais `FiltrosFornecedores` e `OpcoesFornecedor`.
    - `getFornecedores(filtros)`: `GET /v1/dashboard/fornecedores` por `request`, um parâmetro `cod_elemento` por tag, sem `ano_empenho` quando é "Todos os anos", `apenas_pagos` e `q` só quando preenchidos, no padrão de `getBuscaProcessos`.
    - `getFornecedor(cnpj, opcoes)`: remove a pontuação do CNPJ e envia só os 14 dígitos; sem 14 dígitos, rejeita a chamada sem enviar requisição; repassa `ano_empenho`, `limite_empenhos` e `deslocamento_empenhos`.
    - Os stubs antigos (`getCredores`, `getFornecedoresDashboard`) ficam até a tarefa 11.7, para o front continuar compilando.
    - _Requirements: 14.1, 14.2, 14.3, 14.4_

  - [x] 10.2 Acrescentar funções de apresentação em `lib/mappers.ts`
    - Funções puras, sem somar dinheiro: `formatarCnpj` (`00.000.000/0000-00`), `urgenciaContrato(dias_restantes, situacao_vigencia)` (texto e faixa de cor: "Faltam N dias" ou "Falta 1 dia", vermelho até 30, âmbar até 60, verde acima de 60; "Vence hoje" em 0; "Encerrado há N dias"; "Sem data de vigência"), `rotuloSituacaoVigencia` (`Vigente`, `Encerrado`, `Sem data`), `ordenarContratos` (por valor ou por dias, com valor não numérico ou `dias_restantes` nulo por último), `proporcaoBarra` e `percentual` com `paraNumero` (`null` quando o denominador é zero, sem `NaN`) e `descreverRecorte` (ano ou "Todos os anos", tags e busca).
    - A remoção de `buildFornecedores` fica para a tarefa 11.7.
    - _Requirements: 13.4, 16.8, 16.9, 17.4, 18.7, 18.8, 18.9, 18.10, 18.11, 18.12, 18.13_

  - [x] 10.3 Reescrever `hooks/useCredores.ts`
    - `useCredores(filtros)` devolve `UseApiResult<RespostaListaFornecedores | null>` sobre `useApi` e `getFornecedores`: `q` com debounce de 300 ms por `useDebounce` e omitido abaixo de 3 caracteres (ou de 3 dígitos, quando só tem dígitos e separadores), reaproveitando `termoBuscaValido` de `hooks/useEmpenhos.ts` ou a mesma regra; `ano_empenho`, `cod_elemento`, `apenas_pagos`, `limite` e `deslocamento` nas dependências.
    - `useCredor(cnpj, ano, opcoes)` devolve `UseApiResult<RespostaDetalheFornecedor | null>`; com `cnpj` nulo, `data` é `null` e nenhuma requisição sai. Respostas antigas são descartadas pelo `useApi`, e o `ApiError` expõe `title` e `detail`.
    - _Requirements: 14.5, 14.6, 14.7, 14.8, 14.9, 14.10, 14.11_

- [x] 11. Front: tela Fornecedores com dados reais
  - [x] 11.1 Lista, ano, paginação e estados em `features/Fornecedores.tsx`
    - Trocar `getFornecedoresDashboard` e `useApi` por `useCredores`; remover `parseBRL` (percentuais por `paraNumero`) e identificar a seleção por CNPJ, não por posição.
    - Ano: uma chamada inicial leve (`limite=1`, sem `ano_empenho`) só para ler `anos_disponiveis`; o ano inicial é o maior valor (2026 com os dados atuais) e o seletor lista os anos em ordem decrescente mais "Todos os anos", que consulta sem `ano_empenho`.
    - Paginação de 20 por página com `deslocamento = (página - 1) * 20`, total e intervalo vindos da API, "anterior" desabilitada na primeira página e "próxima" na última; mudar ano, tags, `apenas_pagos` ou busca volta à página 1, e mudar ano ou tags limpa a seleção.
    - Indicador de carregamento, `ErroApi` com `title` e `detail` em caso de erro e a mensagem "Nenhum fornecedor encontrado" com `itens` vazio.
    - _Requirements: 13.1, 13.4, 13.5, 15.1, 15.2, 15.3, 15.4, 15.5, 15.6, 15.7, 15.8, 15.9, 15.10, 15.11, 15.12, 15.13_

  - [x] 11.2 Tags, filtros e panorama
    - Remover `EXPENSE_TAGS` e os literais "(964)", "R$ 109.565.500,95", "R$ 81.139.333,70", "R$ 74.624.133,70", "46 Empenhos", "74,5% do total empenhado" e "100% da liquidação efetuada".
    - Uma tag por `Tag_Elemento` com `cod_elemento`, `desc_elemento` e `quantidade_empenhos`; "Todos os tipos" com a soma de `quantidade_empenhos` das tags; seleção múltipla envia um `cod_elemento` por tag e, com todas selecionadas, consulta sem `cod_elemento`; "Apenas empresas pagas nesta classificação (pago > 0)" envia `apenas_pagos`; aviso "Elemento de despesa não informado pela fonte neste período" quando todas as tags são `-1`.
    - Quatro cartões de panorama (sem fornecedor selecionado) com `totais.empenhado`, `totais.liquidado`, `totais.pago` e `totais.quantidade_empenhos` mais `totais.quantidade_credores`, por `formatBRL`; percentuais por `paraNumero` (liquidado sobre empenhado, pago sobre liquidado) com "—" quando o denominador é zero; descrição do recorte aplicado e `catalogo.carregado_em` como momento de atualização.
    - _Requirements: 13.1, 13.2, 16.1, 16.2, 16.3, 16.4, 16.5, 16.6, 16.7, 16.8, 16.9, 16.10, 16.11_

  - [x] 11.3 Cartões de fornecedor, folha de pagamento, pessoa física e seleção
    - Cartão com `orgao_principal`, `nome`, CNPJ formatado, `quantidade_empenhos`, `empenhado`, `liquidado`, `pago`, `politica_principal` e `projeto_atividade_principal`; `objeto_principal` quando não nulo; órgãos adicionais quando `quantidade_orgaos > 1`; barra de proporção sem `NaN` com `empenhado` igual a `"0.00"`; `nome` exatamente como a API devolve.
    - Selo "Folha de pagamento" quando `folha_pagamento` é verdadeiro. Pessoa física: título "CPF protegido (LGPD)", sem linha de CNPJ e sem os botões "Selecionar" e "Isolar", fora da lista suspensa de fornecedores.
    - "Selecionar" alterna o CNPJ mantendo os demais; "Isolar" deixa só ele; a seleção e os dados dos selecionados sobrevivem à troca de página (guardar o `ItemFornecedor` de cada CNPJ selecionado); "Detalhes selecionados" mostra `nome`, `orgao_principal` e `politica_principal`; a lista suspensa traz só itens da página atual que não são pessoa física.
    - _Requirements: 13.1, 17.1, 17.2, 17.3, 17.4, 17.5, 17.6, 17.7, 17.8, 17.9, 17.10, 17.11, 17.12, 17.13, 17.14_

  - [x] 11.4 Detalhe: cabeçalho, distribuição por órgão e empenhos
    - Remover `ORGAOS_DONUT` e `ORGAOS_BAR` e os literais "2023 - 2026", "R$ 69,8M", "FAASP Líder" e "Total: 5 Registros".
    - O Fornecedor_Ativo é o primeiro CNPJ da seleção; `useCredor(cnpjAtivo, ano)` usa o mesmo `ano_empenho` da lista. Cabeçalho com o `nome` quando há mais de um selecionado e selo "Folha de pagamento" quando aplicável.
    - Rosca e barras de "Distribuição por Órgão Executante" a partir de `por_orgao` (valores por `paraNumero`, sem agrupar nem somar no navegador), com `resumo.empenhado` por `formatBRL` no centro da rosca, selo do período (ano ou "Todos os anos") e selo de liderança com `desc_orgao` do primeiro elemento.
    - Tabela de empenhos do Fornecedor_Ativo com paginação por `limite_empenhos` e `deslocamento_empenhos` e total `empenhos.total`. Carregamento e erro (`ErroApi`, inclusive 404) ficam só na área do detalhe, com a lista visível.
    - _Requirements: 13.1, 13.2, 13.5, 18.1, 18.2, 18.3, 18.4, 18.17, 18.18, 18.19_

  - [x] 11.5 Detalhe: contratos com vigência e urgência
    - Remover `CONTRATOS_DATA`, o `getUrgencyBadge` antigo e os literais "18 contratos ativos · 9 históricos".
    - Tabela com `nk_contrato` ou `numero_original_contrato`, `cod_processo`, `desc_orgao`, `objeto`, valor por `formatBRL`, vigência (`data_fim_vigencia` em dd/mm/aaaa), selo de urgência por `urgenciaContrato`, situação por `rotuloSituacaoVigencia` e `contratos.total`; "Valor inconsistente na fonte" quando `valor_suspeito` é verdadeiro.
    - Ordenação por valor ou por dias no navegador (`ordenarContratos`); aviso de truncamento com o número exibido e `contratos.total`; `motivo_indisponivel` quando `disponivel` é falso, mantendo as demais seções; "Nenhum contrato encontrado para este CNPJ" quando `itens` está vazio e `disponivel` é verdadeiro.
    - _Requirements: 13.1, 13.2, 18.5, 18.6, 18.7, 18.8, 18.9, 18.10, 18.11, 18.12, 18.13, 18.14, 18.15, 18.16_

  - [x] 11.6 Cartão "Histórico de versões indisponível"
    - Com Fornecedor_Ativo, exibir um cartão compacto "Histórico de versões indisponível", explicando que o banco guarda apenas a versão ativa de cada credor, sem consultar a API.
    - Remover `versionsForSupplier`, o tipo `CredorVersion`, a linha do tempo de versões, o botão "Ver diferenças", o estado `diffVersion` e o uso de `ProcessSlideOver` (e seu import).
    - _Requirements: 13.1, 19.1, 19.2, 19.3, 19.4_

  - [x] 11.7 Remover stubs e código morto e conferir os literais proibidos
    - Em `lib/api.ts`, remover `getCredores`, `getFornecedoresDashboard` e os imports que ficarem sem uso (`DCredor`, `buildFornecedores`); em `lib/mappers.ts`, remover `buildFornecedores`. O tipo `DCredor` de `data/schema.ts` não é tocado.
    - Conferir com `grep` em `front-end-next/` (fora de `node_modules`) que não restam `EXPENSE_TAGS`, `ORGAOS_DONUT`, `ORGAOS_BAR`, `CONTRATOS_DATA`, `versionsForSupplier`, `CredorVersion`, `getCredores`, `getFornecedoresDashboard`, `buildFornecedores` nem os literais "R$ 109.565.500,95", "R$ 81.139.333,70", "R$ 74.624.133,70", "46 Empenhos", "18 contratos ativos · 9 históricos", "74,5% do total empenhado", "100% da liquidação efetuada", "(964)", "R$ 69,8M", "Total: 5 Registros", "2023 - 2026" e "FAASP Líder".
    - Conferir `parseBRL` só em `features/Fornecedores.tsx` (requisito 13.4): `features/Emendas.tsx` tem uma cópia própria, que é da etapa 8 e não se toca.
    - _Requirements: 13.1, 13.2, 13.3, 13.4_

- [x] 12. Checkpoint - Verificações do front
  - No diretório `front-end-next`, rodar `npx tsc --noEmit` (sem erros), `npm run build` (passando) e `npm run lint` (sem erro novo nos arquivos alterados; linha de base de 24/11/2026: 35 erros e 28 avisos).
  - Ensure all tests pass, ask the user if questions arise.
  - _Requirements: 20.2, 20.3_

- [-] 13. Checkpoint final - Verificações e teste manual com API e Next no ar
  - Repetir a Verificação Python (`.venv/bin/pytest -m "not integracao"`, `ruff check`, `ruff format --check`, `mypy src tests`, `lint-imports`) e a do front (`tsc`, `build`, `lint`). Os testes `-m integracao` só rodam se o usuário autorizar.
  - Subir a API com `.venv/bin/smdhc-etl api servir` (`127.0.0.1:8000`) e o Next, em `front-end-next/`, com `npm run build && npm run start -- -p 3000`, em processos de fundo. O script `start` do `package.json` já fixa `-H 127.0.0.1` (`next start -H 127.0.0.1`), então o Next escuta em `127.0.0.1:3000`. Não usar `npm run dev`: nesta instância o modo de desenvolvimento do Next trava e corrompe o diretório `.next`. Se a ferramenta de processos de fundo não aceitar `&&`, rodar `npm run build` antes e subir `npm run start -- -p 3000` em fundo.
  - O acesso ao banco real (pelo `.env`) é somente leitura e está autorizado pelo usuário só por três canais: `curl` às rotas da API, o Script_Varredura em `/tmp` e as medições de tempo. Nenhum outro acesso ao banco.
  - Pela API (`/api/smdhc/v1/dashboard/fornecedores`), com `ano_empenho=2026`: `limite` 20, 20 tags e Grupo_Pessoa_Fisica com 364 empenhos e cerca de R$ 2,5 mi. Sem `ano_empenho`: `totais.quantidade_empenhos` 44.083, `totais.quantidade_credores` 1.832, GRANTERRA em primeiro (cerca de R$ 491 mi) e a Folha_Executivo em segundo (cerca de R$ 175,4 mi, `folha_pagamento` verdadeiro). Esses valores foram medidos em 25/11/2026 e podem mudar com uma carga nova do banco.
  - CPF fictício em `/api/smdhc/v1/dashboard/fornecedores/{CPF}`, nas duas formas, contígua (`{11 dígitos}`) e pontuada (`123.456.789-01`), responde 422 como Problema_HTTP (`application/problem+json`) com corpo sem nenhuma ocorrência de CPF contíguo nem pontuado; CNPJ de 14 dígitos fora do cache responde 404.
  - Script_Varredura (script temporário fora do repositório, por exemplo em `/tmp`, que imprime só contagens): percorrer as respostas das duas rotas para cada ano de `anos_disponiveis` e para "Todos os anos" e contar CPFs válidos com `cpf_valido` de `utils/lgpd.py` nos nomes e textos do cache, excluindo o `objeto` de contrato. Esperado: 0.
  - Com o cache aquecido, a lista e a busca por nome respondem em menos de 1 s (20 repetições).
  - Conferência na tela, feita por uma pessoa com navegador (o agente deixa esta parte registrada como pendente, sem marcá-la como feita). Na tela `/fornecedores`, sem erro de execução no navegador: lista do ano mais recente com 20 cartões por página e cartões de panorama iguais ao `totais` da API; troca de ano; seleção de tags; "Apenas empresas pagas"; busca por nome, por CNPJ e por 11 dígitos (sem resultados); paginação; seleção e isolamento de fornecedor; detalhe com gráficos, contratos e empenhos; cartão "Histórico de versões indisponível"; cartão de pessoa física sem botões.
  - Ao concluir, encerrar somente os processos iniciados pela execução que escutam nas portas 8000 (API) e 3000 (Next), pelo PID devolvido ao iniciar cada processo ou localizando-o com `lsof -i :8000` e `lsof -i :3000` antes de encerrar, de modo que nenhum processo escute nessas portas e o usuário possa fazer a conferência visual no navegador. Conferir com `git status` que nenhum `.env` ou segredo entrou no commit.
  - Ensure all tests pass, ask the user if questions arise.
  - _Requirements: 1.12, 20.1, 20.2, 20.3, 20.4, 20.5, 20.6, 20.7, 20.8, 20.9, 20.10, 20.11, 20.12, 20.13, 20.14_

## Notes

- Tarefas com `*` são opcionais e podem ser puladas para um MVP: os testes de propriedade (Hypothesis) das Properties 1 a 26 e 28 e os testes unitários adicionais (1.3, 4.18 e 5.11). Nenhuma tarefa de implementação é opcional. Os testes de contrato exigidos pelo requisito 12 (tarefas 1.2, 3.2, 4.5, 5.3, 6.4, 7.4, 7.5, 7.6 e 9.2), o teste de propriedade 5.10 (Property 27) e o apoio de testes (4.4) não levam `*`.
- O requisito 12.16 pede ao menos um teste de propriedade, e a Property 27 (tarefa 5.10) é o teste que o cobre. Ela é obrigatória (sem `*`), de modo que quem executa só as tarefas obrigatórias roda esse teste e atende o 12.16. Nenhuma outra tarefa referencia o 12.16, então nenhuma tarefa que o cubra está marcada como opcional.
- As duas travas de inventário do requisito 12.17 são atualizadas na tarefa que cria o item novo, para que a suíte não falhe entre as tarefas: `consulta_contratos_por_cnpj` entra em `test_dashboard_processos_rotas.py` na tarefa 3.1, e as duas rotas entram em `_ROTAS` de `test_dashboard.py` na tarefa 7.2.
- Cada propriedade do design (1 a 28) tem uma sub-tarefa própria: 1 em 4.6; 2 em 4.10; 3 em 4.7; 4 em 4.8; 5 em 4.11; 6 em 4.12; 7 em 6.7; 8 em 6.5; 9 em 4.13; 10 em 7.7; 11 em 4.16; 12 em 4.17; 13 em 7.8; 14 em 4.14; 15 em 4.15; 16 em 4.9; 17 em 6.8; 18 em 7.9; 19 em 7.10; 20 em 5.6; 21 em 5.4; 22 em 5.5; 23 em 5.7; 24 em 5.8; 25 em 5.9; 26 em 3.3; 27 em 5.10; 28 em 6.6.
- A correção de LGPD fica em `resposta_problema` (`api/esquemas.py`), o ponto único por onde passam todos os handlers de `api/app.py`, em vez de repetir a máscara em cada handler, e `mascarar_caminho` cobre o CPF contíguo (11 dígitos) e o pontuado (`\d{3}\.\d{3}\.\d{3}-\d{2}`), critérios 8.5, 8.12 e 12.5. O handler de 422 (`_tratar_erro_validacao`) só muda se a leitura da tarefa 1.1 mostrar eco do valor em outro campo.
- O import-linter é coberto por 2.2 (registro do módulo em `pyproject.toml` e `PROIBICOES`, com `lint-imports` e `tests/arquitetura`) e conferido de novo nos checkpoints 8 e 13.
- O teste manual (tarefa 13) é o critério de conclusão do `plano-revisado.md` para a etapa 7. O front não tem executor de testes, então a verificação dele é `tsc`, `build`, `lint` e esse teste manual.
- A tarefa 13 tem uma parte que um agente executa e outra que exige uma pessoa. O agente sobe a API e o Next em modo de produção (`npm run build && npm run start -- -p 3000`, nunca `npm run dev`), faz as consultas somente leitura ao banco real por `curl`, pelo Script_Varredura em `/tmp` e pelas medições de tempo (autorizadas pelo usuário) e, ao concluir, encerra só os processos que iniciou nas portas 8000 e 3000. A conferência na tela `/fornecedores` (troca de ano, tags, busca, seleção, detalhe, cartões) exige uma pessoa com navegador: o agente deixa essa parte registrada como pendente, sem marcá-la como feita, e deixa a tarefa 13 aberta para o usuário concluir e confirmar.
- O log de acesso do `uvicorn` continua gravando o caminho completo de uma requisição inválida, inclusive os 11 dígitos (ou a pontuação do CPF pontuado). É um risco residual de operação registrado no design e fora do escopo deste plano.
- Documentação em `docs/` não faz parte deste plano.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1", "2.1", "3.1"] },
    { "id": 1, "tasks": ["1.2", "1.3", "2.2", "3.2", "3.3", "4.1", "4.4", "6.1"] },
    { "id": 2, "tasks": ["4.2", "4.16", "7.1", "7.3"] },
    { "id": 3, "tasks": ["4.3", "4.6", "4.18", "7.6"] },
    { "id": 4, "tasks": ["4.5", "4.7", "4.10", "4.13", "4.17", "5.1", "6.2"] },
    { "id": 5, "tasks": ["4.8", "4.11", "4.14", "5.2", "5.4"] },
    { "id": 6, "tasks": ["4.9", "4.12", "4.15", "5.3", "5.5", "5.7", "6.3"] },
    { "id": 7, "tasks": ["5.6", "5.8", "5.10", "5.11", "6.4", "7.2"] },
    { "id": 8, "tasks": ["5.9", "6.5", "6.7", "7.4", "7.5", "7.7", "7.9"] },
    { "id": 9, "tasks": ["6.6", "6.8", "7.8", "7.10"] },
    { "id": 10, "tasks": ["8"] },
    { "id": 11, "tasks": ["9.1"] },
    { "id": 12, "tasks": ["9.2", "10.1", "10.2"] },
    { "id": 13, "tasks": ["10.3"] },
    { "id": 14, "tasks": ["11.1"] },
    { "id": 15, "tasks": ["11.2"] },
    { "id": 16, "tasks": ["11.3"] },
    { "id": 17, "tasks": ["11.4"] },
    { "id": 18, "tasks": ["11.5"] },
    { "id": 19, "tasks": ["11.6"] },
    { "id": 20, "tasks": ["11.7"] },
    { "id": 21, "tasks": ["12"] },
    { "id": 22, "tasks": ["13"] }
  ]
}
```
