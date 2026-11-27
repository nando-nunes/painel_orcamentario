# Implementation Plan: Processo SEI com dados reais

## Overview

Este plano liga a tela Processo SEI (`front-end-next/features/ProcessoSei.tsx`, rota `/sei`) à API Python. Ele cria dois endpoints somente leitura em `/v1/dashboard` (`/processos` e `/processos/{cod_processo}`), um cache em memória de `vw_empenho_atual` com TTL e trava contra recarga concorrente, e a troca dos dados fixos da tela por chamadas reais.

As tarefas derivam apenas de `design.md` (este spec não tem `requirements.md` preenchido e ele não é usado como fonte). As referências apontam para seções e propriedades do design. O plano segue as "Regras comuns" de `.agents/tasks/plano-integracao-front-end/plano-revisado.md`:

- Só GET, sem CORS, SQL só em `db/repositorios/`, `api/rotas` chamando só `services`, os 6 contratos do import-linter valendo.
- Dinheiro como string de 2 casas ou `null`; somas em `Decimal` no back-end; o front só formata.
- LGPD com a máscara P2 = B da etapa 2B (`utils/lgpd.py`).
- Estrutura de módulos da etapa 5: `db/repositorios/dashboard.py`, `services/dashboard.py` e `api/rotas/dashboard.py`, mais os dois módulos de apoio do design (`utils/cache_ttl.py` e `services/dashboard_processos.py`).
- Trabalho direto na branch `dev`, sem branches novas e sem push sem autorização.
- Antes de mexer no front, ler `front-end-next/AGENTS.md` e o guia relevante em `front-end-next/node_modules/next/dist/docs/` (Next 16).

Linguagem de implementação: Python 3.12 (back-end, Hypothesis para propriedades) e TypeScript (front, Next 16). O design já usa código nessas linguagens, então não há pergunta de linguagem.

## Tasks

- [x] 1. Cache com TTL e trava contra recarga concorrente
  - [x] 1.1 Implementar `src/smdhc_etl/utils/cache_ttl.py`
    - Criar `CacheTtl[T]` com `obter`, `invalidar` e `idade_s`, conforme o pseudocódigo "Cache com TTL e trava" do design: carga única sob `threading.Lock`, caminho quente sem trava, recarga por uma só thread depois do TTL enquanto as outras recebem o snapshot antigo, erro de carga nunca guardado e sem troca do snapshot anterior.
    - Criar `CacheLruTtl[K, V]` com `obter` e `guardar`, no máximo `maximo` entradas, expulsão da menos usada e entrada vencida removida e nunca devolvida.
    - Aceitar `relogio` injetável (padrão `time.monotonic`) para os testes não usarem `sleep`.
    - Sem I/O e sem dependência do domínio (camada `utils`).
    - _Referência: Design, seção "Components and Interfaces" item 1 e "Algorithmic Pseudocode"_

  - [x]* 1.2 Escrever testes de TTL e de uma única recarga sob chamadas concorrentes
    - Em `tests/contrato/test_cache_ttl.py`, com relógio falso para o TTL e `threading.Barrier` para a concorrência.
    - 20 threads com cache frio chamam `carregar` exatamente uma vez e recebem o mesmo objeto; com snapshot vigente, zero vezes; depois do TTL, uma vez, e as chamadas concorrentes recebem o snapshot antigo sem esperar.
    - **Property 9: Uma carga por vez**
    - **Validates: Design, Correctness Properties, Property 9**

  - [x]* 1.3 Escrever teste para falha na carga e na recarga
    - No mesmo arquivo `tests/contrato/test_cache_ttl.py`.
    - Falha na recarga mantém o snapshot anterior; falha na carga inicial não é guardada e a chamada seguinte tenta de novo.
    - **Property 10: Falha não envenena o cache**
    - **Validates: Design, Correctness Properties, Property 10**

  - [x]* 1.4 Escrever teste de propriedade do LRU com Hypothesis
    - No mesmo arquivo `tests/contrato/test_cache_ttl.py`, com sequências aleatórias de `guardar` e `obter` e relógio falso.
    - `CacheLruTtl` nunca guarda mais que `maximo` entradas, expulsa a menos usada e nunca devolve entrada vencida.
    - **Property 16: Limite do LRU**
    - **Validates: Design, Correctness Properties, Property 16**

