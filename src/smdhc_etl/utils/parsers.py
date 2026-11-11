"""Parsers dos formatos das fontes para os tipos do DW.

Contratos (stubs): nenhuma função está implementada e todas levantam ``NotImplementedError``.

Os valores chegam de ``json.loads(..., parse_float=Decimal)`` (ver ``ValorJson``), então todo número
fracionário é ``Decimal`` e ``float`` nunca é um valor válido. Convenções comuns:

- ``None`` e texto vazio (``""``, ou só espaços) significam "sem valor" e devolvem ``None``;
- valor presente e inválido levanta ``ErroNormalizacao`` (erro de dado: o registro é rejeitado);
- ``bool`` não é aceito como número, embora seja subclasse de ``int`` no Python;
- argumento de programa inválido (por exemplo, ``largura < 1``) levanta ``ValueError``.

Funções: ``valor_monetario``, ``codigo``, ``fonte_recurso``, ``conta_despesa``, ``item_despesa``,
``orgao_unidade``, ``data``, ``data_hora``, ``documento``, ``processo_digitos`` e ``indicador``.

Cada docstring lista, no formato ``entrada → saída``, os exemplos que a subtarefa 5.3 testa. Os
exemplos vêm das amostras do painel (``gestao_orcamentaria_*.json``) e do manual da API-SOF.
"""

from __future__ import annotations

from datetime import date, datetime, tzinfo

