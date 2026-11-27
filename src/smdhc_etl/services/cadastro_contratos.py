"""``ServicoCadastroContratos``: cadastro manual de contratos numa transação auditada.

Implementa a interface da Regra 6 do banco: toda alteração manual em contratos ocorre dentro de
uma única transação auditada (``controle_carga`` com origem ``CADASTRO``, ``etl_requisicao`` com
``CADASTRO_CONTRATOS``, método ``FILE`` e status ``OK``, ``stg_raw_json`` com o comando bruto,
gravação de ``d_contrato`` e das tabelas de fato/ponte de contrato e finalização da carga).
Não possui rota HTTP nesta fase.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Final, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from smdhc_etl.audit import RegistradorCarga, gerar_codigo_execucao
from smdhc_etl.db.uow import UnidadeDeTrabalho
from smdhc_etl.domain.catalogo import Endpoint
from smdhc_etl.domain.dimensoes import ChaveNatural, Dimensao, MembroDimensao
from smdhc_etl.domain.enums import MetodoRequisicao, OrigemDado, StatusCarga, StatusSof, TipoCarga
from smdhc_etl.domain.modelos import ContagensCarga, PaginaBruta, PedidoExtracao
from smdhc_etl.domain.tipos import ValorJson, ValorMonetario
from smdhc_etl.errors import ErroIntegridadeInterna, ErroNormalizacao
from smdhc_etl.transformers.dimensions import (
    chave_coordenacao,
    chave_credor,
    chave_dotacao,
    chave_empresa,
    chave_orgao,
)
from smdhc_etl.transformers.facts import FContratoSnapshot
from smdhc_etl.utils import parsers
from smdhc_etl.utils.hashes import hash_parametros, hash_payload, hash_registro

_ARQUIVO_CADASTRO: Final = Path("cadastro_contratos.json")
"""Nome lógico do "arquivo" da requisição ``FILE`` do cadastro (não é gravado no banco)."""

_ATRIBUTOS_TEXTO_CONTRATO: Final[Mapping[str, int | None]] = {
    "numero_original_contrato": 100,
    "cod_processo": 80,
    "produto": 255,
    "gestor": 120,
    "status": 80,
    "observacao": None,
}
"""Atributos descritivos de ``d_contrato`` aceitos em ``atributos_extras`` (com o tamanho)."""

__all__ = [
    "ComandoCadastroContrato",
    "Operador",
    "ResultadoMutacao",
    "ServicoCadastroContratos",
    "ServicoCadastroContratosPadrao",
    "nk_contrato",
]


class Operador(BaseModel):
    """Operador autenticado que requisita uma leitura ou mutação.

    Nesta fase, ``obter_operador`` devolve o operador configurado em ``SMDHC_OPERADOR_LOCAL``;
    posteriormente será preenchido pela integração com o Microsoft Entra ID.
    """

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    identificador: str = Field(min_length=1)


class ComandoCadastroContrato(BaseModel):
    """Comando de cadastro ou atualização manual de contrato (origem ``CADASTRO``).

    Attributes:
        ano_contrato: exercício do contrato (2000 a 2100).
        nk_contrato: chave natural do contrato em ``d_contrato``.
        cod_empresa: código da empresa de escopo (2 dígitos).
        cod_orgao: código do órgão responsável (2 dígitos).
        objeto_contrato: descrição textual do objeto contratual.
        data_assinatura: data de assinatura do contrato, quando informada.
        data_inicio_vigencia: início da vigência contratual, quando informada.
        data_fim_vigencia: término da vigência contratual, quando informada.
        val_original_contrato: valor original contratado.
        atributos_extras: campos complementares para fatos e pontes de contrato, serializados em
            ``stg_raw_json``.
    """

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    ano_contrato: int = Field(ge=2000, le=2100)
    nk_contrato: str = Field(min_length=1, max_length=160)
    cod_empresa: str = Field(default="01", pattern=r"^[0-9]{1,2}$")
    cod_orgao: str = Field(pattern=r"^[0-9]{1,2}$")
    objeto_contrato: str | None = None
    data_assinatura: date | None = None
    data_inicio_vigencia: date | None = None
    data_fim_vigencia: date | None = None
    val_original_contrato: ValorMonetario | None = None
    atributos_extras: dict[str, ValorJson] = Field(default_factory=dict)


class ResultadoMutacao(BaseModel):
    """Resultado da aplicação transacional de um ``ComandoCadastroContrato``.

    Attributes:
        id_carga: identificador da carga ``CADASTRO`` criada em ``controle_carga``.
        id_requisicao: identificador da requisição gravada em ``etl_requisicao``.
        codigo_execucao: código único de execução da carga.
        sk_contrato: chave substituta do contrato em ``d_contrato``.
    """

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    id_carga: int = Field(gt=0)
    id_requisicao: int = Field(gt=0)
    codigo_execucao: str = Field(min_length=1, max_length=100)
    sk_contrato: int = Field(gt=0)


@runtime_checkable
class ServicoCadastroContratos(Protocol):
    """Contrato do serviço de cadastro manual de contratos (sem rota HTTP nesta fase)."""

    def aplicar(self, comando: ComandoCadastroContrato, operador: Operador) -> ResultadoMutacao:
        """Executa o cadastro manual do contrato numa única transação auditada."""
        ...


def _texto_extra(extras: Mapping[str, ValorJson], chave: str, maximo: int | None) -> str | None:
    valor = extras.get(chave)
    if valor is None:
        return None
    if not isinstance(valor, str):
        raise ErroNormalizacao(f"atributos_extras[{chave!r}] deve ser texto.")
    texto = valor.strip()
    if maximo is not None and len(texto) > maximo:
        raise ErroNormalizacao(f"atributos_extras[{chave!r}] excede {maximo} caracteres.")
    return texto or None


def _lista_extra(extras: Mapping[str, ValorJson], chave: str) -> list[ValorJson] | None:
    if chave not in extras:
        return None
    valor = extras[chave]
    if not isinstance(valor, list):
        raise ErroNormalizacao(f"atributos_extras[{chave!r}] deve ser uma lista.")
    return valor


def _decimal_extra(valor: ValorJson, rotulo: str) -> Decimal | None:
    if valor is None:
        return None
    if isinstance(valor, bool) or not isinstance(valor, (str, int, Decimal)):
        raise ErroNormalizacao(f"{rotulo} deve ser decimal (texto, inteiro ou Decimal).")
    try:
        return Decimal(str(valor))
    except InvalidOperation as exc:
        raise ErroNormalizacao(f"{rotulo} não é decimal: {valor!r}.") from exc


@dataclass(frozen=True)
class _Vinculos:
    """Pontes N:N do comando, já validadas (``None`` = o comando não menciona a ponte)."""

    credores: tuple[ChaveNatural, ...] | None = None
    dotacoes: tuple[tuple[ChaveNatural, Decimal | None, Decimal | None], ...] | None = None
    coordenacoes: tuple[ChaveNatural, ...] | None = None


def _vinculos(comando: ComandoCadastroContrato) -> _Vinculos:
    """Lê ``credores``, ``dotacoes`` e ``coordenacoes`` de ``atributos_extras``.

    - ``credores``: lista de CPF/CNPJ (texto, com ou sem pontuação);
    - ``dotacoes``: lista de objetos ``{"nk_dotacao", "percentual_alocacao", "valor_alocado"}``,
      com a dotação do mesmo exercício do contrato;
    - ``coordenacoes``: lista de códigos de coordenação.

    Uma chave ausente deixa a ponte como está; uma lista vazia encerra todos os vínculos dela.
    """
    extras = comando.atributos_extras
    ano = comando.ano_contrato
    credores = _lista_extra(extras, "credores")
    dotacoes = _lista_extra(extras, "dotacoes")
    coordenacoes = _lista_extra(extras, "coordenacoes")

    chaves_credor: tuple[ChaveNatural, ...] | None = None
    if credores is not None:
        lista: list[ChaveNatural] = []
        for item in credores:
            documento = parsers.documento(item)
            if documento is None:
                raise ErroNormalizacao("credores: documento vazio.")
            lista.append(chave_credor(documento))
        chaves_credor = tuple(lista)

    chaves_dotacao: tuple[tuple[ChaveNatural, Decimal | None, Decimal | None], ...] | None = None
    if dotacoes is not None:
        alocacoes: list[tuple[ChaveNatural, Decimal | None, Decimal | None]] = []
        for item in dotacoes:
            nk = item.get("nk_dotacao") if isinstance(item, dict) else None
            if not isinstance(item, dict) or not isinstance(nk, str):
                raise ErroNormalizacao("dotacoes: cada item exige 'nk_dotacao' (texto).")
            alocacoes.append(
                (
                    chave_dotacao(ano, nk),
                    _decimal_extra(item.get("percentual_alocacao"), "percentual_alocacao"),
                    _decimal_extra(item.get("valor_alocado"), "valor_alocado"),
                )
            )
        chaves_dotacao = tuple(alocacoes)

    chaves_coordenacao: tuple[ChaveNatural, ...] | None = None
    if coordenacoes is not None:
        codigos: list[ChaveNatural] = []
        for item in coordenacoes:
            if not isinstance(item, str):
                raise ErroNormalizacao("coordenacoes: cada código deve ser texto.")
            codigos.append(chave_coordenacao(item.strip()))
        chaves_coordenacao = tuple(codigos)

    return _Vinculos(
        credores=chaves_credor, dotacoes=chaves_dotacao, coordenacoes=chaves_coordenacao
    )


class ServicoCadastroContratosPadrao:
    """Implementação padrão de ``ServicoCadastroContratos`` (Regra 6 do banco).

    Executa, numa **única** unidade de trabalho do pool de escrita (commit só no fim, rollback
    integral em qualquer erro):

    1. ``controle_carga`` com ``cod_origem_dado = 'CADASTRO'`` e parâmetros que identificam o
       ``operador`` e o contrato.
    2. ``etl_requisicao`` com ``cod_endpoint = 'CADASTRO_CONTRATOS'``, método ``FILE`` e status
       ``OK`` (``anoReferencia`` = ano do contrato).
    3. ``stg_raw_json`` com o comando e o operador em JSON canônico, e seu ``hash_payload``.
    4. ``d_contrato`` (membro real com o ``nk_contrato`` do comando prefixado pelo ano, ver
       ``nk_contrato``; ano, objeto, datas,
       ``sk_empresa`` e ``sk_orgao`` do mesmo ano e os atributos descritivos de
       ``atributos_extras``), resolvido com ``RepositorioDimensoes.resolver``; ``d_credor`` e
       ``d_dotacao`` (SCD2) e ``d_coordenacao`` das pontes entram como membros inferidos, e o
       repositório cuida das versões.
    5. ``f_contrato_snapshot`` com ``valor_principal = val_original_contrato`` e as pontes
       ``b_contrato_credor``, ``b_contrato_dotacao`` e ``b_contrato_coordenacao`` pelas listas
       ``credores``, ``dotacoes`` e ``coordenacoes`` de ``atributos_extras``
       (``RepositorioFatos.sincronizar_ponte``: abre os vínculos novos e fecha os que saíram).
    6. Finaliza a carga como ``SUCESSO`` na mesma transação.

    ``f_contrato_mensal`` e ``f_contrato_indice_anual`` não são gravadas: o comando não traz
    valores mensais nem índices. O ``registrador`` é aceito por compatibilidade e não é usado,
    porque as unidades próprias do ``GerenciadorAuditoria`` quebrariam a transação única.
    """

    def __init__(
        self,
        fabrica_uow: Callable[[], UnidadeDeTrabalho],
        *,
        registrador: RegistradorCarga | None = None,
        relogio: Callable[[], datetime] | None = None,
        gerador_uuid: Callable[[], uuid.UUID] = uuid.uuid4,
    ) -> None:
        """Guarda a fábrica de unidades de trabalho e as dependências, sem realizar I/O."""
        self._fabrica_uow = fabrica_uow
        self._registrador = registrador
        self._relogio = relogio if relogio is not None else (lambda: datetime.now(UTC))
        self._gerador_uuid = gerador_uuid

    def __repr__(self) -> str:
        return f"{type(self).__name__}(registrador_definido={self._registrador is not None})"

    def aplicar(self, comando: ComandoCadastroContrato, operador: Operador) -> ResultadoMutacao:
        """Aplica ``comando`` em nome de ``operador`` numa única transação auditada.

        Raises:
            ErroNormalizacao: se o comando tem empresa, órgão ou ``atributos_extras`` inválidos
                (nada é gravado: a validação acontece antes da transação).
            ErroConfiguracao: se a credencial de escrita não está configurada.
            ErroCarga: se o banco recusa alguma gravação (rollback integral).
        """
        ano = comando.ano_contrato
        empresa = parsers.codigo(comando.cod_empresa, 2) or comando.cod_empresa
        orgao = parsers.codigo(comando.cod_orgao, 2) or comando.cod_orgao
        k_empresa = chave_empresa(ano, empresa)
        k_orgao = chave_orgao(ano, empresa, orgao)
        k_contrato = ChaveNatural(dimensao=Dimensao.CONTRATO, valores=(nk_contrato(comando),))
        vinculos = _vinculos(comando)
        extras = comando.atributos_extras
        atributos: dict[str, ValorJson | ChaveNatural] = {
            "ano_contrato": ano,
            "objeto": comando.objeto_contrato,
            "data_assinatura": _iso(comando.data_assinatura),
            "data_inicio_vigencia": _iso(comando.data_inicio_vigencia),
            "data_fim_vigencia": _iso(comando.data_fim_vigencia),
            "sk_empresa": k_empresa,
            "sk_orgao": k_orgao,
            **{
                nome: _texto_extra(extras, nome, tam)
                for nome, tam in _ATRIBUTOS_TEXTO_CONTRATO.items()
            },
        }
        membros = [
            MembroDimensao(chave=k_empresa, atributos={}, inferido=True),
            MembroDimensao(chave=k_orgao, atributos={}, inferido=True),
            MembroDimensao(chave=k_contrato, atributos=atributos, inferido=False),
            *(
                MembroDimensao(chave=chave, atributos={}, inferido=True)
                for chave in (
                    *(vinculos.credores or ()),
                    *(d for d, _, _ in vinculos.dotacoes or ()),
                    *(vinculos.coordenacoes or ()),
                )
            ),
        ]
        payload: dict[str, ValorJson] = {
            "comando": comando.model_dump(mode="json"),
            "operador": operador.identificador,
        }
        parametros = {"anoReferencia": str(ano), "nkContrato": comando.nk_contrato}
        agora = self._relogio()
        try:
            pagina = PaginaBruta(
                pedido=PedidoExtracao(
                    endpoint=Endpoint.CADASTRO_CONTRATOS,
                    parametros=parametros,
                    arquivo=_ARQUIVO_CADASTRO,
                ),
                num_pagina=1,
                metodo=MetodoRequisicao.FILE,
                url_sem_credencial=None,
                http_status=None,
                status_sof=StatusSof.OK,
                mensagem_sof=None,
                qtd_paginas=1,
                payload=payload,
                registros=[payload],
                iniciado_em=agora,
                finalizado_em=agora,
            )
        except ValidationError as exc:
            raise ErroNormalizacao(
                f"Comando de cadastro inválido: {exc.error_count()} erro(s)."
            ) from exc
        codigo_execucao = gerar_codigo_execucao(
            origem=OrigemDado.CADASTRO,
            endpoint=Endpoint.CADASTRO_CONTRATOS,
            competencia=None,
            identificador=self._gerador_uuid(),
        )

        with self._fabrica_uow() as uow:
            id_carga = uow.carga.inserir_carga(
                codigo_execucao=codigo_execucao,
                origem=OrigemDado.CADASTRO,
                tipo=TipoCarga.INCREMENTAL,
                janela=None,
                parametros={"operador": operador.identificador, **parametros},
            )
            id_requisicao = uow.carga.inserir_requisicao(
                id_carga=id_carga, pagina=pagina, hash_parametros=hash_parametros(parametros)
            )
            uow.carga.inserir_payload(
                id_carga=id_carga,
                id_requisicao=id_requisicao,
                payload=payload,
                hash_payload=hash_payload(payload),
            )
            sks = uow.dimensoes.resolver(membros, id_carga=id_carga)
            sk_contrato = _sk(sks, k_contrato)
            contexto = {
                "id_carga": id_carga,
                "id_requisicao": id_requisicao,
                "cod_origem_dado": OrigemDado.CADASTRO.value,
                "extraido_em": agora,
            }
            snapshot = FContratoSnapshot(
                sk_contrato=k_contrato,
                hash_registro=hash_registro(payload),
                valor_principal=comando.val_original_contrato,
            )
            linha: dict[str, Any] = {
                "sk_contrato": sk_contrato,
                "ordinal_registro": snapshot.ordinal_registro,
                "hash_registro": snapshot.hash_registro,
                "valor_principal": snapshot.valor_principal,
                **{col: contexto[col] for col in FContratoSnapshot.COLUNAS_CONTEXTO},
            }
            inseridas = uow.fatos.inserir("f_contrato_snapshot", [linha])
            inseridas += self._sincronizar_pontes(uow, vinculos, sks, sk_contrato, id_carga)
            uow.carga.atualizar_status(
                id_carga=id_carga,
                status=StatusCarga.SUCESSO,
                contagens=ContagensCarga(
                    qtd_requisicoes=1,
                    qtd_linhas_lidas=1,
                    qtd_linhas_inseridas=inseridas,
                    qtd_linhas_atualizadas=1,
                ),
                mensagem_erro=None,
            )

        return ResultadoMutacao(
            id_carga=id_carga,
            id_requisicao=id_requisicao,
            codigo_execucao=codigo_execucao,
            sk_contrato=sk_contrato,
        )

    @staticmethod
    def _sincronizar_pontes(
        uow: UnidadeDeTrabalho,
        vinculos: _Vinculos,
        sks: Mapping[ChaveNatural, int],
        sk_contrato: int,
        id_carga: int,
    ) -> int:
        origem = OrigemDado.CADASTRO.value
        abertas = 0
        if vinculos.credores is not None:
            abertas += uow.fatos.sincronizar_ponte(
                "b_contrato_credor",
                [
                    {
                        "sk_contrato": sk_contrato,
                        "sk_credor": _sk(sks, credor),
                        "cod_origem_dado": origem,
                        "id_carga": id_carga,
                    }
                    for credor in vinculos.credores
                ],
                id_carga=id_carga,
                colunas_grupo=("sk_contrato", "cod_origem_dado"),
                grupos=[{"sk_contrato": sk_contrato, "cod_origem_dado": origem}],
            )
        if vinculos.dotacoes is not None:
            abertas += uow.fatos.sincronizar_ponte(
                "b_contrato_dotacao",
                [
                    {
                        "sk_contrato": sk_contrato,
                        "sk_dotacao": _sk(sks, dotacao),
                        "percentual_alocacao": percentual,
                        "valor_alocado": valor,
                        "cod_origem_dado": origem,
                        "id_carga": id_carga,
                    }
                    for dotacao, percentual, valor in vinculos.dotacoes
                ],
                id_carga=id_carga,
                colunas_grupo=("sk_contrato", "cod_origem_dado"),
                grupos=[{"sk_contrato": sk_contrato, "cod_origem_dado": origem}],
            )
        if vinculos.coordenacoes is not None:
            abertas += uow.fatos.sincronizar_ponte(
                "b_contrato_coordenacao",
                [
                    {
                        "sk_contrato": sk_contrato,
                        "sk_coordenacao": _sk(sks, coordenacao),
                        "id_carga": id_carga,
                    }
                    for coordenacao in vinculos.coordenacoes
                ],
                id_carga=id_carga,
                colunas_grupo=("sk_contrato",),
                grupos=[{"sk_contrato": sk_contrato}],
            )
        return abertas


def nk_contrato(comando: ComandoCadastroContrato) -> str:
    """``nk_contrato`` gravado em ``d_contrato`` para o comando.

    O repositório lê o ano do contrato no prefixo ``AAAA|`` da chave (o mesmo formato de
    ``chave_contrato``). Um ``nk_contrato`` que já começa com o ano do contrato e ``|`` é usado
    como veio; os demais ganham o prefixo ``f"{ano_contrato}|"``. A regra é determinística: o
    mesmo comando sempre cai na mesma linha.
    """
    prefixo = f"{comando.ano_contrato}|"
    nk = comando.nk_contrato.strip()
    return nk if nk.startswith(prefixo) else f"{prefixo}{nk}"


def _iso(valor: date | None) -> str | None:
    return None if valor is None else valor.isoformat()


def _sk(sks: Mapping[ChaveNatural, int], chave: ChaveNatural) -> int:
    sk = sks.get(chave)
    if sk is None:
        raise ErroIntegridadeInterna(f"A chave {chave!r} não foi resolvida.")
    return sk
