"""Proteção de dados pessoais (LGPD): o CPF não sai da API.

A regra espelha ``dw_smdhc.exibir_cnpj_publico`` e ``dw_smdhc.exibir_nome_credor_publico``
(``referencias/ddl/dw_smdhc_v5.1.0.sql``): só o documento de 14 dígitos (CNPJ) é público, e o
nome de quem não tem CNPJ aparece como ``Pessoa Fisica``.

As views aplicam essa regra, mas dois caminhos ficam abertos:

- O nome empresarial do MEI é o nome do titular seguido do CPF. O MEI tem CNPJ, então passa pelo
  filtro das views com o CPF no nome (``credor_exibicao``, ``credores_pessoa_juridica``).
- ``dw_smdhc.erro_registro_carga`` guarda a linha bruta da fonte, com CPF e nome de pessoa física.

As funções daqui fecham os dois caminhos. Todas devolvem uma cópia; nada é alterado no lugar.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping
from typing import Final

__all__ = [
    "CPF_PROTEGIDO",
    "DOCUMENTO_PROTEGIDO",
    "PESSOA_FISICA",
    "cpf_valido",
    "mascarar_caminho",
    "mascarar_json",
    "mascarar_nome_credor",
    "mascarar_texto",
]

PESSOA_FISICA: Final = "Pessoa Fisica"
"""Nome exibido no lugar do nome de quem não tem CNPJ, como em ``exibir_nome_credor_publico``."""

CPF_PROTEGIDO: Final = "[CPF protegido]"
"""Texto que substitui um CPF encontrado em dado cru."""

DOCUMENTO_PROTEGIDO: Final = "[documento-protegido]"
"""Texto que substitui, no caminho de uma requisição, um CPF contíguo ou um CPF pontuado.

