"""Parsers dos formatos das fontes para os tipos do DW.

Os valores chegam de ``json.loads(..., parse_float=Decimal)`` (ver ``ValorJson``), então todo número
fracionário é ``Decimal`` e ``float`` nunca é um valor válido. Convenções comuns:

- ``None`` e texto vazio (``""``, ou só espaços) significam "sem valor" e devolvem ``None``;
- valor presente e inválido levanta ``ErroNormalizacao`` (erro de dado: o registro é rejeitado);
- ``bool`` não é aceito como número, embora seja subclasse de ``int`` no Python;
- argumento de programa inválido (por exemplo, ``largura < 1``) levanta ``ValueError``.

Funções: ``valor_monetario``, ``codigo``, ``fonte_recurso``, ``conta_despesa``, ``item_despesa``,
``orgao_unidade``, ``data``, ``data_hora``, ``documento``, ``processo_digitos`` e ``indicador``.
"""

from __future__ import annotations

import re
from datetime import date, datetime, tzinfo
from decimal import Decimal
from typing import Final

from smdhc_etl.domain.tipos import (
    PADRAO_FONTE_RECURSO,
    CodigoContaDespesa,
    CodigoFonteRecurso,
    CodigoItemDespesa,
    ValorJson,
    ValorMonetario,
)
from smdhc_etl.errors import ErroNormalizacao

_QUANTIA_CENTAVO: Final = Decimal("0.01")
_MAXIMO_MONETARIO: Final = Decimal("9999999999999999.99")
_BIGINT_MAX: Final = 2**63 - 1

_RE_MOEDA_BR: Final = re.compile(r"^[+-]?[0-9]+(?:,[0-9]{1,2})?$")
_RE_FONTE_RECURSO: Final = re.compile(PADRAO_FONTE_RECURSO)
_RE_CONTA_DESPESA: Final = re.compile(r"^[0-9]{6,8}$")
_RE_ITEM_DESPESA: Final = re.compile(r"^[0-9]{1,20}$")
_RE_ORGAO_UNIDADE: Final = re.compile(r"^([0-9]+)\.([0-9]{1,2})$")
_RE_DATA_ISO: Final = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_RE_DATA_ISO_HORA: Final = re.compile(r"^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})$")
_RE_DATA_BR: Final = re.compile(r"^(\d{2})/(\d{2})/(\d{4})$")
_RE_DATA_BR_HORA: Final = re.compile(r"^(\d{2})/(\d{2})/(\d{4})[T ](\d{2}):(\d{2}):(\d{2})$")
_RE_DATA_HORA_ISO: Final = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})?$"
)


def valor_monetario(valor: ValorJson) -> ValorMonetario | None:
    """Converte um valor monetário da fonte para ``Decimal`` com 2 casas (``NUMERIC(18,2)``).

    Formatos aceitos:

    - texto no padrão brasileiro do painel: sinal opcional, dígitos, vírgula decimal e de 1 a 2
      casas (``"61511,59"``). Sem separador de milhar e sem ponto decimal;
    - ``int`` (``90000``), completado com ``.00``;
    - ``Decimal`` com até 2 casas, como chega de ``parse_float=Decimal``.

    Args:
        valor: valor lido da fonte.

    Returns:
        Todo ``Decimal`` retornado é quantizado em ``Decimal("0.01")`` e tem exatamente duas
        casas, inclusive para inteiros: ``90000`` → ``Decimal("90000.00")``. Essa escala uniforme
        é exigida por ``hash_registro`` e ``hash_atributos``. Retorna ``None`` para ``None`` e texto
        vazio.

    Raises:
        ErroNormalizacao: ``float``; ``bool``; mais de 2 casas decimais; texto fora do padrão
            (por exemplo ``"61511.59"`` ou ``"1.234,56"``); NaN ou Infinity; mais de 18 dígitos.
    """
    if valor is None:
        return None
    if isinstance(valor, bool):
        raise ErroNormalizacao("Valor monetário não aceita bool.")
    if isinstance(valor, int):
        dec = Decimal(valor)
    elif isinstance(valor, Decimal):
        if not valor.is_finite():
            raise ErroNormalizacao(f"Valor monetário não finito: {valor!r}")
        exp = valor.as_tuple().exponent
        if isinstance(exp, int) and exp < -2 and valor != valor.quantize(_QUANTIA_CENTAVO):
            raise ErroNormalizacao(f"Valor monetário com mais de 2 casas decimais: {valor!r}")
        dec = valor
    elif isinstance(valor, str):
        texto = valor.strip()
        if not texto:
            return None
        if not _RE_MOEDA_BR.fullmatch(texto):
            raise ErroNormalizacao(f"Texto monetário inválido: {valor!r}")
        dec = Decimal(texto.replace(",", "."))
    else:
        raise ErroNormalizacao(f"Tipo inválido para valor monetário: {type(valor).__name__}")

    quantizado = dec.quantize(_QUANTIA_CENTAVO)
    if abs(quantizado) > _MAXIMO_MONETARIO:
        raise ErroNormalizacao(f"Valor monetário excede NUMERIC(18,2): {valor!r}")
    if quantizado == 0:
        return Decimal("0.00")
    return quantizado


