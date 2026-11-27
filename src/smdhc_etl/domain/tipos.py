"""Tipos anotados do domínio.

``ValorMonetario`` (Decimal estrito, 18 dígitos e 2 casas, sem NaN nem Infinity), ``HashSha512``,
``ValorJson`` (valor JSON recursivo que aceita ``Decimal`` e recusa ``float``), códigos de negócio
como texto (``LARGURA_CODIGO`` e os padrões de fonte de recurso, conta e item de despesa copiados
do DDL), ``Competencia``, ``MEMBRO_DESCONHECIDO`` e ``TEXTO_NAO_INFORMADO``.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Annotated, Final

from pydantic import BaseModel, Field, Strict, StringConstraints

ValorMonetario = Annotated[
    Decimal,
    Field(strict=True, max_digits=18, decimal_places=2, allow_inf_nan=False),
]
"""Valor em ``Decimal`` estrito, igual ao domínio ``dw_smdhc.valor_monetario`` (``NUMERIC(18,2)``).

Rejeita ``float``, ``str``, mais de 2 casas, mais de 18 dígitos, NaN e Infinity.
"""

HashSha512 = Annotated[str, StringConstraints(strict=True, pattern=r"^[0-9a-f]{128}$")]
"""Resumo SHA-512 em hexadecimal minúsculo (domínio ``dw_smdhc.hash_sha512``)."""

type ValorJson = (
    Annotated[str, Strict()]
    | Annotated[int, Strict()]
    | Annotated[Decimal, Strict()]
    | Annotated[bool, Strict()]
    | list[ValorJson]
    | dict[str, ValorJson]
    | None
)
"""Valor JSON recursivo: ``str``, ``int``, ``Decimal``, ``bool``, ``None``, listas e dicts.

Os JSONs da API-SOF e do PAINEL são lidos com ``json.loads(..., parse_float=Decimal)``, então todo
número fracionário chega como ``Decimal``. Por isso o tipo aceita ``Decimal`` e **recusa ``float``**
nativo (``1.5`` e ``2.0`` são rejeitados), o que evita perder precisão em valores monetários. É o
lugar do ``JsonValue`` do pydantic, que não aceita ``Decimal`` e aceita ``float``.

Declarado com ``type`` (PEP 695) porque o pydantic não resolve um ``TypeAlias`` implícito e
recursivo (``RecursionError``). Cada membro escalar é estrito: um ``Strict()`` sobre a união inteira
não é aplicável, e sem ele o pydantic converteria ``float`` em ``int`` ou ``Decimal``. Chaves de
dict são ``str``. O ``Decimal`` com NaN ou Infinity é rejeitado.
"""

MEMBRO_DESCONHECIDO: Final = -1
"""Chave substituta do membro "desconhecido" que cada dimensão tem no DDL."""

TEXTO_NAO_INFORMADO: Final = "Nao Informado"
"""Texto gravado nos atributos descritivos do membro desconhecido."""


class TipoCodigo(StrEnum):
    """Códigos de negócio cujo CHECK no DDL é ``^[0-9]{1,n}$`` e que têm largura canônica."""

    EMPRESA = "empresa"
    ORGAO = "orgao"
    UNIDADE = "unidade"
    FUNCAO = "funcao"
    SUBFUNCAO = "subfuncao"
    PROGRAMA = "programa"
    PROJETO_ATIVIDADE = "projeto_atividade"
    CATEGORIA = "categoria"
    GRUPO = "grupo"
    MODALIDADE = "modalidade"
    ELEMENTO = "elemento"
    SUBELEMENTO = "subelemento"


LARGURA_CODIGO: Final[Mapping[TipoCodigo, int]] = MappingProxyType(
    {
        TipoCodigo.EMPRESA: 2,
        TipoCodigo.ORGAO: 2,
        TipoCodigo.UNIDADE: 2,
        TipoCodigo.FUNCAO: 2,
        TipoCodigo.SUBFUNCAO: 3,
        TipoCodigo.PROGRAMA: 4,
        TipoCodigo.PROJETO_ATIVIDADE: 4,
        TipoCodigo.CATEGORIA: 1,
        TipoCodigo.GRUPO: 1,
        TipoCodigo.MODALIDADE: 2,
        TipoCodigo.ELEMENTO: 2,
        TipoCodigo.SUBELEMENTO: 2,
    }
)
"""Largura canônica de cada código: zeros à esquerda até a largura, sem truncar.

A largura é a forma canônica gravada nas dimensões e fica sempre menor ou igual ao ``n`` do CHECK
``^[0-9]{1,n}$`` da coluna (por exemplo, ``cod_subelemento`` aceita até 4 dígitos, mas a forma
canônica tem 2; ``cod_categoria`` e ``cod_grupo`` aceitam até 2, e a forma canônica tem 1).

Fora do mapa, por terem padrão próprio no DDL: fonte de recurso, conta de despesa e item de
despesa (ver ``CodigoFonteRecurso``, ``CodigoContaDespesa`` e ``CodigoItemDespesa``).
"""

PADRAO_FONTE_RECURSO: Final = r"^[0-9]+(\.[0-9]+)*$"
"""Padrão de ``cod_fonte_recurso`` (constraint ``chk_fonte_codigo``)."""

CodigoFonteRecurso = Annotated[
    str,
    StringConstraints(strict=True, max_length=30, pattern=PADRAO_FONTE_RECURSO),
]
"""Código de fonte de recurso: ``VARCHAR(30)`` com segmentos numéricos separados por ponto."""

CodigoContaDespesa = Annotated[str, StringConstraints(strict=True, pattern=r"^[0-9]{6,8}$")]
"""Conta de despesa SOF: ``cod_cta_desp_sof VARCHAR(8)`` (``chk_nat_codigo_sof``), 6 a 8 dígitos."""

CodigoItemDespesa = Annotated[
    str,
    StringConstraints(strict=True, max_length=20, pattern=r"^[0-9]+$"),
]
"""Código de item de despesa: ``cod_item_despesa VARCHAR(20)`` (``chk_item_codigo``)."""


class Competencia(BaseModel, frozen=True):
    """Mês de competência, dentro do intervalo coberto por ``d_tempo`` (2003-01 a 2100-12)."""

    ano: int = Field(ge=2003, le=2100)
    mes: int = Field(ge=1, le=12)

    @property
    def inicio(self) -> date:
        """Primeiro dia do mês da competência."""
        return date(self.ano, self.mes, 1)