- [x] 2. Configuração, contratos de arquitetura e documentação da variável
  - [x] 2.1 Criar `SMDHC_DASHBOARD_CACHE_TTL_S`
    - Em `src/smdhc_etl/config.py`, acrescentar `dashboard_cache_ttl_s: float = Field(default=1800, ge=1)`.
    - Acrescentar a variável ao `.env.example` e à documentação (`docs/arquitetura.md` e `docs/contratos.md`), porque `tests/contrato/test_configuracao.py` e `tests/contrato/test_documentacao.py` exigem os dois para todo campo de configuração.
    - _Referência: Design, seção "Components and Interfaces" item 6 e decisão D4_

  - [x] 2.2 Registrar `services.dashboard_processos` nos contratos de arquitetura
    - Em `pyproject.toml`, acrescentar `smdhc_etl.services.dashboard_processos` a `source_modules` do contrato `caminho de leitura sem schema_dw` do import-linter.
    - Em `tests/arquitetura/test_camadas.py`, acrescentar o mesmo módulo ao conjunto de `PROIBICOES` da regra do `schema_dw`, na mesma alteração (`test_proibicoes_seguem_o_plano` compara os dois).
    - Confirmar que `utils/cache_ttl.py` não exige mudança (a camada `utils` já existe em `CAMADAS`).
    - _Referência: Design, seção "Decisões de estrutura" item 2 e "Arquivos criados e alterados"_

