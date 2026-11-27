"""Conferência SOMENTE LEITURA da tela Processo SEI contra o banco real (``api_smdhc``).

Usa o serviço de verdade (``ServicoDashboardPadrao`` com ``RepositorioProcessosPsycopg`` e o pool
de leitura do ``.env``). Só executa ``SELECT`` nas views ``api_smdhc``: nenhuma escrita, DDL ou
alteração de dados, e o pool força ``default_transaction_read_only=on``.

Autorização e saída
-------------------
- Só roda quando pedido de forma explícita com ``-m integracao`` (por exemplo
  ``.venv/bin/pytest -m integracao tests/integracao/test_dashboard_processos_banco.py -s``). Sem
  isso (``pytest`` puro, ``-m "not integracao"``), os testes são pulados.
- Sem ``.env`` utilizável (credencial de leitura), os testes são pulados com o motivo.
- Imprime só contagens e tempos. Nunca nomes, CPFs, CNPJs, números de processo nem segredos.

Contagens medidas em 24 e 25/11/2026 (design.md, "Medições"): 44.083 linhas em
``vw_empenho_atual``, 3.154 processos de 16 dígitos e 514 empenhos "sem processo". As contagens
mudam a cada carga do ETL. Por isso as constantes ``ESPERADO_*`` valem como referência, e os
testes de contagem aceitam a variação documentada em ``TOLERANCIA_CARGA`` (fração das linhas).
Se a diferença passar disso, o teste reprova e mostra os números reais, em vez de relaxar a
conferência sem aviso.

Tempos: a carga fria do catálogo leva cerca de 7 a 8 s (``vw_empenho_atual`` com 25 colunas, mais
a máscara de LGPD e o índice). O teto aceito é ``LIMITE_CARGA_FRIA_S``, abaixo do
``statement_timeout`` de 30 s. Com o cache aquecido, a busca (chamada ao serviço, sem HTTP)
precisa responder em menos de ``LIMITE_BUSCA_QUENTE_S`` em cada uma de 20 repetições.
"""

from __future__ import annotations

import re
import statistics
import time
from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Final

import pytest

from smdhc_etl.config import Configuracao, carregar_configuracao
from smdhc_etl.db.pools import PoolConexoes, criar_pool_leitura
from smdhc_etl.db.repositorios.dashboard import (
    RepositorioDashboardPsycopg,
    RepositorioProcessosPsycopg,
)
from smdhc_etl.errors import ErroConfiguracao
from smdhc_etl.services.dashboard import (
    ConsultaDetalheProcesso,
    ConsultaProcessos,
    ErroProcessoNaoEncontrado,
    ServicoDashboardPadrao,
)
from smdhc_etl.services.dashboard_processos import (
    SEM_PROCESSO,
    CatalogoProcessos,
    RespostaProcessoSei,
    formatar_numero_sei,
)
from smdhc_etl.utils.lgpd import cpf_valido

pytestmark = pytest.mark.integracao

ESPERADO_PROCESSOS: Final = 3154
ESPERADO_SEM_PROCESSO: Final = 514
ESPERADO_LINHAS: Final = 44083
TOLERANCIA_CARGA: Final = 0.02
"""Variação aceita nas contagens entre a medição de 24/11/2026 e uma carga nova do ETL."""

PROCESSO_PEQUENO: Final = "6074202300004302"
TOTAL_EMPENHADO_PEQUENO: Final = "113260.08"
ESPERADO_EMPENHOS_MAIOR: Final = 19129
PROCESSO_RENAVAM: Final = "6074202100033970"
NUMERO_RENAVAM: Final = "00593729072"

LIMITE_CARGA_FRIA_S: Final = 20.0
LIMITE_BUSCA_QUENTE_S: Final = 1.0
LIMITE_DETALHE_GRANDE_S: Final = 30.0
REPETICOES_BUSCA: Final = 20
BUSCAS_NA_VARREDURA: Final = 60
DETALHES_NA_VARREDURA: Final = 40
SEGUNDOS_PARA_CONECTAR: Final = 15

_NUMERO_DE_11_DIGITOS: Final = re.compile(r"(?<!\d)(?:\d{3}\.\d{3}\.\d{3}-\d{2}|\d{11})(?!\d)")
_DINHEIRO: Final = re.compile(r"^-?\d+\.\d{2}$")
_PALAVRA: Final = re.compile(r"[^\W\d_]{4,}")


@dataclass(frozen=True)
class _Ambiente:
    cfg: Configuracao
    pool: PoolConexoes
    servico: ServicoDashboardPadrao
    catalogo: CatalogoProcessos
    carga_fria_s: float


