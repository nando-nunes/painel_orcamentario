# Implementation Plan: Emendas com dados reais

## Overview

Este plano liga a tela Emendas (`front-end-next/features/Emendas.tsx`, rota `/emendas`) ao que o banco tem, sem números inventados (etapa 8 de `.agents/tasks/plano-integracao-front-end/plano-revisado.md`). O back-end ganha um endpoint somente leitura no router `/v1/dashboard`: `GET /v1/dashboard/emendas/empenhos`, que filtra por `is_emenda_parlamentar` o `CatalogoProcessos` em memória das etapas 6 e 7, sem carga nova de `vw_empenho_atual` e sem consulta SQL nova. O front troca os dados fixos por três fontes, todas pelo caminho `/api/smdhc/*`: o grupo `emendas` de `GET /v1/dashboard/kpis` (KPIs), `GET /v1/dotacao_atual?is_emenda_parlamentar=true&limite=1000` (lista) e a rota nova (notas de empenho).

As tarefas seguem `requirements.md` e `design.md` desta spec, nesta ordem:

1. Back-end, módulo `services/dashboard_emendas.py`: DTOs e constantes, registro em `pyproject.toml` e em `PROIBICOES`, docstring de `LinhaEmpenho`.
2. Núcleo puro: filtro por `is_emenda_parlamentar` sobre `linhas_por_processo` e `linhas_sem_processo`, ordenação, paginação e totais pelas regras de dinheiro, com o apoio de testes e os testes de contrato e de propriedade.
3. Serviço: `obter_empenhos_emendas` no `ServicoDashboard` e no `ServicoDashboardPadrao`, reaproveitando `_obter_catalogo()`.
4. API: rota `GET /v1/dashboard/emendas/empenhos`, com a trava `_ROTAS` e o `schema.openapi.json` atualizados na mesma tarefa, e os testes de rota, de LGPD e de propriedade.
5. Checkpoint das verificações Python.
6. Contrato OpenAPI do front: `lib/api-types.ts` (gerado a partir do `schema.openapi.json`, que a tarefa 4.1 já regenerou e a 6.1 confere) e o teste de coincidência.
7. Front: `lib/api.ts`, `lib/mappers.ts` e `hooks/useEmendas.ts`.
8. Front: `features/Emendas.tsx` em passos pequenos e sequenciais, e remoção do código sem uso (`getEmendas`, `buildEmendas`, `EmendaComDimensoes`, `FatoEmenda`).
9. Checkpoint das verificações do front.
10. Checkpoint final: verificações Python e do front, teste manual com a API e o Next (produção) no ar, e conferência visual pendente para o usuário.

Regras comuns que valem para todas as tarefas:

- Só GET, sem CORS e sem `NEXT_PUBLIC_API_URL`; o navegador fala só com o Next, em `/api/smdhc/*`. Não alterar `tests/contrato/test_api.py:192`.
- SQL só em `db/repositorios/`, sobre as tabelas de `db/schema_api.py`. Esta etapa não cria SQL nem função `consulta_*`, então a trava de inventário de `tests/contrato/test_dashboard_processos_rotas.py` não muda. `api/rotas` chama só `services`, e os 6 contratos do import-linter continuam valendo.
- Dinheiro como string de 2 casas (`"1234.50"`); somas em `Decimal` no back-end. O front só formata (`formatBRL`) e usa `paraNumero`, `percentual` e `formatPercent` para exibição; nenhum valor monetário é somado ou subtraído no navegador (nem por `reduce`).
- LGPD: textos já mascarados na construção do cache; nenhuma resposta contém CPF válido; `cnpj_credor` só sai com exatamente 14 dígitos.
- Parlamentar, partido e `cod_emenda` não são lidos: `identificar_emenda` (`utils/emendas.py`) é um stub, e a tela exibe "Não identificado" com o aviso de regra pendente.
- Sem variável de ambiente nova: o TTL do cache é `dashboard_cache_ttl_s`.
- O front não tem executor de testes: nenhuma dependência de teste (vitest, fast-check) entra no `package.json`, e não há tarefas de testes automatizados do front. A verificação do front é `npx tsc --noEmit`, `npm run build`, `npm run lint` e teste manual. Os testes ficam só em pytest (com Hypothesis quando couber).
- Trabalho direto na branch `dev`, sem branches novas e sem `git push`.
- Antes de mexer no front, ler `front-end-next/AGENTS.md` e o guia relevante em `front-end-next/node_modules/next/dist/docs/` (Next 16).
- O teste manual usa `npm run build && npm run start -- -p 3000` e a API em `127.0.0.1:8000`; nunca `npm run dev`.

**A confirmar com o usuário (única divergência aberta):** o percentual de execução usa `vl_orcado_atualizado` como base, então o PA 9234 mostra "0,0%" e as outras 17 linhas mostram Traço. Se o usuário quiser Traço também no PA 9234, a base passa a ser `vl_disponivel`, com a troca de um argumento na função única `percentualDeExecucao` (tarefa 8.2, reutilizada na 8.7) e o ajuste do valor esperado "0,0%" nos requisitos 10.4 e 18.10 e na tarefa 10. Detalhes na Introdução do `requirements.md` e na nota "base do percentual" do `design.md`.

Linguagem de implementação: Python 3.12 (back-end, Hypothesis para propriedades) e TypeScript (front, Next 16). O design já usa código nessas linguagens, então não há pergunta de linguagem.

## Tasks

- [x] 1. Módulo `services/dashboard_emendas.py`: DTOs, registro de arquitetura e docstring
  - [x] 1.1 Criar o módulo com constantes e DTOs
    - Criar `src/smdhc_etl/services/dashboard_emendas.py`, sem I/O, com a docstring do design: filtra o `CatalogoProcessos` das etapas 6 e 7, não aplica máscara própria e não importa de `dashboard_fornecedores` (os dois módulos de feature ficam irmãos e dependem só da base `dashboard_processos`).
    - Constantes: `_DTO` (`ConfigDict(strict=True, frozen=True, extra="forbid")`), `_ZERO` (`Decimal(0)`) e `_CNPJ_VALIDO` (`re.compile(r"[0-9]{14}")`).
    - DTOs Pydantic com os campos da seção "Data Models" do design: `ItemEmpenhoEmenda` (`ano_empenho`, `cod_empenho`, `data_emissao`, `cod_processo`, `cod_orgao`, `desc_orgao`, `cod_projeto_atividade`, `desc_projeto_atividade`, `cod_elemento`, `desc_elemento`, `credor_exibicao`, `cnpj_credor`, `objeto`, `origem`, `empenhado`, `liquidado`, `pago` e `situacao`), `TotaisEmpenhosEmendas` (`empenhado`, `liquidado`, `pago`, `quantidade_empenhos`) e `RespostaEmpenhosEmendas` (`ano_empenho`, `cod_projeto_atividade`, `itens`, `total`, `limite`, `deslocamento`, `totais`, `catalogo`). Dinheiro com o tipo `Dinheiro` de `services/dashboard.py`; `situacao` com `SituacaoEmpenho` e `catalogo` com `CatalogoInfo`, ambos de `services/dashboard_processos.py`.
    - Importar só o que estas definições usam (`Dinheiro`, `CatalogoInfo`, `SituacaoEmpenho`), para o `ruff check` não acusar import sem uso. Os demais imports do design entram nas tarefas 2.1 e 2.2. `__all__` lista por enquanto só os três DTOs e cresce nessas tarefas.
    - _Requirements: 1.1, 1.12, 4.4, 5.6, 5.7_

  - [x] 1.2 Registrar o módulo nos contratos de arquitetura
    - Em `pyproject.toml`, acrescentar `smdhc_etl.services.dashboard_emendas` a `source_modules` do contrato "caminho de leitura sem schema_dw" do import-linter, ao lado de `dashboard`, `dashboard_processos` e `dashboard_fornecedores`.
    - Em `tests/arquitetura/test_camadas.py`, acrescentar o mesmo módulo ao conjunto de `PROIBICOES` da regra do `schema_dw`, na mesma alteração (`test_proibicoes_seguem_o_plano` compara os dois).
    - Rodar `.venv/bin/pytest tests/arquitetura` e `.venv/bin/lint-imports` e confirmar os 6 contratos satisfeitos. `db/repositorios/dashboard.py` e `services/dashboard.py` já constam das listas e não mudam.
    - _Requirements: 5.3, 5.4, 5.5_

  - [x] 1.3 Atualizar a docstring de `LinhaEmpenho`
    - Em `src/smdhc_etl/services/dashboard_processos.py`, reescrever o trecho da docstring de `LinhaEmpenho` que diz que `is_emenda_parlamentar` "só é carregada, para a tela de Emendas reaproveitar o snapshot; nenhum DTO desta feature a expõe". O texto novo registra que o campo filtra o Recorte_Emendas da Rota_Empenhos_Emendas (`services/dashboard_emendas.recorte_emendas`) e que nenhum DTO de Processo SEI ou de Fornecedores o expõe.
    - Manter sem alteração a frase seguinte, sobre `cod_processo` nas linhas de `linhas_sem_processo`. Só a docstring muda; nenhum código.
    - _Requirements: 5.12_