- [x] 3. Núcleo puro: `services/dashboard_processos.py`
  - [x] 3.1 Criar constantes, normalização, classificação de consulta e DTOs
    - Constantes: `SEM_PROCESSO`, `LIMITE_VALOR_CONTRATO_PLAUSIVEL`, `MIN_CARACTERES_BUSCA`, limites de busca, de empenhos e de seção.
    - Funções: `normalizar_processo`, `formatar_numero_sei`, `variantes_processo`, `normalizar_busca` e `classificar_consulta` (consulta vazia, por número com 3 dígitos ou mais, por texto com 3 caracteres ou mais; menos que isso levanta `ErroConsultaDashboard`).
    - DTOs Pydantic estritos (`strict`, `frozen`, `extra="forbid"`) com os tipos `Dinheiro` e `Percentual` da etapa 5: `CatalogoInfo`, `ItemBuscaProcesso`, `RespostaBuscaProcessos`, `CabecalhoProcesso`, `ResumoAno`, `ResumoFinanceiro`, `EmpenhoProcesso`, `PaginaEmpenhos`, as quatro seções sob demanda (com `disponivel`, `motivo_indisponivel`, `total`, `truncado`) e `RespostaProcessoSei`.
    - _Referência: Design, seções "Data Models" e "Key Functions with Formal Specifications"; decisões D8 e D9_

  - [x] 3.2 Implementar `LinhaEmpenho`, `construir_catalogo` e o índice
    - `LinhaEmpenho` como `NamedTuple` com as 25 colunas, incluindo `is_emenda_parlamentar` (apenas carregada, nenhum DTO a expõe).
    - `construir_catalogo`: máscara LGPD aplicada uma vez (`mascarar_nome_credor` em `credor_exibicao`; máscara de texto em `objeto` do empenho e nas `desc_*`), memoização, internação de strings, separação de `linhas_sem_processo` (cod_processo sem 16 dígitos, hoje `000000000000`) fora de `linhas_por_processo` e do índice, `ProcessoIndexado` com `texto_credor` e `texto_objeto` já mascarados e normalizados.
    - `CatalogoProcessos` imutável com `total_empenhos`, `linhas_sem_processo` e `carregado_em`; nenhuma linha descartada.
    - _Referência: Design, "Construção do catálogo" e decisão D1_

  - [x] 3.3 Implementar `buscar`
    - Camadas `numero_exato`, `numero_parcial`, `credor`, `objeto` e `recentes`, cada processo na primeira camada que casa.
    - Ordem por camada, emissão mais recente e `cod_processo`; `total` é o número real de processos que casam, e `itens` respeita `limite`.
    - _Referência: Design, "Busca" e decisões D8 e D10_

  - [x] 3.4 Implementar resumo financeiro, situação da nota e montagem das seções
    - `resumir_financeiro` só com `Decimal`, pelas regras da tabela "Modelo financeiro": `empenhado_liquido` com a coluna da view ou `total − anulado` quando nula, `liquidado` e `pago` somando restos, `valor_contrato`, `pressao`, `saldo_a_pagar`, percentuais com `None` quando o denominador é zero, e `regras` em texto.
    - `situacao_empenho` (`anulado`, `pago`, `pago_parcial`, `liquidado`, `empenhado`).
    - Mapeadores das seções externas: `valor_atual` do contrato (principal + aditamentos + reajustes − anulação), `valor_suspeito` acima do teto, `objeto` de contrato sem máscara, `historico_reserva` mascarado, credor por `credor_exibicao` e `cnpj_credor`; seção com `disponivel=false` e texto fixo quando a consulta falha.
    - Montagem de `CabecalhoProcesso` (listas limitadas e contagens), paginação de empenhos por `data_emissao` e `cod_empenho` decrescentes, e `montar_avisos` (saldo negativo, objeto ausente antes de 2026, truncamento).
    - _Referência: Design, "Modelo financeiro", "Detalhe do processo" e decisões D5, D6, D7 e D11_

  - [x]* 3.5 Escrever teste de propriedade para equivalência de formatos
    - Em `tests/contrato/test_processos_busca_propriedades.py` (Hypothesis), com `cod_processo` de 16 dígitos.
    - **Property 1: Equivalência de formatos**
    - **Validates: Design, Correctness Properties, Property 1**

  - [x]* 3.6 Escrever teste de propriedade para número exato primeiro
    - No mesmo arquivo de busca.
    - **Property 2: Número exato primeiro**
    - **Validates: Design, Correctness Properties, Property 2**

  - [x]* 3.7 Escrever teste de propriedade para todo item casa
    - No mesmo arquivo de busca, com consultas de número, texto e vazia.
    - **Property 3: Todo item casa**
    - **Validates: Design, Correctness Properties, Property 3**

  - [x]* 3.8 Escrever teste de propriedade para o total real
    - No mesmo arquivo de busca, variando `limite`.
    - **Property 4: Total real**
    - **Validates: Design, Correctness Properties, Property 4**

  - [x]* 3.9 Escrever teste de propriedade para ausência de CPF
    - Em `tests/contrato/test_processos_catalogo_propriedades.py`, com nomes que contêm CPF válido gerado por dígito verificador em `credor_exibicao`, `objeto` de empenho, `desc_*` e `historico_reserva`, inclusive nas `linhas_sem_processo`.
    - Verificar que buscar pelos dígitos do CPF devolve 0 itens por credor; o `objeto` de contrato fica fora da propriedade.
    - **Property 8: Sem CPF**
    - **Validates: Design, Correctness Properties, Property 8**

  - [x]* 3.10 Escrever teste de propriedade para a sentinela fora do catálogo
    - No mesmo arquivo de catálogo: `000000000000` não aparece na busca e `total_processos` conta só processos de 16 dígitos.
    - `total_empenhos + len(linhas_sem_processo)` é igual ao número de linhas lidas, e `linhas_sem_processo` contém exatamente as linhas sem 16 dígitos.
    - **Property 11: Sentinela fora do catálogo**
    - **Validates: Design, Correctness Properties, Property 11**

  - [x]* 3.11 Escrever teste de propriedade para a emenda preservada
    - No mesmo arquivo de catálogo: `LinhaEmpenho.is_emenda_parlamentar` é igual ao valor da linha de origem, inclusive em `linhas_sem_processo`.
    - **Property 18: Emenda preservada no catálogo**
    - **Validates: Design, Correctness Properties, Property 18**

  - [x]* 3.12 Escrever teste de propriedade para o objeto de contrato sem alteração
    - No mesmo arquivo de catálogo: `ContratoProcesso.objeto` sai idêntico ao da view, inclusive "Renavam 00593729072", enquanto `credor_exibicao`, descrição de PA e `historico_reserva` da mesma resposta continuam mascarados.
    - **Property 17: Objeto de contrato sem alteração**
    - **Validates: Design, Correctness Properties, Property 17**

  - [x]* 3.13 Escrever teste de propriedade para a conservação financeira
    - Em `tests/contrato/test_processos_financeiro_propriedades.py`, comparando o resumo com uma soma de referência em `Decimal` escrita no teste, inclusive com colunas opcionais nulas.
    - **Property 5: Conservação financeira**
    - **Validates: Design, Correctness Properties, Property 5**

  - [x]* 3.14 Escrever teste de propriedade para as identidades derivadas
    - No mesmo arquivo financeiro: `saldo_a_pagar = empenhado_liquido − pago` e, com contrato, `pressao = valor_contrato − empenhado_liquido`.
    - **Property 6: Identidades derivadas**
    - **Validates: Design, Correctness Properties, Property 6**

  - [x]* 3.15 Escrever teste de propriedade para dinheiro como texto
    - No mesmo arquivo financeiro: todo campo monetário serializado é `null` ou casa com `^-?\d+\.\d{2}$`, nunca número JSON.
    - **Property 7: Dinheiro como texto**
    - **Validates: Design, Correctness Properties, Property 7**

  - [x]* 3.16 Escrever teste de propriedade para o teto de contrato
    - No mesmo arquivo financeiro: contrato acima de `LIMITE_VALOR_CONTRATO_PLAUSIVEL` sai com `valor_suspeito=true` e não entra em `valor_contrato`.
    - **Property 13: Teto de contrato**
    - **Validates: Design, Correctness Properties, Property 13**

  - [x]* 3.17 Escrever testes unitários do núcleo puro
    - Em `tests/contrato/test_dashboard_processos.py`: normalização e formatação (formatado, só dígitos, com espaços, 12 dígitos, texto), cada camada de correspondência, consulta curta e vazia, empenhado líquido com coluna nula e com coluna diferente da conta, restos nulos, ausência de contrato, saldo negativo, situação da nota.
    - Catálogo: sentinela guardada em `linhas_sem_processo` e fora do índice, máscara no texto de busca.
    - _Referência: Design, seção "Testing Strategy" (testes unitários)_

