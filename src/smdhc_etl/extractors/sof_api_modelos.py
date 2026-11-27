"""Modelos do envelope de resposta da API-SOF v4."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, model_validator


class MetadadosSof(BaseModel):
    """Metadados obrigatórios emitidos pela API-SOF em cada resposta."""

    model_config = ConfigDict(strict=True, extra="forbid", populate_by_name=True)

    status: str = Field(
        validation_alias="txtStatus",
        serialization_alias="txtStatus",
    )
    mensagem_erro: str | None = Field(
        validation_alias="txtMensagemErro",
        serialization_alias="txtMensagemErro",
    )
    qtd_paginas: int = Field(
        ge=0,
        validation_alias="qtdPaginas",
        serialization_alias="qtdPaginas",
    )


class EnvelopeSof(BaseModel):
    """Envelope da API-SOF, com metadados e listas de retorno variáveis por endpoint.

    As listas de retorno diferem entre endpoints, por isso campos adicionais são preservados. A
    chave dos metadados é aceita sem diferenciar maiúsculas e minúsculas, incluindo
    ``metadados`` e ``metaDados``. Mais de uma variante da chave no mesmo envelope é ambígua e é
    recusada.
    """

    model_config = ConfigDict(strict=True, extra="allow", populate_by_name=True)

    metadados: MetadadosSof = Field(
        validation_alias=AliasChoices("metadados", "metaDados"),
        serialization_alias="metadados",
    )

    @model_validator(mode="before")
    @classmethod
    def _normalizar_chave_metadados(cls, dados: Any) -> Any:
        """Canoniza a única chave ``metadados`` sem alterar os demais dados do envelope."""
        if not isinstance(dados, Mapping):
            return dados

        chaves = [
            chave for chave in dados if isinstance(chave, str) and chave.casefold() == "metadados"
        ]
        if len(chaves) > 1:
            raise ValueError("o envelope não pode ter mais de uma chave de metadados")
        if not chaves or chaves[0] == "metadados":
            return dados

        normalizado = dict(dados)
        normalizado["metadados"] = normalizado.pop(chaves[0])
        return normalizado
