"""Tratamento de emendas parlamentares. A regra ainda não foi definida.

Contrato provisório (stub): a assinatura abaixo só fixa o ponto de entrada e pode mudar quando a
regra for definida. Nenhum teste de especificação a cobre até lá.
"""

from __future__ import annotations

from collections.abc import Mapping

from smdhc_etl.domain.dimensoes import MembroDimensao
from smdhc_etl.domain.tipos import ValorJson


def identificar_emenda(
    registro: Mapping[str, ValorJson], ano_exercicio: int
) -> MembroDimensao | None:
    """Identifica a emenda parlamentar de um registro de dotação ou reserva.

    **A regra está em aberto.** Ainda não foi definido de onde vêm ``cod_emenda`` (``VARCHAR(40)``),
    ``tipo_emenda``, ``nome_parlamentar`` e ``entidade_beneficiada``, nem como reconhecer que um
    registro é de emenda. O que o DDL fixa é o destino: a dimensão ``d_emenda``, com chave natural
    ``(ano_exercicio, cod_emenda)`` e o membro ``-1`` ("Nao Informado") para registros sem emenda,
    e a coluna ``sk_emenda`` em ``d_dotacao`` e ``f_reserva_snapshot``.

    Args:
        registro: registro de origem com os valores originais.
        ano_exercicio: exercício do registro, entre 2000 e 2100.

    Returns:
        O membro de ``d_emenda`` do registro, ou ``None`` quando o registro não é de emenda.

    Raises:
        NotImplementedError: sempre, até a regra ser definida.
    """
    raise NotImplementedError