- [x] 2. Núcleo puro: recorte, itens, totais e paginação
  - [x] 2.1 Recorte e ordenação das notas de empenho de emenda
    - Em `services/dashboard_emendas.py`: `_chave_ordem` (`data_emissao` decrescente com nulas por último, depois `ano_empenho` e `cod_empenho` decrescentes, repetida de `dashboard_fornecedores._chave_ordem_empenho` e não importada) e `recorte_emendas(catalogo, *, ano_empenho, cod_projeto_atividade) -> list[LinhaEmpenho]`.
    - `recorte_emendas` percorre todas as listas de `linhas_por_processo` e `linhas_sem_processo`, mantém só as linhas com `is_emenda_parlamentar` verdadeiro, aplica `ano_empenho` e `cod_projeto_atividade` pela conjunção (ausente significa sem filtro) e ordena por `_chave_ordem`. Cada linha pertence a um só dos dois conjuntos (por construção de `construir_catalogo`), então nenhuma é contada duas vezes.
    - Acrescentar `recorte_emendas` a `__all__` e os imports que passam a ser usados (`CatalogoProcessos`, `LinhaEmpenho`).
    - _Requirements: 1.6, 2.1, 2.2, 2.3, 2.7, 3.2, 3.3, 3.4, 3.5, 3.6_

  - [x] 2.2 Itens, totais, paginação e resposta
    - Em `services/dashboard_emendas.py`: `_cnpj_ou_nulo` (`cnpj_credor` só com 14 dígitos numéricos, nulo nos demais casos, regra repetida de `dashboard_fornecedores.chave_credor` e não importada), `_montar_item` e `_montar_totais`.
    - `_montar_item`: `cod_processo` nulo quando a linha tem a Sentinela_Sem_Processo (`SEM_PROCESSO`); `empenhado`, `liquidado` e `pago` por `_dinheiro` sobre `empenhado_liquido_da_linha`, `liquidado_da_linha` e `pago_da_linha`; `situacao` por `situacao_empenho`; os demais campos repassados como estão no catálogo, sem máscara nova.
    - `_montar_totais`: soma em `Decimal` das Regras_Dinheiro sobre o Recorte inteiro, com `quantidade_empenhos` igual ao tamanho do Recorte.
    - `montar_resposta_empenhos_emendas(catalogo, *, ano_empenho, cod_projeto_atividade, limite, deslocamento, ttl_s) -> RespostaEmpenhosEmendas`: `itens` é a fatia `[deslocamento : deslocamento + limite]` do Recorte ordenado; `total` e `totais` cobrem o Recorte inteiro; `deslocamento` maior ou igual a `total` (inclusive Recorte vazio) devolve `itens` vazio com `total` correto e `totais` com `"0.00"` e `quantidade_empenhos` 0; `catalogo` é o `CatalogoInfo` com `total_processos`, `total_empenhos`, `empenhos_sem_processo` e `carregado_em` do snapshot e `ttl_s` recebido.
    - Completar `__all__` (`ItemEmpenhoEmenda`, `RespostaEmpenhosEmendas`, `TotaisEmpenhosEmendas`, `montar_resposta_empenhos_emendas`, `recorte_emendas`) e os imports que passam a ser usados.
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.8, 1.9, 1.10, 1.11, 1.12, 4.1, 4.2, 4.3, 4.4, 4.5, 5.6, 5.7_

  - [x] 2.3 Criar o apoio de testes de emendas
    - Em `tests/apoio/dashboard_emendas.py`, reaproveitando `tests/apoio/dashboard_fornecedores.py` por import (`linha_empenho`, `catalogo_de`, `RepositorioProcessosFalso`, `RepositorioFornecedoresFalso`, `como_repositorio_processos`, `cpfs_st`, `textos_com_cpf_st`, `linha_empenho_st`, `linhas_empenho_st`, `casos_catalogo_st`, `CasoCatalogo`), sem editar esse arquivo.
    - Acrescentar só o que falta: estratégias de `cod_projeto_atividade` e `desc_projeto_atividade` com poucos valores (para filtros e empates); estratégia de linha que sorteia `is_emenda_parlamentar` verdadeiro e falso (hoje `linha_empenho_st` o sorteia sem permitir forçá-lo) e `cod_projeto_atividade`; `casos_emenda_st` e `catalogos_emenda_st`, que garantem ao menos uma linha com `is_emenda_parlamentar` verdadeiro e controlam `linhas_sem_processo` como `casos_catalogo_st(sem_processo=...)`; `soma_regras_dinheiro(linhas)`, que devolve a soma em `Decimal` de `empenhado_liquido_da_linha`, `liquidado_da_linha` e `pago_da_linha` (referência independente do serviço).
    - Fábrica `cliente_de(servico)`, que monta `TestClient(create_app(contexto=...))` com `ServicoLeitura` nulo e `Operador` de teste, no padrão de `tests/contrato/test_dashboard_fornecedores_rotas.py`, para os testes das tarefas 4.2 a 4.6.
    - _Requirements: 6.1, 6.5, 6.9, 6.10, 6.11, 6.12_

  - [x] 2.4 Escrever testes de contrato do núcleo
    - Em `tests/contrato/test_dashboard_emendas_nucleo.py`, sem banco e fora da marca `integracao`, chamando `montar_resposta_empenhos_emendas` sobre catálogos de `catalogo_de`:
    - O Recorte inclui as linhas com `is_emenda_parlamentar` verdadeiro de `linhas_por_processo` e de `linhas_sem_processo` (`000000000000` e nulo), exclui as de valor falso e conta cada linha uma vez; sem filtros, `total` é o número de linhas de emenda dos dois conjuntos; `cod_processo` nulo para a Sentinela_Sem_Processo e mantido para processo de 16 dígitos.
    - Filtros `ano_empenho` e `cod_projeto_atividade`, sozinhos e combinados; filtros sem correspondência devolvem `itens` vazio, `total` 0, totais `"0.00"` e `quantidade_empenhos` 0; `deslocamento` igual e maior que `total`.
    - Ordenação por `data_emissao` decrescente com nulas por último e empate por `ano_empenho` e `cod_empenho` decrescentes; paginação com `limite` e `deslocamento`; `total` e `totais` iguais em qualquer página e soma dos valores das páginas igual a `totais`.
    - Regras_Dinheiro (liquidado e pago somam os restos, valor nulo vale zero) e `situacao` entre `anulado`, `pago`, `pago_parcial`, `liquidado` e `empenhado`; todo valor monetário é string com 2 casas (`"0.00"` sem sinal negativo); `catalogo` com os quatro campos do snapshot e `ttl_s` recebido.
    - _Requirements: 1.2, 1.3, 1.4, 1.5, 1.6, 1.8, 1.9, 1.10, 1.11, 1.12, 2.1, 2.2, 2.3, 2.7, 3.2, 3.3, 3.4, 3.5, 3.6, 4.1, 4.2, 4.3, 4.4, 4.5, 6.1, 6.3, 6.5, 6.6, 6.7_

  - [x] 2.5 Escrever teste de propriedade da conservação por página e do pertencimento ao Recorte
    - Tarefa obrigatória (sem `*`): é o teste de propriedade que cobre o requisito 6.11 e não deve ser pulado junto com os demais testes de propriedade opcionais.
    - Em `tests/contrato/test_dashboard_emendas_propriedades_paginas.py` (Hypothesis, com `catalogos_emenda_st` e as estratégias de `tests/apoio/dashboard_emendas.py`): para conjuntos gerados de Linhas_Empenho com `is_emenda_parlamentar` verdadeiro e falso, em `linhas_por_processo` e em `linhas_sem_processo`, e para `ano_empenho`, `cod_projeto_atividade`, `limite` e `deslocamento` quaisquer, percorrer as páginas do começo ao fim e conferir que:
    - os itens de todas as páginas são exatamente os Empenhos_Emenda do Recorte, sem repetição nem omissão, e nenhuma Linha_Empenho com `is_emenda_parlamentar` falso aparece;
    - a soma de `empenhado`, `liquidado` e `pago` das páginas, em `Decimal`, é igual a `totais` e à soma das Regras_Dinheiro sobre o Recorte (`soma_regras_dinheiro`), e `totais.quantidade_empenhos` é igual a `total`; o Recorte vazio dá `"0.00"` e 0.
    - **Property 7: Conservação dos totais, inclusive por página e no recorte vazio**
    - **Validates: Requirements 1.11, 4.1, 4.2, 4.3, 4.5, 6.11**

  - [ ]* 2.6 Escrever teste de propriedade do catálogo consistente e dos campos obrigatórios
    - No mesmo arquivo `test_dashboard_emendas_propriedades_paginas.py`, com catálogos, filtros, `limite` e `deslocamento` gerados: a resposta tem `ano_empenho`, `cod_projeto_atividade`, `itens`, `total`, `limite`, `deslocamento`, `totais` e `catalogo`, e `catalogo` tem `total_processos`, `total_empenhos` e `empenhos_sem_processo` iguais aos do `CatalogoProcessos` e `ttl_s` igual ao valor passado.
    - **Property 1: Catálogo consistente e campos obrigatórios da resposta**
    - **Validates: Requirements 1.1, 1.12**

  - [ ]* 2.7 Escrever teste de propriedade do pertencimento ao Recorte_Emendas
    - Em `tests/contrato/test_dashboard_emendas_propriedades_recorte.py` (Hypothesis): para qualquer conjunto de Linhas_Empenho distribuídas entre `linhas_por_processo` e `linhas_sem_processo`, o resultado de `recorte_emendas` sem filtros é exatamente o conjunto das linhas com `is_emenda_parlamentar` verdadeiro, cada uma uma vez, e nenhuma linha com valor falso aparece.
    - **Property 2: Pertencimento ao Recorte_Emendas**
    - **Validates: Requirements 1.2, 2.1, 2.2, 2.3, 2.7**

  - [ ]* 2.8 Escrever teste de propriedade da combinação de filtros
    - No mesmo arquivo `test_dashboard_emendas_propriedades_recorte.py`, com `ano_empenho` e `cod_projeto_atividade` presentes ou ausentes: o Recorte com os dois filtros é a interseção dos Recortes obtidos com cada filtro separado, e uma interseção vazia devolve lista vazia.
    - **Property 3: Combinação de filtros por interseção**
    - **Validates: Requirements 3.2, 3.3, 3.4, 3.5, 3.6**

  - [ ]* 2.9 Escrever teste de propriedade da ordenação
    - Em `tests/contrato/test_dashboard_emendas_propriedades_itens.py` (Hypothesis), com datas nulas e repetidas: a sequência de `recorte_emendas` é não crescente em `data_emissao` (nula por último), depois em `ano_empenho` e depois em `cod_empenho`.
    - **Property 4: Ordenação determinística**
    - **Validates: Requirements 1.6**

  - [ ]* 2.10 Escrever teste de propriedade do mapeamento campo a campo do item
    - No mesmo arquivo `test_dashboard_emendas_propriedades_itens.py`, com `cnpj_credor` nulo, vazio e de tamanhos variados e `cod_processo` com e sem processo: `empenhado`, `liquidado` e `pago` do item são `_dinheiro` das Regras_Dinheiro da linha; `situacao` é `situacao_empenho(linha)`; `cod_processo` é nulo se e somente se a linha tem a Sentinela_Sem_Processo; `cnpj_credor` é o da linha se e somente se tem exatamente 14 dígitos, e nulo nos demais casos.
    - **Property 5: Mapeamento campo a campo do item**
    - **Validates: Requirements 1.3, 1.4, 1.5, 5.7**

  - [ ]* 2.11 Escrever teste de propriedade da paginação exata
    - No mesmo arquivo `test_dashboard_emendas_propriedades_paginas.py`, com `limite` de 1 a 500 e `deslocamento` inclusive maior ou igual a `total`: `itens` é exatamente a fatia `[deslocamento : deslocamento + limite]` do Recorte ordenado, com no máximo `limite` itens; `total` é o mesmo para qualquer par `limite` e `deslocamento`; `deslocamento` maior ou igual a `total` devolve `itens` vazio com `total` correto.
    - **Property 6: Paginação exata e total invariante**
    - **Validates: Requirements 1.8, 1.9, 1.10**

  - [ ]* 2.12 Escrever teste de propriedade do dinheiro como texto de duas casas
    - No mesmo arquivo `test_dashboard_emendas_propriedades_itens.py`, serializando a resposta (`model_dump(mode="json")`) com valores que somam zero e combinações que poderiam dar zero negativo: todo campo monetário de `itens` e de `totais` casa com `^-?\d+\.\d{2}$`, nunca é número JSON e nunca é `"-0.00"`.
    - **Property 8: Dinheiro sempre como texto de duas casas**
    - **Validates: Requirements 4.4**

  - [ ]* 2.13 Escrever testes unitários adicionais do núcleo
    - Em `tests/contrato/test_dashboard_emendas_unidades.py`: bordas de `_cnpj_ou_nulo` (13 e 15 dígitos, 14 caracteres com letra, espaços), `_chave_ordem` com duas linhas de mesma data e com as duas sem data, `limite` 500 com Recorte menor que a página, `deslocamento` exatamente igual a `total`, filtro por PA inexistente, campos de texto nulos e `cod_processo` formatado (16 dígitos com pontuação) contra a Sentinela_Sem_Processo.
    - _Requirements: 1.5, 1.6, 1.8, 1.10, 3.6, 5.7_

