# Relatório de investigação: timeout do resumo do painel

## Resposta resumida

O traceback identifica com precisão a instrução que excedeu o `statement_timeout`: a consulta construída por `RepositorioConsultasPsycopg.listar_cargas(ultimas=250)`, executada em `consultas.py:364` por `_ler()`. A rota apenas encaminha `ultimas` ao serviço; o serviço chama `listar_cargas()` e, somente depois que essa consulta termina, chama `contar_tabelas_dw()`.

A causa mais provável é estrutural: `listar_cargas()` faz `LEFT JOIN` de `controle_carga` com `vw_qualidade_carga`, e a view agrega toda a história de cargas juntando `controle_carga`, `etl_requisicao` e `erro_registro_carga` antes de o `LIMIT 250` externo poder reduzir o resultado. O `ultimas=250` limita as cargas retornadas, mas não garante que o PostgreSQL processe somente 250 cargas dentro da view. Os dois joins de muitos registros também podem formar muitas combinações por carga, compensadas apenas por `COUNT(DISTINCT ...)`. Com histórico ou volume de auditoria grande, essa operação pode ultrapassar os 30 segundos configurados.

A correção preferível é tornar a leitura limitada antes das agregações: selecionar primeiro os 250 `id_carga` mais recentes e agregar requisições/erros por esses IDs, no código ou em uma versão reescrita da view. Aumentar `SMDHC_DB_STATEMENT_TIMEOUT_MS` apenas mascara o custo e deve ser uma medida temporária, após medir o plano. A requisição `GET //v1/dotacao_atual?...%20HTTP/1.1%22` é separada: é uma requisição malformada que resulta em 404 e não aparece na cadeia do traceback do resumo.

## Evidências

### Fluxo confirmado da falha

- `src/smdhc_etl/api/rotas/painel.py:53-66` registra `GET /painel/api/resumo`; o parâmetro aceita `1..1000` e a função retorna `servico.obter_resumo(ultimas=ultimas)`. Não há consulta SQL na rota.
- `src/smdhc_etl/services/painel_cargas.py:162-166` começa `obter_resumo()` chamando `self._consultas.listar_cargas(ultimas=ultimas)`.
- `src/smdhc_etl/services/painel_cargas.py:168-169` só chama `contar_tabelas_dw()` depois de obter e enriquecer as cargas. Portanto, o traceback em `listar_cargas()` exclui `contar_tabelas_dw()` como a operação que gerou esta exceção específica.
- `src/smdhc_etl/db/repositorios/consultas.py:148-166` compila a instrução e executa `cur.execute(sql_txt, params)` dentro de `_ler()`. O traceback informado termina exatamente nesse `execute`.
- `src/smdhc_etl/db/repositorios/consultas.py:332-364` constrói `listar_cargas()`: seleciona 20 colunas, faz `controle_carga.outerjoin(vw_qualidade_carga, id_carga)`, ordena por `controle_carga.id_carga DESC` e aplica `.limit(ultimas)`. O erro informado aponta a chamada de `_ler(consulta)` dessa função.

### Operação pesada no schema

- `referencias/ddl/dw_smdhc_v5.1.0.sql:164-204` define `controle_carga` e índices por origem/status. Há chave primária em `id_carga`, mas não há índice que transforme sozinho a view agregada em uma consulta limitada às 250 cargas.
- `referencias/ddl/dw_smdhc_v5.1.0.sql:206-272` define `etl_requisicao`, com índice `idx_requisicao_carga (id_carga, cod_endpoint, num_pagina)`.
- `referencias/ddl/dw_smdhc_v5.1.0.sql:512-542` define `erro_registro_carga`, com índice `idx_erro_carga_status (id_carga, status_correcao)`.
- `referencias/ddl/dw_smdhc_v5.1.0.sql:3459-3480` define `dw_smdhc.vw_qualidade_carga`. A view parte de cada linha de `controle_carga`, faz `LEFT JOIN` com `etl_requisicao` e `erro_registro_carga`, agrupa por carga e calcula quatro contagens com `COUNT(DISTINCT ...)`, incluindo filtro de erros pendentes. Não existe filtro por `id_carga` nem limitação às cargas recentes dentro da view.
- A ausência de filtro interno não prova o plano exato escolhido pelo PostgreSQL, mas explica por que o `LIMIT` aplicado em `listar_cargas()` não deve ser tratado como garantia de uma leitura proporcional a 250 cargas. A confirmação final requer `EXPLAIN (ANALYZE, BUFFERS)` no banco real, sem executar a consulta de análise durante esta investigação.
- `src/smdhc_etl/db/repositorios/consultas.py:486-518` mostra uma segunda operação potencialmente cara, `contar_tabelas_dw()`: ela combina contagens de 30 dimensões, fatos e pontes em `UNION ALL`. Ela não é a causa confirmada deste traceback porque vem depois de `listar_cargas()`, mas deve ser medida separadamente quando o resumo for corrigido.

