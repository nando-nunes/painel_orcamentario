"""Contratos comuns da transformação de registros brutos em linhas do DW."""

from collections.abc import Mapping, Sequence
from typing import Protocol

from pydantic import BaseModel, ConfigDict

from smdhc_etl.domain.dimensoes import MembroDimensao
from smdhc_etl.domain.modelos import ContextoTransformacao, RegistroRejeitado
from smdhc_etl.domain.tipos import ValorJson


class ResultadoTransformacao[L](BaseModel):
    """Membros, linhas de destino e registros recusados produzidos por uma transformação."""

    model_config = ConfigDict(strict=True, extra="forbid")

    membros: list[MembroDimensao]
    linhas: list[L]
    rejeitados: list[RegistroRejeitado]


class Transformador[L](Protocol):
    """Contrato de um transformador sem I/O para um tipo de linha de destino."""

    def transformar(
        self,
        registros: Sequence[Mapping[str, ValorJson]],
        contexto: ContextoTransformacao,
    ) -> ResultadoTransformacao[L]:
        """Transforma registros brutos usando o contexto da carga."""
        ...
