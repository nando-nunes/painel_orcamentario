"""Contratos comuns da transformação de registros brutos em linhas do DW."""

from collections.abc import Mapping, Sequence
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from smdhc_etl.domain.dimensoes import MembroDimensao
from smdhc_etl.domain.modelos import ContextoTransformacao, RegistroRejeitado
from smdhc_etl.domain.tipos import ValorJson


class ResultadoTransformacao[L](BaseModel):
    """Membros, linhas de destino, registros recusados e avisos de uma transformação.

    ``avisos`` são registros **aceitos** com um campo suspeito descartado (categoria
    ``AVISO_QUALIDADE``); diferente de ``rejeitados``, eles não tornam a carga ``PARCIAL``.
    """

    model_config = ConfigDict(strict=True, extra="forbid")

    membros: list[MembroDimensao]
    linhas: list[L]
    rejeitados: list[RegistroRejeitado]
    avisos: list[RegistroRejeitado] = Field(default_factory=list)


class Transformador[L](Protocol):
    """Contrato de um transformador sem I/O para um tipo de linha de destino."""

    def transformar(
        self,
        registros: Sequence[Mapping[str, ValorJson]],
        contexto: ContextoTransformacao,
    ) -> ResultadoTransformacao[L]:
        """Transforma registros brutos usando o contexto da carga."""
        ...