def codigo(valor: ValorJson, largura: int) -> str | None:
    """Normaliza um código numérico de negócio, com zeros à esquerda até ``largura``.

    Só vale para os códigos de ``LARGURA_CODIGO``. Não trunca: um código mais longo que
    ``largura`` sai como veio. Zeros à esquerda que já existem são mantidos. Fonte de recurso,
    conta de despesa e item de despesa têm funções próprias.

    Args:
        valor: ``int`` não negativo ou texto só com dígitos.
        largura: largura canônica do código (``LARGURA_CODIGO[tipo]``), pelo menos 1.

    Returns:
        O código como texto, ou ``None`` para ``None`` e texto vazio.

    Raises:
        ErroNormalizacao: ``float`` ou ``Decimal``; ``bool``; ``int`` negativo; texto com
            caractere que não seja dígito.
        ValueError: ``largura < 1``.
    """
    if isinstance(largura, bool) or not isinstance(largura, int) or largura < 1:
        raise ValueError("largura deve ser um inteiro maior ou igual a 1.")
    if valor is None:
        return None
    if isinstance(valor, bool):
        raise ErroNormalizacao("Código numérico não aceita bool.")
    if isinstance(valor, int):
        if valor < 0:
            raise ErroNormalizacao(f"Código numérico negativo: {valor}")
        texto = str(valor)
    elif isinstance(valor, str):
        texto = valor.strip()
        if not texto:
            return None
        if not (texto.isascii() and texto.isdigit()):
            raise ErroNormalizacao(f"Código numérico inválido: {valor!r}")
    else:
        raise ErroNormalizacao(f"Tipo inválido para código numérico: {type(valor).__name__}")
    return texto.zfill(largura)


def fonte_recurso(valor: ValorJson) -> CodigoFonteRecurso | None:
    """Normaliza o código da fonte de recurso (``cod_fonte_recurso``, ``chk_fonte_codigo``).

    - Forma estruturada (segmentos numéricos separados por ponto): devolvida intacta.
    - Forma curta (só dígitos, texto ou ``int``): zeros à esquerda até 2 dígitos.
    - Um número com ponto (``Decimal`` ou ``float``) não é aceito.

    Args:
        valor: texto ou ``int``.

    Returns:
        O código normalizado, com até 30 caracteres, ou ``None`` para ``None`` e texto vazio.

    Raises:
        ErroNormalizacao: ``float`` ou ``Decimal``; ``bool``; ``int`` negativo; texto fora do
            padrão ``^[0-9]+(\\.[0-9]+)*$``; mais de 30 caracteres.
    """
    if valor is None:
        return None
    if isinstance(valor, bool):
        raise ErroNormalizacao("Fonte de recurso não aceita bool.")
    if isinstance(valor, int):
        if valor < 0:
            raise ErroNormalizacao(f"Fonte de recurso negativa: {valor}")
        resultado = str(valor).zfill(2)
    elif isinstance(valor, str):
        texto = valor.strip()
        if not texto:
            return None
        if texto.isascii() and texto.isdigit():
            resultado = texto.zfill(2)
        elif _RE_FONTE_RECURSO.fullmatch(texto):
            resultado = texto
        else:
            raise ErroNormalizacao(f"Código de fonte de recurso inválido: {valor!r}")
    else:
        raise ErroNormalizacao(f"Tipo inválido para fonte de recurso: {type(valor).__name__}")

    if len(resultado) > 30:
        raise ErroNormalizacao(f"Código de fonte de recurso excede 30 caracteres: {resultado!r}")
    return resultado