- [x] 3. Serviço: `services/dashboard.py`
  - [x] 3.1 Implementar `ConsultaEmpenhosEmendas` e `obter_empenhos_emendas`
    - Criar `ConsultaEmpenhosEmendas` (`ConfigDict` estrito e imutável como as demais consultas) com `ano_empenho: int | None` (2000 a 2100), `cod_projeto_atividade: str | None` (`^[0-9A-Za-z]{1,20}$`), `limite` (1 a 500, padrão 200) e `deslocamento` (>= 0, padrão 0), e acrescentá-la a `__all__`. Sem busca textual: toda validação é por `Field`, sem exceção de negócio.
    - Acrescentar `obter_empenhos_emendas(consulta)` ao Protocol `ServicoDashboard` e à `ServicoDashboardPadrao`: `self._exigir_repositorio_processos()` primeiro, depois `catalogo = self._obter_catalogo()`, o mesmo `CacheTtl` de `buscar_processos` e `listar_fornecedores`, e a chamada a `montar_resposta_empenhos_emendas(..., ttl_s=self._ttl_cache_s)`. Sem `CacheTtl` novo, sem repositório novo, sem SQL e sem função `consulta_*`.
    - `dashboard_emendas` entra por import local dentro do método e `RespostaEmpenhosEmendas` no bloco `TYPE_CHECKING` já existente, como `dashboard_fornecedores`, para não criar ciclo (`dashboard_emendas` importa `dashboard` no nível do módulo).
    - Falha da carga inicial vira `ErroCatalogoProcessosIndisponivel` (503 com texto fixo, que `_obter_catalogo` já produz) e a falta de `repositorio_processos` levanta `ErroConfiguracao` (503), antes de qualquer acesso ao cache. O teste `isinstance(..., ServicoDashboard)` de `tests/contrato/test_dashboard.py` continua valendo.
    - _Requirements: 2.1, 2.4, 2.5, 2.6, 2.8, 2.9, 2.10, 3.1, 3.9_

  - [x] 3.2 Escrever testes de contrato do serviço
    - Em `tests/contrato/test_dashboard_emendas_servico.py`, com os repositórios falsos do apoio e relógio fixo, no padrão de `test_dashboard_fornecedores_servico.py`:
    - A rota de emendas, a de processos (`buscar_processos`) e a de fornecedores (`listar_fornecedores`) compartilham uma única carga do cache, em qualquer ordem de chamada (permutações), depois do TTL (relógio falso) e sob chamadas concorrentes com cache frio (`threading.Barrier`): `empenhos_para_catalogo` é chamado exatamente uma vez.
    - `obter_empenhos_emendas` não aciona nenhuma consulta além da carga do cache: contador de `empenhos_para_catalogo` em 1 e os demais contadores dos repositórios falsos (inclusive `contratos_do_cnpj`) em 0.
    - Falha da carga responde `ErroCatalogoProcessosIndisponivel` sem a mensagem da exceção; sem `repositorio_processos` levanta `ErroConfiguracao` com zero chamadas a `empenhos_para_catalogo`.
    - Linhas de `linhas_sem_processo` com `is_emenda_parlamentar` verdadeiro chegam ao resultado pelo serviço; `catalogo.ttl_s` é o TTL do serviço; os filtros de `ConsultaEmpenhosEmendas` chegam ao núcleo.
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 2.8, 2.9, 2.10, 6.1, 6.8, 6.10_

  - [ ]* 3.3 Escrever teste de propriedade da carga única do cache
    - Em `tests/contrato/test_dashboard_emendas_propriedades_servico.py` (Hypothesis), com `N` de 1 em diante chamadas à rota de processos, à de fornecedores e à de emendas, em ordem sorteada, sequenciais ou concorrentes (`threading.Barrier`): com cache frio, `empenhos_para_catalogo` é chamado exatamente uma vez, qualquer que seja a primeira rota; dentro do TTL, nenhuma chamada adicional.
    - **Property 11: Uma única carga do catálogo para as três rotas**
    - **Validates: Requirements 2.4, 2.5**

