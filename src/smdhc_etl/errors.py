"""Hierarquia de exceções do pacote.

Camada mais baixa: não importa nada de ``smdhc_etl``.
"""

from __future__ import annotations

from datetime import datetime


class ErroSmdhc(Exception):
    """Raiz de todas as exceções levantadas pelo pacote ``smdhc_etl``."""


class ErroConfiguracao(ErroSmdhc):
    """Configuração ausente ou inválida (por exemplo, credencial exigida e não informada).

    A mensagem nunca deve conter o valor de segredos.
    """


class ErroNormalizacao(ErroSmdhc):
    """Valor de fonte inválido para o tipo de destino.

    É um erro de dado, não de programa: o registro afetado é rejeitado e vira uma linha em
    ``erro_registro_carga``, e a carga segue com os demais registros.
    """


class ErroIntegridadeInterna(ErroSmdhc):
    """Violação de uma invariante interna: erro de programação, não de dado.

    Exemplo: uma linha de fato usa uma chave sem membro de dimensão declarado. Nunca deve ser
    resolvido gravando ``NULL`` nem ``-1`` em silêncio.
    """


class ErroRequisicao(ErroSmdhc):
    """Requisição à API-SOF que continuou falhando depois de esgotadas as tentativas."""

    def __init__(
        self,
        mensagem: str = "",
        *,
        url_sem_credencial: str | None = None,
        http_status: int | None = None,
        iniciado_em: datetime | None = None,
        finalizado_em: datetime | None = None,
    ) -> None:
        super().__init__(mensagem)
        self.url_sem_credencial = url_sem_credencial
        self.http_status = http_status
        self.iniciado_em = iniciado_em
        self.finalizado_em = finalizado_em

    @property
    def recuperavel(self) -> bool:
        """Indica se a falha é transitória (rede/timeout, HTTP 408, 429 ou 5xx)."""
        if self.http_status is None:
            return True
        return self.http_status in (408, 429) or 500 <= self.http_status <= 599


class ErroCarga(ErroSmdhc):
    """Falha que impede concluir uma carga (ciclo de vida, gravação ou finalização)."""