def conta_despesa(valor: ValorJson) -> CodigoContaDespesa | None:
    """Normaliza a conta de despesa SOF (``cod_cta_desp_sof``, ``chk_nat_codigo_sof``).

    Tem de 6 a 8 dígitos numéricos e **nunca é preenchida** com zeros.

    Args:
        valor: ``int`` ou texto só com dígitos.

    Returns:
        A conta como texto, ou ``None`` para ``None`` e texto vazio.

    Raises:
        ErroNormalizacao: menos de 6 ou mais de 8 dígitos; caractere que não seja dígito;
            ``float`` ou ``Decimal``; ``bool``; ``int`` negativo.
    """
    if valor is None:
        return None
    if isinstance(valor, bool):
        raise ErroNormalizacao("Conta de despesa não aceita bool.")
    if isinstance(valor, int):
        if valor < 0:
            raise ErroNormalizacao(f"Conta de despesa negativa: {valor}")
        texto = str(valor)
    elif isinstance(valor, str):
        texto = valor.strip()
        if not texto:
            return None
    else:
        raise ErroNormalizacao(f"Tipo inválido para conta de despesa: {type(valor).__name__}")

    if not _RE_CONTA_DESPESA.fullmatch(texto):
        raise ErroNormalizacao(f"Conta de despesa fora do padrão de 6 a 8 dígitos: {valor!r}")
    return texto


def item_despesa(valor: ValorJson) -> CodigoItemDespesa | None:
    """Normaliza o código do item de despesa (``cod_item_despesa``, ``chk_item_codigo``).

    Args:
        valor: ``int`` ou texto só com dígitos.

    Returns:
        O código como texto (1 a 20 dígitos), ou ``None`` para ``None`` e texto vazio.

    Raises:
        ErroNormalizacao: valor que não seja inteiro não negativo ou texto de 1 a 20 dígitos.
    """
    if valor is None:
        return None
    if isinstance(valor, bool):
        raise ErroNormalizacao("Item de despesa não aceita bool.")
    if isinstance(valor, int):
        if valor < 0:
            raise ErroNormalizacao(f"Item de despesa negativo: {valor}")
        texto = str(valor)
    elif isinstance(valor, str):
        texto = valor.strip()
        if not texto:
            return None
    else:
        raise ErroNormalizacao(f"Tipo inválido para item de despesa: {type(valor).__name__}")

    if not _RE_ITEM_DESPESA.fullmatch(texto):
        raise ErroNormalizacao(f"Código de item de despesa inválido: {valor!r}")
    return texto


def orgao_unidade(valor: ValorJson) -> tuple[str, str] | None:
    """Separa o campo combinado ``ORGAOUNIDADE`` (ou ``ORGUNEXECUTORA``) em órgão e unidade.

    O painel grava órgão e unidade como um número ``<órgão>.<unidade>``: ``78.1`` é o órgão
    ``78`` e a unidade ``10``. A parte fracionária é completada à direita até 2 dígitos e o órgão
    à esquerda até 2 dígitos.

    Args:
        valor: ``Decimal`` com 1 ou 2 casas, ou texto equivalente.

    Returns:
        ``(órgão, unidade)``, com o órgão completado até 2 dígitos e a unidade com 2 dígitos, ou
        ``None`` para ``None`` e texto vazio.

    Raises:
        ErroNormalizacao: ``float``; ``bool``; ``int`` sem parte fracionária; mais de 2 casas;
            valor negativo; texto fora do padrão.
    """
    if valor is None:
        return None
    if isinstance(valor, Decimal):
        if not valor.is_finite() or valor < 0:
            raise ErroNormalizacao(f"ORGAOUNIDADE inválido: {valor!r}")
        texto = format(valor, "f")
    elif isinstance(valor, str):
        texto = valor.strip()
        if not texto:
            return None
    else:
        raise ErroNormalizacao(f"Tipo inválido para ORGAOUNIDADE: {type(valor).__name__}")

    achado = _RE_ORGAO_UNIDADE.fullmatch(texto)
    if achado is None:
        raise ErroNormalizacao(f"Formato inválido para ORGAOUNIDADE: {valor!r}")
    orgao_str, unidade_str = achado.group(1), achado.group(2)
    return (orgao_str.zfill(2), unidade_str.ljust(2, "0"))