- [x] 4. API: rota, trava de rotas, schema do front e testes
  - [x] 4.1 Criar a rota `GET /v1/dashboard/emendas/empenhos`, a trava `_ROTAS` e o `schema.openapi.json`
    - Em `src/smdhc_etl/api/rotas/dashboard.py`: `_PARAMETROS_EMPENHOS_EMENDAS` (`ano_empenho`, `cod_projeto_atividade`, `limite`, `deslocamento`, nenhum repetível); `_RESPOSTAS_EMPENHOS_EMENDAS` com 422 e 503 como `application/problem+json` (mesmo padrão de `_RESPOSTAS_LISTA_FORNECEDORES`, reaproveitando o 503 de `_RESPOSTAS_BUSCA_PROCESSOS`); e a rota `/emendas/empenhos`, só `GET`, com `Depends(obter_operador)`, `Depends(obter_servico_dashboard)`, `response_model=RespostaEmpenhosEmendas`, `ano_empenho` (`Query(ge=2000, le=2100)`), `cod_projeto_atividade` (`Query(pattern=r"^[0-9A-Za-z]{1,20}$")`), `limite` (1 a 500, padrão 200) e `deslocamento` (>= 0, padrão 0).
    - Chamar `_conferir_parametros(request, _PARAMETROS_EMPENHOS_EMENDAS, frozenset())` antes do serviço, para parâmetro desconhecido ou repetido responder 422, e depois `servico.obter_empenhos_emendas(ConsultaEmpenhosEmendas(...))`. Sem `try`/`except ErroConsultaDashboard`, porque todo 422 desta rota vem da validação do FastAPI. Imports novos: `ConsultaEmpenhosEmendas` (de `services.dashboard`) e `RespostaEmpenhosEmendas` (de `services.dashboard_emendas`).
    - Na mesma tarefa que cria a rota (para a suíte não falhar entre tarefas), atualizar `tests/contrato/test_dashboard.py`: `test_rotas_do_dashboard_sao_so_get_e_dependem_de_obter_operador` compara por igualdade exata `{r.path for r in rotas_dashboard.router.routes}` com `_ROTAS`. Acrescentar `"/v1/dashboard/emendas/empenhos"` a `_ROTAS` e rodar `.venv/bin/pytest tests/contrato/test_dashboard.py`.
    - Na mesma tarefa, regenerar `front-end-next/schema.openapi.json`. O teste `test_schema_do_front_coincide_com_o_openapi_da_aplicacao` (em `tests/contrato/test_dashboard_fornecedores_openapi.py`) compara o documento inteiro e passa hoje; sem a regeneração ele falharia com a rota nova, e o checkpoint 5 não fecharia. Na raiz do repositório, com o comando exato do `front-end-next/README.md`: `.venv/bin/python -c "import json; from smdhc_etl.api.app import create_app; print(json.dumps(create_app().openapi(), ensure_ascii=False, indent=2, sort_keys=True))" > front-end-next/schema.openapi.json`. Conferir com `git diff --stat` que o arquivo só ganha a rota e os schemas `RespostaEmpenhosEmendas`, `ItemEmpenhoEmenda` e `TotaisEmpenhosEmendas`, e rodar `.venv/bin/pytest tests/contrato/test_dashboard_fornecedores_openapi.py`. `lib/api-types.ts` fica para a tarefa 6.1.
    - _Requirements: 1.1, 1.7, 2.8, 2.9, 3.1, 3.7, 3.8, 3.9, 4.4, 5.1, 5.2, 5.3, 5.8, 5.9, 5.11_

  - [x] 4.2 Escrever testes de contrato da rota
    - Em `tests/contrato/test_dashboard_emendas_rotas.py`, com `cliente_de` do apoio e `ServicoDashboardPadrao` sobre repositórios falsos:
    - A rota só tem `GET` no OpenAPI, depende de `obter_operador` e documenta 422 e 503 como `application/problem+json`; `tests/contrato/test_api.py:192` não muda.
    - 200 com `ano_empenho`, `cod_projeto_atividade`, `itens`, `total`, `limite`, `deslocamento`, `totais` e `catalogo`, com os padrões 200 e 0; todo valor monetário da resposta é string com 2 casas, e os schemas `ItemEmpenhoEmenda` e `TotaisEmpenhosEmendas` do OpenAPI tipam os campos de dinheiro como string com `pattern` `^-?\d+\.\d{2}$`.
    - 422 como Problema_HTTP para parâmetro desconhecido, cada um dos quatro parâmetros repetido, `limite` 0 e 501, `deslocamento` -1, `ano_empenho` 1999 e 2101, e `cod_projeto_atividade` fora do padrão (vazio, com hífen, com espaço e com 21 caracteres).
    - 503 como Problema_HTTP quando a carga do cache falha, sem vazar a causa (exceção com trecho de SQL e segredo fictício ausentes do corpo), e quando o serviço não tem repositório de processos (sem credencial de leitura), sem chamar `empenhos_para_catalogo`.
    - _Requirements: 1.1, 1.7, 2.8, 2.9, 3.7, 3.8, 3.9, 4.4, 5.1, 5.2, 5.8, 5.9, 6.2, 6.3, 6.4, 6.8, 6.13_

  - [x] 4.3 Escrever testes de contrato de LGPD da rota
    - Em `tests/contrato/test_dashboard_emendas_lgpd.py`, pela resposta HTTP, com catálogos de `catalogo_de` (inclusive linhas de `linhas_sem_processo`):
    - Nome de MEI com CPF no fim chega em `credor_exibicao` sem os 11 dígitos; `cnpj_credor` com 11 e com 15 dígitos, vazio e nulo chega `null`, e com 14 dígitos é mantido; CPF válido, contíguo e pontuado, em `objeto`, `desc_projeto_atividade`, `desc_orgao` e `desc_elemento` chega mascarado, e o corpo serializado inteiro não contém o CPF em nenhuma das duas formas.
    - _Requirements: 5.6, 5.7, 6.9_

  - [x] 4.4 Escrever teste de propriedade da ausência de CPF nas respostas
    - Tarefa obrigatória (sem `*`): é o teste de propriedade que cobre o requisito 6.12 e não deve ser pulado junto com os demais testes de propriedade opcionais.
    - Em `tests/contrato/test_dashboard_emendas_propriedades_lgpd.py` (Hypothesis, com `cpfs_st` e `textos_com_cpf_st` do apoio): inserir CPF válido em `credor_exibicao`, `objeto`, `desc_projeto_atividade`, `desc_orgao` e `desc_elemento` das linhas brutas, antes da máscara de `construir_catalogo`, com `is_emenda_parlamentar` verdadeiro, com e sem processo. O corpo serializado da resposta da rota (`response.text`) não contém o CPF inserido, contíguo nem pontuado, e tem 0 ocorrências de CPF_Valido (sequências de exatamente 11 dígitos, `(?<!\d)\d{11}(?!\d)`, que passam em `cpf_valido`).
    - **Property 9: Ausência de CPF nas respostas**
    - **Validates: Requirements 5.6, 6.12**

  - [ ]* 4.5 Escrever teste de propriedade do erro de carga que nunca vaza a causa
    - Em `tests/contrato/test_dashboard_emendas_propriedades_rotas.py` (Hypothesis), com mensagens de exceção geradas livremente, inclusive com trecho de SQL e um segredo fictício (padrão de `SEGREDO` em `test_dashboard_fornecedores_servico.py`): a rota responde 503 como Problema_HTTP e `title`, `detail` e `instance` não contêm a mensagem original.
    - **Property 10: Erro de carga nunca vaza a causa**
    - **Validates: Requirements 2.8**

  - [ ]* 4.6 Escrever testes unitários adicionais da rota
    - Em `tests/contrato/test_dashboard_emendas_rotas_extras.py`: valores nos limites aceitos (`limite` 500, `ano_empenho` 2000 e 2100, `cod_projeto_atividade` de 1 e de 20 caracteres alfanuméricos, `deslocamento` muito grande), eco dos filtros na resposta, `cod_projeto_atividade` comparado de forma exata (maiúsculas e minúsculas distintas) e `ano_empenho` sem nenhuma linha devolvendo 200 vazio.
    - _Requirements: 1.7, 3.1, 3.2, 3.4, 3.6, 3.9_

- [x] 5. Checkpoint - Verificações Python
  - Rodar `.venv/bin/pytest -m "not integracao"`, `.venv/bin/ruff check`, `.venv/bin/ruff format --check src tests`, `.venv/bin/mypy src tests` e `.venv/bin/lint-imports` (os 6 contratos do import-linter satisfeitos).
  - Conferir com `git diff --stat` que `tests/contrato/test_api.py` e `tests/contrato/test_dashboard_processos_rotas.py` não foram alterados (nenhuma função `consulta_*` nasceu, então o requisito 5.10 não se aplica) e que `front-end-next/package.json` também não.
  - Verificar o ramo "sem SQL novo" do requisito 5.3: `git status --short src/smdhc_etl/db` vazio e nenhum commit da spec tocando esse diretório (`git log --oneline -- src/smdhc_etl/db` sem entrada nova), e o teste `test_todas_as_consultas_do_repositorio_estao_cobertas_pela_verificacao` passando sem edição, o que prova que o conjunto de `consulta_*` não mudou.
  - Ensure all tests pass, ask the user if questions arise.
  - _Requirements: 5.3, 5.5, 5.10, 6.1, 18.1_

