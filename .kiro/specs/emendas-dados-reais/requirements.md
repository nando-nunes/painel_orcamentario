# Requirements Document

## Introduction

Esta funcionalidade (etapa 8 do plano `/home/ubuntu/painel_orcamentario/.agents/tasks/plano-integracao-front-end/plano-revisado.md`) liga a tela Emendas (`front-end-next/features/Emendas.tsx`, rota `/emendas`) ao que o banco tem, sem números inventados. O back-end Python (`src/smdhc_etl`) ganha um endpoint somente leitura no router `/v1/dashboard` das etapas 5 a 7: `GET /v1/dashboard/emendas/empenhos`, com as notas de empenho de emenda parlamentar. O front Next 16 troca os dados fixos por três fontes, todas pelo caminho `/api/smdhc/*`: o grupo Emendas de `GET /v1/dashboard/kpis` (KPIs), `GET /v1/dotacao_atual?is_emenda_parlamentar=true&limite=1000` (lista) e o endpoint novo (notas de empenho).

Decisões que valem para todos os requisitos (todas as decisões do usuário abaixo vêm da fase de esclarecimento):

- **Fonte dos KPIs:** o grupo `emendas` de `quebra` de cada cartão de `GET /v1/dashboard/kpis` (etapa 5, fonte `dotacao`). Esse grupo já existe e soma com Atividades e Folha no total, no centavo. A resposta não traz "reduzido" nem a contagem de emendas.
- **Fonte da lista:** `GET /v1/dotacao_atual?is_emenda_parlamentar=true&limite=1000`. O limite máximo da rota é 1000 (1001 responde 422).
- **Fonte das notas de empenho:** o `CatalogoProcessos` da etapa 6 (cache em memória de `vw_empenho_atual`), percorrendo `linhas_por_processo` e `linhas_sem_processo`, filtrado por `is_emenda_parlamentar`. Esta etapa não faz carga nova de `vw_empenho_atual` e não cria consulta SQL nova.
- **Rota nova:** `GET /v1/dashboard/emendas/empenhos`, no padrão das etapas 6 e 7: somente GET, `Depends(obter_operador)`, dinheiro como string de 2 casas, nomes pela máscara de CPF, falha da carga do cache em 503 e `_exigir_repositorio_processos` antes de qualquer outra ação. `mascarar_caminho` e `resposta_problema` já cobrem o `instance` dos erros.
- **Dinheiro:** somas e diferenças ficam no back-end, em `Decimal`. O front só formata (`formatBRL`) e calcula percentuais de exibição (`paraNumero`, `percentual`, `formatPercent`). Nenhum valor monetário é somado ou subtraído no navegador.
- **Parlamentar e partido:** `cod_emenda`, `nome_parlamentar` e `entidade_beneficiada` são nulos e não existe coluna de partido, porque a regra de emendas (`src/smdhc_etl/utils/emendas.py`, função `identificar_emenda`) ainda é um stub que lança `NotImplementedError`. A tela exibe "Não identificado" e avisa que a regra de emendas está pendente.
- **Divergência entre orçado inicial e atualizado:** a tela mostra os dois valores lado a lado, com aviso de redução, e cada linha da lista mostra `vl_reduzido`. Percentual sem base vira "—", nunca "0%" nem `NaN`.
- **Aba "Emendas Recebidas":** não tem fonte no banco. A aba mostra só um aviso. Saem da aba os KPIs, o `SegmentedBar`, o agrupamento por parlamentar e partido, o treemap e o `parseBRL`.
- **Coluna Temática:** reaproveita a heurística provisória da Visão Executiva (`pautaPorNome` e `pautaDe` de `lib/mappers.ts`, que é a base de `temasDoProjeto`), com o rótulo "classificação provisória". Isso exige exportar de `lib/mappers.ts` o que for necessário.
- **Verificação do front:** só `npx tsc --noEmit`, `npm run build`, `npm run lint` e teste manual. Os testes automatizados ficam só em pytest (com Hypothesis quando couber). Nenhuma dependência de teste (vitest, fast-check) é instalada no front.

Premissas adotadas pelo usuário (assumidas como dadas):

- A tela cobre só 2026, competência 11/2026, porque os anos anteriores não têm dotação detalhada. Os chips fictícios de ano e mês viram um rótulo fixo com a competência e a data de extração, lidos de `/v1/dashboard/filtros` ou de `/v1/dashboard/kpis`.
- A busca por PA e por descrição filtra localmente as 18 linhas carregadas, e a tela avisa isso em texto.
- O código exibido é o PA (`cod_projeto_atividade`). A descrição do PA já traz o código da emenda no começo (por exemplo "E2884 - Realização do Projeto…"), e `cod_emenda` fica fora da tela.
- O saldo vem do campo `saldo` dos KPIs (e de `vl_saldo_dotacao` por linha), e não de `vl_autorizado − vl_empenhado` no front. O total de emendas é a contagem de itens da lista (18).
- O Detalhe perde "Atualizado há 30 minutos", "Taxa de pagamento de 69%", "Dez/2024" e a linha falsa de "Notas de Empenho Vinculadas". As notas de empenho vêm da rota nova, com estado vazio.
- `getEmendas`, `buildEmendas` e `EmendaComDimensoes` (e `FatoEmenda`, se ficarem sem uso) saem do front. A tela usa os tipos gerados em `lib/api-types.ts`.
- Se houver módulo de serviço, consulta ou rota nova, são atualizados `pyproject.toml`, `tests/arquitetura/test_camadas.py`, a trava `_ROTAS` (`tests/contrato/test_dashboard.py`) e, só se nascer consulta SQL nova, a trava `consulta_*` (`tests/contrato/test_dashboard_processos_rotas.py`), além de `front-end-next/schema.openapi.json` (com `sort_keys=True`) e `front-end-next/lib/api-types.ts`.
- O trabalho acontece direto na branch `dev`, sem branch nova e sem push. O teste manual usa `npm run build && npm run start -- -p 3000` e a API em `127.0.0.1:8000`, nunca `npm run dev`. Ao concluir, o Executor encerra só os processos que iniciou nas portas 8000 e 3000. A conferência visual na tela fica pendente para o usuário, e a tarefa final da spec fica aberta.

Premissas adotadas nesta spec sem confirmação do usuário:

