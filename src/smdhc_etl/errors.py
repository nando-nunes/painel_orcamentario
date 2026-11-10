"""Hierarquia de exceções do pacote.

Camada mais baixa: não importa nada de ``smdhc_etl``.
"""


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


class ErroCarga(ErroSmdhc):
    """Falha que impede concluir uma carga (ciclo de vida, gravação ou finalização)."""