def data(valor: ValorJson) -> date | None:
    """Converte uma data da fonte para ``date``.

    Formatos aceitos:

    - ISO ``AAAA-MM-DD`` (``DT_MVTO_EPH`` do painel);
    - ISO com hora ``AAAA-MM-DDTHH:MM:SS`` (``DT_EPH``, ``DT_CRIA_DOTA``): a hora é descartada, sem
      conversão de fuso;
    - ``dd/mm/aaaa`` e ``dd/mm/aaaa hh:mm:ss`` (ou ``dd/mm/aaaaThh:mm:ss``) da API-SOF
      (``datEmpenho``, ``datAssinaturaContrato``, ``datVigencia``, ``datPublicacaoContrato``,
      ``datMovimento``).

    Args:
        valor: texto com a data.

    Returns:
        A data, ou ``None`` para ``None`` e texto vazio.

    Raises:
        ErroNormalizacao: data inexistente; formato não listado; tipo que não seja texto.
    """
    if valor is None:
        return None
    if not isinstance(valor, str):
        raise ErroNormalizacao(f"Data deve ser texto, recebeu {type(valor).__name__}")
    texto = valor.strip()
    if not texto:
        return None
    m_br_hora = _RE_DATA_BR_HORA.fullmatch(texto)
    if m_br_hora is not None:
        d_s, m_s, a_s, hh_s, mm_s, ss_s = m_br_hora.groups()
        texto = f"{a_s}-{m_s}-{d_s}T{hh_s}:{mm_s}:{ss_s}"

    try:
        if _RE_DATA_ISO.fullmatch(texto):
            return date.fromisoformat(texto)
        if _RE_DATA_ISO_HORA.fullmatch(texto):
            return datetime.fromisoformat(texto).date()
        achado_br = _RE_DATA_BR.fullmatch(texto)
        if achado_br is not None:
            dia, mes, ano = (
                int(achado_br.group(1)),
                int(achado_br.group(2)),
                int(achado_br.group(3)),
            )
            return date(ano, mes, dia)
    except ValueError as erro:
        raise ErroNormalizacao(f"Data inválida: {valor!r}") from erro

    raise ErroNormalizacao(f"Formato de data não reconhecido: {valor!r}")


def data_hora(valor: ValorJson, fuso: tzinfo) -> datetime | None:
    """Converte um instante da fonte para ``datetime`` com fuso (``TIMESTAMPTZ``).

    Aceita ISO ``AAAA-MM-DDTHH:MM:SS`` com fração opcional de 1 a 6 dígitos. Texto sem
    deslocamento é interpretado em ``fuso``. Texto com deslocamento (``Z`` ou ``+hh:mm``) mantém o
    instante e é convertido para ``fuso``.

    Args:
        valor: texto com data e hora.
        fuso: fuso aplicado a texto sem deslocamento (``Configuracao.fuso`` como ``ZoneInfo``).

    Returns:
        ``datetime`` com ``tzinfo`` igual a ``fuso``, ou ``None`` para ``None`` e texto vazio.

    Raises:
        ErroNormalizacao: instante inexistente; formato não listado (inclusive data sem hora);
            tipo que não seja texto.
    """
    if valor is None:
        return None
    if not isinstance(valor, str):
        raise ErroNormalizacao(f"Data/hora deve ser texto, recebeu {type(valor).__name__}")
    texto = valor.strip()
    if not texto:
        return None
    if not _RE_DATA_HORA_ISO.fullmatch(texto):
        raise ErroNormalizacao(f"Formato de data/hora inválido: {valor!r}")

    try:
        instante = datetime.fromisoformat(texto)
    except ValueError as erro:
        raise ErroNormalizacao(f"Data/hora inexistente: {valor!r}") from erro

    if instante.tzinfo is None:
        return instante.replace(tzinfo=fuso)
    return instante.astimezone(fuso)