- **Ano da tela:** o ano é o maior `ano_execucao` com `fonte` igual a `dotacao` em `/v1/dashboard/filtros` (2026 hoje), e não uma constante no código. A chamada da lista acrescenta `ano_execucao` ao filtro pedido, para a lista e os KPIs usarem o mesmo ano. Hoje isso não muda o resultado (18 linhas).
- **Parâmetros da rota nova:** `ano_empenho`, `cod_projeto_atividade` (valor único, para o Detalhe pedir só as notas do PA), `limite` (1 a 500, padrão 200) e `deslocamento`. A resposta traz `itens`, `total`, `limite`, `deslocamento`, `totais` e `catalogo`.
- **Base do percentual de execução:** `vl_orcado_atualizado`, a mesma base da árvore da Visão Executiva (`percentual_execucao`, nulo com orçado zero). Nas 17 linhas com orçado atualizado de R$ 0,00, o percentual vira "—". O PA 9234 tem orçado atualizado de R$ 0,65 (todo congelado) e empenhado de R$ 0,00, então exibe "0,0%" por essa base. O pedido registra percentual indefinido nas 18 linhas. Se o usuário quiser "—" também no PA 9234, a base passa a ser `vl_disponivel`. Esta é a única divergência a confirmar.
- **Aviso de redução:** como a soma de `vl_reduzido` e a diferença entre inicial e atualizado ficam no back-end, e os KPIs não trazem "reduzido", o aviso do total é qualitativo (sem valor de diferença). O valor quantitativo aparece em cada linha, por `vl_reduzido`.
- **Truncamento:** uma lista com exatamente 1000 itens (o limite máximo da rota) mostra um aviso de que pode haver mais emendas que as exibidas.
- **Identidade das linhas:** cada linha da lista é identificada por `nk_dotacao`, e não pela posição, e a lista chega ordenada por `cod_projeto_atividade` crescente.
- **Parlamentar e partido:** aparecem sempre como "Não identificado", sem ler `nome_parlamentar` e sem inferir nome de `desc_projeto_atividade`.
- **Cartões de KPI:** a tela exibe um cartão para cada elemento de `cartoes` (os 8 cartões da API, na ordem da API) mais o cartão "Total de Emendas".
- **Lint:** os 4 erros atuais (2 `no-unescaped-entities` em `features/Emendas.tsx:621` e 2 `no-explicit-any` em `lib/mappers.ts`) estão nos trechos removidos (aba Recebidas e `buildEmendas`) e deixam de existir.

Decisões de planejamento sem critério próprio de aceitação (decorrem de critérios existentes e não mudam o comportamento pedido pelo usuário):

- **Selo "Emenda Identificada" removido do Detalhe.** Nenhum critério o cita pelo nome. Ele contradiria "Não identificado" e o Aviso_Regra_Pendente (critérios 12.1 a 12.3), pois afirmaria que a emenda foi identificada. A remoção está na tarefa 8.6 e o literal entra na conferência da tarefa 8.10.
- **Caixa de busca removida do Detalhe.** A busca só filtra a Lista_Emendas (critérios 8.6 e 8.7), então no Detalhe seria um controle sem efeito. O critério 8.8 só fala de "botão exibido na busca"; a remoção no Detalhe segue o mesmo princípio (nenhum controle sem função). A remoção está na tarefa 8.3.

**A confirmar com o usuário (única divergência aberta): base do percentual de execução.** A spec usa `vl_orcado_atualizado` como Base_Percentual (a mesma da Visão Executiva). Com os dados de 11/2026, 17 das 18 linhas mostram "—" e o PA 9234 mostra "0,0%" (empenhado R$ 0,00 sobre atualizado R$ 0,65, todo congelado). O pedido registra percentual indefinido nas 18 linhas. Se o usuário quiser "—" também no PA 9234, a base passa a ser `vl_disponivel`; isso altera o glossário (Base_Percentual), os critérios 10.4, 13.4 e 18.10 e a função única `percentualDeExecucao` de `Emendas.tsx` (tarefas 8.2 e 8.7).

Valores de referência medidos no banco real em 11/2026 (login de leitura). Servem de conferência manual; uma carga nova do banco pode alterá-los:

- **`vw_dotacao_atual`:** 18 linhas com `is_emenda_parlamentar`, todas com `ind_emnd_orcm = 'S'`, órgão 34 e PA entre 9025 e 9234. Orçado inicial (`vl_orcado_ano`) R$ 4.255.000,00; reduzido (`vl_reduzido`) R$ 4.254.999,35; orçado atualizado R$ 0,65, só no PA 9234, congelado (`vl_congelado_liquido` R$ 0,65). Empenhado, liquidado, pago e saldo R$ 0,00. `cod_emenda`, `nome_parlamentar` e `entidade_beneficiada` nulos; `cod_coordenacao` -1 ("Nao Informado"); `pa` e `papa` nulos. Nenhum CPF válido nos campos de texto.
- **`GET /v1/dotacao_atual?is_emenda_parlamentar=true&limite=1000`:** 18 itens, total 18, em cerca de 0,13 s.
- **`GET /v1/dashboard/kpis?ano_execucao=2026`:** fonte `dotacao`, competência 11/2026, extraída em 17/11/2026. Grupo emendas: orçamento inicial 4.255.000,00; congelado 0,65; disponível 0,00; atualizado 0,65; empenhado 0,00; liquidado 0,00; pago 0,00; saldo 0,00. Atualizado total (os três grupos): R$ 824.438.298,46. Resposta em cerca de 0,34 s.
- **`vw_empenho_atual`, `vw_reserva_atual`:** 0 linhas com `is_emenda_parlamentar` verdadeiro em 2021 a 2026, 0 com PA começando por 9 e 0 com `cod_emenda`. Hoje a rota nova devolve lista vazia e a tela mostra "Nenhum empenho de emenda carregado". A carga a frio do cache de empenhos leva cerca de 8 s.

## Glossary