- [x] 4. Repositório: consultas SQL de processos em `db/repositorios/dashboard.py`
  - [x] 4.1 Criar as cinco funções `consulta_*`
    - `consulta_empenhos_catalogo` com exatamente as 25 colunas da lista do design (inclui `is_emenda_parlamentar`; exclui `num_contrato`, `val_a_liquidar` e `val_a_pagar`), sem filtro.
    - `consulta_reservas_processo`, `consulta_contratos_processo`, `consulta_liquidacoes_processo` e `consulta_compromissos_processo` com a tabela de filtros, ordens e colunas de janela (`count(*) OVER ()`, somas) do design.
    - Cada função devolve `Select` sobre as tabelas de `db/schema_api.py`, sem join entre views, com `cod_processo IN (digitos, formatado)`, valores e `LIMIT` como parâmetros, compilada por `db.sql.compilar`.
    - _Referência: Design, "Components and Interfaces" item 3, tabela de consultas_

  - [x] 4.2 Criar o Protocol `RepositorioProcessos` e `RepositorioProcessosPsycopg`
    - Cinco métodos do Protocol, mantendo `RepositorioDashboard` da etapa 5 sem mudança.
    - A implementação Psycopg usa o pool de leitura e devolve `list[dict[str, Any]]`.
    - _Referência: Design, "Decisões de estrutura" item 3_

  - [x]* 4.3 Escrever testes de SQL das consultas
    - Em `tests/contrato/test_dashboard_processos_sql.py`: cada `consulta_*` compila, só referencia views de `api_smdhc` e não referencia `dw_smdhc`, usa `IN` com parâmetros e `LIMIT` parametrizado, e as consultas de seção têm função de janela.
    - `consulta_empenhos_catalogo` seleciona exatamente as 25 colunas.
    - _Referência: Design, "Testing Strategy" (SQL e SQL do catálogo)_

