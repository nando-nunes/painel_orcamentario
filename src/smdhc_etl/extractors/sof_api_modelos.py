"""Modelos de entrada/saída da SOF API v4."""

from pydantic import BaseModel


class MetadadosSof(BaseModel):
    """Metadados do envelope de resposta da SOF API."""

    txtStatus: str
    txtMensagemErro: str | None = None
    qtdPaginas: int


class EnvelopeSof(BaseModel):
    """Envelope completo da resposta da SOF API."""

    metadados: MetadadosSof