- **API**: Serviço FastAPI somente leitura, acessado pelo navegador em `/api/smdhc/*` por meio de rewrites do Next.
- **Rota_Empenhos_Emendas**: Rota `GET /v1/dashboard/emendas/empenhos`, em `api/rotas/dashboard.py`.
- **Rota_Kpis**: Rota `GET /v1/dashboard/kpis` da etapa 5, que devolve os cartões, a fonte, a competência e a quebra Atividades, Folha e Emendas.
- **Rota_Filtros**: Rota `GET /v1/dashboard/filtros` da etapa 5, que devolve cada ano, a fonte e a competência carregada.
- **Rota_Dotacao_Atual**: Rota `GET /v1/dotacao_atual`, a rota genérica de `vw_dotacao_atual`, com filtro de igualdade por coluna, `limite` de 1 a 1000, `ordenar_por` e `incluir_total`.
- **Servico_Dashboard**: Implementação `ServicoDashboardPadrao` de `services/dashboard.py`, que obtém o Cache_Empenhos por `_obter_catalogo`.
- **Repositorio_Dashboard**: Módulo `db/repositorios/dashboard.py`, único com SQL do dashboard, sobre as tabelas de `db/schema_api.py`.
- **Cache_Empenhos**: Snapshot `CatalogoProcessos` da etapa 6, em memória, carregado de `vw_empenho_atual`, com `linhas_por_processo`, `linhas_sem_processo`, TTL configurável (`dashboard_cache_ttl_s`) e trava contra recarga concorrente.
- **Linha_Empenho**: Elemento `LinhaEmpenho` do Cache_Empenhos, com `is_emenda_parlamentar`, `cnpj_credor`, `credor_exibicao` (já mascarado), `cod_projeto_atividade`, `ano_empenho` e valores.
- **Empenho_Emenda**: Linha_Empenho com `is_emenda_parlamentar` verdadeiro, presente em `linhas_por_processo` ou em `linhas_sem_processo`.
- **Recorte_Emendas**: Conjunto dos Empenhos_Emenda que atendem aos filtros `ano_empenho` e `cod_projeto_atividade`; sem filtros, todos os Empenhos_Emenda do Cache_Empenhos.
- **Item_Empenho_Emenda**: Elemento de `itens` da Rota_Empenhos_Emendas, com `ano_empenho`, `cod_empenho`, `data_emissao`, `cod_processo`, `cod_orgao`, `desc_orgao`, `cod_projeto_atividade`, `desc_projeto_atividade`, `cod_elemento`, `desc_elemento`, `credor_exibicao`, `cnpj_credor`, `objeto`, `origem`, `empenhado`, `liquidado`, `pago` e `situacao`.
- **Totais_Emendas**: Objeto `totais` da Rota_Empenhos_Emendas, com `empenhado`, `liquidado`, `pago` e `quantidade_empenhos` do Recorte_Emendas inteiro.
- **Regras_Dinheiro**: Funções `empenhado_liquido_da_linha` (empenhado), `liquidado_da_linha` e `pago_da_linha` de `services/dashboard_processos.py`, em que liquidado e pago somam os restos e valor nulo vale zero.
- **Sentinela_Sem_Processo**: Valor `000000000000` de `cod_processo`, que marca as Linhas_Empenho de `linhas_sem_processo`.
- **Problema_HTTP**: Resposta de erro `application/problem+json` (RFC 9457).
- **CPF_Valido**: Sequência de 11 dígitos com dígito verificador de CPF válido, conforme `utils/lgpd.py`.
- **Dotacao_Emenda**: Elemento `LinhaDotacaoAtual` de `vw_dotacao_atual` com `is_emenda_parlamentar` verdadeiro, devolvido pela Rota_Dotacao_Atual.
- **Lista_Emendas**: Conjunto das Dotacoes_Emenda carregadas pela Tela_Emendas (18 hoje).
- **Grupo_Emendas**: Valor `emendas` de `quebra` de um cartão da Rota_Kpis.
- **Competencia**: Objeto `competencia` da Rota_Kpis (`ano_execucao`, `mes_referencia`, `data_extracao_fonte`).
- **Regra_Emendas_Pendente**: Situação em que `identificar_emenda` (`src/smdhc_etl/utils/emendas.py`) é um stub, e por isso parlamentar, partido e `cod_emenda` não existem nos dados.
- **Aviso_Regra_Pendente**: Texto da tela que informa que a regra de emendas está pendente e que parlamentar e partido não são identificados.
- **Aviso_Reducao**: Texto da tela que informa que o orçado atualizado das emendas é menor que o orçado inicial.
- **Aviso_Recebidas**: Texto da aba "Emendas Recebidas" que informa que não há fonte no banco para essa aba.
- **Base_Percentual**: Valor de `vl_orcado_atualizado` da linha, denominador do percentual de execução.
- **Traco**: Texto "—" que a tela exibe no lugar de valor nulo ou de percentual sem base.
- **Tematica_Provisoria**: Temática calculada no front pela heurística de `lib/mappers.ts` (`pautaPorNome` e `pautaDe`), exibida com o rótulo "classificação provisória".
- **Tela_Emendas**: Componente `features/Emendas.tsx`, servido na rota `/emendas`.
- **Aba_Recebidas**: Aba "Emendas Recebidas" da Tela_Emendas.
- **Hook_Emendas**: Módulo `hooks/useEmendas.ts`, no modelo de `hooks/useEmpenhos.ts` e `hooks/useCredores.ts`.
- **Cliente_API**: Módulo `lib/api.ts`, que expõe `request`, `ApiError`, `listarView`, `getKpisDashboard` e `getFiltrosDashboard`.
- **Componente_Erro**: Componente `components/ErroApi.tsx`, que exibe `title` e `detail` de um Problema_HTTP.
- **Regras_Comuns**: Seção "Regras comuns" do plano `plano-revisado.md`.
- **Verificacao_Python**: Execução de `.venv/bin/pytest -m "not integracao"`, `.venv/bin/ruff check`, `.venv/bin/ruff format --check`, `.venv/bin/mypy src tests` e `.venv/bin/lint-imports`.
- **Verificacao_Front**: Execução de `npx tsc --noEmit`, `npm run build` e `npm run lint` em `front-end-next/`.
- **Teste_Manual**: Conferência feita com a API em `127.0.0.1:8000` (`.venv/bin/smdhc-etl api servir`) e o Next em `127.0.0.1:3000` (`npm run build && npm run start -- -p 3000`, em modo de produção) no ar. O modo de desenvolvimento do Next não é usado nesta instância porque trava e corrompe o diretório `.next`.
- **Projeto**: Repositório `/home/ubuntu/painel_orcamentario`, branch `dev`, com o back-end `src/smdhc_etl` e o front-end `front-end-next/`.
- **Executor**: Pessoa ou agente que executa a Verificacao_Python, a Verificacao_Front e o Teste_Manual.
- **Script_Varredura**: Script gravado em `/tmp`, fora do Projeto, que percorre as respostas da Rota_Empenhos_Emendas e da Rota_Dotacao_Atual com `is_emenda_parlamentar=true`, conta ocorrências de CPF_Valido e imprime somente contagens.

## Requirements

### Requirement 1: Lista de empenhos de emenda na rota nova

**User Story:** Como analista, quero consultar as notas de empenho de emenda parlamentar com empenhado, liquidado e pago reais, para acompanhar a execução das emendas.

#### Acceptance Criteria

1. WHEN a Rota_Empenhos_Emendas recebe parâmetros válidos, THE API SHALL responder 200 com os campos `ano_empenho`, `cod_projeto_atividade`, `itens`, `total`, `limite`, `deslocamento`, `totais` e `catalogo`.
2. THE Servico_Dashboard SHALL devolver um Item_Empenho_Emenda por Empenho_Emenda do Recorte_Emendas, sem agrupar.
3. THE Servico_Dashboard SHALL devolver `empenhado`, `liquidado` e `pago` de cada Item_Empenho_Emenda calculados pelas Regras_Dinheiro sobre a Linha_Empenho correspondente.
4. THE Servico_Dashboard SHALL devolver `situacao` de cada Item_Empenho_Emenda pela regra de `situacao_empenho` da etapa 6, com um valor entre `anulado`, `pago`, `pago_parcial`, `liquidado` e `empenhado`.
5. THE Servico_Dashboard SHALL devolver `cod_processo` nulo no Item_Empenho_Emenda cuja Linha_Empenho tem a Sentinela_Sem_Processo.
6. THE Servico_Dashboard SHALL ordenar `itens` por `data_emissao` decrescente com datas nulas por último e, em empate, por `ano_empenho` decrescente e `cod_empenho` decrescente.
7. THE Rota_Empenhos_Emendas SHALL aceitar `limite` inteiro de 1 a 500, com padrão 200, e `deslocamento` inteiro maior ou igual a 0, com padrão 0.
8. THE Servico_Dashboard SHALL devolver em `itens` no máximo `limite` Itens_Empenho_Emenda do Recorte_Emendas, a partir do `deslocamento`.
9. THE Servico_Dashboard SHALL devolver em `total` o número de Empenhos_Emenda do Recorte_Emendas inteiro, e não apenas o da página.
10. IF `deslocamento` é maior ou igual a `total`, THEN THE API SHALL responder 200 com `itens` vazio e `total` correto.
11. WHEN o Recorte_Emendas não contém Empenho_Emenda, THE API SHALL responder 200 com `itens` vazio, `total` igual a 0 e Totais_Emendas com os valores `"0.00"` e `quantidade_empenhos` igual a 0.
12. THE Servico_Dashboard SHALL devolver em `catalogo` o mesmo bloco de informação do Cache_Empenhos que a etapa 6 devolve em `GET /v1/dashboard/processos`, com `total_processos`, `total_empenhos`, `empenhos_sem_processo`, `carregado_em` e `ttl_s`.
13. WHILE o Cache_Empenhos está carregado e dentro do TTL, THE API SHALL responder a Rota_Empenhos_Emendas em menos de 1 segundo, medido com a API no ar.