- [x] 6. Contrato OpenAPI do front
  - [x] 6.1 Regenerar `schema.openapi.json` e gerar `lib/api-types.ts`
    - A parte nova desta tarefa é `lib/api-types.ts`, que depende do `schema.openapi.json` já gravado pela tarefa 4.1; o comando do schema é repetido só para garantir que nada ficou defasado depois dela (por exemplo, ajuste de docstring ou de DTO durante o checkpoint 5, já que a docstring da rota vira `description` no OpenAPI).
    - Na raiz do repositório, calcular `sha256sum front-end-next/schema.openapi.json`, repetir o comando exato do `front-end-next/README.md` (`json.dumps(..., ensure_ascii=False, indent=2, sort_keys=True)` sobre `create_app().openapi()`, redirecionado a `front-end-next/schema.openapi.json`) e calcular o hash de novo. Sem ajuste de rota ou DTO depois da 4.1, os dois hashes são iguais; se diferirem, o diff deve conter só o ajuste feito depois. Em seguida, em `front-end-next/`, rodar `npm run gerar:tipos`.
    - Conferir com `git diff --stat front-end-next/schema.openapi.json front-end-next/lib/api-types.ts` que `lib/api-types.ts` ganha só a rota `/v1/dashboard/emendas/empenhos` e os schemas `RespostaEmpenhosEmendas`, `ItemEmpenhoEmenda` e `TotaisEmpenhosEmendas`, e que os tipos existentes não mudam.
    - _Requirements: 5.11_

  - [x] 6.2 Estender o teste de coincidência do schema do front
    - Em `tests/contrato/test_dashboard_fornecedores_openapi.py`, que já tem um teste genérico (`test_schema_do_front_coincide_com_o_openapi_da_aplicacao` compara o documento inteiro, rotas novas inclusive), estender o arquivo em vez de criar outro teste de comparação ou outro arquivo. Não renomear o arquivo (nome histórico da spec de fornecedores).
    - Acrescentar `ROTAS_EMENDAS: Final = ("/v1/dashboard/emendas/empenhos",)` e um teste parametrizado, `test_schema_do_front_contem_a_rota_de_emendas`: a rota está em `paths` do schema do front, só com `get`, e os schemas `RespostaEmpenhosEmendas`, `ItemEmpenhoEmenda` e `TotaisEmpenhosEmendas` estão em `components.schemas`.
    - Acrescentar uma checagem de que `front-end-next/lib/api-types.ts` (lido como texto UTF-8) contém o caminho `/v1/dashboard/emendas/empenhos` e os três nomes de schema, para a falta de `npm run gerar:tipos` falhar a suíte. Atualizar a docstring do módulo para citar a rota de emendas, e rodar `.venv/bin/pytest tests/contrato/test_dashboard_fornecedores_openapi.py`.
    - _Requirements: 5.11_

- [x] 7. Front: cliente HTTP, mappers e hooks
  - [x] 7.1 Acrescentar `getEmpenhosEmendas` em `lib/api.ts`
    - Ler `front-end-next/AGENTS.md` e o guia relevante em `front-end-next/node_modules/next/dist/docs/` antes de editar.
    - Tipos `RespostaEmpenhosEmendas` e `ItemEmpenhoEmenda` (`Schemas[...]`, vindos de `lib/api-types.ts`), o tipo `FiltrosEmpenhosEmendas` (`ano_empenho`, `cod_projeto_atividade`, `limite`, `deslocamento`) e, se ainda não houver export equivalente, `LinhaDotacaoAtual` (`Schemas['LinhaDotacaoAtual']`).
    - `getEmpenhosEmendas(filtros)`: `GET /v1/dashboard/emendas/empenhos` por `request`, enviando só os parâmetros recebidos (`ano_empenho` e `cod_projeto_atividade` nulos ou ausentes não saem; `limite` e `deslocamento` só quando definidos), no padrão de `getBuscaProcessos` e `getFornecedores`. Só GET e sem `NEXT_PUBLIC_API_URL`.
    - `getEmendas` e o `import { buildEmendas }` ficam até a tarefa 8.10, para o front continuar compilando. Rodar `npx tsc --noEmit`.
    - _Requirements: 7.1, 7.2, 7.5_

  - [x] 7.2 Exportar a heurística de temática e criar `temaDaLinhaDotacao` em `lib/mappers.ts`
    - Acrescentar `export` a `pautaPorNome` e a `pautaDe`, sem mudar o corpo: `temasDoProjeto` e a Visão Executiva continuam chamando as mesmas funções, com o mesmo comportamento.
    - Criar `temaDaLinhaDotacao(linha)`, que recebe `cod_projeto_atividade`, `desc_projeto_atividade` e `cod_orgao` de uma linha de `dotacao_atual` (todos podem ser nulos ou ausentes) e devolve a temática provisória. Com `cod_projeto_atividade` presente, delega a `pautaDe({ cod_projeto_atividade, desc_projeto_atividade }, cod_orgao ?? null)`. Sem código, usa `pautaPorNome(desc_projeto_atividade ?? undefined) || 'Outras'`. Não copia a heurística.
    - `buildEmendas` fica até a tarefa 8.10. Rodar `npx tsc --noEmit`.
    - _Requirements: 16.1, 16.3, 16.4_

  - [x] 7.3 Criar `hooks/useEmendas.ts`
    - Novo arquivo `'use client'` no modelo de `hooks/useEmpenhos.ts` e `hooks/useCredores.ts`, sobre `useApi` e `UseApiResult`, com três hooks:
    - `useKpisEmendas(anoExecucao: number | null)`: `UseApiResult<RespostaKpisDashboard | null>` por `getKpisDashboard({ ano_execucao })`, só com `ano_execucao` (sem órgão nem PA); com ano nulo, `data` nulo e nenhuma requisição.
    - `useListaEmendas(anoExecucao: number | null)`: `UseApiResult<PaginaView<LinhaDotacaoAtual> | null>` por `listarView('dotacao_atual', { is_emenda_parlamentar: true, ano_execucao }, { limite: 1000, ordenar_por: ['cod_projeto_atividade'], incluir_total: true })`; exportar a constante do limite (`LIMITE_LISTA_EMENDAS = 1000`) para a tela avisar sobre truncamento; com ano nulo, `data` nulo e nenhuma requisição.
    - `useEmpenhosEmendas(anoEmpenho: number | null, codProjetoAtividade: string | null)`: `UseApiResult<RespostaEmpenhosEmendas | null>` por `getEmpenhosEmendas({ ano_empenho, cod_projeto_atividade })`; sem emenda selecionada (PA nulo), `data` nulo e nenhuma requisição.
    - Respostas antigas são descartadas pelo `useApi` e o `ApiError` expõe `title` e `detail` do Problema_HTTP. Rodar `npx tsc --noEmit`.
    - _Requirements: 7.3, 7.4, 7.6, 7.7, 7.8, 7.9, 9.5_

