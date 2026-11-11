# Implementation Plan: Utilitários, Fontes e Transformação (Tasks 5 a 8)

## Overview

- **Task 5:** fecha as três decisões em aberto das Tasks 3 e 4 (`ValorJson`, `CategoriaErro`, `painel_diretorio`) e cria os contratos de `utils/` (stubs com docstrings) com a especificação executável em `tests/especificacao/` (xfail estrito).
- **Task 6:** camada de fontes (`extractors/`): `Extrator`, `ClienteSofApi`, `LeitorArquivoPainel` e o envelope SOF.
- **Task 7:** registros de origem (`transformers/base.py`, `registros_painel.py`, `registros_sof.py`) e fixtures dos JSONs do painel.
- **Task 8:** saída da transformação (`facts.py`, `dimensions.py`, `TRANSFORMADORES`).

Esta spec continua a spec `ddl-catalogo` (Tasks 2 a 4, fechada com 13/13). Nesta rodada só a **Task 5** é executada; as Tasks 6 a 8 ficam mapeadas e não iniciadas.

Fontes do texto: plano aprovado em `/tmp/plano/msg351.md` (seções "Utilitários", "Fontes", "Transformação" e Tasks 5 a 8) e Ajustes 1 e 2 em `/tmp/plano/msg431.md`.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["5.1"] },
    { "id": 1, "tasks": ["5.2"] },
    { "id": 2, "tasks": ["5.3"] },
    { "id": 3, "tasks": ["5.4"] },
    { "id": 4, "tasks": ["6.1", "7.1"] },
    { "id": 5, "tasks": ["6.2", "7.2"] },
    { "id": 6, "tasks": ["6.3", "7.3", "8.1"] },
    { "id": 7, "tasks": ["8.2"] },
    { "id": 8, "tasks": ["8.3"] }
  ]
}
```

## Tasks

- [x] 5. Fechamento das decisões em aberto (Tasks 3/4) e contratos de utilitários (`utils/`)
  - [x] 5.1 Fechar as 3 decisões pendentes em `domain` e `config` e atualizar os testes de contrato correspondentes
    - `src/smdhc_etl/domain/tipos.py`: criar o tipo recursivo `ValorJson: TypeAlias = str | int | Decimal | bool | None | list["ValorJson"] | dict[str, "ValorJson"]`; aceita `Decimal` (vindo de `json.loads(..., parse_float=Decimal)`) e não aceita `float` nativo
    - Usar `ValorJson` no lugar de `JsonValue` do pydantic nos DTOs de `dimensoes.py` (`MembroDimensao.atributos`) e de `modelos.py` (`PaginaBruta.payload` e `registros`, `RegistroRejeitado`, `ContextoCarga`, `ContextoTransformacao.parametros`, quando houver valor JSON); o tipo `ValorJson` precisa funcionar na validação do pydantic sem aceitar `float`
    - `src/smdhc_etl/domain/enums.py`: popular `CategoriaErro(StrEnum)` com `VALIDACAO_SCHEMA`, `NORMALIZACAO_VALOR`, `CHAVE_NATURAL_INVALIDA`, `INTEGRIDADE_REFERENCIAL`, `REQUISICAO_SOF` e `REGRA_NEGOCIO`; registrar na docstring que a coluna `categoria_erro` não tem CHECK no DDL (ou a constraint, se existir)
    - `src/smdhc_etl/config.py`: alterar o default de `painel_diretorio` para `Path(".")`; `/home/ubuntu` fica apenas documentado em comentário do `.env.example` (as chaves do `.env.example` continuam iguais aos campos de `Configuracao`)
    - Atualizar `tests/contrato/` (`test_enums.py`, `test_tipos.py`, `test_modelos.py`, `test_dimensoes.py`, `test_configuracao.py`) para refletir `ValorJson` (aceita `Decimal`, `int`, `str`, `bool`, `None`, listas e dicts aninhados; rejeita `float`), os 6 membros de `CategoriaErro` e o novo default de `painel_diretorio`
    - Manter a camada `domain` importando só `smdhc_etl.errors` e sem pandas, httpx, psycopg, sqlalchemy nem fastapi
  - [x] 5.2 Implementar os stubs e docstrings em `src/smdhc_etl/utils/{hashes,parsers,emendas}.py`
    - Todos os stubs são tipados (compatíveis com `mypy --strict`), levantam `NotImplementedError` e têm docstring completa em português
    - `hashes.py`: `json_canonico(valor: ValorJson) -> bytes` (UTF-8, chaves ordenadas, separadores `,` e `:`, `ensure_ascii=False`, `Decimal` em notação fixa, sem NaN nem Infinity), `sha512_hex`, `hash_parametros`, `hash_payload`, `hash_registro`, `hash_atributos` (todas devolvem `HashSha512`; `hash_parametros` também serve para `hash_filtros`) e `hmac_documento(doc, chave)` (HMAC-SHA512 para `hash_cpf_portador`)
    - `parsers.py`, com os exemplos das amostras na docstring (Ajuste 1 de `/tmp/plano/msg431.md`):
      - `valor_monetario`: `"61511,59"` → `Decimal("61511.59")`; `90000` → `Decimal("90000.00")`; `""` ou `None` → `None`; `0` → `Decimal("0.00")`; `float` ou mais de 2 casas → `ErroNormalizacao`
      - `codigo(valor: ValorJson, largura: int) -> str | None`: zero à esquerda até a largura (ex.: `8` com largura 2 → `"08"`)
      - `fonte_recurso(valor: ValorJson) -> CodigoFonteRecurso | None`: `None` ou `""` → `None`; `"00.1.500.9001"` → `"00.1.500.9001"` intacto; `"8"`, `8` → `"08"`; `"08"` → `"08"`; `0` → `"00"`; `8.1` (float ou `Decimal`), `"00.1.a"`, `"8."`, `".8"` ou mais de 30 caracteres → `ErroNormalizacao`
      - `conta_despesa(valor: ValorJson) -> CodigoContaDespesa | None`: 6 a 8 dígitos numéricos, sem preenchimento; `33503900` → `"33503900"`; `"339039"` → `"339039"`; fora disso → `ErroNormalizacao`
      - `orgao_unidade`: `78.1` → `("78", "10")` (mesma forma para `Decimal("78.1")`, que é como o valor chega com `parse_float=Decimal`)
      - `data`, `data_hora`, `documento`, `processo_digitos`, `indicador`
      - `item_despesa`: stub documentado; a forma canônica depende das respostas reais da API-SOF (String(2) em `/empenhos` e Inteiro em `/itensDespesa` no manual)
    - `emendas.py`: um stub tipado com docstring; a regra ainda não foi definida
    - `utils` importa só `smdhc_etl.domain` e `smdhc_etl.errors`
  - [x] 5.3 Implementar os testes de especificação em `tests/especificacao/{test_hashes,test_parsers,test_emendas}.py`
    - Cada caso usa `@pytest.mark.xfail(raises=NotImplementedError, strict=True)` e cobre todos os exemplos das docstrings de 5.2
    - Em `test_hashes.py`, os valores esperados são calculados com `hashlib` e `hmac` dentro do próprio teste (a partir do JSON canônico montado com `json.dumps` no teste)
    - Em `test_parsers.py`, os casos de erro usam `pytest.raises(ErroNormalizacao)` dentro do corpo do teste xfail
    - O caso de `item_despesa` e todo `test_emendas.py` usam `@pytest.mark.skip(reason="forma canônica/regra a definir")`
    - Nomes de arquivo únicos em todo o `tests/` (não há `__init__.py` em `tests/`)
    - Demo: `pytest tests/especificacao -ra` lista os xfail como backlog da fase seguinte
  - [x] 5.4 Verificação da Task 5
    - Rodar `.venv/bin/pytest`, `.venv/bin/ruff check`, `.venv/bin/ruff format --check`, `.venv/bin/mypy src` e `.venv/bin/lint-imports` e corrigir tudo que falhar, até passar 100%
    - Conferir que `git status` mostra alterações só em `src/smdhc_etl/domain/`, `src/smdhc_etl/config.py`, `src/smdhc_etl/utils/`, `.env.example`, `tests/contrato/` e `tests/especificacao/`
    - Não fazer commit nem push

- [x] 6. Camada de fontes (`extractors/`)
  - [x] 6.1 Implementar `src/smdhc_etl/extractors/base.py` e `sof_api_modelos.py`
    - `base.py`: `Extrator` (`Protocol` com `extrair(pedido) -> Iterator[PaginaBruta]`)
    - `sof_api_modelos.py`: `MetadadosSof` e `EnvelopeSof` (nome `metadados` sem diferenciar maiúsculas)
  - [x] 6.2 Implementar `sof_api.py` e `painel_json.py` (construtores reais, métodos stub)
    - `ClienteSofApi(cfg, http: httpx.Client | None = None)`: documenta paginação de `numPagina` 1 a `qtdPaginas`, JSON com `parse_float=Decimal`, token só no header, 3 tentativas com backoff (rede, 5xx e 429), limite de requisições por segundo e busca da lista de retorno (`lista_retorno`, `lista_alternativa`, única chave de lista fora de `metadados`)
    - `LeitorArquivoPainel(cfg)`: uma única página com método `FILE`; funções `inferir_endpoint(caminho) -> Endpoint` (aceita `gestao_orcamentaria_dotacoes (6).json`) e `data_extracao(caminho) -> date`
    - `repr` de `ClienteSofApi` não expõe o token
  - [x] 6.3 Criar os testes em `tests/contrato/` e `tests/especificacao/`
    - As duas classes satisfazem `Extrator`; `EnvelopeSof` aceita um envelope sintético e rejeita quando falta `metadados`
    - Casos xfail estritos: paginação, `url_sem_credencial` sem token (com respx) e `inferir_endpoint("gestao_orcamentaria_dotacoes (6).json")`
    - Demo: construir `ClienteSofApi` com token fictício e mostrar que o `repr` não expõe o token

- [x] 7. Registros de origem (`transformers/` e fixtures)
  - [x] 7.1 Implementar `transformers/base.py`, `registros_painel.py` e `registros_sof.py`
    - `base.py`: `ResultadoTransformacao[L]`, `Transformador[L]` (`Protocol`)
    - `registros_painel.py`: 4 modelos com alias igual à chave do JSON, tipos brutos estritos (sem coerção) e colunas extras ignoradas
    - `registros_sof.py`: 26 modelos de item com todos os campos opcionais, conforme as seções do manual (`referencias/2024.09.16.MANUAL_SOF_API.md`)
  - [x] 7.2 Criar `tests/fixtures/painel/*.json`
    - Mesmas chaves das amostras, 3 a 5 registros por arquivo, documentos e nomes fictícios
    - Casos de borda: `"61511,59"`, `90000`, `""`, `0`, `78.1`, CPF, CNPJ e credor "E"
  - [x] 7.3 Criar `tests/contrato/test_registros_painel.py` e testes de `registros_sof`
    - As fixtures passam na validação e os aliases são iguais às chaves das fixtures
    - Com `SMDHC_AMOSTRAS_DIR` definido, todos os registros reais passam e as chaves batem (sem a variável, o teste é pulado)
    - Existe um modelo para cada endpoint SOF

- [x] 8. Saída da transformação
  - [x] 8.1 Implementar `transformers/facts.py`
    - Modelos das 14 tabelas de fato e das 5 pontes, com campos de nome igual à coluna do DDL
    - `sk_*` tipado como `ChaveNatural | None`; `None` vira -1 quando a coluna é NOT NULL e NULL quando aceita NULL; chaves do grão obrigatórias (Ajuste 2 de `/tmp/plano/msg431.md`)
    - `COLUNAS_CONTEXTO` (`id_carga`, `id_requisicao`, `cod_origem_dado`, `extraido_em`, `hash_filtros`) e `COLUNAS_GERENCIADAS` em cada tabela
    - `FLiquidacao.sk_empenho` opcional, com `ano_empenho` e `cod_empenho_origem` guardados
  - [x] 8.2 Implementar `transformers/dimensions.py` e `TRANSFORMADORES`
    - Construtores de chave natural como stubs, incluindo `chave_empenho(ano, cod_empresa, cod_empenho)`
    - `TRANSFORMADORES: Mapping[Endpoint, type[Transformador[Any]]]` com classes stub para os 30 endpoints em escopo
  - [x] 8.3 Criar `tests/contrato/test_fatos.py` e testes dos transformadores
    - Em cada tabela, modelo + contexto + gerenciadas é igual às colunas do DDL, sem sobreposição
    - `sk_*` tipado como `ChaveNatural | None`; cada endpoint em escopo tem transformador e a tabela de saída está em `tabelas_destino`
    - Casos xfail estritos do Ajuste 2: liquidação de 2024 gera empenho inferido com empresa de 2024; sem `COD_EPH` o resultado é `None`; `COD_EPH = 0` é rejeitado; em `/liquidacoes` a chave vem dos parâmetros

## Notes

- Nesta rodada só a Task 5 é executada. As Tasks 6 a 8 ficam `not_started`.
- Não alterar o DDL (`referencias/ddl/`), não fazer commit nem push.
- Estilo do projeto: Python 3.12+ (venv em 3.14), `ruff` com linha de 100 colunas, `mypy --strict`, `pytest` com `filterwarnings = ["error"]` e `xfail_strict`. Identificadores em português, alinhados ao DDL.
- Camadas (import-linter): `utils` → `domain` → `errors`; `domain` e `config` importam só `smdhc_etl.errors`.
- Mudanças em `tests/apoio/` só podem ser aditivas e sem quebrar os testes existentes.
- Ao rodar tarefas em paralelo, cada uma verifica só os próprios arquivos; a verificação do projeto inteiro fica na subtarefa final de cada Task.