- [x] 5. Serviço: `services/dashboard.py`
  - [x] 5.1 Criar exceções, construtor e `buscar_processos`
    - Exceções `ErroProcessoNaoEncontrado` (404) e `ErroCatalogoProcessosIndisponivel` (503), ambas `ErroSmdhc`.
    - Acrescentar `buscar_processos` e `obter_processo` ao Protocol `ServicoDashboard`.
    - `ServicoDashboardPadrao` recebe `repositorio_processos` opcional (sem ele, os métodos novos levantam `ErroConfiguracao`), `ttl_cache_s` e `relogio`; cria o `CacheTtl` do catálogo (carga: `empenhos_para_catalogo` mais `construir_catalogo`), o `CacheLruTtl` de 64 entradas e o `ThreadPoolExecutor` de 4 threads.
    - `buscar_processos` usa o snapshot e devolve `RespostaBuscaProcessos` com `CatalogoInfo`; falha da carga inicial vira `ErroCatalogoProcessosIndisponivel`.
    - _Referência: Design, "Components and Interfaces" item 4, "Sequence Diagrams" (busca) e decisão D2_

  - [x] 5.2 Implementar `obter_processo`
    - Seguir o pseudocódigo "Detalhe do processo": 404 para processo ausente (inclusive `000000000000`), ano padrão igual ao maior ano, 422 com os anos válidos para `ano_empenho` inválido.
    - `_ler_externos`: LRU por `(cod, ano)`, quatro consultas em paralelo no executor, erro de uma seção vira seção indisponível sem derrubar as outras, e resposta com falha parcial não vai para o LRU.
    - Resumo do processo inteiro; empenhos, liquidações e compromissos do ano selecionado; `avisos`.
    - _Referência: Design, "Detalhe do processo", "Error Handling" e decisões D2, D5 a D7 e D11_

  - [x]* 5.3 Escrever teste para o ano válido
    - Em `tests/contrato/test_dashboard_processos_servico.py`, com fake em memória de `RepositorioProcessos` e contador de chamadas.
    - **Property 12: Ano válido**
    - **Validates: Design, Correctness Properties, Property 12**

  - [x]* 5.4 Escrever teste para a degradação por seção
    - No mesmo arquivo de serviço: falha em uma seção deixa as outras e o resumo corretos, a seção sai com `disponivel=false` e texto fixo (sem a mensagem da exceção), e a resposta incompleta não entra no LRU.
    - **Property 14: Degradação por seção**
    - **Validates: Design, Correctness Properties, Property 14**

  - [x]* 5.5 Escrever testes unitários do serviço
    - No mesmo arquivo de serviço: carga inicial falha gera `ErroCatalogoProcessosIndisponivel` e a chamada seguinte tenta de novo; recarga falha mantém o snapshot; paginação de empenhos; 404; segunda abertura do mesmo processo e ano vem do LRU; sem `repositorio_processos` levanta `ErroConfiguracao`.
    - _Referência: Design, "Testing Strategy" (testes unitários) e "Error Handling"_