### Requirement 2: Cache único, sem nova carga

**User Story:** Como mantenedor, quero que a rota de emendas leia o mesmo cache de empenhos das telas Processo SEI e Fornecedores, para que o banco não pague a carga de cerca de 8 segundos mais uma vez.

#### Acceptance Criteria

1. THE Servico_Dashboard SHALL calcular a Rota_Empenhos_Emendas sobre todas as Linhas_Empenho de `linhas_por_processo` e de `linhas_sem_processo` do Cache_Empenhos.
2. THE Servico_Dashboard SHALL tratar como Empenho_Emenda toda Linha_Empenho com `is_emenda_parlamentar` verdadeiro, e SHALL excluir do Recorte_Emendas toda Linha_Empenho com `is_emenda_parlamentar` falso.
3. THE Servico_Dashboard SHALL contar cada Linha_Empenho uma única vez, de modo que uma Linha_Empenho presente em `linhas_por_processo` não seja contada de novo em `linhas_sem_processo`.
4. WHEN a Rota_Empenhos_Emendas é chamada depois de uma chamada a `GET /v1/dashboard/processos` ou a `GET /v1/dashboard/fornecedores` dentro do TTL, THE Servico_Dashboard SHALL reutilizar o Cache_Empenhos sem nova consulta a `vw_empenho_atual`.
5. WHEN duas requisições à Rota_Empenhos_Emendas chegam com o Cache_Empenhos vazio, THE Servico_Dashboard SHALL executar uma única carga de `vw_empenho_atual`.
6. THE Servico_Dashboard SHALL ler a Rota_Empenhos_Emendas somente do Cache_Empenhos, sem consulta SQL própria e sem nova função `consulta_*` no Repositorio_Dashboard.
7. WHEN a Rota_Empenhos_Emendas é chamada sem filtros, THE API SHALL devolver `total` igual ao número de Linhas_Empenho com `is_emenda_parlamentar` verdadeiro somadas em `linhas_por_processo` e `linhas_sem_processo`.
8. IF a carga do Cache_Empenhos falha, THEN THE API SHALL responder 503 como Problema_HTTP sem expor a mensagem da exceção nem trecho de SQL.
9. IF o pool de leitura não tem credencial configurada, THEN THE API SHALL responder 503 como Problema_HTTP, depois de `_exigir_repositorio_processos` e antes de qualquer acesso ao Cache_Empenhos.
10. THE API SHALL usar o TTL do Cache_Empenhos já configurado em `dashboard_cache_ttl_s`, sem variável de ambiente nova.

### Requirement 3: Filtros e validação de parâmetros

**User Story:** Como desenvolvedor do front, quero filtrar as notas por ano e por PA, para o Detalhe da emenda pedir só as notas do próprio PA.

#### Acceptance Criteria

1. THE Rota_Empenhos_Emendas SHALL aceitar os parâmetros `ano_empenho`, `cod_projeto_atividade`, `limite` e `deslocamento`.
2. WHERE `ano_empenho` é informado, THE Servico_Dashboard SHALL restringir o Recorte_Emendas às Linhas_Empenho com `ano_empenho` igual ao valor informado.
3. WHILE `ano_empenho` não é informado, THE Servico_Dashboard SHALL calcular a Rota_Empenhos_Emendas sobre todos os anos do Cache_Empenhos.
4. WHERE `cod_projeto_atividade` é informado, THE Servico_Dashboard SHALL restringir o Recorte_Emendas às Linhas_Empenho com `cod_projeto_atividade` igual ao valor informado.
5. THE Servico_Dashboard SHALL combinar os filtros `ano_empenho` e `cod_projeto_atividade` pela conjunção dos dois.
6. WHEN os filtros não deixam nenhuma Linha_Empenho, THE API SHALL responder 200 com `itens` vazio e `total` igual a 0.
7. IF a requisição contém parâmetro de consulta desconhecido, THEN THE API SHALL responder 422 como Problema_HTTP.
8. IF a requisição repete qualquer parâmetro de consulta, THEN THE API SHALL responder 422 como Problema_HTTP.
9. IF `limite` está fora de 1 a 500, `deslocamento` é negativo, `ano_empenho` está fora de 2000 a 2100 ou `cod_projeto_atividade` não atende a `^[0-9A-Za-z]{1,20}$`, THEN THE API SHALL responder 422 como Problema_HTTP.

### Requirement 4: Totais e regras de dinheiro

**User Story:** Como analista, quero totais de empenhado, liquidado e pago que fechem com as notas listadas, para conferir os números sem recalcular.

#### Acceptance Criteria

1. THE Servico_Dashboard SHALL devolver Totais_Emendas calculado sobre o Recorte_Emendas inteiro, independente de `limite` e `deslocamento`.
2. THE Servico_Dashboard SHALL calcular `totais.empenhado`, `totais.liquidado` e `totais.pago` como a soma, em `Decimal`, das Regras_Dinheiro sobre as Linhas_Empenho do Recorte_Emendas.
3. THE Servico_Dashboard SHALL devolver `totais.quantidade_empenhos` igual a `total`.
4. THE API SHALL serializar todo valor monetário da Rota_Empenhos_Emendas como string decimal com 2 casas, por exemplo `"1234.50"`, e `"0.00"` para zero, sem sinal negativo no zero.
5. THE Servico_Dashboard SHALL devolver `totais` de modo que a soma de `empenhado`, `liquidado` e `pago` dos Itens_Empenho_Emenda de todas as páginas seja igual ao valor correspondente de Totais_Emendas.

### Requirement 5: Contrato HTTP, LGPD e arquitetura do back-end

**User Story:** Como mantenedor, quero que o endpoint novo siga as regras comuns do plano, para preservar somente leitura, LGPD e as camadas do código.

#### Acceptance Criteria

