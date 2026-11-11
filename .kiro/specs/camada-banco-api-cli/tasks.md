# Implementation Plan: Camada de Banco, Auditoria, API HTTP, CLI, Integração e Documentação (Tasks 9 a 14)

## Overview

- **Task 9:** camada de banco (`src/smdhc_etl/db/`): `schema_dw`, `schema_api`, pools, compilação de SQL, unidade de trabalho e repositórios. Inclui a subtarefa 9.0 com os ajustes da revisão da Task 8.
- **Task 10:** auditoria, contratos de pipeline, planejador e orquestração.
- **Task 11:** serviços, composição (`bootstrap`) e API HTTP local com as 24 rotas.
- **Task 12:** CLI `smdhc-etl`.
- **Task 13:** SQL de papéis, testes de integração e CI.
- **Task 14:** documentação (`docs/` e README).

Esta spec continua as specs `ddl-catalogo` (Tasks 2 a 4) e `contratos-transformacao-fontes` (Tasks 5 a 8), ambas fechadas. Nesta rodada só a **Task 9** é executada; as Tasks 10 a 14 ficam mapeadas e não iniciadas.

Fontes do texto: plano aprovado em `/tmp/plano/msg351.md` (seções "Banco" e Tasks 9 a 14) e ajustes em `/tmp/plano/msg431.md` (Ajustes 2 e 3).

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["9.0"] },
    { "id": 1, "tasks": ["9.1", "9.2", "9.3"] },
    { "id": 2, "tasks": ["9.4"] },
    { "id": 3, "tasks": ["9.5"] },
    { "id": 4, "tasks": ["9.6"] },
    { "id": 5, "tasks": ["10.0"] },
    { "id": 6, "tasks": ["10.1"] },
    { "id": 7, "tasks": ["10.2"] },
    { "id": 8, "tasks": ["10.3"] },
    { "id": 9, "tasks": ["10.4", "11.1"] },
    { "id": 10, "tasks": ["11.2", "12.1"] },
    { "id": 11, "tasks": ["11.3", "12.2", "13.1"] },
    { "id": 12, "tasks": ["13.2", "13.3"] },
    { "id": 13, "tasks": ["14.1"] },
    { "id": 14, "tasks": ["14.2"] },
    { "id": 15, "tasks": ["14.3"] }
  ]
}
```

## Tasks

- [x] 9. Camada de banco (`src/smdhc_etl/db/`)
  - [x] 9.0 Ajustes rápidos decorrentes da revisão da Task 8
    - `src/smdhc_etl/domain/modelos.py`: adicionar `cod_empresa_escopo: str = "01"` em `ContextoTransformacao` (validar 1 a 2 dígitos, como `^[0-9]{1,2}$`); em `transformers/registro.py`, os transformadores passam a ser instanciados sem argumentos (`Transformador.__init__(self) -> None`) e leem a empresa de `contexto.cod_empresa_escopo`; `TRANSFORMADORES[endpoint]()` precisa passar no `mypy --strict`; atualizar docstrings e testes afetados (`tests/contrato/test_transformadores.py`, `tests/contrato/test_modelos.py`, `tests/especificacao/test_transformador_liquidacoes.py`)
    - `src/smdhc_etl/transformers/registros_painel.py`: `ANO_EPH` e `COD_EPH` de `RegistroLiquidacaoPainel` passam a `int | str | None = None`, para que `None` e `""` cheguem ao transformador e virem `sk_empenho = None` (-1), conforme o Ajuste 2; atualizar `tests/contrato/test_registros_painel.py` se necessário (as fixtures e amostras continuam válidas; a chave continua presente no registro)
    - `src/smdhc_etl/transformers/facts.py`: validação na classe base (`_LinhaDw`) garantindo que todo campo `sk_*` preenchido com `ChaveNatural` aponte para a `Dimensao` correta daquela FK (por exemplo, rejeitar `Dimensao.ORGAO` em `sk_unidade`); o mapa campo → `Dimensao` é derivado das FKs do DDL e conferido em `tests/contrato/test_fatos.py` contra o oráculo (`Tabela.chaves_estrangeiras`); decidir e documentar os campos cuja FK admite mais de uma dimensão ou cujo nome difere da dimensão (`sk_orgao_executor`, `sk_unidade_executora`, `sk_fonte_recurso_exec`, `sk_natureza_despesa` etc.)
    - `pyproject.toml`: `mypy_path = ["src", "tests"]` em `[tool.mypy]`, para que o `mypy` resolva `apoio.ddl_catalogo`; `mypy src tests` deve passar sem erros (corrigir os erros preexistentes em `tests/`, sem enfraquecer os testes)
  - [x] 9.1 Implementar `src/smdhc_etl/db/schema_dw.py`
    - SQLAlchemy Core com `MetaData(schema="dw_smdhc")`: as 57 tabelas de `dw_smdhc` mais a view `vw_qualidade_carga`, espelhando nomes de colunas, tipos (`BigInteger`, `Integer`, `SmallInteger`, `String`/`CHAR` com o tamanho do DDL, `Text`, `Boolean`, `Date`, `DateTime(timezone=True)`, `Numeric(18, 2)`, `Numeric(9, 6)`, `Numeric(12, 6)`, `Numeric(12, 8)`, `JSONB`, `UUID`), `nullable`, `Identity` e `Computed` (`GENERATED ALWAYS AS ... STORED`); os domínios `hash_sha512` (`CHAR`/`VARCHAR(128)`) e `valor_monetario` (`Numeric(18, 2)`) mapeiam para o tipo base
    - Não duplicar CHECKs, índices ou triggers: o DDL é a fonte única; o módulo descreve só o que as consultas precisam
    - `valor_sk_ausente(tabela: str, coluna: str) -> int | None` (Ajuste 2): lê a definição de `schema_dw` e devolve `MEMBRO_DESCONHECIDO` (-1) quando a coluna `sk_*` é `NOT NULL` no DDL e `None` quando aceita `NULL` (como em `f_despesa_sof_snapshot` e `f_despesa_credor_sof_snapshot`); tabela ou coluna inexistente levanta `ErroIntegridadeInterna`; implementada de verdade, porque só lê o schema
  - [x] 9.2 Implementar `src/smdhc_etl/db/schema_api.py`
    - SQLAlchemy Core com `MetaData(schema="api_smdhc")`: as 24 views de `api_smdhc` com suas colunas exatas
    - `EspecView` (`dataclass` congelada): `nome`, `recurso`, `tabela_sa`, `colunas`, `colunas_filtraveis` (todas as colunas não numéricas) e `ordenacao_padrao`; `VIEWS_API: Mapping[str, EspecView]` (somente leitura), sem rotas POST, PUT, PATCH nem DELETE
  - [x] 9.3 Implementar `src/smdhc_etl/db/pools.py` e `src/smdhc_etl/db/sql.py`
    - `criar_pool_escrita(cfg: Configuracao) -> ConnectionPool` e `criar_pool_leitura(cfg: Configuracao) -> ConnectionPool` com `psycopg_pool.ConnectionPool` e `open=False`; a senha vai em `kwargs`, nunca na conninfo (para não vazar no `repr`); `statement_timeout` via `options`; o pool de leitura usa `default_transaction_read_only=on`; credenciais ausentes levantam `ErroConfiguracao` (por `cfg.credenciais_escrita()` e `cfg.credenciais_leitura()`)
    - `compilar(stmt: Executable) -> tuple[str, Mapping[str, Any]]` com `postgresql.dialect(paramstyle="pyformat")`: SQL com placeholders `%(nome)s` compatíveis com `psycopg`
  - [x] 9.4 Implementar `src/smdhc_etl/db/uow.py` e `src/smdhc_etl/db/repositorios/{carga,dimensoes,fatos,leitura}.py`
    - `Protocol`s `UnidadeDeTrabalho` (1 transação: `commit` sem exceção, `rollback` com exceção), `RepositorioCarga`, `RepositorioDimensoes`, `RepositorioFatos` e `RepositorioLeitura`, com as assinaturas do plano (`/tmp/plano/msg351.md`, seção "Banco"), e as classes psycopg stub (`raise NotImplementedError` nos métodos de I/O)
    - `RepositorioDimensoes.resolver()` documenta as regras do Ajuste 2: cria todo membro que falta, na mesma transação e antes do COPY dos fatos, incluindo os pais aninhados (recursivamente); respeita o trigger `validar_ano_referencias` de `d_empenho` (a `sk_empresa` tem de ser do ano do empenho ou -1); membro `inferido=True` grava só a chave e nunca sobrescreve atributo já gravado, e o membro real completa a mesma linha; chave sem membro declarado é `ErroIntegridadeInterna`, nunca NULL nem -1 silencioso
    - `RepositorioFatos.inserir` usa `valor_sk_ausente` para decidir -1 ou NULL; `RepositorioLeitura` usa `EspecView`
    - `db` importa só `domain`, `utils`, `config` e `errors` (import-linter); a senha nunca aparece em `repr`, logs nem mensagens de erro
  - [x] 9.5 Criar `tests/contrato/test_schema_db.py` e `tests/contrato/test_pools_sql.py`
    - `schema_dw` contra o oráculo `ddl_catalogo`: mesmas 57 tabelas, mesmas colunas, mesmo `nullable`, mesmo comprimento de `VARCHAR` e `CHAR`, mesma precisão e escala de `NUMERIC`, mesmas colunas `Identity` e `Computed`
    - `schema_api` e `VIEWS_API` contra as 24 views do oráculo (mesmos nomes e colunas); `colunas_filtraveis` são as não numéricas
    - `valor_sk_ausente(tabela, coluna)` para todas as FKs `sk_*` das tabelas de fato: `-1` nas `NOT NULL` (incluindo `f_liquidacao.sk_empenho`) e `None` nas anuláveis de `f_despesa_sof_snapshot` e `f_despesa_credor_sof_snapshot`; tabela ou coluna inexistente falha
    - `compilar()` de um `SELECT` parametrizado em `api_smdhc.vw_dotacao_atual` com placeholders `%(...)s`
    - `criar_pool_escrita` e `criar_pool_leitura`: `open=False`, senha ausente do `repr`, `default_transaction_read_only=on` na leitura, `ErroConfiguracao` quando falta senha; nenhum teste abre conexão
    - Os repositórios e a unidade de trabalho satisfazem seus `Protocol`s
    - Demo: imprimir o SQL compilado de um `SELECT` em `api_smdhc.vw_dotacao_atual`
  - [x] 9.6 Verificação da Task 9
    - Rodar `.venv/bin/pytest`, `.venv/bin/ruff check`, `.venv/bin/ruff format --check`, `.venv/bin/mypy src tests` e `.venv/bin/lint-imports` e corrigir tudo que falhar, até passar 100%
    - Conferir que `git status` mostra alterações só nos escopos das Tasks 5 a 9 e do `pyproject.toml`; não alterar o DDL; não fazer commit nem push

- [x] 10. Auditoria, pipelines, planejador e ordem de execução
  - [x] 10.0 Ajuste rápido decorrente da revisão da Task 9
    - `src/smdhc_etl/db/schema_api.py` e `tests/contrato/test_schema_db.py`: `EspecView.colunas_filtraveis` passa a incluir todas as colunas cujo tipo não é `Numeric` (inteiros como `ano_*`, `mes_*` e códigos, datas, booleanos e strings); ficam de fora só os valores monetários e decimais `Numeric`; atualizar a docstring do módulo, a de `EspecView` e os testes (a amostra concreta passa a afirmar que `ano_exercicio`, `mes_referencia` e `sk_fato_dotacao_sof` são filtráveis e `vl_orcado_ano` não é)
    - `RepositorioCarga.inserir_requisicao` (`db/repositorios/carga.py`) e `audit.py`: documentar que `ano_referencia` e `mes_referencia` são extraídos de `pagina.pedido.parametros` usando `ESPECIFICACOES[endpoint].chave_ano` e `ESPECIFICACOES[endpoint].chave_mes` (confirmar os nomes dos campos em `domain/catalogo.py` e no CASE de `validar_origem_requisicao()`; endpoints sem chave gravam `NULL`)
  - [x] 10.1 Implementar `src/smdhc_etl/audit.py` e `src/smdhc_etl/pipelines/base.py`
    - `audit.py`: `Protocol` `RegistradorCarga` e a implementação stub (`GerenciadorAuditoria` ou nome equivalente) com `abrir`, `registrar_pagina`, `registrar_rejeitados`, `finalizar` e `encerrar_orfas`, sobre `UnidadeDeTrabalho` e os repositórios de `db`
    - Documentar as regras de status final da carga: `ERRO` se houve exceção ou nenhuma página `OK`; `PARCIAL` se alguma página terminou em `ERRO_*` ou houve linha rejeitada em `erro_registro_carga`; `SUCESSO` nos demais casos; documentar o formato de `codigo_execucao`: `"<origem>:<endpoint>:<AAAA-MM>:<uuid curto>"`, com no máximo 100 caracteres, e o que fazer com endpoints sem competência
    - `abrir` usa uma unidade de trabalho própria e faz commit imediato, para a carga existir mesmo que a transação de dados falhe; `encerrar_orfas` fecha cargas `EM_ANDAMENTO` deixadas por uma execução interrompida
    - `pipelines/base.py`: `PedidoCarga(BaseModel, frozen=True)` com `endpoint`, `competencia`, `arquivo`, `data_extracao` e `finalidade`; `Pipeline` (`Protocol`) com `endpoints: ClassVar[frozenset[Endpoint]]` e `executar(self, pedido: PedidoCarga) -> ResumoCarga`
  - [x] 10.2 Implementar `planejamento.py`, `orquestrador.py` e os módulos de pipeline por domínio
    - `pipelines/planejamento.py`: `Protocol` `PlanejadorRequisicoes` com `planejar(self, endpoint: Endpoint, competencia: Competencia) -> Sequence[PedidoExtracao]` e a classe stub, documentando de onde vem cada combinação de parâmetros de cada endpoint da API-SOF v4 (parâmetros obrigatórios e "ao menos um" de `ESPECIFICACOES`, exercício e mês da competência, empresa do escopo, órgãos de `escopo_orgaos`, uma chamada por empenho em `liquidacoes` e `compromissosPagar`)
    - `pipelines/{catalogos,dotacoes,reservas,empenhos,liquidacoes,compromissos,contratos,receitas,cartoes}.py`: classes stub que declaram `endpoints: ClassVar[frozenset[Endpoint]]` exatamente conforme a tabela de endpoints → pipeline do plano (`/tmp/plano/msg351.md`) e cujo `executar()` levanta `NotImplementedError`
    - `pipelines/orquestrador.py`: `PIPELINES: Mapping[Endpoint, type[Pipeline]]` com os 30 endpoints com `escopo_fase1=True`, `DEPENDENCIAS: Mapping[Endpoint, frozenset[Endpoint]]` e `ORDEM_EXECUCAO: tuple[tuple[Endpoint, ...], ...]` nas 4 ondas: (1) catálogos do exercício; (2) JSONs do PAINEL, com `PAINEL_DOTACOES` primeiro; (3) fatos SOF, respeitando as dependências; (4) `credores`
    - `pipelines` e `audit` importam só as camadas abaixo (import-linter); sem I/O nos módulos de pipeline nesta fase
  - [x] 10.3 Criar os testes em `tests/contrato/` e `tests/especificacao/`
    - `tests/contrato/test_pipelines.py`: os 30 endpoints com `escopo_fase1=True` têm exatamente um pipeline em `PIPELINES` e os 3 fora de escopo (`PAINEL_EXECUCAO`, `PAINEL_CONTRATOS`, `CADASTRO_CONTRATOS`) não aparecem; `ORDEM_EXECUCAO` contém cada um dos 30 endpoints exatamente uma vez; toda dependência de `DEPENDENCIAS[ep]` aparece em fase anterior; `endpoints` de cada classe coerente com `PIPELINES`; `PedidoCarga` e os Protocols
    - `tests/especificacao/test_status_carga.py` (já existente: atualizar sem perder o que há): casos `xfail(raises=NotImplementedError, strict=True)` do cálculo de `SUCESSO`, `PARCIAL` e `ERRO`, da geração de `codigo_execucao` e de `encerrar_orfas`
    - Demo: `pytest tests/contrato -k pipelines -v`
  - [x] 10.4 Verificação da Task 10
    - Rodar `.venv/bin/pytest`, `.venv/bin/ruff check`, `.venv/bin/ruff format --check`, `.venv/bin/mypy src tests` e `.venv/bin/lint-imports` e corrigir tudo que falhar, até passar 100%; não fazer commit nem push

- [ ] 11. Serviços, composição e API HTTP
  - [ ] 11.1 Implementar `services/leitura.py`, `services/cadastro_contratos.py` e `bootstrap.py`
    - Só interface nos serviços; `bootstrap.py` com `ContextoApi` e `ContextoEtl`
  - [ ] 11.2 Implementar `api/app.py`, `api/dependencias.py`, `api/esquemas.py` e `api/rotas/`
    - `create_app(cfg=None, contexto=None)` com lifespan que abre o pool de leitura com `wait=False`; ponto único de autenticação em `dependencias.py`; problem+json, serialização de `NUMERIC` como texto e gerador de modelos a partir de `EspecView` em `esquemas.py`; rotas de saúde e de views (24 rotas `/v1/<recurso>` e `/v1/views`)
  - [ ] 11.3 Criar os testes com `TestClient` e contexto falso
    - `/saude` responde 200; o OpenAPI tem as 24 rotas e nenhuma rota POST, PUT, PATCH ou DELETE; colunas `NUMERIC` aparecem como texto; filtro inexistente e `limite>1000` dão 422; `GET /v1/dotacao_atual` dá 501 problem+json
    - Demo: subir a factory `smdhc_etl.api.app:create_app` com o uvicorn, só no endereço local, e abrir a página `/docs`

- [ ] 12. CLI
  - [ ] 12.1 Implementar `src/smdhc_etl/cli.py`
    - `smdhc-etl` com argparse, códigos de saída definidos, mensagem "não implementado nesta fase" e `api servir` chamando o uvicorn pela string da factory, ligado aos pipelines pelo `bootstrap`
  - [ ] 12.2 Criar os testes da CLI
    - `--help` de cada subcomando; `--mes 13` sai com 2; execução de stub sai com 1 e a mensagem
    - Demo: `smdhc-etl --help` e `smdhc-etl carregar painel <arquivo> --data-extracao 2026-10-31`

- [ ] 13. SQL de papéis, testes de integração e CI
  - [ ] 13.1 Criar `sql/bootstrap/001_papeis.sql` e `002_grants.sql`
    - Idempotentes (`\gexec`); papéis de escrita (`service_role`) e leitura (`authenticated`, somente leitura)
  - [ ] 13.2 Criar `tests/integracao/test_banco.py`
    - Recusa qualquer banco cujo nome não termine em `_teste`; confere `schema_dw` e `schema_api` contra `information_schema` e `cfg_endpoint` contra `ESPECIFICACOES`; o login de leitura lê as 24 views e recebe negação em `dw_smdhc` e em `INSERT`
    - Testes do Ajuste 2 numa transação desfeita ao final: `sk_empenho` NULL e sk inexistente falham e -1 passa; o trigger barra empenho de 2024 com empresa de 2026 e aceita com empresa de 2024
  - [ ] 13.3 Criar `.github/workflows/ci.yml`
    - Job de qualidade em Python 3.12 e 3.14 (ruff, mypy, lint-imports e pytest sem integração, inclusive `tests/test_pilha_asgi.py`); job de integração com serviço `postgres:17` e banco `smdhc_teste`: `001` → DDL → `002` → `pytest -m integracao`
    - Localmente, o job de integração é pulado com o motivo; o workflow só é validado no primeiro push

- [ ] 14. Documentação
  - [ ] 14.1 Criar `docs/arquitetura.md`, `docs/contratos.md` e a seção do README
    - Arquitetura: camadas, diagramas, papéis e pools, tabela de regras, comportamentos do DDL e decisões. Contratos: `Protocol`s e DTOs por camada, endpoint → pipeline → tabelas → views, chaves naturais e `chave_comum_sof`, regras de normalização com exemplos, mapeamento campo a campo dos 4 JSONs, planejamento das requisições SOF, contrato HTTP e CLI. README: instalação, variáveis e comandos
  - [ ] 14.2 Criar os testes de documentação
    - Todo `Endpoint` em escopo aparece na tabela de `docs/contratos.md`; toda variável de `Configuracao` aparece no README
  - [ ] 14.3 Verificação final
    - Rodar `pytest`, `ruff`, `mypy` e `lint-imports` uma última vez e revisar a documentação

## Notes

- A Task 9 está concluída. Nesta rodada só a Task 10 é executada; as Tasks 11 a 14 ficam `not_started`.
- Não alterar o DDL (`referencias/ddl/`), não fazer commit nem push.
- Estilo do projeto: Python 3.12+ (venv em 3.14), `ruff` com linha de 100 colunas, `mypy --strict`, `pytest` com `filterwarnings = ["error"]` e `xfail_strict`. Identificadores em português, alinhados ao DDL.
- Camadas (import-linter): `db` importa só `domain`, `utils`, `config` e `errors`; `domain` e `config` importam só `smdhc_etl.errors`.
- Senhas e tokens nunca aparecem em `repr`, `str`, logs nem mensagens de erro.
- Nenhum teste de contrato abre conexão com PostgreSQL; a validação contra um banco real é da Task 13.
- Mudanças em `tests/apoio/` só podem ser aditivas e sem quebrar os testes existentes.