- [x] 6. API: rotas, handlers e ligação no contexto
  - [x] 6.1 Criar as rotas em `api/rotas/dashboard.py`
    - `GET /v1/dashboard/processos` (`q` com até 100 caracteres, `limite` de 1 a 50, padrão 8) e `GET /v1/dashboard/processos/{cod_processo}` (path com `^[0-9]{16}$`, `ano_empenho`, `limite_empenhos` de 1 a 500 e `deslocamento_empenhos`).
    - Só `GET`, `Depends(obter_operador)`, parâmetros desconhecidos ou repetidos respondem 422 por `_conferir_parametros`, e `responses` documenta 404, 422 e 503.
    - _Referência: Design, "Components and Interfaces" item 5 e decisão D9_

  - [x] 6.2 Criar os handlers 404 e 503 em `api/app.py`
    - `ErroProcessoNaoEncontrado` gera 404 "Processo não encontrado" e `ErroCatalogoProcessosIndisponivel` gera 503 "Catálogo de processos indisponível", ambos `application/problem+json`.
    - _Referência: Design, "Components and Interfaces" item 5 e "Error Handling"_

  - [x] 6.3 Ligar o repositório e o TTL em `bootstrap.criar_contexto_api`
    - Passar `RepositorioProcessosPsycopg` (pool de leitura) e `dashboard_cache_ttl_s` ao `ServicoDashboardPadrao`; ajustar `api/dependencias.py` se necessário.
    - Sem credencial de leitura, os métodos novos continuam respondendo 503.
    - _Referência: Design, "Components and Interfaces" itens 4 e 6_

  - [x]* 6.4 Escrever testes de rota e a propriedade de somente leitura
    - Em `tests/contrato/test_dashboard_processos_rotas.py`: as duas rotas só têm `GET`, dependem de `obter_operador`, o OpenAPI documenta 404, 422 e 503, `q` curta e `cod_processo` fora do formato respondem 422, processo ausente responde 404, e `tests/contrato/test_api.py:192` não muda.
    - Verificar que o SQL compilado de cada `consulta_*` só referencia views do schema `api_smdhc`.
    - **Property 15: Somente leitura e só `api_smdhc`**
    - **Validates: Design, Correctness Properties, Property 15**

  - [x]* 6.5 Escrever teste de ligação do bootstrap
    - No mesmo arquivo de rotas: `criar_contexto_api` liga o repositório de processos ao pool de leitura e passa `SMDHC_DASHBOARD_CACHE_TTL_S` ao serviço.
    - _Referência: Design, "Testing Strategy" (Configuração)_

- [x] 7. Checkpoint - Verificações Python
  - Rodar `.venv/bin/pytest -m "not integracao"`, `.venv/bin/ruff check`, `.venv/bin/ruff format --check`, `.venv/bin/mypy src tests` e `.venv/bin/lint-imports`.
  - Ensure all tests pass, ask the user if questions arise.

- [x] 8. Contrato OpenAPI e documentação das rotas
  - [x] 8.1 Regenerar `front-end-next/schema.openapi.json` e `lib/api-types.ts`
    - Gerar o schema com `create_app().openapi()` e rodar o script `gerar:tipos` do front.
    - Conferir que os schemas `RespostaBuscaProcessos`, `ItemBuscaProcesso` e `RespostaProcessoSei` aparecem em `lib/api-types.ts`.
    - _Referência: Design, "Components and Interfaces" item 7_

  - [x] 8.2 Documentar as rotas novas e o cache
    - Em `docs/contratos.md` (seção 7.1), listar `GET /v1/dashboard/processos` e `GET /v1/dashboard/processos/{cod_processo}`, com os códigos 404, 422 e 503.
    - Em `docs/arquitetura.md`, descrever o cache em memória do catálogo (estado por worker, TTL, recarga) e o LRU de seções.
    - Manter `.venv/bin/pytest tests/contrato/test_documentacao.py` passando.
    - _Referência: Design, "Architecture", "Decisões de estrutura" item 5 e "Performance Considerations"_