1. THE API SHALL expor a Rota_Empenhos_Emendas somente com o método GET no OpenAPI, sem alterar o teste `tests/contrato/test_api.py:192`.
2. THE Rota_Empenhos_Emendas SHALL declarar a dependência `obter_operador`.
3. THE API SHALL implementar `api/rotas` chamando somente `services`. IF esta funcionalidade criar consulta SQL, THEN THE Projeto SHALL manter todo SQL novo em `db/repositorios/`, sobre as tabelas de `db/schema_api.py`, com o pool de leitura e sem referência a `dw_smdhc`; caso contrário, THE Projeto SHALL manter `src/smdhc_etl/db/` sem alteração e o conjunto de funções `consulta_*` do Repositorio_Dashboard igual ao anterior. Esta etapa não cria SQL, então vale o segundo ramo, verificado por `src/smdhc_etl/db/` sem diff e pelo teste de inventário de `consulta_*` passando sem edição.
4. WHEN um módulo de `services/` ou de `db/repositorios/` é criado para esta funcionalidade, THE Projeto SHALL listá-lo em `source_modules` do contrato "caminho de leitura sem schema_dw" do `pyproject.toml` e na chave correspondente de `PROIBICOES` em `tests/arquitetura/test_camadas.py`.
5. THE Projeto SHALL concluir `.venv/bin/lint-imports` com os 6 contratos do import-linter satisfeitos.
6. THE Servico_Dashboard SHALL devolver `credor_exibicao`, `objeto`, `desc_orgao`, `desc_projeto_atividade` e `desc_elemento` pelos valores já mascarados na construção do Cache_Empenhos, de modo que nenhuma resposta da Rota_Empenhos_Emendas contenha CPF_Valido nesses campos e nenhum nome de MEI termine com os 11 dígitos do titular.
7. THE Servico_Dashboard SHALL devolver `cnpj_credor` somente quando a Linha_Empenho tem `cnpj_credor` com exatamente 14 dígitos, e `cnpj_credor` nulo nos demais casos.
8. THE API SHALL responder os erros 422 e 503 da Rota_Empenhos_Emendas como Problema_HTTP e SHALL documentá-los no OpenAPI com o media type `application/problem+json`.
9. WHEN a Rota_Empenhos_Emendas é criada, THE Projeto SHALL incluir `/v1/dashboard/emendas/empenhos` na lista `_ROTAS` de `tests/contrato/test_dashboard.py`, de modo que o teste de rotas só GET com `obter_operador` passe.
10. IF a implementação criar função `consulta_*` no Repositorio_Dashboard, THEN THE Projeto SHALL atualizar, em `tests/contrato/test_dashboard_processos_rotas.py`, a verificação que compara as funções `consulta_*` com as consultas cobertas.
11. THE Projeto SHALL regenerar `front-end-next/schema.openapi.json` a partir de `create_app().openapi()`, serializado com chaves ordenadas (`sort_keys=True`, conforme `front-end-next/README.md`), e `front-end-next/lib/api-types.ts` por `npm run gerar:tipos`, de modo que os dois arquivos contenham a Rota_Empenhos_Emendas e coincidam com o OpenAPI da aplicação.
12. THE Projeto SHALL atualizar a docstring de `LinhaEmpenho` em `services/dashboard_processos.py`, que hoje afirma que nenhum DTO expõe `is_emenda_parlamentar`, para registrar que o campo serve ao filtro da Rota_Empenhos_Emendas.

### Requirement 6: Testes Python

**User Story:** Como mantenedor, quero testes de contrato e de propriedade como os das etapas 5 a 7, para que uma regressão nos totais, na LGPD ou nas rotas falhe antes de chegar ao painel.

#### Acceptance Criteria

1. THE Projeto SHALL conter testes em `tests/contrato/` para a Rota_Empenhos_Emendas, em arquivos `test_dashboard_emendas*.py`, executáveis sem banco e fora da marca `integracao`.
2. THE Projeto SHALL testar que a Rota_Empenhos_Emendas existe somente com GET no OpenAPI e depende de `obter_operador`.
3. THE Projeto SHALL testar que todo valor monetário da Rota_Empenhos_Emendas é string com 2 casas decimais.
4. THE Projeto SHALL testar o retorno 422 como Problema_HTTP para parâmetro desconhecido, parâmetro repetido, `limite` e `deslocamento` inválidos, `ano_empenho` inválido e `cod_projeto_atividade` fora do padrão.
5. THE Projeto SHALL testar que o Recorte_Emendas inclui as Linhas_Empenho de `linhas_sem_processo` com `is_emenda_parlamentar` verdadeiro, exclui as com valor falso e devolve `cod_processo` nulo para a Sentinela_Sem_Processo.
6. THE Projeto SHALL testar a combinação dos filtros `ano_empenho` e `cod_projeto_atividade`, o resultado vazio com status 200 e `deslocamento` além do `total`.
7. THE Projeto SHALL testar a ordenação, a paginação e a igualdade entre Totais_Emendas e a soma das páginas.
8. THE Projeto SHALL testar que a falha de carga do Cache_Empenhos responde 503 sem vazar a causa, e que a ausência de repositório de processos responde 503.
9. THE Projeto SHALL testar que o nome de um MEI com CPF no fim chega sem os 11 dígitos, que `cnpj_credor` com tamanho diferente de 14 dígitos chega nulo e que CPF_Valido em `objeto` e em `desc_projeto_atividade` chega mascarado.
10. THE Projeto SHALL testar que a Rota_Empenhos_Emendas, a rota de processos e as rotas de fornecedores compartilham uma única carga do Cache_Empenhos, inclusive sob chamadas concorrentes, e que a Rota_Empenhos_Emendas não aciona consulta SQL além da carga do Cache_Empenhos.
11. THE Projeto SHALL conter ao menos um teste de propriedade (Hypothesis) que verifica, para conjuntos gerados de Linhas_Empenho (com `is_emenda_parlamentar` verdadeiro e falso, em `linhas_por_processo` e em `linhas_sem_processo`) e para quaisquer `limite` e `deslocamento`, que os itens de todas as páginas são exatamente os Empenhos_Emenda do Recorte_Emendas, que a soma de `empenhado`, `liquidado` e `pago` das páginas é igual a Totais_Emendas e à soma das Regras_Dinheiro sobre o Recorte_Emendas, e que nenhuma Linha_Empenho com `is_emenda_parlamentar` falso aparece.
12. THE Projeto SHALL conter ao menos um teste de propriedade (Hypothesis) que verifica, para textos gerados com CPF_Valido inseridos em `credor_exibicao`, `objeto` e `desc_projeto_atividade`, que o corpo serializado da resposta contém 0 ocorrências de CPF_Valido.
13. THE Projeto SHALL testar que o OpenAPI documenta os erros 422 e 503 da Rota_Empenhos_Emendas com `application/problem+json`.
14. THE Projeto SHALL manter o `package.json` do front sem dependência nova de teste, e SHALL verificar o front somente pela Verificacao_Front e pelo Teste_Manual.

### Requirement 7: Cliente HTTP tipado e hooks do front

**User Story:** Como mantenedor, quero um cliente tipado pelo OpenAPI e hooks no modelo de `useEmpenhos.ts`, para que a tela consuma as três fontes sem formatos improvisados.

#### Acceptance Criteria

1. THE Cliente_API SHALL expor `getEmpenhosEmendas`, tipada com os tipos de `lib/api-types.ts`, que chama por `request` o caminho `/v1/dashboard/emendas/empenhos`.
2. WHEN `getEmpenhosEmendas` recebe `ano_empenho`, `cod_projeto_atividade`, `limite` ou `deslocamento`, THE Cliente_API SHALL enviar à API somente os parâmetros recebidos.
3. THE Cliente_API SHALL carregar a Lista_Emendas por `listarView('dotacao_atual', …)` com `is_emenda_parlamentar` verdadeiro, `ano_execucao` igual ao ano da tela, `limite` 1000 e `ordenar_por` igual a `cod_projeto_atividade`.
4. THE Cliente_API SHALL carregar os KPIs por `getKpisDashboard` e o ano e a competência por `getFiltrosDashboard`.
5. THE Cliente_API SHALL enviar à API somente requisições com método GET e SHALL operar sem `NEXT_PUBLIC_API_URL`.
6. THE Hook_Emendas SHALL expor um hook para os KPIs de Emendas, um hook para a Lista_Emendas e um hook para as notas de empenho, cada um devolvendo `UseApiResult` da resposta correspondente.
7. WHILE nenhuma emenda está selecionada, THE Hook_Emendas SHALL devolver `data` nulo no hook das notas de empenho, sem enviar requisição.
8. WHEN uma resposta antiga chega depois de uma requisição mais nova do mesmo hook, THE Hook_Emendas SHALL descartar a resposta antiga.
9. IF a API responde com Problema_HTTP, THEN THE Hook_Emendas SHALL expor o `ApiError` com `title` e `detail` do problema.
10. THE Cliente_API SHALL operar sem a função `getEmendas`, e `lib/mappers.ts` SHALL operar sem `buildEmendas`.

