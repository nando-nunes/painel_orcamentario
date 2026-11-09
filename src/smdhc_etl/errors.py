"""Exceções personalizadas do pacote smdhc_etl."""


class ErroSmdhc(Exception):
    """Raised when an error occurs in the smdhc_etl package."""


class ErroConfiguracao(ErroSmdhc):
    """Raised when configuration is invalid or missing."""


class ErroNormalizacao(ErroSmdhc):
    """Raised when data normalization fails."""


class ErroIntegridadeInterna(ErroSmdhc):
    """Raised when internal integrity is violated (programming error)."""


class ErroRequisicao(ErroSmdhc):
    """Raised when an API request fails after retries."""


class ErroCarga(ErroSmdhc):
    """Raised when a load operation fails."""