- [x] 8. Front: tela Emendas com dados reais
  - [x] 8.1 Aba "Emendas Recebidas" só com o Aviso_Recebidas
    - Esta tarefa vem primeiro porque `Recebidas` e `SegmentedBar` dependem do tipo antigo `EmendaComDimensoes`; sem ela, a troca de tipo da tarefa 8.2 quebraria a compilação.
    - Em `features/Emendas.tsx`, trocar o componente `Recebidas` (KPIs, `SegmentedBar` com os percentuais fixos 52,5, 12,7, 20,6 e 14,2, agrupamento por parlamentar e partido, treemap e seletores de ano e mês) por um único `Card` com o Aviso_Recebidas: não há fonte no banco para as emendas recebidas. Sem props de dados e sem requisição.
    - Remover o que só ela usava: `MultiSelect`, `Legend`, `parseBRL`, o import de `SegmentedBar` (o componente em `components/charts.tsx` não é tocado) e os imports de `lib/ui` que ficarem sem uso. Manter as duas abas e o breadcrumb. Os 2 erros `no-unescaped-entities` (linha 621) saem junto com o trecho. O restante do arquivo continua com os dados antigos até a tarefa 8.2.
    - Rodar `npx tsc --noEmit`.
    - _Requirements: 8.9, 14.1, 14.2, 14.3, 14.4, 15.3, 15.8, 17.3_

  - [x] 8.2 Ano da tela, lista de emendas e estados
    - Obter o ano da tela por `useApi(getFiltrosDashboard, [])`: o maior `ano_execucao` com `fonte` igual a `dotacao`, e não uma constante. Sem esse ano, exibir "Nenhuma dotação detalhada carregada" e não montar a lista. Falha dos filtros mostra `ErroApi`.
    - Carregar a lista por `useListaEmendas(ano)` e trocar `EmendaComDimensoes` por `LinhaDotacaoAtual` (de `lib/api.ts`) em `Consolidado` e em `Emendas()`; sai o uso de `getEmendas` e de `useApi(getEmendas)` do arquivo. A emenda aberta fica no estado como `nk_dotacao` (e a linha é derivada da lista), e o Detalhe vira provisório e mínimo (ação "Voltar à listagem", PA e descrição) até as tarefas 8.6 a 8.8.
    - Uma linha por item, com `key` e identidade por `nk_dotacao`. Colunas: código PA (botão que abre o Detalhe) com `desc_projeto_atividade`, orçado inicial (`vl_orcado_ano`), reduzido (`vl_reduzido`), orçado atualizado (`vl_orcado_atualizado`), empenhado (`vl_empenhado_liquido`), pago (`vl_pago_exercicio`) e % execução. Todo valor por `formatBRL` (Traço para nulo). Linha marcada como reduzida quando `paraNumero(vl_reduzido)` é maior que zero.
    - % execução: função local `percentualDeExecucao(linha)` em `features/Emendas.tsx` (não exportada), que devolve `percentual(linha.vl_empenhado_liquido, linha.vl_orcado_atualizado)` de `lib/mappers.ts`, formatado por `formatPercent`. É a única função que escolhe a base: a lista usa-a aqui e o Detalhe a reutiliza na tarefa 8.7. Base nula ou zero dá Traço, nunca "0%" nem `NaN`. A cor da célula só se aplica quando o percentual não é nulo. Se o usuário preferir Traço também no PA 9234 (hoje "0,0%"), a troca é do segundo argumento para `vl_disponivel`, nessa função, em um ponto só.
    - Estados: indicador de carregamento; `ErroApi` no lugar da lista; "Nenhuma emenda carregada" com `itens` vazio; aviso de que a lista está limitada ao máximo da rota e pode haver mais emendas quando `itens.length` é igual a `LIMITE_LISTA_EMENDAS`.
    - Remover `temaPorCodigo` (a coluna Temática volta na tarefa 8.9, com a heurística) e os cartões `Metric` que somavam dinheiro com `reduce` e calculavam `vl_autorizado − vl_empenhado` (os KPIs entram na tarefa 8.4; o componente `Metric` pode ser reaproveitado).
    - Rodar `npx tsc --noEmit`.
    - _Requirements: 8.1, 8.4, 10.1, 10.2, 10.3, 10.4, 10.5, 10.7, 10.8, 10.10, 10.11, 10.12, 11.5, 11.6, 15.1, 15.4, 15.7, 17.1, 17.4_

  - [x] 8.3 Busca local e remoção dos seletores fictícios
    - Reescrever `SearchBox`: caixa controlada que filtra a lista já carregada por `cod_projeto_atividade` e `desc_projeto_atividade`, com `filtrarPorBusca` de `lib/buscaLocal.ts` (sem diferenciar maiúsculas de minúsculas e sem requisição à API), com o texto ao lado da caixa de que a busca filtra somente as emendas já carregadas. O título e o placeholder falam só de código PA e descrição.
    - Remover `ExposedFilter` e os seletores fictícios de ano (opções de 2022 a 2026, valor inicial 2024) e de mês (valor inicial "Set"), e o botão "Pesquisar", que não tem função: nenhum controle sem efeito. No Detalhe, a caixa de busca deixa de ser exibida, porque a busca só filtra a lista e lá seria um controle sem efeito (decisão de planejamento registrada nas Notes, sem critério próprio; o mais próximo é o 8.8).
    - O total de registros é o número de linhas exibidas depois da busca; busca sem resultado mostra "Nenhuma emenda encontrada para a busca" (mensagem distinta de "Nenhuma emenda carregada"). Rodar `npx tsc --noEmit`.
    - _Requirements: 8.5, 8.6, 8.7, 8.8, 10.6, 10.9, 15.8_

  - [x] 8.4 KPIs do grupo Emendas, competência e escopo da tela
    - Carregar `useKpisEmendas(ano)` e exibir um cartão para cada elemento de `cartoes`, na ordem da API, com `titulo` e o valor de `quebra.emendas` por `formatBRL` (Traço quando `quebra` é nula), mais o cartão "Total de Emendas" com o número de itens da lista carregada. O cartão de saldo usa o `quebra.emendas` do cartão de chave `saldo`. Nenhuma soma, subtração ou `reduce` sobre dinheiro.
    - Indicador de carregamento na área dos KPIs; `ErroApi` na área dos KPIs mantendo a lista visível; falha da lista mantendo os KPIs visíveis.
    - Rótulo fixo da competência, lido de `competencia` da resposta dos KPIs, no formato "Competência 11/2026 · extraída em 17/11/2026" (mês com dois dígitos e `data_extracao_fonte` por `formatDateBR`), e o aviso de que a tela cobre só o ano carregado, porque os anos anteriores não têm dotação detalhada no banco.
    - Rodar `npx tsc --noEmit`.
    - _Requirements: 8.2, 8.3, 9.1, 9.2, 9.3, 9.4, 9.5, 9.6, 9.7, 9.8, 10.11, 17.4_

  - [x] 8.5 Orçado inicial e atualizado lado a lado e Aviso_Reducao
    - Na área dos KPIs, um bloco com o orçamento inicial (`orcamento_inicial`) e o atualizado (`atualizado`) do grupo `emendas`, lado a lado, cada um por `formatBRL`.
    - Quando `paraNumero` do atualizado é menor que o do inicial, exibir o Aviso_Reducao: o orçado atualizado das emendas é menor que o inicial, e a coluna "Reduzido" mostra a redução de cada emenda. A comparação só decide a exibição do aviso; nenhuma diferença é calculada nem exibida. Se um dos dois valores não é numérico, omitir o aviso.
    - Rodar `npx tsc --noEmit`.
    - _Requirements: 11.1, 11.2, 11.3, 11.4_

  - [x] 8.6 Detalhe: cabeçalho, "Não identificado" e Aviso_Regra_Pendente
    - Trocar o Detalhe provisório pelo cabeçalho: `cod_projeto_atividade` (código da emenda), `desc_projeto_atividade`, `cod_dotacao_formatado`, `desc_orgao`, coordenação, parlamentar, partido e a ação "Voltar à listagem". Parlamentar e partido sempre "Não identificado", sem ler `nome_parlamentar` nem `cod_emenda` e sem inferir nome de `desc_projeto_atividade`. Coordenação "Não informada" quando `desc_coordenacao` é nula ou o código é `-1`. Campo nulo de texto vira Traço.
    - Remover o selo "Emenda Identificada", que contradiz a regra pendente (decisão de planejamento registrada nas Notes, sem critério próprio; decorre de 12.1 a 12.3), e o texto "Atualizado há 30 minutos", que dá lugar ao rótulo de competência da tarefa 8.4 (passado como prop ao Detalhe).
    - Remover o bloco fixo "Auditoria Compass" ("Taxa de pagamento de 69%" e "Prazo estimado para conclusão: Dez/2024") e exibir no lugar o Aviso_Regra_Pendente (a regra de identificação de emendas está pendente, e parlamentar e partido ainda não são identificados) e, quando `paraNumero(vl_reduzido)` é maior que zero, o Aviso_Reducao da emenda, com `vl_reduzido` por `formatBRL`. Criar o aviso como componente único e exibi-lo também na visão consolidada, acima da lista.
    - Rodar `npx tsc --noEmit`.
    - _Requirements: 12.1, 12.2, 12.3, 12.4, 12.5, 13.1, 13.6, 13.14, 15.2_

  - [x] 8.7 Detalhe: resumo financeiro, barra de execução e linha do tempo
    - Resumo financeiro com `vl_orcado_ano`, `vl_reduzido`, `vl_orcado_atualizado`, `vl_congelado_liquido`, `vl_empenhado_liquido`, `vl_liquidado`, `vl_pago_exercicio` e `vl_saldo_dotacao`, cada um por `formatBRL`. O saldo é o `vl_saldo_dotacao`, sem `vl_autorizado − vl_empenhado`; `vl_reduzido` é o mesmo da lista.
    - Barra de execução com `percentualDeExecucao(emenda)`, a função criada na tarefa 8.2 (a mesma base da lista, sem repetir a escolha do denominador): quando o percentual é nulo, `ProgressBar` recebe zero e o texto mostra o Traço por `formatPercent`. Remover `Math.round(a / b)` e a conta do saldo no navegador.
    - Linha do tempo da execução com orçado atualizado, empenhado, pago e saldo vindos da dotação, por `formatBRL`; o estado de cada marco usa só comparação de `paraNumero` com zero, sem somar dinheiro. Remover o texto "Caminho e datas estimadas da emenda por PA" e qualquer data estimada.
    - Rodar `npx tsc --noEmit`.
    - _Requirements: 11.5, 13.2, 13.3, 13.4, 13.5, 17.1, 17.2_

  - [x] 8.8 Detalhe: notas de empenho vinculadas com estado vazio
    - Com o Detalhe aberto, chamar `useEmpenhosEmendas(anoDaTela, emenda.cod_projeto_atividade ?? null)`. Só renderizar `data` quando o `cod_projeto_atividade` devolvido na resposta é o da emenda aberta, porque o `useApi` mantém a resposta anterior até a nova chegar.
    - Seção "Notas de Empenho Vinculadas" com uma linha por Item_Empenho_Emenda (`key` por `ano_empenho` e `cod_empenho`): `cod_empenho` e `ano_empenho`, `data_emissao` por `formatDateBR` (Traço para data nula), `credor_exibicao` (Traço quando nulo), `empenhado`, `liquidado` e `pago` por `formatBRL`, e `situacao` em `StatusPill` com rótulos legíveis (anulado, pago, pago parcial, liquidado, empenhado).
    - `itens` vazio mostra "Nenhum empenho de emenda carregado"; `total` maior que o número de `itens` mostra quantas notas estão exibidas e o `total`; carregamento só na seção, mantendo o resumo financeiro visível; `ErroApi` só na seção, mantendo os demais blocos do Detalhe.
    - Remover a linha fixa que repetia o código da emenda, o valor empenhado e o valor pago da dotação.
    - Rodar `npx tsc --noEmit`.
    - _Requirements: 13.7, 13.8, 13.9, 13.10, 13.11, 13.12, 13.13, 15.7, 17.4_

  - [x] 8.9 Coluna Temática provisória
    - Acrescentar à lista a coluna Temática, depois do código PA, com `temaDaLinhaDotacao(linha)` de `lib/mappers.ts`, sem copiar a heurística para `Emendas.tsx`. O cabeçalho da coluna traz o rótulo visível "classificação provisória". Nunca usar `sigla_partido` como temática. Manter a pílula visual da tela anterior.
    - Rodar `npx tsc --noEmit`.
    - _Requirements: 10.1, 16.1, 16.2, 16.3, 16.5_

  - [x] 8.10 Remover o código sem uso e conferir os literais proibidos
    - Em `lib/api.ts`, remover `getEmendas` e os imports que ficarem sem uso (`EmendaComDimensoes` e `buildEmendas`); em `lib/mappers.ts`, remover `buildEmendas` (leva junto os 2 erros `no-explicit-any`); em `data/schema.ts`, remover `EmendaComDimensoes` e, depois de `grep` confirmar que nenhum arquivo a importa, `FatoEmenda`.
    - Conferir com `grep` em `front-end-next/` (fora de `node_modules` e `.next`) que não restam `temaPorCodigo`, `parseBRL`, `buildEmendas`, `getEmendas`, `EmendaComDimensoes`, `FatoEmenda` nem, em `features/Emendas.tsx`, `SegmentedBar`, `nome_parlamentar`, `cod_emenda`, `sigla_partido`, `any` explícito, `Math.round(` sobre razão de valores nem `reduce` sobre dinheiro. Conferir também os literais "Atualizado há 30 minutos", "Taxa de pagamento de 69%", "Dez/2024", "Auditoria Compass", "Emenda Identificada" e os percentuais fixos "52,5", "12,7", "20,6" e "14,2".
    - Rodar `npx tsc --noEmit`.
    - _Requirements: 7.10, 15.1, 15.2, 15.3, 15.5, 15.6, 15.8_