### Requirement 8: Escopo, competência e busca local na tela

**User Story:** Como analista, quero ver qual competência a tela cobre e buscar por PA ou descrição, para saber a que data os números se referem.

#### Acceptance Criteria

1. WHEN a Tela_Emendas é aberta, THE Tela_Emendas SHALL determinar o ano como o maior `ano_execucao` com `fonte` igual a `dotacao` na resposta da Rota_Filtros.
2. THE Tela_Emendas SHALL exibir um rótulo fixo com a competência e a data de extração lidas da Competencia, no formato "Competência 11/2026 · extraída em 17/11/2026", com a data formatada por `formatDateBR`.
3. THE Tela_Emendas SHALL exibir o aviso de que a tela cobre só o ano carregado, porque os anos anteriores não têm dotação detalhada no banco.
4. IF a Rota_Filtros não devolve ano com `fonte` igual a `dotacao`, THEN THE Tela_Emendas SHALL exibir o aviso "Nenhuma dotação detalhada carregada" e SHALL omitir os KPIs, a lista e as notas de empenho.
5. THE Tela_Emendas SHALL operar sem os seletores fictícios de ano (opções de 2022 a 2026, valor inicial 2024) e de mês (valor inicial "Set").
6. WHEN o usuário digita na caixa de busca, THE Tela_Emendas SHALL filtrar a Lista_Emendas localmente por `cod_projeto_atividade` e `desc_projeto_atividade`, sem diferenciar maiúsculas de minúsculas e sem enviar requisição à API.
7. THE Tela_Emendas SHALL exibir junto da caixa de busca o texto que informa que a busca filtra somente as emendas já carregadas.
8. THE Tela_Emendas SHALL operar sem controle sem função, de modo que todo botão exibido na busca tenha efeito.
9. THE Tela_Emendas SHALL manter as duas abas "Ao Orçamento" e "Emendas Recebidas" e o caminho de navegação (breadcrumb) correspondente.

### Requirement 9: KPIs do grupo Emendas

**User Story:** Como analista, quero os KPIs das emendas vindos do mesmo cálculo da Visão Executiva, para que os números das duas telas coincidam.

#### Acceptance Criteria

1. THE Tela_Emendas SHALL exibir um cartão para cada elemento de `cartoes` da Rota_Kpis, na ordem da API, com `titulo` e o valor de `quebra.emendas` formatado por `formatBRL`.
2. IF `quebra` do cartão é nula, THEN THE Tela_Emendas SHALL exibir o Traco no valor do cartão.
3. THE Tela_Emendas SHALL exibir o cartão "Total de Emendas" com o número de itens da Lista_Emendas.
4. THE Tela_Emendas SHALL exibir o cartão de saldo com o valor de `quebra.emendas` do cartão de chave `saldo`, sem calcular `vl_autorizado − vl_empenhado` no navegador.
5. THE Tela_Emendas SHALL consultar a Rota_Kpis somente com `ano_execucao`, sem filtro de órgão nem de PA.
6. WHILE a Rota_Kpis está sendo carregada, THE Tela_Emendas SHALL exibir um indicador de carregamento na área dos KPIs.
7. IF a chamada da Rota_Kpis falha, THEN THE Tela_Emendas SHALL exibir o Componente_Erro na área dos KPIs e manter visível a lista de emendas.
8. THE Tela_Emendas SHALL operar sem soma ou subtração de valor monetário no navegador, inclusive sem `reduce` sobre valores monetários.

### Requirement 10: Lista de emendas

**User Story:** Como analista, quero ver cada emenda com orçado inicial, reduzido, orçado atualizado, empenhado e pago, para identificar quais emendas perderam dotação e quais executaram.

#### Acceptance Criteria

1. THE Tela_Emendas SHALL exibir uma linha por Dotacao_Emenda da Lista_Emendas, com `cod_projeto_atividade` como código PA, `desc_projeto_atividade`, Tematica_Provisoria, `vl_orcado_ano`, `vl_reduzido`, `vl_orcado_atualizado`, `vl_empenhado_liquido`, `vl_pago_exercicio` e o percentual de execução.
2. THE Tela_Emendas SHALL identificar cada linha da lista por `nk_dotacao`, e não pela posição.
3. THE Tela_Emendas SHALL formatar todo valor monetário da lista com `formatBRL` de `lib/decimal.ts`, com o Traco para valor nulo.
4. THE Tela_Emendas SHALL calcular o percentual de execução de cada linha como `vl_empenhado_liquido` sobre a Base_Percentual, pela função `percentual` de `lib/mappers.ts`, e SHALL formatá-lo por `formatPercent`.
5. IF a Base_Percentual da linha é nula ou igual a zero, THEN THE Tela_Emendas SHALL exibir o Traco no percentual de execução, e SHALL NOT exibir "0%" nem `NaN`.
6. THE Tela_Emendas SHALL exibir o total de registros igual ao número de linhas exibidas depois da busca local.
7. IF a Lista_Emendas tem exatamente 1000 itens, THEN THE Tela_Emendas SHALL exibir o aviso de que a lista está limitada ao máximo da rota e pode haver mais emendas.
8. WHEN a Rota_Dotacao_Atual devolve `itens` vazio, THE Tela_Emendas SHALL exibir a mensagem "Nenhuma emenda carregada".
9. WHEN a busca local não deixa nenhuma linha, THE Tela_Emendas SHALL exibir a mensagem "Nenhuma emenda encontrada para a busca".
10. WHILE a Lista_Emendas está sendo carregada, THE Tela_Emendas SHALL exibir um indicador de carregamento.
11. IF a chamada da Rota_Dotacao_Atual falha, THEN THE Tela_Emendas SHALL exibir o Componente_Erro no lugar da lista e manter visíveis os KPIs.
12. WHEN o usuário aciona o código PA de uma linha, THE Tela_Emendas SHALL abrir o Detalhe dessa emenda.

### Requirement 11: Orçado inicial e atualizado lado a lado e aviso de redução

**User Story:** Como analista, quero ver o orçado inicial e o atualizado lado a lado com um aviso de redução, para não confundir as emendas reduzidas com emendas sem orçamento.

#### Acceptance Criteria

1. THE Tela_Emendas SHALL exibir o orçamento inicial e o orçamento atualizado do Grupo_Emendas lado a lado, na área dos KPIs, cada um formatado por `formatBRL`.
2. WHEN o valor numérico do orçamento atualizado do Grupo_Emendas é menor que o do orçamento inicial, THE Tela_Emendas SHALL exibir o Aviso_Reducao com o texto de que o orçado atualizado das emendas é menor que o inicial e de que a coluna "Reduzido" mostra a redução de cada emenda.
3. THE Tela_Emendas SHALL comparar os dois valores com `paraNumero` apenas para decidir a exibição do Aviso_Reducao, sem exibir diferença calculada no navegador.
4. IF um dos dois valores não é numérico, THEN THE Tela_Emendas SHALL omitir o Aviso_Reducao.
5. THE Tela_Emendas SHALL exibir `vl_reduzido` de cada linha da lista na coluna "Reduzido", e SHALL exibir o Detalhe com o mesmo valor.
6. WHERE `vl_reduzido` da linha é numérico e maior que zero, THE Tela_Emendas SHALL marcar a linha como reduzida.