def documento(valor: ValorJson) -> str | None:
    """Normaliza um CPF ou CNPJ para somente dígitos (``num_cpf_cnpj``).

    Remove a pontuação (``.``, ``/`` e ``-``) e confere o tamanho: 11 dígitos (CPF) ou 14 (CNPJ).
    Um ``int`` é recusado porque perde os zeros à esquerda e o tamanho original.

    Args:
        valor: texto com o documento, formatado ou não.

    Returns:
        Os 11 ou 14 dígitos, ou ``None`` para ``None`` e texto vazio.

    Raises:
        ErroNormalizacao: tamanho diferente de 11 e 14 dígitos; caractere fora de dígitos e da
            pontuação; ``int``, ``float`` ou ``Decimal``.
    """
    if valor is None:
        return None
    if not isinstance(valor, str):
        raise ErroNormalizacao(f"Documento deve ser texto, recebeu {type(valor).__name__}")
    texto = valor.strip()
    if not texto:
        return None
    if not all((c.isascii() and c.isdigit()) or c in ".-/" for c in texto):
        raise ErroNormalizacao(f"Documento contém caractere inválido: {valor!r}")
    digitos = re.sub(r"[./-]", "", texto)
    if len(digitos) not in (11, 14):
        raise ErroNormalizacao(f"Documento deve ter 11 ou 14 dígitos: {valor!r}")
    return digitos


def processo_digitos(valor: ValorJson) -> int | None:
    """Extrai os dígitos de um número de processo SEI/SOF para ``processo_sof`` (``BIGINT``).

    Remove ``.``, ``/`` e ``-``. Sequências só de zeros (``"0000-0.000.000-0"``, ``0``) devolvem
    ``None``.

    Args:
        valor: ``int`` não negativo ou texto com dígitos e pontuação.

    Returns:
        O número com os zeros à esquerda descartados, ou ``None`` para ``None``, texto vazio e
        número só de zeros.

    Raises:
        ErroNormalizacao: caractere fora de dígitos e da pontuação; mais de 18 dígitos; ``int``
            negativo; ``float`` ou ``Decimal``; ``bool``.
    """
    if valor is None:
        return None
    if isinstance(valor, bool):
        raise ErroNormalizacao("Processo não aceita bool.")
    if isinstance(valor, int):
        if valor < 0:
            raise ErroNormalizacao(f"Processo negativo: {valor}")
        if valor == 0:
            return None
        if len(str(valor)) > 18 or valor > _BIGINT_MAX:
            raise ErroNormalizacao(f"Processo excede 18 dígitos: {valor}")
        return valor
    if isinstance(valor, str):
        texto = valor.strip()
        if not texto:
            return None
        if not all((c.isascii() and c.isdigit()) or c in ".-/" for c in texto):
            raise ErroNormalizacao(f"Processo contém caractere inválido: {valor!r}")
        digitos = re.sub(r"[./-]", "", texto)
        if not digitos or len(digitos) > 18:
            raise ErroNormalizacao(f"Processo inválido ou com mais de 18 dígitos: {valor!r}")
        numero = int(digitos)
        if numero == 0:
            return None
        return numero
    raise ErroNormalizacao(f"Tipo inválido para processo: {type(valor).__name__}")


def indicador(valor: ValorJson) -> str | None:
    """Normaliza um indicador sim/não do painel (``IND_ACTC_REDC``, ``IND_COTA_PESL`` e outros).

    Aceita ``"S"`` e ``"N"`` (também minúsculas ou com espaços nas pontas) e ``bool``.

    Args:
        valor: texto ou ``bool``.

    Returns:
        ``"S"``, ``"N"`` ou ``None`` para ``None`` e texto vazio.

    Raises:
        ErroNormalizacao: qualquer outro texto (``"X"``, ``"SIM"``, ``"1"``); ``int``, ``float`` ou
            ``Decimal``.
    """
    if valor is None:
        return None
    if isinstance(valor, bool):
        return "S" if valor else "N"
    if isinstance(valor, str):
        texto = valor.strip().upper()
        if not texto:
            return None
        if texto in ("S", "N"):
            return texto
        raise ErroNormalizacao(f"Indicador inválido: {valor!r}")
    raise ErroNormalizacao(f"Tipo inválido para indicador: {type(valor).__name__}")
