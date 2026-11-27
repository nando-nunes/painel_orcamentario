# Review: fix-listar-cargas-timeout

## Escopo do diff
`git diff 721ae445b143737791070f3b7b4c7c5e215fb401...HEAD` toca apenas:
- `src/smdhc_etl/db/repositorios/consultas.py` (método `listar_cargas`, protocolo e docstring)
- `tests/contrato/test_pools_sql.py` (testes novos)

Nenhum outro arquivo foi alterado: `detalhar_carga`, `consultar_status`, `schema_dw.py` (DDL/`VIEW_QUALIDADE_CARGA`), `bootstrap.py`, `cli.py`, configs de timeout (`SMDHC_DB_STATEMENT_TIMEOUT_MS`) e a URL de `/v1/dotacao_atual` permanecem intocados, confirmado via `git diff` restrito a esses caminhos (sem saída).

## Verificação da implementação
- `listar_cargas` agora monta uma CTE `cargas_recentes` com `ORDER BY id_carga DESC LIMIT :ultimas` sobre `CONTROLE_CARGA`, e só então agrega `ETL_REQUISICAO` (`requisicoes_das_recentes`, filtrando `status_sof`) e `ERRO_REGISTRO_CARGA` (`erros_das_recentes`, filtrando `status_correcao = 'PENDENTE'`) via `JOIN` contra essa CTE já limitada — confirmado inspecionando o SQL compilado (reproduzido localmente com `RepositorioConsultasPsycopg` e pool/cursor mockados): o `LIMIT` aparece dentro da CTE `cargas_recentes`, antes das CTEs de agregação, e a consulta externa só referencia as três CTEs (nunca as tabelas de auditoria em bruto), eliminando produto cartesiano.
- Os filtros de status reproduzem exatamente a lógica de `vw_qualidade_carga` no DDL (`status_sof = 'OK'`, `status_sof IN ('ERRO_HTTP','ERRO_SOF')`, `status_correcao = 'PENDENTE'`), confirmado comparando com `CREATE VIEW dw_smdhc.vw_qualidade_carga` no DDL e com os valores do enum `StatusSof`/`StatusCorrecao` em `domain/enums.py`.
- `COALESCE(..., 0)` é aplicado às quatro colunas agregadas, preservando o comportamento de cargas sem requisições/erros (mesmo efeito observável de antes, via `LEFT OUTER JOIN` com a view).
- As 20 chaves do dicionário de retorno (`colunas_cc` + 4 agregadas) são exatamente as pedidas na tarefa, na mesma ordem.
- Ordenação `id_carga desc` e validação `ultimas < 1 -> ErroIntegridadeInterna` preservadas (inalteradas no diff, confirmadas no SQL gerado e no teste `test_listar_cargas_recusa_ultimas_menor_que_1`).
- `detalhar_carga` e `consultar_status` continuam usando `VIEW_QUALIDADE_CARGA` sem alteração.
- `services/painel_cargas.py` e a API consomem apenas o dicionário devolvido por `listar_cargas`; como as chaves não mudaram, nenhuma alteração é necessária nesses consumidores (confirmado: nenhum deles aparece no diff).

## Testes contratuais novos
Em `tests/contrato/test_pools_sql.py`:
- `test_listar_cargas_aplica_limit_antes_de_agregar_requisicoes_e_erros`: confere a ordem textual das CTEs e do `LIMIT` no SQL compilado.
- `test_listar_cargas_agrega_requisicoes_e_erros_sem_duplicar_linhas_por_carga`: confere que a consulta externa não referencia as tabelas de auditoria em bruto e que cada CTE agrega por `id_carga`.
- `test_listar_cargas_usa_coalesce_para_cargas_sem_requisicoes_ou_erros`: cobre carga sem requisições/erros, contagens em 0.
- `test_listar_cargas_mantem_as_mesmas_chaves_de_hoje`: compara as chaves do dicionário com a lista completa pedida na tarefa.
- `test_listar_cargas_recusa_ultimas_menor_que_1`: preserva a validação existente.
Todos os cenários pedidos pela tarefa estão cobertos.

## Evidência de execução (registrada no corpo do commit `7ef721e`, não reexecutada)
- `pytest tests/contrato/test_pools_sql.py -q`: 44 passed
- `pytest -q`: 2472 passed, 5 skipped, 1 failed — a falha é `tests/integracao/test_banco.py::test_papel_de_leitura_le_as_22_views_e_e_barrado_em_dw_smdhc_e_em_escrita` (teste de integração contra banco real, sobre permissões de views de `api_smdhc`, nada relacionado a `listar_cargas`), e o coder relata ter reproduzido a mesma falha via `git stash` antes da mudança. Inspecionei o teste (linhas 351-366 de `tests/integracao/test_banco.py`): de fato testa SELECT nas 22 views de `api_smdhc` e savepoints, sem relação com `controle_carga`/`listar_cargas`. Falha pré-existente, fora do escopo desta tarefa.
- `ruff check`: All checks passed
- `ruff format --check`: 111 files already formatted
- `mypy src tests`: Success
- `lint-imports`: Contracts: 6 kept, 0 broken

## Conclusão
Nenhum bloqueador encontrado. A mudança atende exatamente ao escopo pedido, sem efeitos colaterais em código fora do método `listar_cargas`, com docstring atualizada e testes contratuais cobrindo os cenários exigidos.