### Requirement 12: Parlamentar e partido não identificados

**User Story:** Como analista, quero saber que parlamentar e partido não são identificados porque a regra de emendas está pendente, para não interpretar a ausência do dado como erro da tela.

#### Acceptance Criteria

1. THE Tela_Emendas SHALL exibir "Não identificado" nos campos de parlamentar e de partido do Detalhe.
2. THE Tela_Emendas SHALL exibir o Aviso_Regra_Pendente na visão consolidada e no Detalhe, com o texto de que a regra de identificação de emendas está pendente e de que parlamentar e partido ainda não são identificados.
3. THE Tela_Emendas SHALL operar sem inferir parlamentar a partir de `desc_projeto_atividade`, sem ler `nome_parlamentar` e sem ler `cod_emenda`.
4. THE Tela_Emendas SHALL exibir o PA como código da emenda e a descrição do PA como descrição da emenda.
5. WHEN `desc_coordenacao` é nula ou o código da coordenação é `-1`, THE Tela_Emendas SHALL exibir "Não informada" no campo de coordenação do Detalhe.

### Requirement 13: Detalhe da emenda e notas de empenho

**User Story:** Como analista, quero abrir uma emenda e ver o resumo financeiro e as notas de empenho vinculadas ao PA, para acompanhar a execução sem dados inventados.

#### Acceptance Criteria

1. WHEN o usuário abre o Detalhe de uma emenda, THE Tela_Emendas SHALL exibir `cod_projeto_atividade`, `desc_projeto_atividade`, `cod_dotacao_formatado`, `desc_orgao` e a coordenação da emenda, além de parlamentar e partido, e a ação "Voltar à listagem".
2. THE Tela_Emendas SHALL exibir no Detalhe o resumo financeiro com `vl_orcado_ano`, `vl_reduzido`, `vl_orcado_atualizado`, `vl_congelado_liquido`, `vl_empenhado_liquido`, `vl_liquidado`, `vl_pago_exercicio` e `vl_saldo_dotacao`, cada um formatado por `formatBRL`.
3. THE Tela_Emendas SHALL exibir no Detalhe o saldo pelo valor de `vl_saldo_dotacao`, sem calcular `vl_autorizado − vl_empenhado` no navegador.
4. THE Tela_Emendas SHALL exibir no Detalhe a barra de execução com o percentual calculado como no requisito 10.4, e SHALL exibir a barra vazia com o Traco quando o percentual é nulo.
5. THE Tela_Emendas SHALL exibir a Linha do Tempo da Execução com os valores de orçado atualizado, empenhado, pago e saldo vindos da dotação, sem texto de data estimada.
6. THE Tela_Emendas SHALL exibir no lugar de "Atualizado há 30 minutos" o rótulo de competência do requisito 8.2.
7. WHEN o Detalhe é aberto, THE Hook_Emendas SHALL consultar a Rota_Empenhos_Emendas com o `ano_empenho` da tela e o `cod_projeto_atividade` da emenda aberta.
8. THE Tela_Emendas SHALL exibir a seção "Notas de Empenho Vinculadas" com uma linha por Item_Empenho_Emenda, com `cod_empenho` e `ano_empenho`, `data_emissao` formatada por `formatDateBR` (o Traco para data nula), `credor_exibicao`, `empenhado`, `liquidado`, `pago` e `situacao`, cada valor monetário formatado por `formatBRL`.
9. WHEN a Rota_Empenhos_Emendas devolve `itens` vazio, THE Tela_Emendas SHALL exibir a mensagem "Nenhum empenho de emenda carregado" na seção de notas de empenho.
10. IF `total` da Rota_Empenhos_Emendas é maior que o número de `itens`, THEN THE Tela_Emendas SHALL exibir o número de notas exibidas e o `total`.
11. THE Tela_Emendas SHALL operar sem a linha fixa de nota de empenho que repetia o código da emenda, o valor empenhado e o valor pago da dotação.
12. WHILE as notas de empenho estão sendo carregadas, THE Tela_Emendas SHALL exibir um indicador de carregamento na seção de notas e manter visível o resumo financeiro.
13. IF a chamada da Rota_Empenhos_Emendas falha, THEN THE Tela_Emendas SHALL exibir o Componente_Erro na seção de notas e manter visíveis os demais blocos do Detalhe.
14. THE Tela_Emendas SHALL operar sem o texto de auditoria fixo que afirma "taxa de pagamento de 69%" e "Prazo estimado para conclusão: Dez/2024", e SHALL exibir no lugar o Aviso_Regra_Pendente e o Aviso_Reducao quando se aplicam.

### Requirement 14: Aba Emendas Recebidas

**User Story:** Como analista, quero saber que a aba Emendas Recebidas não tem fonte no banco, para não ler números fictícios como reais.

#### Acceptance Criteria

1. WHEN o usuário abre a Aba_Recebidas, THE Tela_Emendas SHALL exibir o Aviso_Recebidas com o texto de que não há fonte no banco para as emendas recebidas.
2. THE Tela_Emendas SHALL operar na Aba_Recebidas sem os KPIs, sem o `SegmentedBar`, sem o agrupamento por parlamentar e partido, sem o treemap, sem os seletores de ano e mês e sem a função `parseBRL`.
3. THE Tela_Emendas SHALL operar sem os valores fixos de percentual do `SegmentedBar` (52,5, 12,7, 20,6 e 14,2).
4. THE Tela_Emendas SHALL exibir a Aba_Recebidas sem enviar requisição própria à API.

### Requirement 15: Remoção dos dados fixos e do código sem uso no front

**User Story:** Como analista, quero que a tela Emendas mostre só números e textos vindos da API ou de regra declarada, para não confundir dados fictícios com dados reais.

#### Acceptance Criteria

1. THE Tela_Emendas SHALL operar sem a constante `temaPorCodigo`.
2. THE Tela_Emendas SHALL operar sem os literais "Atualizado há 30 minutos", "Taxa de pagamento de 69%", "Dez/2024" e "Auditoria Compass" em afirmação de execução dentro dos parâmetros esperados.
3. THE Tela_Emendas SHALL operar sem a função `parseBRL`, e SHALL calcular percentuais de exibição com `paraNumero` e `percentual`.
4. THE Tela_Emendas SHALL formatar todo valor monetário com `formatBRL` de `lib/decimal.ts`.
5. THE Projeto SHALL remover `buildEmendas` de `lib/mappers.ts`, `getEmendas` de `lib/api.ts` e os `import` correspondentes.
6. THE Projeto SHALL remover `EmendaComDimensoes` de `data/schema.ts`, e SHALL remover `FatoEmenda` quando nenhum arquivo do front a importar.
7. THE Tela_Emendas SHALL usar os tipos gerados em `lib/api-types.ts` para a Dotacao_Emenda e para o Item_Empenho_Emenda.
8. THE Tela_Emendas SHALL operar sem `any` explícito e sem caractere não escapado em texto JSX.

### Requirement 16: Coluna Temática provisória

**User Story:** Como analista, quero uma coluna de temática marcada como provisória, para filtrar mentalmente as emendas por área sem tomar a classificação como oficial.

#### Acceptance Criteria