- [x] 9. Front-end: tela Processo SEI com dados reais
  - [x] 9.1 Acrescentar `getBuscaProcessos` e `getProcessoSei` em `lib/api.ts`
    - Tipos `RespostaBuscaProcessos`, `ItemBuscaProcesso` e `RespostaProcessoSei` vindos de `lib/api-types.ts`; o `cod_processo` vai só com dígitos.
    - Remover os stubs `getProcessos` e `getEmpenhosPorAno` depois de conferir que nada mais os importa.
    - _Referência: Design, "Components and Interfaces" item 7_

  - [x] 9.2 Criar `hooks/useDebounce.ts`
    - `useDebounce<T>(valor, atrasoMs)` genérico, sem dependência nova.
    - _Referência: Design, "Components and Interfaces" item 7_

  - [x] 9.3 Reescrever `hooks/useEmpenhos.ts`
    - `useBuscaProcessos(termo)`: usa `useApi`, não requisita com menos de 3 caracteres ou dígitos, e aceita termo vazio só para a chamada inicial.
    - `useDetalheProcesso(cod, ano)`: `cod` e `ano` nas dependências; `ano = null` deixa o servidor escolher o mais recente.
    - _Referência: Design, "Components and Interfaces" item 7 e "Example Usage"_

  - [x] 9.4 Reescrever o núcleo de `features/ProcessoSei.tsx`
    - Remover `NOTAS_EMPENHO`, os valores fixos dos 7 cartões (R$ 350.000,00, 51,8% e outros) e a barra fixa, a frase "896 processos catalogados", as tags fixas (`CPM - Políticas`, `33503900`) e `resolveEmpenhoPartition`.
    - Busca com debounce de 300 ms (uma requisição por pausa) via `useBuscaProcessos`; chamada inicial `limite=1` para `catalogo.total_processos` e para aquecer o cache do servidor.
    - Detalhe por `useDetalheProcesso`; 7 cartões de `resumo` com `formatBRL` e `formatPercent(paraNumero(...))` (nenhuma soma de dinheiro no front); barra com `percentual_pago`; tags de `projetos_atividades`, `elementos` e `politicas`.
    - Seletor de ano só com `processo.anos_empenho` (troca de `ano_empenho`), selo "Ano {ano}", tabela de empenhos paginada com a `situacao`.
    - Credor sempre por `credor_exibicao` e `cnpj_credor`, com "CPF protegido (LGPD)" quando não há CNPJ; objeto ausente antes de 2026 com aviso.
    - Estados de carregamento (inclusive o aviso de que a primeira abertura pode levar alguns segundos), vazio, erro (RFC 9457 pelo componente de erro da etapa 2) e aviso de `saldo_a_pagar` negativo.
    - _Referência: Design, "Mudanças na tela" e decisões D8, D10 e D11_

  - [x] 9.5 Acrescentar as seções recolhidas em `features/ProcessoSei.tsx`
    - Reservas, Liquidações, Compromissos a pagar e Contratos, cada uma com contagem, aviso de `truncado` e aviso "Seção indisponível. Tente novamente" quando `disponivel=false`.
    - Contratos com número original, vigência e valor, ou "Sem contrato vinculado"; valor suspeito sinalizado; as liquidações não são somadas.
    - _Referência: Design, "Mudanças na tela" e decisões D5 e D7_

  - [x] 9.6 Remover o código morto de partições
    - Apagar `lib/partitions.ts` e o tipo `ProcessoSei` de `data/mock.ts` depois de conferir que nada mais os importa.
    - Conferir com `grep` que não restam `NOTAS_EMPENHO`, `896`, `partitions` nem `resolveEmpenhoPartition` em `front-end-next`.
    - _Referência: Design, "Components and Interfaces" item 7_

  - [x] 9.7 Checkpoint - Verificações do front
    - Rodar `npx tsc --noEmit` sem erros, `npm run build` passando e `npm run lint` sem erro novo nos arquivos alterados (linha de base: 35 erros e 28 avisos), no diretório `front-end-next`.
    - Ensure all tests pass, ask the user if questions arise.

- [x] 10. Verificação com o banco real
  - [x] 10.1 Criar teste de integração `tests/integracao/test_dashboard_processos_banco.py`
    - Marcado `integracao`, só leitura, usa o login de leitura do `.env`, imprime só contagens e só roda quando o usuário autorizar.
    - Cache frio em torno de 7 a 8 s; com o cache aquecido, a busca responde em menos de 1 s em 20 repetições.
    - `catalogo.total_processos = 3154`, `empenhos_sem_processo = 514` e `total_empenhos + empenhos_sem_processo = 44083`.
    - Detalhe de `6074202300004302`: `total_empenhado` R$ 113.260,08 e contrato de mesmo valor; detalhe do maior processo (19.129 empenhos) com `truncado = true` em liquidações e compromissos, sem estourar o `statement_timeout`.
    - Contrato com "Renavam 00593729072" sai com o `objeto` original; nenhum CPF válido em 100 respostas de busca e de detalhe (a varredura ignora o `objeto` de contrato).
    - _Referência: Design, "Testing Strategy" (Verificação com o banco real) e "Performance Considerations"_

