"""JSON canônico e SHA-512.

- ``json_canonico``: serialização determinística, base de todos os hashes.
- ``sha512_hex``: resumo SHA-512 de bytes.
- ``hash_parametros`` (e ``hash_filtros``), ``hash_payload``, ``hash_registro`` e
  ``hash_atributos``: SHA-512 do JSON canônico do respectivo conteúdo.

Todas as funções de hash devolvem ``HashSha512`` (128 caracteres hexadecimais minúsculos, domínio
``dw_smdhc.hash_sha512``). O cálculo é feito em Python e nunca recebe segredos no conteúdo.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from decimal import Decimal

from smdhc_etl.domain.dimensoes import ChaveNatural
from smdhc_etl.domain.tipos import HashSha512, ValorJson
from smdhc_etl.errors import ErroNormalizacao


def _serializar_canonico(valor: ValorJson) -> str:
    """Serializa recursivamente um ``ValorJson`` para texto JSON canônico."""
    if valor is None:
        return "null"
    if isinstance(valor, bool):
        return "true" if valor else "false"
    if isinstance(valor, int):
        return str(valor)
    if isinstance(valor, Decimal):
        if not valor.is_finite():
            raise ErroNormalizacao(f"Decimal não finito em JSON canônico: {valor!r}")
        return format(valor, "f")
    if isinstance(valor, str):
        return json.dumps(valor, ensure_ascii=False)
    if isinstance(valor, list):
        return "[" + ",".join(_serializar_canonico(item) for item in valor) + "]"
    if isinstance(valor, dict):
        partes: list[str] = []
        for chave in sorted(valor.keys()):
            if not isinstance(chave, str):
                raise ErroNormalizacao(
                    f"Chave de objeto JSON deve ser str, recebeu {type(chave).__name__}"
                )
            chave_json = json.dumps(chave, ensure_ascii=False)
            partes.append(f"{chave_json}:{_serializar_canonico(valor[chave])}")
        return "{" + ",".join(partes) + "}"
    raise ErroNormalizacao(f"Tipo inválido para JSON canônico: {type(valor).__name__}")


def json_canonico(valor: ValorJson) -> bytes:
    """Serializa um valor JSON de forma determinística, em UTF-8.

    Regras:

    - chaves de objeto em ordem lexicográfica (por ponto de código), em qualquer profundidade;
    - separadores ``,`` e ``:`` sem espaços e sem quebras de linha;
    - ``ensure_ascii=False``: caracteres não ASCII saem em UTF-8, não como ``\\uXXXX``;
    - ``Decimal`` em notação fixa, sem expoente e **sem normalizar a escala** (``format(d, "f")``):
      ``Decimal("1.50")`` sai ``1.50`` e ``Decimal("1E+2")`` sai ``100``. Dois valores iguais com
      escalas diferentes geram bytes diferentes, de propósito: o hash descreve o que a fonte enviou;
    - ``int`` e ``bool`` na forma JSON (``true``, ``false``) e ``None`` como ``null``;
    - listas mantêm a ordem.

    Args:
        valor: valor JSON lido com ``json.loads(..., parse_float=Decimal)``.

    Returns:
        Os bytes UTF-8 do JSON canônico.

    Raises:
        ErroNormalizacao: ``Decimal`` NaN ou Infinity, ``float`` (inclusive ``nan`` e ``inf``) ou
            qualquer tipo fora de ``ValorJson``.

    Exemplos testados na 5.3 (entrada → saída)::

        {"b": 1, "a": "x"} → b'{"a":"x","b":1}'
        {"a": [1, None, True, False]} → b'{"a":[1,null,true,false]}'
        {"v": Decimal("61511.59")} → b'{"v":61511.59}'
        {"v": Decimal("1.50")} → b'{"v":1.50}'
        {"v": Decimal("1E+2")} → b'{"v":100}'
        {"n": "Ação"} → '{"n":"Ação"}'.encode("utf-8")
        {"o": {"z": 1, "a": 2}} → b'{"o":{"a":2,"z":1}}'
        {"v": Decimal("NaN")} → ErroNormalizacao
        {"v": Decimal("Infinity")} → ErroNormalizacao
        {"v": 1.5} (float) → ErroNormalizacao
    """
    return _serializar_canonico(valor).encode("utf-8")


def sha512_hex(dados: bytes) -> HashSha512:
    """Calcula o SHA-512 de ``dados`` em hexadecimal minúsculo.

    Args:
        dados: bytes a resumir.

    Returns:
        128 caracteres hexadecimais minúsculos.

    Exemplos testados na 5.3 (entrada → saída)::

        b"" → hashlib.sha512(b"").hexdigest()
        b"abc" → hashlib.sha512(b"abc").hexdigest()
    """
    return hashlib.sha512(dados).hexdigest()


def hash_parametros(parametros: Mapping[str, str]) -> HashSha512:
    """Resume os parâmetros de uma requisição ou os filtros de uma carga.

    Também serve para ``hash_filtros`` (mesma função, mesmos bytes). Os parâmetros são sempre
    texto, sem ``numPagina`` e sem credenciais (garantia de ``PedidoExtracao``). A ordem de
    inserção não altera o resultado.

    Args:
        parametros: nome do parâmetro → valor em texto.

    Returns:
        SHA-512 de ``json_canonico(dict(parametros))``.

    Exemplos testados na 5.3 (entrada → saída)::

        {"anoExercicio": "2026", "mesInicial": "1"} →
            sha512(b'{"anoExercicio":"2026","mesInicial":"1"}')
        {"mesInicial": "1", "anoExercicio": "2026"} → mesmo hash do exemplo anterior
        {} → sha512(b"{}")
        {"anoExercicio": "2025"} → hash diferente de {"anoExercicio": "2026"}
    """
    copia: dict[str, ValorJson] = {}
    for chave, valor in parametros.items():
        if not isinstance(chave, str) or not isinstance(valor, str):
            raise ErroNormalizacao("Parâmetros de requisição devem ter chave e valor str.")
        copia[chave] = valor
    return sha512_hex(json_canonico(copia))


def hash_payload(payload: ValorJson) -> HashSha512:
    """Resume o corpo de uma resposta (página inteira) como veio da fonte.

    Args:
        payload: corpo JSON da resposta ou conteúdo do arquivo do painel.

    Returns:
        SHA-512 de ``json_canonico(payload)``.

    Exemplos testados na 5.3 (entrada → saída)::

        {"metadados": {"qtdPaginas": 1}, "lstEmpenhos": []} →
            sha512(b'{"lstEmpenhos":[],"metadados":{"qtdPaginas":1}}')
        [{"b": 1, "a": 2}] → sha512(b'[{"a":2,"b":1}]')
        None → sha512(b"null")
    """
    return sha512_hex(json_canonico(payload))


def hash_registro(registro: dict[str, ValorJson]) -> HashSha512:
    """Resume um registro (item) da fonte, com os valores originais.

    Detecta mudança de qualquer campo do registro entre cargas. A ordem das chaves não altera o
    resultado.

    Args:
        registro: objeto JSON de um item da lista de retorno.

    Returns:
        SHA-512 de ``json_canonico(registro)``.

    Exemplos testados na 5.3 (entrada → saída)::

        {"COD_EPH": 25867, "VAL_MVTO_EPH": "61511,59"} →
            sha512(b'{"COD_EPH":25867,"VAL_MVTO_EPH":"61511,59"}')
        {"VAL_MVTO_EPH": "61511,59", "COD_EPH": 25867} → mesmo hash do exemplo anterior
        {"COD_EPH": 25867} → hash diferente de {"COD_EPH": 25868}
    """
    if not isinstance(registro, dict):
        raise ErroNormalizacao("Registro deve ser um dicionário JSON.")
    return sha512_hex(json_canonico(registro))


def _converter_valor_atributo(
    valor: ValorJson | ChaveNatural | int | str,
) -> ValorJson:
    """Converte recursivamente ``ChaveNatural`` para estrutura JSON serializável."""
    if isinstance(valor, ChaveNatural):
        return {
            "dimensao": valor.dimensao.value,
            "valores": [_converter_valor_atributo(v) for v in valor.valores],
        }
    if isinstance(valor, list):
        return [_converter_valor_atributo(item) for item in valor]
    if isinstance(valor, dict):
        return {k: _converter_valor_atributo(v) for k, v in valor.items()}
    return valor


def hash_atributos(atributos: Mapping[str, ValorJson | ChaveNatural]) -> HashSha512:
    """Resume os atributos de um membro de dimensão (detecção de mudança do SCD2).

    Uma ``ChaveNatural`` (referência a outra dimensão) entra como o objeto JSON
    ``{"dimensao": <valor do enum>, "valores": [...]}``, com as chaves aninhadas convertidas do
    mesmo modo.

    Args:
        atributos: nome da coluna → valor (``MembroDimensao.atributos``).

    Returns:
        SHA-512 de ``json_canonico`` dos atributos já convertidos.

    Exemplos testados na 5.3 (entrada → saída)::

        {"txt_razao_social": "ACME", "txt_tipo_natureza": "J"} →
            sha512(b'{"txt_razao_social":"ACME","txt_tipo_natureza":"J"}')
        {"txt_tipo_natureza": "J", "txt_razao_social": "ACME"} → mesmo hash do exemplo anterior
        {"txt_razao_social": "ACME"} → hash diferente de {"txt_razao_social": "ACME LTDA"}
        {"sk_orgao": ChaveNatural(dimensao=Dimensao.ORGAO, valores=(2026, "08"))} →
            sha512(b'{"sk_orgao":{"dimensao":"d_orgao","valores":[2026,"08"]}}')
    """
    convertido: dict[str, ValorJson] = {
        chave: _converter_valor_atributo(valor) for chave, valor in atributos.items()
    }
    return sha512_hex(json_canonico(convertido))
