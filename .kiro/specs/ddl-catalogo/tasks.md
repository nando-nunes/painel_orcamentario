# Implementation Plan: Oráculo do DDL, Domínio e Configuração (Tasks 2 a 4)

## Overview

- **Task 2:** parser estático de `referencias/ddl/dw_smdhc_v5.1.0.sql` em `tests/apoio/ddl_catalogo.py`, sem conexão com PostgreSQL, e testes das contagens da seção 14 do DDL.
- **Task 3:** `errors` e `domain` (enums, tipos, catálogo dos 33 endpoints, registro das 31 dimensões e DTOs), conferidos contra o oráculo do DDL. Inclui os ajustes 1 e 2 do plano aprovado.
- **Task 4:** `Configuracao` com `pydantic-settings` e `.env.example`.

O texto do plano aprovado e dos três ajustes está em `/tmp/plano/msg351.md` (plano) e `/tmp/plano/msg431.md` (ajustes 1 a 3).

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["2.1"] },
    { "id": 1, "tasks": ["2.2"] },
    { "id": 2, "tasks": ["3.1"] },
    { "id": 3, "tasks": ["3.2", "3.3", "4.1"] },
    { "id": 4, "tasks": ["3.4", "4.2"] },
    { "id": 5, "tasks": ["3.5"] },
    { "id": 6, "tasks": ["4.3"] }
  ]
}
```

## Tasks

- [x] 2. Oráculo do DDL (`tests/apoio`)
  - [x] 2.1 Implementar `tests/apoio/ddl_catalogo.py`
    - Fazer o parsing estático de `referencias/ddl/dw_smdhc_v5.1.0.sql`, respeitando blocos `$$` e strings com aspas simples
    - Extrair as 57 tabelas de `dw_smdhc` e suas colunas (tipo, NOT NULL, default, GENERATED ALWAYS/BY DEFAULT, STORED)
    - Extrair constraints UNIQUE (incluindo `UNIQUE NULLS NOT DISTINCT` de `d_fonte_recurso`) e listas de valores de `CHECK (... IN (...))`
    - Extrair as 3 linhas de `d_origem_dado` e as 33 linhas de `cfg_endpoint`
    - Identificar as 31 tabelas de dimensão que possuem o membro `-1` `Nao Informado`
    - Extrair as 24 views de `api_smdhc` e suas colunas exatas, resolvendo `m.*` em `vw_empenho_atual`, CTEs e `UNION ALL` em `vw_catalogo_programatico`
    - Extrair os argumentos de `validar_contexto_fato` nos 14 triggers de fatos e os mapeamentos `v_chave_ano` e `v_chave_mes` da função `validar_origem_requisicao()`
    - Extrair os padrões regex dos CHECKs (`coluna ~ '...'`) e os domínios com seus CHECKs (ajuste 1 do plano)
    - Não alterar o DDL nem nada fora de `tests/apoio/`
  - [x] 2.2 Implementar `tests/apoio/test_ddl_catalogo.py` e fazer `pytest tests/apoio -v` passar 100%
    - Validar todas as contagens da seção 14 do DDL (tabelas, views, linhas de `d_origem_dado` e `cfg_endpoint`, dimensões com membro `-1`, triggers de fatos)
    - Validar os itens extraídos em 2.1 (colunas, UNIQUE, CHECK IN, padrões regex, domínios, argumentos dos triggers, `v_chave_ano` e `v_chave_mes`)
    - Garantir `tests/apoio/__init__.py`
    - Rodar `pytest tests/apoio -v` e corrigir até passar 100%

- [x] 3. Domínio (`errors` e `domain`)
  - [x] 3.1 Implementar `src/smdhc_etl/errors.py` e `src/smdhc_etl/domain/enums.py`
    - `errors.py`: hierarquia com raiz `ErroSmdhc` e as filhas `ErroConfiguracao`, `ErroNormalizacao` (valor de fonte inválido, que vira linha em `erro_registro_carga`), `ErroIntegridadeInterna` (erro de programação: nunca NULL nem -1 silencioso), `ErroRequisicao` (API-SOF falha após as tentativas) e `ErroCarga`; docstrings em português; sem imports de `smdhc_etl`
    - `enums.py`: `StrEnum` para `OrigemDado`, `StatusCarga`, `TipoCarga`, `MetodoRequisicao`, `FinalidadeRequisicao`, `StatusSof`, `StatusCorrecao`, `TipoEventoContrato`, `TipoNaturezaCredor` e `CategoriaErro`
    - Membros e valores de cada enum iguais à lista `CHECK ... IN (...)` correspondente no DDL (`referencias/ddl/dw_smdhc_v5.1.0.sql`); conferir no DDL, não nos módulos antigos do histórico do Git
    - Se algum enum não tiver CHECK no DDL, usar só valores que o DDL mencione (comentários incluídos) e relatar a lacuna no resumo final
    - Anotar na docstring de cada enum a tabela e a constraint de origem
  - [x] 3.2 Implementar `src/smdhc_etl/domain/tipos.py` (ajuste 1 do plano)
    - `ValorMonetario`: `Decimal` estrito, no máximo 18 dígitos e 2 casas, sem NaN nem Infinity; rejeitar `float`, `str`, mais de 2 casas e mais de 18 dígitos
    - `HashSha512`: `str` estrita com padrão `^[0-9a-f]{128}$`
    - `Competencia` (`BaseModel` congelado): `ano` de 2003 a 2100, `mes` de 1 a 12 e propriedade `inicio -> date`
    - `MEMBRO_DESCONHECIDO = -1` e `TEXTO_NAO_INFORMADO = "Nao Informado"`
    - `TipoCodigo` e `LARGURA_CODIGO: Mapping[TipoCodigo, int]` só com os códigos cujo CHECK no DDL é `^[0-9]{1,n}$` e largura ≤ n: empresa 2, orgao 2, unidade 2, funcao 2, subfuncao 3, programa 4, projeto_atividade 4, categoria 1, grupo 1, modalidade 2, elemento 2 e subelemento 2
    - `fonte_recurso`, `conta_despesa` e `item_despesa` ficam fora de `LARGURA_CODIGO` (padrão próprio no DDL), com tipos copiados do DDL: `PADRAO_FONTE_RECURSO = r"^[0-9]+(\.[0-9]+)*$"`, `CodigoFonteRecurso` (`max_length=30`), `CodigoContaDespesa` (`^[0-9]{6,8}$`) e `CodigoItemDespesa` (`max_length=20`, `^[0-9]+$`)
    - `CodigoFonteRecurso` aceita `"8"`, `"08"` e `"00.1.500.9001"` e rejeita `"00.1.a"`, `"8."`, `".8"` e 31 caracteres
    - Não importar pandas, httpx, psycopg, sqlalchemy nem fastapi
  - [x] 3.3 Implementar `src/smdhc_etl/domain/catalogo.py` e `src/smdhc_etl/domain/dimensoes.py`
    - `catalogo.py`: `Endpoint` (`StrEnum` com os 33 códigos de `cfg_endpoint`), `EspecificacaoEndpoint` (`dataclass` congelada com origem, método, caminho, lista de retorno, lista alternativa, parâmetros obrigatórios, parâmetros "ao menos um", paginado, chave de ano, chave de mês, tabelas de destino e `escopo_fase1`) e `ESPECIFICACOES: Mapping[Endpoint, EspecificacaoEndpoint]`
    - Cada especificação igual à linha de `cfg_endpoint`, às chaves de `validar_origem_requisicao()` (`v_chave_ano` e `v_chave_mes`) e aos argumentos dos 14 triggers `validar_contexto_fato` (cada tabela de fato aparece em `tabelas_destino` dos endpoints que o trigger aceita)
    - `escopo_fase1` é verdadeiro para 30 endpoints; ficam fora `PAINEL_EXECUCAO`, `PAINEL_CONTRATOS` e `CADASTRO_CONTRATOS`
    - Para endpoints de catálogo, `tabelas_destino` lista a dimensão correspondente; usar só tabelas que existam no DDL e documentar as escolhas na docstring
    - `dimensoes.py`: `Dimensao` (`StrEnum` com as 31 tabelas que têm o membro -1), `ChaveNatural` (`BaseModel` congelado; `valores: tuple[str | int | ChaveNatural, ...]`, com o pai aninhado), `MembroDimensao` (`chave`, `atributos: dict[str, JsonValue | ChaveNatural]`, `inferido: bool`, que nunca sobrescreve atributo já gravado), `EspecDimensao` (tabela, `coluna_sk`, `chave_natural`, `colunas_atributo`, `scd2`) e `DIMENSOES: Mapping[Dimensao, EspecDimensao]`
    - A chave natural de cada dimensão corresponde a um UNIQUE do DDL
  - [x] 3.4 Implementar `src/smdhc_etl/domain/modelos.py` (ajuste 2 do plano)
    - DTOs `PedidoExtracao`, `PaginaBruta`, `RegistroRejeitado`, `ContextoCarga`, `ReferenciaRequisicao`, `ContagensCarga`, `ResumoCarga` e `ContextoTransformacao`, com os campos do plano, usando `Endpoint`, os enums e `AwareDatetime`
    - `PaginaBruta.status_sof` nunca é `PENDENTE`; `payload: dict[str, JsonValue] | list[JsonValue] | None`
    - `ContextoTransformacao` carrega `parametros` (os parâmetros da requisição), necessários para montar a chave do empenho em `/liquidacoes`
    - `PedidoCarga` e `Pipeline` não entram aqui (ficam em `pipelines/base.py`, Task 10)
  - [x] 3.5 Criar os testes de contrato do domínio em `tests/contrato/`
    - Usar o oráculo `apoio.ddl_catalogo`; nomes de arquivo únicos em todo o `tests/` (não há `__init__.py` em `tests/`)
    - `test_enums.py`: cada enum igual à lista `CHECK ... IN` da tabela e da constraint indicadas
    - `test_catalogo.py`: `Endpoint` igual aos 33 códigos de `cfg_endpoint`; `ESPECIFICACOES` igual às linhas de `cfg_endpoint`, ao CASE de ano e mês e aos argumentos dos triggers de contexto; 30 endpoints em escopo
    - `test_dimensoes.py`: `Dimensao` igual às 31 tabelas com membro -1; `coluna_sk` é a chave primária; a chave natural corresponde a um UNIQUE; as colunas de atributo existem na tabela
    - `test_tipos.py`: cada entrada de `LARGURA_CODIGO` aponta para uma coluna com CHECK `^[0-9]{1,n}$` e largura ≤ n; nenhuma coluna de código com outro padrão aparece em `LARGURA_CODIGO`; padrões e `max_length` de fonte, conta e item iguais aos do DDL; casos de `CodigoFonteRecurso` da Task 3.2
    - `ValorMonetario` com `hypothesis`: aceita decimais válidos de até 18 dígitos e 2 casas; rejeita NaN, Infinity, `float`, `str`, 3 casas e mais de 18 dígitos
    - `HashSha512` e `Competencia` fora dos limites são rejeitados; `Competencia(ano=2003, mes=1)` é aceita e `Competencia(ano=2002, mes=12)` não
    - `test_modelos.py`: `PaginaBruta` rejeita `PENDENTE`; `ChaveNatural` aninhada é comparável e usável como chave de dicionário; `ContextoTransformacao` expõe `parametros`
    - Demo: `python -c "from smdhc_etl.domain.catalogo import ESPECIFICACOES; print(len(ESPECIFICACOES))"` imprime 33

- [x] 4. Configuração
  - [x] 4.1 Implementar `src/smdhc_etl/config.py` e atualizar `.env.example`
    - `Configuracao(BaseSettings)` com `env_prefix="SMDHC_"`, `.env` opcional e `extra="ignore"`
    - Campos e defaults do plano: geral (`ambiente`, `fuso`), banco (`db_host`, `db_porta=5432`, `db_nome`, `db_sslmode`, usuários e senhas de escrita e leitura, sem padrão para host, nome e usuários, `db_pool_min`, `db_pool_max`, `db_statement_timeout_ms`), API-SOF (`sof_api_base_url`, `sof_api_token`, `sof_api_timeout_s`, `sof_api_max_tentativas`, `sof_api_requisicoes_por_segundo`, `sof_api_concorrencia`), escopo (`escopo_empresa="01"`, `escopo_orgaos` lido de lista JSON), arquivos e segurança (`painel_diretorio`, `hmac_cpf_chave`) e API HTTP (`api_host=127.0.0.1`, `api_porta=8000`, `api_cors_origens=[]`, `operador_local`)
    - Segredos (`db_escrita_senha`, `db_leitura_senha`, `sof_api_token`, `hmac_cpf_chave`) em `SecretStr | None`; instanciar sem senhas não pode falhar
    - Métodos que exigem as credenciais só quando um pool for criado ou a API-SOF for chamada (por exemplo `credenciais_escrita()` e `credenciais_leitura()`), levantando `ErroConfiguracao` com mensagem que não revela segredos
    - `carregar_configuracao()` devolve a `Configuracao` lida do ambiente
    - Só pode importar `smdhc_etl.errors` do pacote
    - `.env.example` com exatamente as variáveis `SMDHC_<CAMPO>` de `Configuracao`, segredos vazios e comentários por grupo
  - [x] 4.2 Criar os testes de `Configuracao` em `tests/contrato/test_configuracao.py`
    - Isolar do ambiente real: `Configuracao(_env_file=None)` e `monkeypatch` das variáveis `SMDHC_*`
    - Os defaults batem com o plano; host, nome e usuários do banco não têm padrão no código (acesso direto pela VPC, sem túnel SSH)
    - `SMDHC_ESCOPO_ORGAOS='["08","34","78","90"]'` e `SMDHC_API_CORS_ORIGENS='[]'` são lidos como listas
    - Segredos não aparecem em `repr`, `str` nem `model_dump`
    - Sem senhas a instanciação funciona e `credenciais_escrita()` e `credenciais_leitura()` levantam `ErroConfiguracao`; com senhas devolvem os valores
    - As chaves de `.env.example` são iguais aos campos de `Configuracao` (com o prefixo `SMDHC_`)
    - Demo: imprimir a configuração carregada com os segredos mascarados
  - [x] 4.3 Verificação final das Tasks 3 e 4
    - Rodar `pytest`, `ruff check`, `ruff format --check`, `mypy src` e `lint-imports` e corrigir tudo que falhar
    - `pip check` sem conflitos
    - Conferir que `git status` não mostra alterações fora do escopo: `src/smdhc_etl/errors.py`, `src/smdhc_etl/config.py`, `src/smdhc_etl/domain/`, `tests/contrato/`, `.env.example` e este spec


## Notes

- O parser do oráculo não pode depender de conexão com PostgreSQL.
- Task 2: alterações restritas a `tests/apoio/`. Nas Tasks 3 e 4, mudanças em `tests/apoio/` só podem ser aditivas e sem quebrar os 81 testes existentes.
- Não alterar o DDL, não fazer commit nem push.
- Estilo do projeto: Python 3.12+ (venv em 3.14), `ruff` com linha de 100 colunas, `mypy --strict`, `pytest` com `filterwarnings = ["error"]` e `xfail_strict`. Identificadores em português, alinhados ao DDL.
- Camadas (import-linter): `domain` e `config` importam só `smdhc_etl.errors`; `domain` não usa pandas, httpx, psycopg, sqlalchemy nem fastapi.
- Ao rodar várias tarefas em paralelo, cada uma verifica só os próprios arquivos (`ruff check <arquivos>`, `mypy <módulos>`); a verificação do projeto inteiro fica na Task 4.3.