def _exigir_autorizacao(config: pytest.Config) -> None:
    expressao = str(config.getoption("markexpr") or "")
    if "integracao" not in expressao or "not integracao" in expressao:
        pytest.skip("conferência no banco real: rode com -m integracao (somente leitura)")


@pytest.fixture(scope="module")
def ambiente(request: pytest.FixtureRequest) -> Iterator[_Ambiente]:
    """Abre o pool de leitura e mede a carga fria do catálogo (a primeira chamada ao serviço)."""
    _exigir_autorizacao(request.config)
    try:
        cfg = carregar_configuracao()
        cfg.credenciais_leitura()
        cfg.host_banco()
        cfg.nome_banco()
    except ErroConfiguracao as erro:
        pytest.skip(f"sem .env utilizável para o login de leitura: {erro}")
    pool = criar_pool_leitura(cfg)
    try:
        pool.open(wait=True, timeout=SEGUNDOS_PARA_CONECTAR)
    except Exception:
        pool.close()
        pytest.fail(
            f"Não foi possível conectar com o login de leitura em {SEGUNDOS_PARA_CONECTAR}s.",
            pytrace=False,
        )
    servico = ServicoDashboardPadrao(
        RepositorioDashboardPsycopg(pool),
        RepositorioProcessosPsycopg(pool),
        ttl_cache_s=cfg.dashboard_cache_ttl_s,
    )
    try:
        inicio = time.perf_counter()
        servico.buscar_processos(ConsultaProcessos(q=None, limite=1))
        carga_fria_s = time.perf_counter() - inicio
        catalogo = servico._obter_catalogo()  # snapshot já em cache: sem nova carga
        yield _Ambiente(
            cfg=cfg, pool=pool, servico=servico, catalogo=catalogo, carga_fria_s=carga_fria_s
        )
    finally:
        pool.close()


# ---------------------------------------------------------------------------
# Auxiliares
# ---------------------------------------------------------------------------


def _varrer_textos(valor: Any, caminho: str = "") -> Iterator[tuple[str, str]]:
    """Percorre um JSON e devolve ``(caminho, texto)`` de cada string que não é dinheiro."""
    if isinstance(valor, str):
        if not _DINHEIRO.match(valor):
            yield caminho, valor
    elif isinstance(valor, dict):
        for chave, filho in valor.items():
            yield from _varrer_textos(filho, f"{caminho}.{chave}" if caminho else str(chave))
    elif isinstance(valor, list):
        for indice, filho in enumerate(valor):
            yield from _varrer_textos(filho, f"{caminho}[{indice}]")


def _cpfs_validos_em(dados: dict[str, Any]) -> list[str]:
    """Caminhos (sem os valores) com CPF válido. O ``objeto`` de contrato fica de fora."""
    achados: list[str] = []
    for caminho, texto in _varrer_textos(dados):
        if re.fullmatch(r"contratos\.itens\[\d+\]\.objeto", caminho):
            continue
        achados.extend(
            caminho for m in _NUMERO_DE_11_DIGITOS.finditer(texto) if cpf_valido(m.group())
        )
    return achados


def _json(resposta: Any) -> dict[str, Any]:
    dados: dict[str, Any] = resposta.model_dump(mode="json")
    return dados