### Timeout aplicado

- `src/smdhc_etl/config.py:64-66` define `db_statement_timeout_ms` com padrão `30000`.
- `src/smdhc_etl/db/pools.py:38-44` monta `options` com `-c statement_timeout=<valor>` para cada conexão.
- `README.md`, seção de variáveis, documenta `SMDHC_DB_STATEMENT_TIMEOUT_MS=30000`. Logo, `psycopg.errors.QueryCanceled: canceling statement due to statement timeout` é compatível com cancelamento pelo PostgreSQL após 30 segundos, e não com erro de sintaxe, validação de `ultimas` ou falha de conexão.

### Por que `ultimas=250` agrava ou revela o problema

O botão usa 250 como valor selecionado e o JavaScript chama `/painel/api/resumo?ultimas=250` em `src/smdhc_etl/api/painel_html.py:698-705`. O valor é maior que o default da rota (200), embora continue dentro do limite de 1000. Isso aumenta apenas o resultado final de `listar_cargas`; o custo dominante provavelmente vem da agregação global da view, que já precisa considerar o histórico e seus registros relacionados. Portanto, 250 pode ser o ponto em que o tempo total passa de 30 segundos, mas não é evidência de que exatamente 250 linhas sejam o problema.

### Requisição malformada para `dotacao_atual`

- `src/smdhc_etl/api/painel_html.py:981-989` obtém o recurso de `/v1/views` e guarda o nome retornado pelo catálogo.
- `src/smdhc_etl/api/painel_html.py:1040-1057` monta a URL como ``/v1/${encodeURIComponent(recurso)}?...``. Para `dotacao_atual`, o caminho normal é `/v1/dotacao_atual?...`; esse código não acrescenta uma segunda barra nem texto `HTTP/1.1` à URL.
- `src/smdhc_etl/api/rotas/views.py:37-40` registra o router com `prefix="/v1"`, e `src/smdhc_etl/api/rotas/views.py:127-150` cria rotas no formato `/{recurso}`. O backend espera `/v1/dotacao_atual`, não `//v1/dotacao_atual`.
- `src/smdhc_etl/db/repositorios/leitura.py:147-173` trata a consulta normal, com `LIMIT`, `OFFSET`, ordenação e filtros. A linha observada contém `//v1`, `%20HTTP/1.1%22` e ainda mostra `HTTP/1.1` no fim da linha. Isso é sintoma de cliente, proxy, ferramenta de teste ou composição de request line que inseriu a própria linha HTTP no alvo, não de uma consulta SQL produzida pelo endpoint.
- O log dessa requisição termina em 404 e é uma conexão distinta da requisição `/painel/api/resumo` que terminou em 500. Não há evidência de que ela cause o timeout do resumo; os dois problemas devem ser tratados separadamente.

## Conclusões

### Fatos confirmados

1. O erro do traceback ocorre na execução de `listar_cargas(ultimas=250)`, antes de `contar_tabelas_dw()`.
2. O timeout da sessão é 30.000 ms por padrão e é aplicado pelo pool via `statement_timeout`.
3. A consulta de `listar_cargas()` depende de `vw_qualidade_carga`, que agrega o histórico completo e junta duas tabelas de auditoria antes de o chamador limitar as cargas.
4. A view não filtra internamente as cargas recentes.
5. A requisição `//v1/...%20HTTP/1.1%22` é malformada e recebe 404; o código do painel mostrado constrói o caminho normal e não contém essa forma.
6. A suíte contratual relacionada foi executada sem alterar o repositório: 554 testes passaram em 8,24 s (`test_api.py`, `test_pools_sql.py` e `test_schema_db.py`). O primeiro comando de teste não produziu saída e terminou com código -1; a repetição com caminhos absolutos passou integralmente.