from smdhc_etl.domain.tipos import (
    CodigoContaDespesa,
    CodigoFonteRecurso,
    CodigoItemDespesa,
    ValorJson,
    ValorMonetario,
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

    Exemplos testados na 5.3 (entrada → saída)::

        "61511,59" → Decimal("61511.59")
        "442,79" → Decimal("442.79")
        "0,5" → Decimal("0.50")
        "-198,12" → Decimal("-198.12")
        90000 → Decimal("90000.00")
        0 → Decimal("0.00")
        Decimal("16580488") → Decimal("16580488.00")
        Decimal("30000.5") → Decimal("30000.50")
        "" → None
        None → None
        1.5 (float) → ErroNormalizacao
        "1,234" → ErroNormalizacao
        Decimal("1.234") → ErroNormalizacao
        "61511.59" → ErroNormalizacao
        "abc" → ErroNormalizacao
        True → ErroNormalizacao
    """
    raise NotImplementedError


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

    Exemplos testados na 5.3 (entrada → saída)::

        (8, 2) → "08"
        ("8", 2) → "08"
        ("08", 2) → "08"
        (0, 2) → "00"
        (241, 3) → "241"
        (4023, 4) → "4023"
        (14, 2) → "14"
        (123, 2) → "123"
        ("", 2) → None
        (None, 2) → None
        (8.1, 2) (Decimal("8.1")) → ErroNormalizacao
        ("A1", 2) → ErroNormalizacao
        (-1, 2) → ErroNormalizacao
        (8, 0) → ValueError
    """
    raise NotImplementedError


def fonte_recurso(valor: ValorJson) -> CodigoFonteRecurso | None:
    """Normaliza o código da fonte de recurso (``cod_fonte_recurso``, ``chk_fonte_codigo``).

    O mesmo recurso chega em dois formatos: curto nas dotações (``COD_FONT_REC: 8``, que já
    perdeu o zero à esquerda) e estruturado em empenhos e reservas (``"00.1.500.9001"``).

    - Forma estruturada (segmentos numéricos separados por ponto): devolvida intacta.
    - Forma curta (só dígitos, texto ou ``int``): zeros à esquerda até 2 dígitos. Os 2 dígitos são
      um mínimo, não uma largura fixa: ``123`` sai ``"123"``.
    - Um número com ponto (``Decimal``) não é aceito: os zeros dos segmentos não são recuperáveis
      (mesmo problema de ``ORGAOUNIDADE: 78.1``). Já o texto ``"8.1"`` é a forma estruturada
      com dois segmentos e passa intacto.

    A decomposição da forma estruturada em exercício, destinação e vinculação não é feita aqui.

    Args:
        valor: texto ou ``int``.

    Returns:
        O código normalizado, com até 30 caracteres, ou ``None`` para ``None`` e texto vazio.

    Raises:
        ErroNormalizacao: ``float`` ou ``Decimal`` (por exemplo ``8.1``); ``bool``; ``int``
            negativo; texto fora do padrão ``^[0-9]+(\\.[0-9]+)*$`` (``"00.1.a"``, ``"8."``,
            ``".8"``); mais de 30 caracteres.

    Exemplos testados na 5.3 (entrada → saída)::

        None → None
        "" → None
        "00.1.500.9001" → "00.1.500.9001"
        "8" → "08"
        8 → "08"
        "08" → "08"
        0 → "00"
        123 → "123"
        "8.1" → "8.1"
        8.1 (float) → ErroNormalizacao
        Decimal("8.1") → ErroNormalizacao
        "00.1.a" → ErroNormalizacao
        "8." → ErroNormalizacao
        ".8" → ErroNormalizacao
        "0" * 31 → ErroNormalizacao
        -1 → ErroNormalizacao
    """
    raise NotImplementedError


def conta_despesa(valor: ValorJson) -> CodigoContaDespesa | None:
    """Normaliza a conta de despesa SOF (``cod_cta_desp_sof``, ``chk_nat_codigo_sof``).

    Tem de 6 a 8 dígitos numéricos e **nunca é preenchida** com zeros: completar ``339039`` até 8
    dígitos mudaria a conta.

    Args:
        valor: ``int`` ou texto só com dígitos.

    Returns:
        A conta como texto, ou ``None`` para ``None`` e texto vazio.

    Raises:
        ErroNormalizacao: menos de 6 ou mais de 8 dígitos; caractere que não seja dígito (por
            exemplo ``"33.50.39"``); ``float`` ou ``Decimal``; ``bool``; ``int`` negativo.

    Exemplos testados na 5.3 (entrada → saída)::

        33503900 → "33503900"
        33903900 → "33903900"
        "339039" → "339039"
        339039 → "339039"
        "33503900" → "33503900"
        "" → None
        None → None
        33503 → ErroNormalizacao
        335039001 → ErroNormalizacao
        "33.50.39" → ErroNormalizacao
        Decimal("33503900.5") → ErroNormalizacao
    """
    raise NotImplementedError


def item_despesa(valor: ValorJson) -> CodigoItemDespesa | None:
    """Normaliza o código do item de despesa (``cod_item_despesa``, ``chk_item_codigo``).

    **Stub com a forma canônica em aberto.** O DDL aceita ``^[0-9]+$`` com até 20 caracteres, mas
    o manual da API-SOF tipa o campo como ``String(2)`` em ``/empenhos`` e como Inteiro em
    ``/itensDespesa``. Sem as respostas reais da API, não dá para decidir entre manter o texto
    como veio e completar com zeros à esquerda (``7`` → ``"07"``, o que faria ``"7"`` e ``"07"``
    caírem no mesmo membro). O painel traz ``COD_ITEM_DESP_SOF: 99``, um ``int``.

    Até a decisão, o comportamento esperado é só o que as duas formas têm em comum: ``None`` e
    texto vazio devolvem ``None``, e valor que não seja inteiro não negativo (``float``,
    ``Decimal``, ``bool``, texto com letras) levanta ``ErroNormalizacao``.

    Args:
        valor: ``int`` ou texto só com dígitos.

    Returns:
        O código como texto, ou ``None`` para ``None`` e texto vazio.

    Raises:
        ErroNormalizacao: ver acima.

    Exemplos testados na 5.3: nenhum. O caso fica pulado até a forma canônica ser definida.
    """
    raise NotImplementedError


def orgao_unidade(valor: ValorJson) -> tuple[str, str] | None:
    """Separa o campo combinado ``ORGAOUNIDADE`` (ou ``ORGUNEXECUTORA``) em órgão e unidade.

    O painel grava órgão e unidade como um número ``<órgão>.<unidade>``: ``78.1`` é o órgão
    ``78`` e a unidade ``10``. O zero final da unidade se perdeu na gravação como número, então a
    parte fracionária é completada à direita até 2 dígitos. Com ``parse_float=Decimal`` o número
    chega como ``Decimal("78.1")``. O mesmo vale para texto no formato ``"78.1"``.

    Um inteiro sem parte fracionária (``78``) é recusado: não dá para saber se a unidade é ``00``
    ou se a informação se perdeu.

    Args:
        valor: ``Decimal`` com 1 ou 2 casas, ou texto equivalente.

    Returns:
        ``(órgão, unidade)``, com o órgão completado até 2 dígitos e a unidade com 2 dígitos, ou
        ``None`` para ``None`` e texto vazio.

    Raises:
        ErroNormalizacao: ``float``; ``bool``; ``int`` sem parte fracionária; mais de 2 casas;
            valor negativo; texto fora do padrão.

    Exemplos testados na 5.3 (entrada → saída)::

        Decimal("78.1") → ("78", "10")
        Decimal("34.1") → ("34", "10")
        Decimal("78.10") → ("78", "10")
        Decimal("8.01") → ("08", "01")
        Decimal("34.0") → ("34", "00")
        "78.1" → ("78", "10")
        "" → None
        None → None
        78.1 (float) → ErroNormalizacao
        78 → ErroNormalizacao
        Decimal("78.123") → ErroNormalizacao
        "78,1" → ErroNormalizacao
    """
    raise NotImplementedError


def data(valor: ValorJson) -> date | None:
    """Converte uma data da fonte para ``date``.

    Formatos aceitos:

    - ISO ``AAAA-MM-DD`` (``DT_MVTO_EPH`` do painel);
    - ISO com hora ``AAAA-MM-DDTHH:MM:SS`` (``DT_EPH``, ``DT_CRIA_DOTA``): a hora é descartada, sem
      conversão de fuso;
    - ``dd/mm/aaaa`` da API-SOF (``datEmpenho``, ``datMovimento``).

    Args:
        valor: texto com a data.

    Returns:
        A data, ou ``None`` para ``None`` e texto vazio (por exemplo ``DT_PGTO: ""``).

    Raises:
        ErroNormalizacao: data inexistente (``"2026-02-30"``); formato não listado; tipo que não
            seja texto.

    Exemplos testados na 5.3 (entrada → saída)::

        "2026-11-04" → date(2026, 11, 4)
        "2026-10-28T00:00:00" → date(2026, 10, 28)
        "04/11/2026" → date(2026, 11, 4)
        "" → None
        None → None
        "2026-02-30" → ErroNormalizacao
        "31/04/2026" → ErroNormalizacao
        "11/04/26" → ErroNormalizacao
        20261104 → ErroNormalizacao
    """
    raise NotImplementedError


def data_hora(valor: ValorJson, fuso: tzinfo) -> datetime | None:
    """Converte um instante da fonte para ``datetime`` com fuso (``TIMESTAMPTZ``).

    Aceita ISO ``AAAA-MM-DDTHH:MM:SS`` com fração opcional de 1 a 6 dígitos (o painel emite 5 ou
    6, como em ``CRIADO_EM``). Texto sem deslocamento é interpretado em ``fuso``. Texto com
    deslocamento (``Z`` ou ``+hh:mm``) mantém o instante e é convertido para ``fuso``.

    Args:
        valor: texto com data e hora.
        fuso: fuso aplicado a texto sem deslocamento (``Configuracao.fuso`` como ``ZoneInfo``).

    Returns:
        ``datetime`` com ``tzinfo`` igual a ``fuso``, ou ``None`` para ``None`` e texto vazio
        (por exemplo ``ATUALIZADO_EM: ""``).

    Raises:
        ErroNormalizacao: instante inexistente; formato não listado (inclusive data sem hora);
            tipo que não seja texto.

    Exemplos testados na 5.3, com ``fuso = ZoneInfo("America/Sao_Paulo")`` (entrada → saída)::

        "2026-10-29T12:12:51.232562" → datetime(2026, 10, 29, 12, 12, 51, 232562, tzinfo=fuso)
        "2026-10-29T12:12:56.77549" → datetime(2026, 10, 29, 12, 12, 56, 775490, tzinfo=fuso)
        "2026-10-28T00:00:00" → datetime(2026, 10, 28, 0, 0, tzinfo=fuso)
        "2026-10-29T15:12:51Z" → datetime(2026, 10, 29, 12, 12, 51, tzinfo=fuso)
        "" → None
        None → None
        "2026-10-28" → ErroNormalizacao
        "2026-10-29T25:00:00" → ErroNormalizacao
        "29/10/2026 12:12" → ErroNormalizacao
    """
    raise NotImplementedError


def documento(valor: ValorJson) -> str | None:
    """Normaliza um CPF ou CNPJ para somente dígitos (``num_cpf_cnpj``).

    Remove a pontuação (``.``, ``/`` e ``-``) e confere o tamanho: 11 dígitos (CPF) ou 14 (CNPJ),
    como o CHECK ``^([0-9]{11}|[0-9]{14})$`` de ``d_credor``. Os dígitos verificadores **não** são
    conferidos. Um ``int`` é recusado porque perde os zeros à esquerda e o tamanho original.

    Args:
        valor: texto com o documento, formatado ou não.

    Returns:
        Os 11 ou 14 dígitos, ou ``None`` para ``None`` e texto vazio.

    Raises:
        ErroNormalizacao: tamanho diferente de 11 e 14 dígitos; caractere fora de dígitos e da
            pontuação; ``int``, ``float`` ou ``Decimal``.

    Exemplos testados na 5.3 (entrada → saída)::

        "50.076.064/0001-44" → "50076064000144"
        "39.277.486/0001-45" → "39277486000145"
        "123.456.789-09" → "12345678909"
        "12345678909" → "12345678909"
        "" → None
        None → None
        "123.456.789" → ErroNormalizacao
        "12345678A09" → ErroNormalizacao
        12345678909 → ErroNormalizacao
    """
    raise NotImplementedError


def processo_digitos(valor: ValorJson) -> int | None:
    """Extrai os dígitos de um número de processo SEI/SOF para ``processo_sof`` (``BIGINT``).

    O mesmo processo chega como ``int`` (``6074202300091884``), como texto só com dígitos, ou
    formatado (``"6074.2025/0008665-5"``). Remove ``.``, ``/`` e ``-``. O texto original continua
    indo para ``cod_processo`` (``VARCHAR(80)``), sem passar por esta função.

    O SOF usa zeros (``"0000-0.000.000-0"``, ``"000000000000"``) como "sem processo": esse caso
    devolve ``None`` em vez de ``0``.

    Args:
        valor: ``int`` não negativo ou texto com dígitos e pontuação.

    Returns:
        O número com os zeros à esquerda descartados, ou ``None`` para ``None``, texto vazio e
        número só de zeros.

    Raises:
        ErroNormalizacao: caractere fora de dígitos e da pontuação; mais de 18 dígitos (não cabe
            em ``BIGINT``); ``int`` negativo; ``float`` ou ``Decimal``; ``bool``.

    Exemplos testados na 5.3 (entrada → saída)::

        "6074.2025/0008665-5" → 6074202500086655
        6074202300091884 → 6074202300091884
        "6074202300091884" → 6074202300091884
        "0000-0.000.000-0" → None
        "000000000000" → None
        0 → None
        "" → None
        None → None
        "6074.2025/ABC" → ErroNormalizacao
        "1234567890123456789" → ErroNormalizacao
        -1 → ErroNormalizacao
        Decimal("6074.5") → ErroNormalizacao
    """
    raise NotImplementedError


def indicador(valor: ValorJson) -> str | None:
    """Normaliza um indicador sim/não do painel (``IND_ACTC_REDC``, ``IND_COTA_PESL`` e outros).

    As colunas ``ind_*`` do DDL são ``CHAR(1)`` e guardam ``"S"`` ou ``"N"``. Aceita ``"S"`` e
    ``"N"`` (também minúsculas ou com espaços nas pontas) e ``bool``. Não serve para colunas
    ``CHAR(1)`` que guardam outro código, como ``IND_CTA_SINT_ANLT`` (``"A"``), ``B2`` e ``B3``:
    essas passam sem normalização.

    Args:
        valor: texto ou ``bool``.

    Returns:
        ``"S"``, ``"N"`` ou ``None`` para ``None`` e texto vazio.

    Raises:
        ErroNormalizacao: qualquer outro texto (``"X"``, ``"SIM"``, ``"1"``); ``int``, ``float`` ou
            ``Decimal``.

    Exemplos testados na 5.3 (entrada → saída)::

        "S" → "S"
        "N" → "N"
        "s" → "S"
        " n " → "N"
        True → "S"
        False → "N"
        "" → None
        None → None
        "X" → ErroNormalizacao
        "SIM" → ErroNormalizacao
        1 → ErroNormalizacao
    """
    raise NotImplementedError
