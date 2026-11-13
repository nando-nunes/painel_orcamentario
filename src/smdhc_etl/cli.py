"""CLI ``smdhc-etl`` (argparse): ``carregar``, ``status``, ``verificar-banco`` e ``api servir``.

Códigos de saída:

- ``0`` (``CODIGO_SUCESSO``): carga concluída com ``SUCESSO``, comando concluído ou ``--help``.
- ``1`` (``CODIGO_ERRO``): carga concluída com ``ERRO``, falha de execução (configuração, banco,
  arquivo, API-SOF) ou ``verificar-banco`` com alguma conferência reprovada.
- ``2`` (``CODIGO_USO_INVALIDO``): erro de sintaxe ou validação de argumentos na linha de comando
  (ex.: ``--mes 13``, ``--ano 1999``, endpoint inválido, data inválida, arquivo do PAINEL sem
  endpoint reconhecível).
- ``3`` (``CODIGO_PARCIAL``): carga concluída com ``PARCIAL`` (linhas rejeitadas ou páginas com
  erro após tentativas).

O resumo de cada carga (``id_carga``, status, contagens e mensagens) sai em ``stdout``; erros saem
em ``stderr``.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Callable, Sequence
from datetime import date
from pathlib import Path
from typing import Any, Final

import uvicorn
from pydantic import ValidationError

from smdhc_etl.bootstrap import ContextoEtl, criar_contexto_etl
from smdhc_etl.config import carregar_configuracao
from smdhc_etl.domain.catalogo import ESPECIFICACOES, Endpoint
from smdhc_etl.domain.enums import FinalidadeRequisicao, OrigemDado, StatusCarga
from smdhc_etl.domain.modelos import ResumoCarga
from smdhc_etl.domain.tipos import Competencia
from smdhc_etl.errors import ErroCarga, ErroSmdhc
from smdhc_etl.extractors.painel_csv import inferir_endpoint
from smdhc_etl.pipelines.base import PedidoCarga
from smdhc_etl.pipelines.orquestrador import PIPELINES

__all__ = [
    "CODIGO_ERRO",
    "CODIGO_PARCIAL",
    "CODIGO_SUCESSO",
    "CODIGO_USO_INVALIDO",
    "FACTORY_APP",
    "construir_parser",
    "main",
]

CODIGO_SUCESSO: Final = 0
CODIGO_ERRO: Final = 1
CODIGO_USO_INVALIDO: Final = 2
CODIGO_PARCIAL: Final = 3

FACTORY_APP: Final = "smdhc_etl.api.app:create_app"
"""Caminho da factory FastAPI passada ao ``uvicorn`` sem importar ``smdhc_etl.api``."""

_ENDPOINTS_PAINEL: Final[dict[str, Endpoint]] = {
    ep.value: ep for ep in PIPELINES if ESPECIFICACOES[ep].origem is OrigemDado.PAINEL
}
_ENDPOINTS_SOF: Final[dict[str, Endpoint]] = {
    ep.value: ep for ep in PIPELINES if ESPECIFICACOES[ep].origem is OrigemDado.SOF_API
}
_SUFIXOS_ARQUIVO_PAINEL: Final[tuple[tuple[str, Endpoint], ...]] = (
    ("dotacoes", Endpoint.PAINEL_DOTACOES),
    ("reservas", Endpoint.PAINEL_RESERVAS),
    ("empenhos", Endpoint.PAINEL_EMPENHOS),
    ("liquidacoes", Endpoint.PAINEL_LIQUIDACOES),
)


def _validar_ano(valor: str) -> int:
    try:
        ano = int(valor)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"ano inválido: {valor!r}") from exc
    if not (2003 <= ano <= 2100):
        raise argparse.ArgumentTypeError(f"ano fora do intervalo permitido (2003 a 2100): {ano}")
    return ano


def _validar_mes(valor: str) -> int:
    try:
        mes = int(valor)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"mês inválido: {valor!r}") from exc
    if not (1 <= mes <= 12):
        raise argparse.ArgumentTypeError(f"mês fora do intervalo permitido (1 a 12): {mes}")
    return mes


def _validar_inteiro_positivo(valor: str) -> int:
    try:
        numero = int(valor)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"inteiro inválido: {valor!r}") from exc
    if numero < 1:
        raise argparse.ArgumentTypeError(f"o valor deve ser >= 1: {numero}")
    return numero


def _validar_porta(valor: str) -> int:
    try:
        porta = int(valor)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"porta inválida: {valor!r}") from exc
    if not (1 <= porta <= 65535):
        raise argparse.ArgumentTypeError(f"porta fora do intervalo permitido (1 a 65535): {porta}")
    return porta


def _validar_data_iso(valor: str) -> date:
    try:
        data = date.fromisoformat(valor)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"data inválida {valor!r}; esperado formato AAAA-MM-DD"
        ) from exc
    if not (2003 <= data.year <= 2100):
        raise argparse.ArgumentTypeError(
            f"ano da data fora do intervalo permitido (2003 a 2100): {data.year}"
        )
    return data


def _validar_finalidade(valor: str) -> FinalidadeRequisicao:
    try:
        return FinalidadeRequisicao(valor.upper())
    except ValueError as exc:
        opcoes = ", ".join(f.value for f in FinalidadeRequisicao)
        raise argparse.ArgumentTypeError(
            f"finalidade inválida {valor!r}; escolha entre: {opcoes}"
        ) from exc


def _validar_endpoint_painel(valor: str) -> Endpoint:
    ep = _ENDPOINTS_PAINEL.get(valor)
    if ep is None:
        opcoes = ", ".join(_ENDPOINTS_PAINEL)
        raise argparse.ArgumentTypeError(
            f"endpoint do PAINEL inválido {valor!r}; escolha entre: {opcoes}"
        )
    return ep


def _validar_endpoint_sof(valor: str) -> Endpoint:
    ep = _ENDPOINTS_SOF.get(valor)
    if ep is None:
        opcoes = ", ".join(_ENDPOINTS_SOF)
        raise argparse.ArgumentTypeError(
            f"endpoint da API-SOF inválido {valor!r}; escolha entre: {opcoes}"
        )
    return ep


def construir_parser() -> argparse.ArgumentParser:
    """Constrói o ``ArgumentParser`` completo do comando ``smdhc-etl``."""
    parser = argparse.ArgumentParser(
        prog="smdhc-etl",
        description="ETL do DW SMDHC (SOF e API-SOF v4) e servidor da API de leitura.",
    )
    subparsers = parser.add_subparsers(dest="comando", required=True)

    # Subcomando: carregar {painel,sof,competencia}
    parser_carregar = subparsers.add_parser(
        "carregar",
        help="Executa cargas de dados do PAINEL, da API-SOF ou de uma competência inteira.",
        description="Executa cargas no DW SMDHC a partir dos CSVs do PAINEL ou da API-SOF v4.",
    )
    sub_carregar = parser_carregar.add_subparsers(dest="fonte_carga", required=True)

    parser_painel = sub_carregar.add_parser(
        "painel",
        help="Carrega um arquivo CSV do PAINEL Orçamentário.",
        description=(
            "Carrega um arquivo CSV do PAINEL (dotações, reservas, empenhos, liquidações)."
        ),
    )
    parser_painel.add_argument(
        "arquivo",
        type=Path,
        metavar="ARQUIVO",
        help="Caminho para o arquivo CSV do PAINEL.",
    )
    parser_painel.add_argument(
        "--endpoint",
        type=_validar_endpoint_painel,
        default=None,
        help="Código do endpoint PAINEL (inferido do nome do arquivo quando omitido).",
    )
    parser_painel.add_argument(
        "--data-extracao",
        dest="data_extracao",
        type=_validar_data_iso,
        default=None,
        metavar="AAAA-MM-DD",
        help="Data de extração do arquivo no formato AAAA-MM-DD.",
    )
    parser_painel.add_argument(
        "--finalidade",
        type=_validar_finalidade,
        default=FinalidadeRequisicao.PUBLICACAO,
        help="Finalidade da carga (PUBLICACAO, DIAGNOSTICO ou REPROCESSAMENTO).",
    )

    parser_sof = sub_carregar.add_parser(
        "sof",
        help="Carrega um endpoint específico da API-SOF v4.",
        description="Executa a extração, transformação e carga de um endpoint da API-SOF v4.",
    )
    parser_sof.add_argument(
        "--endpoint",
        required=True,
        type=_validar_endpoint_sof,
        help="Código do endpoint da API-SOF v4 em escopo.",
    )
    parser_sof.add_argument(
        "--ano",
        required=True,
        type=_validar_ano,
        help="Ano de exercício/referência (2003 a 2100).",
    )
    parser_sof.add_argument(
        "--mes",
        required=False,
        type=_validar_mes,
        default=None,
        help="Mês de referência (1 a 12).",
    )
    parser_sof.add_argument(
        "--finalidade",
        type=_validar_finalidade,
        default=FinalidadeRequisicao.PUBLICACAO,
        help="Finalidade da carga (PUBLICACAO, DIAGNOSTICO ou REPROCESSAMENTO).",
    )

    parser_competencia = sub_carregar.add_parser(
        "competencia",
        help="Executa todas as fases de ORDEM_EXECUCAO para uma competência.",
        description="Executa a carga completa da competência nas 4 ondas de ORDEM_EXECUCAO.",
    )
    parser_competencia.add_argument(
        "--ano",
        required=True,
        type=_validar_ano,
        help="Ano da competência (2003 a 2100).",
    )
    parser_competencia.add_argument(
        "--mes",
        required=True,
        type=_validar_mes,
        help="Mês da competência (1 a 12).",
    )
    parser_competencia.add_argument(
        "--diretorio-painel",
        dest="diretorio_painel",
        type=Path,
        default=None,
        help="Diretório onde estão os 4 arquivos CSV do PAINEL.",
    )
    parser_competencia.add_argument(
        "--finalidade",
        type=_validar_finalidade,
        default=FinalidadeRequisicao.PUBLICACAO,
        help="Finalidade das cargas (PUBLICACAO, DIAGNOSTICO ou REPROCESSAMENTO).",
    )

    # Subcomando: status
    parser_status = subparsers.add_parser(
        "status",
        help="Consulta vw_qualidade_carga para inspecionar cargas recentes ou uma específica.",
        description="Lê dw_smdhc.vw_qualidade_carga para exibir o status das cargas.",
    )
    parser_status.add_argument(
        "--id-carga",
        dest="id_carga",
        type=_validar_inteiro_positivo,
        default=None,
        help="Identificador específico da carga (id_carga).",
    )
    parser_status.add_argument(
        "--ultimas",
        type=_validar_inteiro_positivo,
        default=10,
        help="Quantidade de cargas mais recentes a listar (padrão: 10).",
    )

    # Subcomando: verificar-banco
    subparsers.add_parser(
        "verificar-banco",
        help="Verifica somente leitura os endpoints, views, membros -1 e permissões do banco.",
        description=(
            "Confere os 31 endpoints, as 22 views de api_smdhc, os 30 membros -1 e as permissões."
        ),
    )

    # Subcomando: api servir
    parser_api = subparsers.add_parser(
        "api",
        help="Comandos do servidor HTTP local da API de leitura.",
        description="Gerencia a API HTTP FastAPI de leitura do dashboard.",
    )
    sub_api = parser_api.add_subparsers(dest="acao_api", required=True)
    parser_servir = sub_api.add_parser(
        "servir",
        help="Inicia o servidor uvicorn usando a factory smdhc_etl.api.app:create_app.",
        description="Sobe o servidor HTTP local com uvicorn em modo factory.",
    )
    parser_servir.add_argument(
        "--host",
        type=str,
        default=None,
        help="Endereço de escuta (padrão: SMDHC_API_HOST ou 127.0.0.1).",
    )
    parser_servir.add_argument(
        "--porta",
        type=_validar_porta,
        default=None,
        help="Porta TCP de escuta (padrão: SMDHC_API_PORTA ou 8000).",
    )

    return parser


def _resolver_endpoint_painel(
    caminho: Path, endpoint_informado: Endpoint | None
) -> Endpoint | None:
    """Resolve o ``Endpoint`` do arquivo do PAINEL: ``--endpoint``, o nome exato ou o sufixo.

    Devolve ``None`` quando o nome do arquivo não identifica nenhum dos quatro CSVs em escopo.
    """
    if endpoint_informado is not None:
        return endpoint_informado
    try:
        endpoint = inferir_endpoint(caminho)
    except ErroCarga:
        nome_limpo = re.sub(r"\s*\(\d+\)$", "", caminho.stem.lower())
        for sufixo, ep in _SUFIXOS_ARQUIVO_PAINEL:
            if sufixo in nome_limpo:
                return ep
        return None
    return endpoint if endpoint.value in _ENDPOINTS_PAINEL else None


def _imprimir(dados: Any) -> None:
    """Escreve ``dados`` em ``stdout`` como JSON legível (datas e decimais como texto)."""
    print(json.dumps(dados, ensure_ascii=False, indent=2, default=str))


def _imprimir_resumo(resumo: ResumoCarga) -> None:
    _imprimir(resumo.model_dump(mode="json"))


def _codigo_saida_resumo(resumo: ResumoCarga) -> int:
    """Traduz ``ResumoCarga.status`` para o código de saída da CLI (0, 1 ou 3)."""
    if resumo.status is StatusCarga.SUCESSO:
        return CODIGO_SUCESSO
    if resumo.status is StatusCarga.PARCIAL:
        return CODIGO_PARCIAL
    return CODIGO_ERRO


def _executar_carregar(args: argparse.Namespace, contexto: ContextoEtl) -> int:
    if args.fonte_carga == "painel":
        endpoint = _resolver_endpoint_painel(args.arquivo, args.endpoint)
        if endpoint is None:
            print(
                f"erro: não foi possível identificar o CSV do PAINEL de {args.arquivo.name!r}; "
                "informe --endpoint.",
                file=sys.stderr,
            )
            return CODIGO_USO_INVALIDO
        competencia = (
            Competencia(ano=args.data_extracao.year, mes=args.data_extracao.month)
            if args.data_extracao is not None
            else None
        )
        pedido = PedidoCarga(
            endpoint=endpoint,
            competencia=competencia,
            arquivo=args.arquivo,
            data_extracao=args.data_extracao,
            finalidade=args.finalidade,
        )
        resumo = contexto.executar_pedido(pedido)
        _imprimir_resumo(resumo)
        return _codigo_saida_resumo(resumo)

    if args.fonte_carga == "sof":
        endpoint = args.endpoint
        espec = ESPECIFICACOES[endpoint]
        if espec.chave_mes is not None and args.mes is None:
            print(
                f"erro: o endpoint {endpoint.value!r} exige o parâmetro --mes.",
                file=sys.stderr,
            )
            return CODIGO_USO_INVALIDO
        mes = args.mes if args.mes is not None else 1
        competencia = Competencia(ano=args.ano, mes=mes)
        pedido = PedidoCarga(
            endpoint=endpoint,
            competencia=competencia,
            finalidade=args.finalidade,
        )
        resumo = contexto.executar_pedido(pedido)
        _imprimir_resumo(resumo)
        return _codigo_saida_resumo(resumo)

    if args.fonte_carga == "competencia":
        competencia = Competencia(ano=args.ano, mes=args.mes)
        resumos = contexto.carregar_competencia(
            competencia,
            diretorio_painel=args.diretorio_painel,
            finalidade=args.finalidade,
        )
        _imprimir([r.model_dump(mode="json") for r in resumos])
        codigos = [_codigo_saida_resumo(r) for r in resumos]
        if CODIGO_ERRO in codigos:
            return CODIGO_ERRO
        if CODIGO_PARCIAL in codigos:
            return CODIGO_PARCIAL
        return CODIGO_SUCESSO

    return CODIGO_USO_INVALIDO


def main(
    argv: Sequence[str] | None = None,
    *,
    fabrica_contexto: Callable[[], ContextoEtl] | None = None,
) -> int:
    """Ponto de entrada da CLI ``smdhc-etl``.

    Args:
        argv: lista de argumentos (usa ``sys.argv[1:]`` quando ``None``).
        fabrica_contexto: fábrica opcional de ``ContextoEtl`` para injeção em testes.

    Returns:
        Código de saída (``0``, ``1``, ``2`` ou ``3``).
    """
    parser = construir_parser()
    try:
        args = parser.parse_args(list(argv) if argv is not None else None)
    except SystemExit as exc:
        if exc.code in (0, None):
            return CODIGO_SUCESSO
        return CODIGO_USO_INVALIDO

    if args.comando == "api" and args.acao_api == "servir":
        cfg = carregar_configuracao()
        host = args.host if args.host is not None else cfg.api_host
        porta = args.porta if args.porta is not None else cfg.api_porta
        uvicorn.run(FACTORY_APP, host=host, port=porta, factory=True)
        return CODIGO_SUCESSO

    criar_ctx = fabrica_contexto if fabrica_contexto is not None else criar_contexto_etl
    contexto: ContextoEtl | None = None
    try:
        contexto = criar_ctx()
        if args.comando == "carregar":
            return _executar_carregar(args, contexto)
        if args.comando == "status":
            linhas = contexto.consultar_status(id_carga=args.id_carga, ultimas=args.ultimas)
            _imprimir(linhas)
            if args.id_carga is not None and not linhas:
                print(f"smdhc-etl: carga {args.id_carga} não encontrada.", file=sys.stderr)
                return CODIGO_ERRO
            return CODIGO_SUCESSO
        if args.comando == "verificar-banco":
            verificacao = contexto.verificar_banco()
            _imprimir(verificacao)
            return CODIGO_SUCESSO if verificacao.get("ok") else CODIGO_ERRO
        return CODIGO_USO_INVALIDO
    except ValidationError as exc:
        print(f"smdhc-etl: parâmetros inválidos: {exc}", file=sys.stderr)
        return CODIGO_USO_INVALIDO
    except ErroSmdhc as exc:
        print(f"smdhc-etl: erro: {exc}", file=sys.stderr)
        return CODIGO_ERRO
    finally:
        if contexto is not None:
            contexto.fechar()


if __name__ == "__main__":
    raise SystemExit(main())
