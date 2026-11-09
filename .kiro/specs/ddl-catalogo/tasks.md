# Implementation Plan: Oráculo do DDL (Task 2)

## Overview

Implementa o parser estático de `referencias/ddl/dw_smdhc_v5.1.0.sql` em `tests/apoio/ddl_catalogo.py`, sem conexão com PostgreSQL, e os testes que conferem as contagens da seção 14 do DDL.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["2.1"] },
    { "id": 1, "tasks": ["2.2"] }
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

## Notes

- O parser não pode depender de conexão com PostgreSQL.
- Alterações ficam restritas a `tests/apoio/`.