- [x] 9. Checkpoint - Verificações do front
  - No diretório `front-end-next`, rodar `npx tsc --noEmit` (sem erros), `npm run build` (passando) e `npm run lint` (nenhum erro novo). Linha de base antes desta spec: 13 erros e 14 avisos no front inteiro. Devem sumir os 2 erros `no-unescaped-entities` de `features/Emendas.tsx` e os 2 `no-explicit-any` de `lib/mappers.ts`, restando 9 erros. Os avisos de import sem uso (`ChevronDown` e `Handshake`) também somem se a reescrita não os importa mais; nenhum aviso novo.
  - Conferir com `git status` e `git diff --stat` que `package.json` e `package-lock.json` não mudaram (sem dependência de teste) e que só os arquivos previstos foram alterados (o build não deve deixar alteração em `tsconfig.json` nem em `next-env.d.ts`).
  - Ensure all tests pass, ask the user if questions arise.
  - _Requirements: 6.14, 18.2, 18.3_

- [x] 10. Checkpoint final - Verificações e teste manual com API e Next no ar
  - Repetir a Verificação Python (`.venv/bin/pytest -m "not integracao"`, `.venv/bin/ruff check`, `.venv/bin/ruff format --check src tests`, `.venv/bin/mypy src tests`, `.venv/bin/lint-imports` com os 6 contratos) e a do front (`npx tsc --noEmit`, `npm run build`, `npm run lint`). Os testes `-m integracao` só rodam se o usuário autorizar.
  - Subir a API com `.venv/bin/smdhc-etl api servir` (`127.0.0.1:8000`) e o Next, em `front-end-next/`, com `npm run build && npm run start -- -p 3000`, em processos de fundo. O script `start` já fixa `-H 127.0.0.1`. Não usar `npm run dev`: nesta instância o modo de desenvolvimento do Next trava e corrompe o diretório `.next`. Se a ferramenta de processos de fundo não aceitar `&&`, rodar `npm run build` antes e subir só `npm run start -- -p 3000` em fundo. Anotar o PID de cada processo iniciado.
  - O acesso ao banco real (pelo `.env`) é somente leitura e está autorizado pelo usuário só por três canais: `curl` às rotas da API, o Script_Varredura em `/tmp` (fora do repositório, imprime só contagens) e as medições de tempo. Nenhum outro acesso ao banco.
  - Tempo da rota nova: logo depois de subir a API, com o cache vazio, a primeira chamada a `/api/smdhc/v1/dashboard/emendas/empenhos` leva cerca de 8 s (carga a frio de `vw_empenho_atual`); as 20 chamadas seguintes respondem em menos de 1 s, sem segunda carga.
  - KPIs, em `/api/smdhc/v1/dashboard/kpis?ano_execucao=2026`: `fonte` `dotacao`, competência 11/2026, extraída em 17/11/2026 e, no grupo `emendas` de `quebra`, `orcamento_inicial` `"4255000.00"`, `congelado` `"0.65"`, `disponivel` `"0.00"`, `atualizado` `"0.65"`, `empenhado` `"0.00"`, `liquidado` `"0.00"`, `pago` `"0.00"` e `saldo` `"0.00"`.
  - Lista, em `/api/smdhc/v1/dotacao_atual?is_emenda_parlamentar=true&ano_execucao=2026&limite=1000&incluir_total=true`: 18 itens e `total` 18. O script confirma fora do front que a soma de `vl_orcado_ano` é R$ 4.255.000,00, a de `vl_reduzido` é R$ 4.254.999,35 e a de `vl_orcado_atualizado` é R$ 0,65 (iguais ao grupo `emendas`), e que empenhado, liquidado, pago e saldo somam R$ 0,00.
  - Rota nova, sem filtro e com `ano_empenho` de cada ano de 2021 a 2026: 200, `itens` vazio, `total` 0, `totais` com `"0.00"` e `quantidade_empenhos` 0 (as notas de empenho vêm vazias). Com parâmetro desconhecido e com `limite=501`: 422 como `application/problem+json`.
  - Repetir as chamadas pelo proxy do Next (`127.0.0.1:3000/api/smdhc/...`) e conferir que `GET http://127.0.0.1:3000/emendas` responde 200. Conferir que nenhuma resposta JSON nem o HTML servido de `/emendas` contém `NaN` ou `Infinity` (o HTML cobre só a renderização inicial; a tela com dados é montada no navegador, e `null` e `undefined` aparecem de forma legítima nos payloads, então esses dois ficam para a conferência visual).
  - Script_Varredura: percorrer as respostas da rota nova (sem filtro e com cada ano) e de `dotacao_atual?is_emenda_parlamentar=true`, contar nos campos de texto as sequências de 11 dígitos que passam em `cpf_valido` de `utils/lgpd.py` e imprimir só contagens. Esperado: 0. Os valores acima foram medidos em 11/2026 e podem mudar com uma carga nova do banco.
  - Conferência visual na tela `/emendas`, feita por uma pessoa com navegador (o agente a registra como pendente, sem marcá-la como feita): rótulo "Competência 11/2026 · extraída em 17/11/2026"; cartões de KPI com os valores acima em reais; Aviso_Reducao; 18 linhas na lista, Traço no percentual das 17 linhas com orçado atualizado zero e "0,0%" no PA 9234; coluna Temática com "classificação provisória"; busca local, abertura e volta do Detalhe; no Detalhe, Aviso_Regra_Pendente, "Não identificado" em parlamentar e partido, `vl_reduzido` e "Nenhum empenho de emenda carregado"; aba "Emendas Recebidas" só com o aviso; troca entre as abas sem erro de execução; nenhum "NaN", "undefined", "Infinity" ou "null" em elemento visível.
  - Ao concluir, encerrar somente os processos iniciados por esta execução que escutam nas portas 8000 (API) e 3000 (Next), pelo PID anotado ou localizando-o com `lsof -i :8000` e `lsof -i :3000` antes de encerrar, de modo que nenhum processo iniciado pela execução continue escutando. Conferir com `git status` que nenhum `.env` ou segredo entrou no commit; trabalho em `dev`, sem `git push`.
  - Esta tarefa permanece aberta (não marcar como concluída) até o usuário confirmar a conferência visual.
  - Ensure all tests pass, ask the user if questions arise.
  - _Requirements: 1.13, 17.5, 18.1, 18.2, 18.3, 18.4, 18.5, 18.6, 18.7, 18.8, 18.9, 18.10, 18.11, 18.12, 18.13, 18.14, 18.15, 18.16, 18.17, 18.18, 18.19_