def _espalhados[T](itens: tuple[T, ...], quantidade: int) -> list[T]:
    """``quantidade`` itens espaçados de forma regular, sem depender de aleatoriedade."""
    passo = max(1, len(itens) // quantidade)
    return list(itens[::passo][:quantidade])


def _maior_palavra(texto: str | None) -> str | None:
    palavras = _PALAVRA.findall(texto or "")
    return max(palavras, key=len) if palavras else None


def _detalhar(amb: _Ambiente, cod: str, ano: int | None = None) -> RespostaProcessoSei:
    return amb.servico.obter_processo(ConsultaDetalheProcesso(cod_processo=cod, ano_empenho=ano))


# ---------------------------------------------------------------------------
# Catálogo e desempenho
# ---------------------------------------------------------------------------


def test_carga_fria_do_catalogo_e_contagens(ambiente: _Ambiente) -> None:
    catalogo = ambiente.catalogo
    linhas = catalogo.total_empenhos + catalogo.empenhos_sem_processo
    print(
        f"\n[catalogo] carga fria: {ambiente.carga_fria_s:.2f} s (limite {LIMITE_CARGA_FRIA_S} s)"
    )
    print(
        f"[catalogo] total_processos={catalogo.total_processos} "
        f"empenhos_sem_processo={catalogo.empenhos_sem_processo} "
        f"total_empenhos={catalogo.total_empenhos} soma={linhas} "
        f"(medição de 24/11/2026: {ESPERADO_PROCESSOS}, {ESPERADO_SEM_PROCESSO}, "
        f"{ESPERADO_LINHAS - ESPERADO_SEM_PROCESSO}, {ESPERADO_LINHAS})"
    )
    assert ambiente.carga_fria_s < LIMITE_CARGA_FRIA_S
    assert catalogo.total_processos == len(catalogo.linhas_por_processo) == len(catalogo.indice)
    assert abs(linhas - ESPERADO_LINHAS) <= ESPERADO_LINHAS * TOLERANCIA_CARGA, linhas
    assert (
        abs(catalogo.total_processos - ESPERADO_PROCESSOS) <= ESPERADO_PROCESSOS * TOLERANCIA_CARGA
    ), catalogo.total_processos
    assert (
        abs(catalogo.empenhos_sem_processo - ESPERADO_SEM_PROCESSO)
        <= ESPERADO_SEM_PROCESSO * TOLERANCIA_CARGA
    ), catalogo.empenhos_sem_processo
    assert all(linha.cod_processo == SEM_PROCESSO for linha in catalogo.linhas_sem_processo)
    resposta = ambiente.servico.buscar_processos(ConsultaProcessos(q=None, limite=1))
    assert resposta.catalogo.total_processos == catalogo.total_processos
    assert resposta.catalogo.empenhos_sem_processo == catalogo.empenhos_sem_processo
    assert resposta.catalogo.total_empenhos == catalogo.total_empenhos


def test_busca_com_cache_aquecido_responde_em_menos_de_1_s(ambiente: _Ambiente) -> None:
    indice = ambiente.catalogo.indice
    p_numero = indice[len(indice) // 3]
    p_credor = next(p for p in indice if _maior_palavra(p.credor_exibicao))
    p_objeto = next(p for p in indice if _maior_palavra(p.objeto))
    palavra_credor = _maior_palavra(p_credor.credor_exibicao)
    palavra_objeto = _maior_palavra(p_objeto.objeto)
    assert palavra_credor is not None and palavra_objeto is not None
    tipos: list[tuple[str, str | None]] = [
        ("numero_formatado", formatar_numero_sei(p_numero.cod_processo)),
        ("so_digitos", p_numero.cod_processo),
        ("credor", palavra_credor),
        ("objeto", palavra_objeto),
        ("vazia", None),
    ]
    tempos: list[float] = []
    por_tipo: dict[str, list[float]] = {nome: [] for nome, _ in tipos}
    for repeticao in range(REPETICOES_BUSCA):
        nome, q = tipos[repeticao % len(tipos)]
        inicio = time.perf_counter()
        resposta = ambiente.servico.buscar_processos(ConsultaProcessos(q=q, limite=8))
        decorrido = time.perf_counter() - inicio
        tempos.append(decorrido)
        por_tipo[nome].append(decorrido)
        assert resposta.total >= len(resposta.itens) >= 1, nome
    resumo = ", ".join(f"{nome}={max(v) * 1000:.1f} ms" for nome, v in por_tipo.items())
    print(
        f"\n[busca quente] {REPETICOES_BUSCA} repetições: "
        f"máximo={max(tempos) * 1000:.1f} ms, mediana={statistics.median(tempos) * 1000:.1f} ms "
        f"(limite {LIMITE_BUSCA_QUENTE_S * 1000:.0f} ms)"
    )
    print(f"[busca quente] máximo por tipo: {resumo}")
    assert max(tempos) < LIMITE_BUSCA_QUENTE_S


def test_sentinela_sem_processo_nao_aparece_na_busca_nem_no_detalhe(ambiente: _Ambiente) -> None:
    """``000000000000`` (12 dígitos) é recusado pela rota (422); com 16 zeros, o detalhe é 404."""
    assert SEM_PROCESSO not in ambiente.catalogo.linhas_por_processo
    assert all(p.cod_processo != SEM_PROCESSO for p in ambiente.catalogo.indice)
    with pytest.raises(ErroProcessoNaoEncontrado):
        _detalhar(ambiente, "0" * 16)
    resposta = ambiente.servico.buscar_processos(ConsultaProcessos(q=SEM_PROCESSO, limite=50))
    print(f"\n[sentinela] itens na busca pelo valor sentinela={len(resposta.itens)}")
    assert all(item.cod_processo != SEM_PROCESSO for item in resposta.itens)


# ---------------------------------------------------------------------------
# Detalhes
# ---------------------------------------------------------------------------


def test_detalhe_do_processo_pequeno_bate_com_a_medicao(ambiente: _Ambiente) -> None:
    inicio = time.perf_counter()
    det = _detalhar(ambiente, PROCESSO_PEQUENO)
    decorrido = time.perf_counter() - inicio
    contratos = det.contratos
    print(
        f"\n[detalhe pequeno] {decorrido:.2f} s; empenhos={det.empenhos.total} "
        f"ano_selecionado={det.ano_selecionado} anos={len(det.processo.anos_empenho)} "
        f"contratos={contratos.total} reservas={det.reservas.total} "
        f"liquidacoes={det.liquidacoes.total} compromissos={det.compromissos_a_pagar.total}"
    )
    print(
        f"[detalhe pequeno] total_empenhado={det.resumo.total_empenhado} "
        f"valor_contrato={det.resumo.valor_contrato}"
    )
    assert det.resumo.total_empenhado == TOTAL_EMPENHADO_PEQUENO
    assert contratos.disponivel and contratos.total >= 1
    assert det.resumo.valor_contrato == det.resumo.total_empenhado
    assert all(
        s.disponivel
        for s in (det.reservas, det.liquidacoes, det.compromissos_a_pagar, det.contratos)
    )


def test_detalhe_do_maior_processo_trunca_secoes_sem_estourar_o_timeout(
    ambiente: _Ambiente,
) -> None:
    """O ano mais recente do maior processo tem poucos empenhos; o teste usa o ano mais pesado."""
    cod, linhas = max(ambiente.catalogo.linhas_por_processo.items(), key=lambda kv: len(kv[1]))
    por_ano: dict[int, int] = {}
    for linha in linhas:
        por_ano[linha.ano_empenho] = por_ano.get(linha.ano_empenho, 0) + 1
    ano_pesado = max(por_ano, key=lambda ano: por_ano[ano])
    print(
        f"\n[maior processo] empenhos={len(linhas)} (medição: {ESPERADO_EMPENHOS_MAIOR}) "
        f"empenhos por ano={sorted(por_ano.items())} ano_pesado={ano_pesado}"
    )
    assert abs(len(linhas) - ESPERADO_EMPENHOS_MAIOR) <= ESPERADO_EMPENHOS_MAIOR * TOLERANCIA_CARGA
    for ano in sorted(por_ano):
        inicio = time.perf_counter()
        det = _detalhar(ambiente, cod, ano)
        decorrido = time.perf_counter() - inicio
        print(
            f"[maior processo] ano {ano}: {decorrido:.2f} s; "
            f"empenhos_do_ano={det.empenhos.total} itens_empenhos={len(det.empenhos.itens)}; "
            f"liquidacoes total={det.liquidacoes.total} itens={len(det.liquidacoes.itens)} "
            f"truncado={det.liquidacoes.truncado}; "
            f"compromissos total={det.compromissos_a_pagar.total} "
            f"itens={len(det.compromissos_a_pagar.itens)} "
            f"truncado={det.compromissos_a_pagar.truncado}; "
            f"contratos total={det.contratos.total} truncado={det.contratos.truncado}; "
            f"reservas={det.reservas.total}"
        )
        assert decorrido < LIMITE_DETALHE_GRANDE_S
        for secao in (det.liquidacoes, det.compromissos_a_pagar, det.reservas, det.contratos):
            assert secao.disponivel, secao.motivo_indisponivel
        if ano == ano_pesado:
            assert det.liquidacoes.truncado is True
            assert det.compromissos_a_pagar.truncado is True


def test_contrato_com_renavam_sai_com_o_objeto_original(ambiente: _Ambiente) -> None:
    with ambiente.pool.connection() as conn:
        linhas = conn.execute(
            "SELECT nk_contrato, objeto FROM api_smdhc.vw_contrato_atual "
            "WHERE cod_processo = %s AND objeto LIKE %s",
            (PROCESSO_RENAVAM, f"%{NUMERO_RENAVAM}%"),
        ).fetchall()
        conn.rollback()
    assert len(linhas) >= 1, "contrato com Renavam não encontrado na view"
    originais = {str(nk): str(objeto) for nk, objeto in linhas}

    det = _detalhar(ambiente, PROCESSO_RENAVAM)
    saidos = {c.nk_contrato: c.objeto for c in det.contratos.itens}
    print(
        f"\n[renavam] contratos com o trecho na view={len(originais)} "
        f"contratos no detalhe={len(det.contratos.itens)} (total {det.contratos.total})"
    )
    assert det.contratos.disponivel
    for nk, original in originais.items():
        assert nk in saidos, "o contrato com Renavam não veio no detalhe"
        assert saidos[nk] == original
        assert NUMERO_RENAVAM in original
        assert "[CPF protegido]" not in original
    assert all("[CPF protegido]" not in (c.objeto or "") for c in det.contratos.itens)


# ---------------------------------------------------------------------------
# LGPD: nenhum CPF válido em 100 respostas
# ---------------------------------------------------------------------------


def test_nenhum_cpf_valido_em_100_respostas_de_busca_e_detalhe(ambiente: _Ambiente) -> None:
    indice = ambiente.catalogo.indice
    amostra = _espalhados(indice, max(BUSCAS_NA_VARREDURA, DETALHES_NA_VARREDURA))

    achados: list[str] = []
    buscas = 0
    for posicao in range(BUSCAS_NA_VARREDURA):
        p = amostra[posicao % len(amostra)]
        tipo = posicao % 4
        palavra_credor = _maior_palavra(p.credor_exibicao)
        palavra_objeto = _maior_palavra(p.objeto)
        if tipo == 0:
            q: str | None = formatar_numero_sei(p.cod_processo)
        elif tipo == 1:
            q = p.cod_processo
        elif tipo == 2:
            q = palavra_credor or p.cod_processo
        else:
            q = palavra_objeto or palavra_credor or p.cod_processo
        resposta = ambiente.servico.buscar_processos(ConsultaProcessos(q=q, limite=50))
        buscas += 1
        achados.extend(f"busca:{c}" for c in _cpfs_validos_em(_json(resposta)))

    detalhes = 0
    secoes_indisponiveis = 0
    inicio = time.perf_counter()
    for p in amostra[:DETALHES_NA_VARREDURA]:
        det = _detalhar(ambiente, p.cod_processo)
        detalhes += 1
        secoes_indisponiveis += sum(
            not s.disponivel
            for s in (det.reservas, det.liquidacoes, det.compromissos_a_pagar, det.contratos)
        )
        achados.extend(f"detalhe:{c}" for c in _cpfs_validos_em(_json(det)))
    print(
        f"\n[lgpd] respostas varridas: buscas={buscas} detalhes={detalhes} "
        f"(total {buscas + detalhes}) em {time.perf_counter() - inicio:.1f} s nos detalhes; "
        f"seções indisponíveis={secoes_indisponiveis}; CPFs válidos encontrados={len(achados)}"
    )
    if achados:
        print(f"[lgpd] caminhos com CPF válido: {sorted(set(achados))}")
    assert buscas + detalhes >= 100
    assert achados == []


def test_busca_pelos_digitos_de_um_cpf_do_banco_nao_acha_credor(ambiente: _Ambiente) -> None:
    """CPF no fim do nome de MEI (``credor_exibicao`` da view) não pode virar chave de busca."""
    with ambiente.pool.connection() as conn:
        linhas = conn.execute(
            "SELECT DISTINCT credor_exibicao FROM api_smdhc.vw_empenho_atual "
            "WHERE credor_exibicao ~ '[0-9]{11}' LIMIT 200"
        ).fetchall()
        conn.rollback()
    cpfs = sorted(
        {
            m.group()
            for (nome,) in linhas
            for m in _NUMERO_DE_11_DIGITOS.finditer(str(nome))
            if cpf_valido(m.group())
        }
    )[:30]
    print(f"\n[lgpd] nomes com 11 dígitos lidos={len(linhas)} CPFs válidos testados={len(cpfs)}")
    com_credor = 0
    for cpf in cpfs:
        resposta = ambiente.servico.buscar_processos(ConsultaProcessos(q=cpf, limite=50))
        com_credor += sum(1 for item in resposta.itens if item.correspondencia == "credor")
        dados = _json(resposta)
        assert dados["consulta"] == cpf  # a resposta repete o que o usuário digitou
        dados["consulta"] = None
        assert _cpfs_validos_em(dados) == []
    print(f"[lgpd] itens por credor encontrados pela busca com CPF={com_credor}")
    assert com_credor == 0


def test_dinheiro_do_resumo_e_texto_com_duas_casas(ambiente: _Ambiente) -> None:
    det = _detalhar(ambiente, PROCESSO_PEQUENO)
    campos = (
        det.resumo.total_empenhado,
        det.resumo.empenhado_liquido,
        det.resumo.liquidado,
        det.resumo.pago,
        det.resumo.saldo_a_pagar,
    )
    assert all(_DINHEIRO.match(c) for c in campos)
    assert Decimal(det.resumo.saldo_a_pagar) == Decimal(det.resumo.empenhado_liquido) - Decimal(
        det.resumo.pago
    )