- [x] 11. Checkpoint final
  - Confirmar que `.venv/bin/pytest -m "not integracao"`, `ruff check`, `ruff format --check`, `mypy src tests` e `lint-imports` passam, e que as verificações do front (`tsc`, `build`, `lint`) seguem passando.
  - Com autorização do usuário, rodar `.venv/bin/pytest -m integracao tests/integracao/test_dashboard_processos_banco.py` e confirmar a busca em menos de 1 s com o cache aquecido; encerrar os servidores temporários e conferir com `git status` que nenhum `.env` ou segredo entrou no commit.
  - Ensure all tests pass, ask the user if questions arise.

## Notes

- Tarefas com `*` são opcionais (testes) e podem ser puladas para um MVP; a tarefa 10.1 não é opcional porque a checagem de busca abaixo de 1 s com cache aquecido foi pedida explicitamente.
- Todas as referências apontam para seções, decisões (D1 a D11) e propriedades (1 a 18) de `design.md`. `requirements.md` está vazio por decisão do usuário e não é fonte.
- Os testes de propriedade ficam em três arquivos por assunto (busca, catálogo, financeiro) e os unitários em `test_dashboard_processos.py`, `test_dashboard_processos_servico.py`, `test_dashboard_processos_rotas.py`, `test_dashboard_processos_sql.py` e `test_cache_ttl.py`, para tarefas de arquivos diferentes poderem rodar em paralelo.
- Cada propriedade do design (1 a 18) tem uma sub-tarefa própria: 1 a 4 em 3.5 a 3.8; 5 a 7 em 3.13 a 3.15; 8 em 3.9; 9 em 1.2; 10 em 1.3; 11 em 3.10; 12 em 5.3; 13 em 3.16; 14 em 5.4; 15 em 6.4; 16 em 1.4; 17 em 3.12; 18 em 3.11.
- Testes de integração (`-m integracao`) usam o banco do `.env`, com rollback, e só rodam se o usuário pedir.
- O front não tem executor de testes; a verificação é `tsc`, `build`, `lint` e teste manual com a API (`.venv/bin/smdhc-etl api servir`) e o Next (`npm run dev`) no ar, que devem ser encerrados ao terminar.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1", "2.1", "3.1", "4.1"] },
    { "id": 1, "tasks": ["1.2", "2.2", "3.2", "4.2", "4.3"] },
    { "id": 2, "tasks": ["1.3", "3.3", "3.9"] },
    { "id": 3, "tasks": ["1.4", "3.4", "3.5", "3.10", "5.1"] },
    { "id": 4, "tasks": ["3.6", "3.11", "3.13", "3.17", "5.2", "6.2", "6.3"] },
    { "id": 5, "tasks": ["3.7", "3.12", "3.14", "5.3", "6.1"] },
    { "id": 6, "tasks": ["3.8", "3.15", "5.4", "6.4"] },
    { "id": 7, "tasks": ["3.16", "5.5", "6.5"] },
    { "id": 8, "tasks": ["7"] },
    { "id": 9, "tasks": ["8.1", "8.2", "10.1"] },
    { "id": 10, "tasks": ["9.1", "9.2"] },
    { "id": 11, "tasks": ["9.3"] },
    { "id": 12, "tasks": ["9.4"] },
    { "id": 13, "tasks": ["9.5"] },
    { "id": 14, "tasks": ["9.6"] },
    { "id": 15, "tasks": ["9.7"] },
    { "id": 16, "tasks": ["11"] }
  ]
}
```
