"""Classes base para transformers."""

from typing import Any, TypeVar

from pydantic import BaseModel

from smdhc_etl.domain.modelos import RegistroRejeitado

__all__ = [
    "ChaveNatural",
    "ContextoTransformacao",
    "MembroDimensao",
    "RegistroRejeitado",
    "ResultadoTransformacao",
    "Transformador",
]

T = TypeVar("T")


class MembroDimensao(BaseModel):
    """Membro de dimensão com atributos inferidos ou reais."""

    chave: "ChaveNatural"
    atributos: dict[str, Any]
    inferido: bool = False


class ChaveNatural(BaseModel, frozen=True):
    """Chave natural de uma dimensão, com valores para encontrar ou criar o membro."""

    dimensao: str
    valores: tuple[str | int | "ChaveNatural", ...]


class ResultadoTransformacao[T]:
    """Resultado da transformação de uma página."""

    membros: list[MembroDimensao]
    linhas: list[T]
    rejeitados: list[RegistroRejeitado]


class Transformador[T]:
    """Protocolo para transformers de dados."""

    def transformar(
        self, registros: list[dict[str, Any]], contexto: "ContextoTransformacao"
    ) -> ResultadoTransformacao[T]:
        raise NotImplementedError


class ContextoTransformacao(BaseModel):
    """Contexto de transformação."""

    id_carga: int
    endpoint: str
    competencia: tuple[int, int] | None