1. THE Tela_Emendas SHALL exibir na coluna Temática o valor calculado pela heurística da Visão Executiva, com `pautaDe` e `pautaPorNome` de `lib/mappers.ts`, aplicada a `cod_projeto_atividade`, `desc_projeto_atividade` e `cod_orgao` da linha.
2. THE Tela_Emendas SHALL exibir o rótulo "classificação provisória" no cabeçalho da coluna Temática ou em texto adjacente visível.
3. THE Projeto SHALL exportar de `lib/mappers.ts` a função necessária para a Tela_Emendas calcular a temática de uma linha de `dotacao_atual`, sem copiar a heurística para `features/Emendas.tsx`.
4. THE Projeto SHALL manter o comportamento de `temasDoProjeto` e da Visão Executiva sem alteração depois da exportação.
5. THE Tela_Emendas SHALL operar sem usar `sigla_partido` como valor de temática.

### Requirement 17: Nenhum NaN na tela

**User Story:** Como analista, quero que nenhum valor da tela apareça como NaN, undefined ou Infinity, para confiar nos números mesmo quando o total é zero.

#### Acceptance Criteria

1. THE Tela_Emendas SHALL calcular todo percentual pela função `percentual` de `lib/mappers.ts`, que devolve nulo para base zero, base nula ou resultado não finito, e SHALL formatá-lo por `formatPercent`, que devolve o Traco para valor nulo.
2. WHEN o percentual é nulo, THE Tela_Emendas SHALL passar zero à largura da barra de progresso e exibir o Traco no texto.
3. THE Tela_Emendas SHALL operar sem o treemap e sem divisão cujo denominador seja soma calculada no navegador.
4. THE Tela_Emendas SHALL exibir o Traco no lugar de valor monetário nulo, de data nula e de campo de texto nulo.
5. WHEN o Teste_Manual abre `/emendas` com os dados de 11/2026 (totais zerados), THE Tela_Emendas SHALL exibir nenhum elemento com os textos "NaN", "undefined", "Infinity" ou "null".

### Requirement 18: Critério de conclusão

**User Story:** Como mantenedor, quero um critério objetivo de conclusão, para só encerrar a etapa 8 com back-end, front e tela verificados.

#### Acceptance Criteria

1. WHEN a Verificacao_Python é executada, THE Projeto SHALL concluir `pytest -m "not integracao"`, `ruff check`, `ruff format --check`, `mypy src tests` e `lint-imports` sem erros.
2. WHEN a Verificacao_Front é executada, THE Projeto SHALL concluir `npx tsc --noEmit` sem erros e `npm run build` com sucesso.
3. WHEN `npm run lint` é executado, THE Projeto SHALL registrar nenhum erro de lint nos arquivos alterados, e os 4 erros de 24/11/2026 em `features/Emendas.tsx` e `lib/mappers.ts` SHALL deixar de existir.
4. WHEN o Teste_Manual solicita `/api/smdhc/v1/dashboard/kpis?ano_execucao=2026`, THE API SHALL devolver `fonte` igual a `dotacao`, competência 11/2026 e, no Grupo_Emendas, `orcamento_inicial` `"4255000.00"`, `congelado` `"0.65"`, `disponivel` `"0.00"`, `atualizado` `"0.65"`, `empenhado` `"0.00"`, `liquidado` `"0.00"`, `pago` `"0.00"` e `saldo` `"0.00"`.
5. WHEN o Teste_Manual solicita `/api/smdhc/v1/dotacao_atual?is_emenda_parlamentar=true&ano_execucao=2026&limite=1000&incluir_total=true`, THE API SHALL devolver 18 itens e `total` igual a 18, e o Script_Varredura SHALL confirmar fora do front que a soma de `vl_orcado_ano` é R$ 4.255.000,00, a de `vl_reduzido` é R$ 4.254.999,35 e a de `vl_orcado_atualizado` é R$ 0,65, iguais aos valores do Grupo_Emendas.
6. WHEN o Teste_Manual solicita `/api/smdhc/v1/dashboard/emendas/empenhos` sem filtro e com `ano_empenho` de cada ano de 2021 a 2026, THE API SHALL responder 200 com `itens` vazio, `total` igual a 0 e Totais_Emendas com os valores `"0.00"`.
7. WHEN o Teste_Manual solicita a Rota_Empenhos_Emendas com parâmetro desconhecido e com `limite` igual a 501, THE API SHALL responder 422 como Problema_HTTP.
8. WHEN o Teste_Manual solicita a Rota_Empenhos_Emendas com o Cache_Empenhos já carregado, THE API SHALL responder em menos de 1 segundo, e a primeira chamada com o cache vazio SHALL levar o tempo da carga a frio de cerca de 8 segundos, sem segunda carga nas chamadas seguintes.
9. WHEN o Executor roda o Script_Varredura sobre as respostas da Rota_Empenhos_Emendas e da Rota_Dotacao_Atual com `is_emenda_parlamentar=true`, THE Script_Varredura SHALL contar 0 ocorrências de CPF_Valido nos campos de texto.
10. WHEN o Teste_Manual abre `/emendas`, THE Tela_Emendas SHALL exibir o rótulo "Competência 11/2026 · extraída em 17/11/2026", os cartões de KPI com os valores do requisito 18.4 formatados em reais, o Aviso_Reducao, 18 linhas na lista, o Traco no percentual das 17 linhas com Base_Percentual zero, "0,0%" no PA 9234 e a coluna Temática com o rótulo "classificação provisória".
11. WHEN o Teste_Manual abre o Detalhe de uma emenda, THE Tela_Emendas SHALL exibir o Aviso_Regra_Pendente, "Não identificado" em parlamentar e partido, `vl_reduzido` e a mensagem "Nenhum empenho de emenda carregado".
12. WHEN o Teste_Manual abre a Aba_Recebidas, THE Tela_Emendas SHALL exibir somente o Aviso_Recebidas, sem KPIs, sem barra segmentada, sem agrupamento e sem treemap.
13. WHEN o Teste_Manual percorre a tela, THE Tela_Emendas SHALL concluir a busca local, a abertura e a volta do Detalhe e a troca entre as duas abas sem erro de execução no navegador e sem a ocorrência de "NaN", "undefined", "Infinity" ou "null" em elemento visível.
14. WHERE o Executor não dispõe de navegador, THE Executor SHALL verificar por `curl`, pelo proxy do Next em `/api/smdhc/*`, as respostas que a Tela_Emendas consome, e SHALL registrar a conferência visual da tela como pendente para o usuário.
15. WHEN o Executor inicia o Teste_Manual, THE Executor SHALL subir a API com `.venv/bin/smdhc-etl api servir` em `127.0.0.1:8000` e o Next, em `front-end-next/`, com `npm run build && npm run start -- -p 3000`, escutando em `127.0.0.1:3000`, e SHALL operar sem `npm run dev`.
16. WHEN o Teste_Manual termina, THE Executor SHALL encerrar somente os processos que ele próprio iniciou e que escutam nas portas 8000 (API) e 3000 (Next), de modo que nenhum processo iniciado pelo Executor escute nessas portas.
17. THE Executor SHALL limitar o acesso ao banco real durante o Teste_Manual a consultas somente leitura, feitas por `curl` às rotas da API, pelo Script_Varredura em `/tmp` e por medições de tempo, conforme autorização do usuário.
18. THE Executor SHALL trabalhar direto na branch `dev`, sem criar branch e sem executar `git push`.
19. THE Executor SHALL deixar a conferência visual da tela no navegador como pendência do usuário, e a tarefa final da spec SHALL permanecer aberta até a confirmação do usuário.