## Notes

- Tarefas com `*` são opcionais e podem ser puladas para um MVP: os testes de propriedade (Hypothesis) das Properties 1 a 6, 8, 10 e 11 (tarefas 2.6 a 2.12, 3.3 e 4.5) e os testes unitários adicionais (2.13 e 4.6). Nenhuma tarefa de implementação é opcional. O apoio de testes (2.3), os testes de contrato (2.4, 3.2, 4.2, 4.3 e 6.2) e os dois testes de propriedade obrigatórios (2.5 e 4.4) não levam `*`.
- Os requisitos 6.11 e 6.12 pedem ao menos um teste de propriedade cada. A tarefa 2.5 (Property 7, conservação por página) cobre o 6.11 e a 4.4 (Property 9, ausência de CPF) cobre o 6.12; as duas são obrigatórias, de modo que quem executa só as tarefas obrigatórias atende os dois requisitos. O teste da 2.5 também confere que os itens de todas as páginas são exatamente os Empenhos_Emenda do Recorte e que nenhuma linha com `is_emenda_parlamentar` falso aparece, sem depender da Property 2 (opcional, tarefa 2.7).
- Cada propriedade do design (1 a 11) tem uma sub-tarefa própria: 1 em 2.6; 2 em 2.7; 3 em 2.8; 4 em 2.9; 5 em 2.10; 6 em 2.11; 7 em 2.5; 8 em 2.12; 9 em 4.4; 10 em 4.5; 11 em 3.3.
- Travas de inventário: o módulo novo entra em `pyproject.toml` e em `PROIBICOES` na tarefa 1.2; o caminho novo entra em `_ROTAS` de `tests/contrato/test_dashboard.py` na tarefa 4.1, a mesma que cria a rota, para a suíte não falhar entre tarefas. A trava `consulta_*` de `tests/contrato/test_dashboard_processos_rotas.py` não muda, porque esta etapa não cria consulta SQL (o requisito 5.10 não se aplica).
- O `schema.openapi.json` é regenerado já na tarefa 4.1, e não só na 6.1. O motivo é que `test_schema_do_front_coincide_com_o_openapi_da_aplicacao` já compara o documento OpenAPI inteiro com o arquivo do front e passa hoje; com a rota nova e o arquivo antigo, ele falharia no checkpoint 5. A tarefa 6.1 repete o mesmo comando (resultado idêntico) e gera `lib/api-types.ts`. Pelo mesmo motivo, a tarefa 6.2 estende `tests/contrato/test_dashboard_fornecedores_openapi.py` com a rota de emendas, sem duplicar o teste de comparação.
- Em `features/Emendas.tsx`, as tarefas 8.1 a 8.9 editam o mesmo arquivo e ficam em ondas sequenciais. A aba "Emendas Recebidas" sai primeiro (8.1) porque depende do tipo antigo; a troca de tipo (8.2) deixa um Detalhe provisório e mínimo, que as tarefas 8.6 a 8.8 completam. `getEmendas`, `buildEmendas`, `EmendaComDimensoes` e `FatoEmenda` só saem na tarefa 8.10, para o front compilar a cada passo.
- O front não tem executor de testes, então não há tarefas de testes automatizados dele. A verificação é `tsc`, `build`, `lint` e o teste manual da tarefa 10. A linha de base do lint (13 erros e 14 avisos) foi medida antes desta spec.
- Hoje `vw_empenho_atual` não tem nenhuma linha com `is_emenda_parlamentar` verdadeiro, então a rota nova devolve lista vazia com os dados reais e a tela mostra "Nenhum empenho de emenda carregado". O comportamento com notas de emenda existentes é coberto só pelos testes pytest, com repositórios falsos.
- **A confirmar com o usuário (divergência única, registrada na Introdução do `requirements.md`):** o percentual de execução usa `vl_orcado_atualizado` como base (a mesma da Visão Executiva), então o PA 9234 mostra "0,0%" e as outras 17 linhas mostram Traço. Se o usuário quiser Traço também no PA 9234, a base passa a ser `vl_disponivel`, com a troca de um argumento na função `percentualDeExecucao` (criada na tarefa 8.2 e reutilizada na 8.7), mais o ajuste do valor esperado nos requisitos 10.4 e 18.10 e na tarefa 10.
- **Decisões de planejamento sem critério próprio** (registradas também na Introdução do `requirements.md`; não mudam o comportamento pedido): (a) o selo "Emenda Identificada" sai do Detalhe (tarefa 8.6), porque afirmaria que a emenda foi identificada e contradiz "Não identificado" e o aviso de regra pendente (12.1 a 12.3); (b) a caixa de busca sai do Detalhe (tarefa 8.3), porque a busca só filtra a lista (8.6 e 8.7) e lá seria um controle sem efeito (o 8.8 só cita "botão exibido na busca").
- **Requisito 5.3 com ramo condicional:** esta etapa não cria SQL, então vale o ramo "sem SQL novo" do critério (`src/smdhc_etl/db/` sem diff e conjunto de `consulta_*` igual). Não há tarefa de implementação para ele; a verificação está no checkpoint 5, e a 1.2 e a 4.1 cobrem a parte "`api/rotas` chama só `services`".
- **Duplicação deliberada e docstring:** `dashboard_emendas.py` repete duas funções pequenas de `dashboard_fornecedores.py` (`_chave_ordem` e `_cnpj_ou_nulo`, esta com o `_CNPJ_VALIDO`) para os dois módulos de feature não dependerem um do outro (tarefas 1.1, 2.1 e 2.2; design, "Decisões de estrutura", item 1). A docstring de `LinhaEmpenho` é atualizada na tarefa 1.3 (requisito 5.12; design, seção 5 de "Components and Interfaces").
- A tarefa 10 tem uma parte que um agente executa e outra que exige uma pessoa. O agente sobe a API e o Next em modo de produção (nunca `npm run dev`), faz as consultas somente leitura ao banco real por `curl`, pelo Script_Varredura em `/tmp` e pelas medições de tempo (autorizadas pelo usuário) e, ao concluir, encerra só os processos que iniciou nas portas 8000 e 3000. A conferência na tela `/emendas` exige uma pessoa com navegador: o agente a deixa registrada como pendente, sem marcá-la como feita, e deixa a tarefa 10 aberta.
- Documentação em `docs/` não faz parte deste plano.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1", "1.3"] },
    { "id": 1, "tasks": ["1.2", "2.1", "2.3"] },
    { "id": 2, "tasks": ["2.2"] },
    { "id": 3, "tasks": ["2.4", "2.5", "2.7", "2.9", "2.13", "3.1"] },
    { "id": 4, "tasks": ["2.6", "2.8", "2.10", "3.2", "3.3", "4.1"] },
    { "id": 5, "tasks": ["2.11", "2.12", "4.2", "4.3", "4.4", "4.5", "4.6"] },
    { "id": 6, "tasks": ["5"] },
    { "id": 7, "tasks": ["6.1"] },
    { "id": 8, "tasks": ["6.2", "7.1", "7.2"] },
    { "id": 9, "tasks": ["7.3"] },
    { "id": 10, "tasks": ["8.1"] },
    { "id": 11, "tasks": ["8.2"] },
    { "id": 12, "tasks": ["8.3"] },
    { "id": 13, "tasks": ["8.4"] },
    { "id": 14, "tasks": ["8.5"] },
    { "id": 15, "tasks": ["8.6"] },
    { "id": 16, "tasks": ["8.7"] },
    { "id": 17, "tasks": ["8.8"] },
    { "id": 18, "tasks": ["8.9"] },
    { "id": 19, "tasks": ["8.10"] },
    { "id": 20, "tasks": ["9"] },
    { "id": 21, "tasks": ["10"] }
  ]
}
```