Nome diferente de ``CPF_PROTEGIDO`` porque ``mascarar_caminho`` não confere o dígito verificador
(ao contrário de ``mascarar_texto``): o objetivo é nunca ecoar um documento de 11 dígitos que
chegou num caminho inválido, mesmo quando essa sequência não é um CPF de fato (por exemplo,
dígitos repetidos).
"""

_CPF_FORMATADO: Final = re.compile(r"(?<!\d)\d{3}\.\d{3}\.\d{3}-\d{2}(?!\d)")
_ONZE_DIGITOS: Final = re.compile(r"(?<!\d)\d{11}(?!\d)")
_CPF_NO_FIM_DO_NOME: Final = re.compile(
    r"[\s,-]*(?<!\d)(?:\d{3}\.\d{3}\.\d{3}-\d{2}|\d{11})(?!\d)\s*$"
)
_SEPARADOR_DE_NOMES: Final = re.compile(r"(\s*;\s*)")
_NAO_LETRA: Final = re.compile(r"[^a-z]")
_NAO_DIGITO: Final = re.compile(r"\D")
_CHAVE_DOCUMENTO: Final = re.compile(r"cpf")
_CHAVE_NOME: Final = re.compile(r"razao|rzao|fantasia")
"""Chaves de nome do credor nas fontes: ``txtRazaoSocial``, ``razaoSocialCredor``,
``txtNomeFantasia`` (API-SOF) e ``NOM_RZAO_SOCI_SOF`` (PAINEL). ``NOM_EMP_SOF`` e ``nomEmpresa``
são o nome da empresa municipal e ficam de fora."""

_DIGITOS_CNPJ: Final = 14


def cpf_valido(valor: str) -> bool:
    """Diz se ``valor`` é um CPF com os dois dígitos verificadores corretos.

    Aceita 11 dígitos, com ou sem os pontos e o traço. As sequências de um dígito só (como
    ``11111111111``) passam na conta, mas não são CPF, e são recusadas.
    """
    digitos = valor.replace(".", "").replace("-", "")
    if len(digitos) != 11 or not (digitos.isascii() and digitos.isdigit()):
        return False
    if len(set(digitos)) == 1:
        return False
    for posicao in (9, 10):
        soma = sum(
            int(digito) * (posicao + 1 - indice) for indice, digito in enumerate(digitos[:posicao])
        )
        if (soma * 10) % 11 % 10 != int(digitos[posicao]):
            return False
    return True


def _mascarar_onze_digitos(achado: re.Match[str]) -> str:
    return CPF_PROTEGIDO if cpf_valido(achado.group()) else achado.group()


def mascarar_texto(texto: str) -> str:
    """Troca cada CPF de ``texto`` por ``CPF_PROTEGIDO``.

    - ``123.456.789-09`` (com pontuação): sempre, porque esse formato é específico de CPF.
    - 11 dígitos seguidos: só se os dígitos verificadores fecham. Sem essa conta, números de
      fatura, de processo e outros de 11 dígitos seriam apagados à toa.
    - Número maior (como CNPJ, de 14 dígitos) e CNPJ formatado não são tocados.
    """
    return _ONZE_DIGITOS.sub(_mascarar_onze_digitos, _CPF_FORMATADO.sub(CPF_PROTEGIDO, texto))


def mascarar_caminho(caminho: str) -> str:
    """Troca por ``DOCUMENTO_PROTEGIDO`` todo CPF pontuado e toda sequência de 11 dígitos.

    Vale para um caminho HTTP (``request.url.path``). Aplica o padrão pontuado antes do contíguo,
    na mesma ordem de ``mascarar_texto``, e não confere o dígito verificador. Sequências de 10,
    12, 14 (CNPJ) ou 16 (processo SEI) dígitos ficam como estão.

    Nenhuma rota do projeto tem um segmento de 11 dígitos nem no formato ``123.456.789-01``, então
    a troca é segura para toda a API. Ela evita ecoar um documento que chegou num caminho
    inválido, como ``GET /v1/dashboard/fornecedores/{11 dígitos}``.
    """
    sem_pontuado = _CPF_FORMATADO.sub(DOCUMENTO_PROTEGIDO, caminho)
    return _ONZE_DIGITOS.sub(DOCUMENTO_PROTEGIDO, sem_pontuado)


def _mascarar_um_nome(nome: str) -> str:
    sem_cpf = mascarar_texto(_CPF_NO_FIM_DO_NOME.sub("", nome))
    if not sem_cpf.strip() and nome.strip():
        return PESSOA_FISICA
    return sem_cpf


def mascarar_nome_credor(nome: str | None) -> str | None:
    """Tira o CPF do titular de um nome de credor.

    O nome de MEI termina com o CPF (``JOSE DA SILVA 12345678901``), e o CPF sai do fim do nome
    mesmo sem dígito verificador válido. Um CPF no meio do nome vira ``CPF_PROTEGIDO``. Se só
    sobra o CPF, o resultado é ``PESSOA_FISICA``. Nomes separados por ``;`` (como em
    ``credores_pessoa_juridica``) são tratados um a um, e os separadores ficam como estavam.
    """
    if nome is None:
        return None
    partes = _SEPARADOR_DE_NOMES.split(nome)
    return "".join(
        _mascarar_um_nome(parte) if indice % 2 == 0 else parte
        for indice, parte in enumerate(partes)
    )


def _normalizar_chave(chave: object) -> str:
    decomposta = unicodedata.normalize("NFKD", str(chave).lower())
    return _NAO_LETRA.sub("", decomposta)


def _documento_pessoal(valor: object) -> bool:
    """Diz se o valor de uma chave de documento é CPF ou se parece com um (não é CNPJ nem vazio).

    Qualquer documento que não tenha 14 dígitos é tratado como pessoal, como em
    ``exibir_cnpj_publico``. Isso inclui CPF com zeros à esquerda perdidos e CPF digitado errado.
    """
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    if isinstance(valor, bool) or not isinstance(valor, (str, int)):
        return False
    digitos = _NAO_DIGITO.sub("", str(valor))
    return bool(digitos) and len(digitos) != _DIGITOS_CNPJ


def _mascarar_mapeamento(mapa: Mapping[str, object]) -> dict[str, object]:
    chaves = {chave: _normalizar_chave(chave) for chave in mapa}
    documentos_pessoais = {
        chave
        for chave, valor in mapa.items()
        if _CHAVE_DOCUMENTO.search(chaves[chave]) and _documento_pessoal(valor)
    }
    saida: dict[str, object] = {}
    for chave, valor in mapa.items():
        if chave in documentos_pessoais:
            saida[chave] = CPF_PROTEGIDO
        elif isinstance(valor, str) and valor.strip() and _CHAVE_NOME.search(chaves[chave]):
            saida[chave] = PESSOA_FISICA if documentos_pessoais else mascarar_nome_credor(valor)
        else:
            saida[chave] = mascarar_json(valor)
    return saida


def mascarar_json(valor: object) -> object:
    """Devolve uma cópia de um valor JSON sem CPF e sem nome de pessoa física.

    - Num objeto, a chave de documento (``numCpfCnpj``, ``COD_CPF_CNPJ_SOF``, ``cpfCnpjCredor``)
      com valor que não é CNPJ vira ``CPF_PROTEGIDO``, e os nomes do credor no mesmo objeto
      (``txtRazaoSocial``, ``NOM_RZAO_SOCI_SOF``, ``razaoSocialCredor``, ``txtNomeFantasia``) viram
      ``PESSOA_FISICA``. Com CNPJ, os nomes só perdem o CPF do MEI.
    - Qualquer outro texto, em qualquer nível, passa por ``mascarar_texto``.
    - Números, booleanos e ``None`` fora de chave de documento ficam como estão.
    """
    if isinstance(valor, str):
        return mascarar_texto(valor)
    if isinstance(valor, Mapping):
        return _mascarar_mapeamento(valor)
    if isinstance(valor, (list, tuple)):
        return [mascarar_json(item) for item in valor]
    return valor
