"""Tipos anotados do domínio, conforme o DDL."""

from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any, Final

from pydantic import AfterValidator, BaseModel, Field, StringConstraints
from pydantic_core import PydanticCustomError

from smdhc_etl.domain.enums import TipoCodigo

ValorMonetario = Annotated[
    Decimal,
    Field(strict=True, max_digits=18, decimal_places=2, allow_inf_nan=False),
]


def _validar_hash_sha512(v: str) -> str:
    if not (len(v) == 128 and all(c in "0123456789abcdef" for c in v)):
        raise PydanticCustomError(
            "hash_sha512_invalido", "Hash SHA-512 deve ter 128 caracteres hexadecimais"
        )
    return v


HashSha512 = Annotated[str, AfterValidator(_validar_hash_sha512)]


def _validar_codigo_curto(v: str, largura: int) -> str:
    """Código numérico curto com zero à esquerda até a largura."""
    if not v.isdigit() or len(v) > largura:
        raise PydanticCustomError("codigo_curto_invalido", f"Código deve ter até {largura} dígitos")
    return v.zfill(largura)


def _validar_codigo_estruturado(v: str) -> str:
    """Código estruturado: segmentos numéricos separados por ponto."""
    if not all(s.isdigit() for s in v.split(".") if s):
        raise PydanticCustomError(
            "codigo_estruturado_invalido", "Código estruturado deve ser N.N...N"
        )
    return v


MEMBRO_DESCONHECIDO: Final = -1
TEXTO_NAO_INFORMADO: Final = "Nao Informado"


LARGURA_CODIGO: Final[Mapping[TipoCodigo, int]] = {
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


PADRAO_FONTE_RECURSO: Final = r"^[0-9]+(\.[0-9]+)*$"
CodigoFonteRecurso = Annotated[
    str, StringConstraints(strict=True, max_length=30, pattern=PADRAO_FONTE_RECURSO)
]
CodigoContaDespesa = Annotated[str, StringConstraints(strict=True, pattern=r"^[0-9]{6,8}$")]
CodigoItemDespesa = Annotated[
    str, StringConstraints(strict=True, max_length=20, pattern=r"^[0-9]+$")
]


class Competencia(BaseModel, frozen=True):
    """Competência de execução: ano e mês."""

    ano: int = Field(ge=2003, le=2100)
    mes: int = Field(ge=1, le=12)

    @property
    def inicio(self) -> date:
        return date(self.ano, self.mes, 1)


class ChaveNatural(BaseModel, frozen=True):
    """Chave natural de uma dimensão, com valores para encontrar ou criar o membro."""

    dimensao: str
    valores: tuple[str | int | "ChaveNatural", ...]


class MembroDimensao(BaseModel):
    """Membro de dimensão com atributos inferidos ou reais."""

    chave: ChaveNatural
    atributos: dict[str, Any]
    inferido: bool = False


class PedidoCarga(BaseModel, frozen=True):
    """Pedido de execução de carga."""

    endpoint: str
    competencia: Competencia | None = None
    arquivo: Path | None = None
    data_extracao: date | None = None
    finalidade: str = "PUBLICACAO"


class ResumoCarga(BaseModel):
    """Resumo de uma carga executada."""

    id_carga: int
    status: str
    codigos_execucao: list[str]
    contagens: dict[str, int]
    mensagens: list[str]