### Hipóteses que ainda precisam de medição

- A maior parcela do tempo pode estar na expansão dos joins da view, na agregação e nos `COUNT(DISTINCT)`, especialmente quando uma carga tem muitas requisições e muitos erros.
- `contar_tabelas_dw()` pode ser outro gargalo depois que `listar_cargas()` deixar de falhar, pois faz contagens sem filtro em muitas tabelas. Isso não é a causa demonstrada pelo traceback atual.
- O plano pode variar conforme estatísticas, volume, versão do PostgreSQL e existência efetiva dos índices do DDL no banco em execução. A aplicação não tem evidência local do plano do banco remoto.

## Recomendações

### Correção principal, em código ou schema

Escolher uma única implementação, preferencialmente a consulta no repositório para manter a regra de limite explícita:

1. obter primeiro os `id_carga` mais recentes em `controle_carga`, com `ORDER BY id_carga DESC LIMIT :ultimas`;
2. calcular as contagens de `etl_requisicao` agrupadas por `id_carga` apenas para esses IDs;
3. calcular `erros_pendentes` agrupados por `id_carga` apenas para esses IDs;
4. juntar esses agregados às 250 cargas selecionadas e preservar as mesmas colunas e chaves de resposta.

Uma alternativa equivalente é reescrever `vw_qualidade_carga` com subconsultas pré-agregadas por `id_carga`, eliminando o produto entre requisições e erros. Para preservar o comportamento do endpoint, a consulta externa ainda deve limitar as cargas antes de agregar, ou a view deve receber outra forma de filtro. Não alterar o formato retornado pelo serviço sem atualizar seus testes e o HTML.

### Configuração e índices

- Não recomendar aumentar permanentemente o timeout como correção. Se for necessário um alívio temporário, ajustar `SMDHC_DB_STATEMENT_TIMEOUT_MS` conscientemente e registrar o novo valor, mas isso aumenta o tempo ocupado por cada conexão.
- Confirmar no banco real que existem os índices do DDL: PK de `controle_carga`, `idx_requisicao_carga` e `idx_erro_carga_status`. Eles ajudam a versão limitada/agregada, mas não resolvem a multiplicação de linhas da view por si só.
- Só adicionar índices depois de medir o plano. Os índices atuais já cobrem a chave de junção `id_carga`; o problema provável é a forma da agregação, não a ausência óbvia de índice nessa chave.

## Validação recomendada antes e depois da correção

1. No banco de homologação, capturar `EXPLAIN (ANALYZE, BUFFERS, VERBOSE)` da consulta compilada por `listar_cargas(ultimas=250)` e medir separadamente `SELECT * FROM dw_smdhc.vw_qualidade_carga` e a consulta de `contar_tabelas_dw()`. Não executar `EXPLAIN ANALYZE` em produção sem autorização, pois ele executa a consulta.
2. Comparar `EXPLAIN (BUFFERS, VERBOSE)` sem `ANALYZE` quando só for possível inspecionar o plano sem executar.
3. Testar o novo caminho com histórico pequeno, histórico grande, cargas sem requisições, cargas sem erros e cargas com muitas requisições/erros. Verificar que contagens e campos do JSON permanecem iguais.
4. Executar os comandos documentados no README após a implementação: `/home/ubuntu/painel_orcamentario/.venv/bin/pytest`, `/home/ubuntu/painel_orcamentario/.venv/bin/ruff check`, `/home/ubuntu/painel_orcamentario/.venv/bin/ruff format --check`, `/home/ubuntu/painel_orcamentario/.venv/bin/mypy src tests` e `/home/ubuntu/painel_orcamentario/.venv/bin/lint-imports`.
5. Validar a requisição de views com exatamente `/v1/dotacao_atual?limite=50&deslocamento=0&incluir_total=true` e confirmar 200 quando o banco estiver disponível. Rastrear no cliente/proxy que produz o log a origem da string `//v1` e do trecho `%20HTTP/1.1%22`; não modificar a rota do backend para aceitar esse request malformado sem primeiro identificar o emissor.
