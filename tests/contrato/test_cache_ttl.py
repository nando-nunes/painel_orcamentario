"""Contrato de ``utils/cache_ttl.py``, sem banco e sem ``sleep`` para o TTL.

- ``CacheTtl``: validade medida por um relógio falso; carga única sob chamadas concorrentes
  (Property 9: uma carga por vez), coordenada com ``threading.Barrier`` e ``threading.Event``.
- Falha na carga e na recarga (Property 10: falha não envenena o cache).
"""

from __future__ import annotations

import logging
import threading
from concurrent.futures import Future, ThreadPoolExecutor, as_completed

import pytest
from hypothesis import given
from hypothesis import strategies as st

from smdhc_etl.utils.cache_ttl import CacheLruTtl, CacheTtl

THREADS = 20
ESPERA_S = 10.0  # teto de segurança contra travamento; só estoura se houver defeito
JANELA_S = 0.05  # tempo dado às demais threads para chegarem à trava durante a carga


class RelogioFalso:
    """Relógio controlado pelo teste."""

    def __init__(self) -> None:
        self.agora = 0.0

    def __call__(self) -> float:
        return self.agora


class Carregador:
    """Registra cada chamada e devolve um objeto novo a cada carga.

    Com ``bloquear=True``, a carga avisa que começou (``entrou``) e só termina depois de
    ``liberar``, para que o teste observe o que as outras threads fazem durante a carga.
    """

    def __init__(self, *, bloquear: bool = False) -> None:
        self._trava = threading.Lock()
        self.bloquear = bloquear
        self.valores: list[object] = []
        self.entrou = threading.Event()
        self.liberar = threading.Event()

    @property
    def chamadas(self) -> int:
        with self._trava:
            return len(self.valores)

    def __call__(self) -> object:
        valor = object()
        with self._trava:
            self.valores.append(valor)
        if self.bloquear:
            self.entrou.set()
            assert self.liberar.wait(ESPERA_S), "carga não foi liberada pelo teste"
        return valor


def _disparar(
    pool: ThreadPoolExecutor, cache: CacheTtl[object], *, quantidade: int = THREADS
) -> list[Future[object]]:
    """Inicia ``quantidade`` threads que chamam ``obter`` ao mesmo tempo (barreira)."""
    barreira = threading.Barrier(quantidade)

    def tarefa() -> object:
        barreira.wait(ESPERA_S)
        return cache.obter()

    return [pool.submit(tarefa) for _ in range(quantidade)]


def test_cache_frio_com_threads_concorrentes_carrega_uma_vez() -> None:
    """Cache frio: 20 threads esperam a mesma carga e recebem o mesmo objeto."""
    carregador = Carregador(bloquear=True)
    cache = CacheTtl(carregador, ttl_s=60.0, relogio=RelogioFalso())
    with ThreadPoolExecutor(max_workers=THREADS) as pool:
        futuros = _disparar(pool, cache)
        try:
            assert carregador.entrou.wait(ESPERA_S)
            # dá tempo às outras 19 threads de chegarem à trava; se não houvesse trava, cada uma
            # chamaria ``carregar`` nesta janela. O resultado não depende da janela: depois da
            # carga, o valor guardado é servido sem nova chamada.
            threading.Event().wait(JANELA_S)
        finally:
            carregador.liberar.set()
        resultados = [f.result(timeout=ESPERA_S) for f in futuros]

    assert carregador.chamadas == 1
    assert len(resultados) == THREADS
    assert all(r is carregador.valores[0] for r in resultados)


def test_snapshot_vigente_nao_chama_carregar() -> None:
    """Dentro do TTL, nenhuma das 20 threads chama ``carregar`` de novo."""
    relogio = RelogioFalso()
    carregador = Carregador()
    cache = CacheTtl(carregador, ttl_s=10.0, relogio=relogio)
    inicial = cache.obter()
    assert carregador.chamadas == 1

    relogio.agora = 9.999  # um instante antes de vencer
    with ThreadPoolExecutor(max_workers=THREADS) as pool:
        resultados = [f.result(timeout=ESPERA_S) for f in _disparar(pool, cache)]

    assert carregador.chamadas == 1
    assert all(r is inicial for r in resultados)


def test_ttl_vence_exatamente_no_limite() -> None:
    """Com ``agora - carregado_em < ttl`` vigente: no instante do TTL o valor já venceu."""
    relogio = RelogioFalso()
    carregador = Carregador()
    cache = CacheTtl(carregador, ttl_s=10.0, relogio=relogio)

    primeiro = cache.obter()
    relogio.agora = 9.999
    assert cache.obter() is primeiro
    assert carregador.chamadas == 1

    relogio.agora = 10.0
    segundo = cache.obter()
    assert segundo is not primeiro
    assert carregador.chamadas == 2

    # a validade conta a partir da recarga, não da primeira carga
    relogio.agora = 19.999
    assert cache.obter() is segundo
    assert carregador.chamadas == 2


def test_snapshot_vencido_recarrega_uma_vez_e_as_demais_recebem_o_antigo_sem_esperar() -> None:
    """Depois do TTL, uma thread recarrega e as outras 19 devolvem o antigo enquanto ela carrega."""
    relogio = RelogioFalso()
    carregador = Carregador()
    cache = CacheTtl(carregador, ttl_s=10.0, relogio=relogio)
    antigo = cache.obter()
    assert carregador.chamadas == 1

    carregador.bloquear = True  # a recarga fica parada até o teste liberar
    relogio.agora = 11.0
    with ThreadPoolExecutor(max_workers=THREADS) as pool:
        futuros = _disparar(pool, cache)
        try:
            assert carregador.entrou.wait(ESPERA_S)

            # com a recarga ainda travada, 19 threads precisam terminar: não esperam a carga
            completas = as_completed(futuros, timeout=ESPERA_S)
            terminadas = [next(completas) for _ in range(THREADS - 1)]
            assert all(f.result() is antigo for f in terminadas)
            assert carregador.chamadas == 2
        finally:
            carregador.liberar.set()  # em caso de falha, não deixa o pool preso
        novo = carregador.valores[1]
        pendente = [f for f in futuros if f not in terminadas]
        assert len(pendente) == 1
        assert pendente[0].result(timeout=ESPERA_S) is novo

    assert novo is not antigo
    assert carregador.chamadas == 2
    assert cache.obter() is novo  # depois da recarga, todos veem o valor novo
    assert carregador.chamadas == 2


class ErroDeCarga(Exception):
    """Falha simulada da fonte (banco fora, ``statement_timeout``)."""


class CarregadorInstavel:
    """Carregador cujo resultado de cada chamada vem de uma fila de desfechos.

    ``True`` devolve um objeto novo; ``False`` levanta ``ErroDeCarga``. Cada chamada consome um
    desfecho, então o teste controla qual carga falha e conta todas as tentativas.
    """

    def __init__(self, desfechos: list[bool]) -> None:
        self._trava = threading.Lock()
        self._desfechos = list(desfechos)
        self.chamadas = 0
        self.valores: list[object] = []

    def __call__(self) -> object:
        with self._trava:
            self.chamadas += 1
            ok = self._desfechos.pop(0)
            if not ok:
                raise ErroDeCarga("fonte indisponível")
            valor = object()
            self.valores.append(valor)
            return valor


def test_falha_na_carga_inicial_propaga_e_nao_e_guardada() -> None:
    """Sem snapshot, a falha sobe ao chamador; a chamada seguinte tenta de novo e guarda o valor."""
    carregador = CarregadorInstavel([False, False, True])
    cache = CacheTtl(carregador, ttl_s=60.0, relogio=RelogioFalso())

    for tentativa in (1, 2):
        with pytest.raises(ErroDeCarga):
            cache.obter()
        assert carregador.chamadas == tentativa
        assert cache.idade_s is None  # nenhum valor nem erro foi guardado

    valor = cache.obter()
    assert carregador.chamadas == 3
    assert valor is carregador.valores[0]
    assert cache.idade_s == 0.0

    # recuperado: agora o valor vigente é servido sem nova carga
    assert cache.obter() is valor
    assert carregador.chamadas == 3


def test_falha_na_carga_inicial_nao_trava_as_threads_seguintes() -> None:
    """A trava é liberada quando a carga falha: a chamada seguinte não fica presa."""
    carregador = CarregadorInstavel([False, True])
    cache = CacheTtl(carregador, ttl_s=60.0, relogio=RelogioFalso())

    with pytest.raises(ErroDeCarga):
        cache.obter()
    with ThreadPoolExecutor(max_workers=1) as pool:
        valor = pool.submit(cache.obter).result(timeout=ESPERA_S)

    assert valor is carregador.valores[0]
    assert carregador.chamadas == 2


def test_falha_na_recarga_mantem_o_snapshot_anterior(caplog: pytest.LogCaptureFixture) -> None:
    """Depois do TTL, a recarga que falha devolve o valor antigo, sem erro e com aviso no log."""
    relogio = RelogioFalso()
    carregador = CarregadorInstavel([True, False])
    cache = CacheTtl(carregador, ttl_s=10.0, relogio=relogio)
    antigo = cache.obter()

    relogio.agora = 11.0
    with caplog.at_level(logging.WARNING, logger="smdhc_etl.utils.cache_ttl"):
        assert cache.obter() is antigo

    assert carregador.chamadas == 2
    assert any(r.levelno == logging.WARNING for r in caplog.records)


def test_falha_na_recarga_nao_renova_a_validade_e_a_proxima_chamada_tenta_de_novo() -> None:
    """O antigo continua vencido após a falha; a chamada seguinte recarrega e troca o snapshot."""
    relogio = RelogioFalso()
    carregador = CarregadorInstavel([True, False, False, True])
    cache = CacheTtl(carregador, ttl_s=10.0, relogio=relogio)
    antigo = cache.obter()

    relogio.agora = 11.0
    assert cache.obter() is antigo
    assert cache.idade_s == 11.0  # a falha não reiniciou a contagem do TTL
    assert cache.obter() is antigo  # nova tentativa, nova falha, mesmo valor antigo
    assert carregador.chamadas == 3

    novo = cache.obter()  # a fonte voltou
    assert carregador.chamadas == 4
    assert novo is carregador.valores[1]
    assert novo is not antigo
    assert cache.idade_s == 0.0
    assert cache.obter() is novo
    assert carregador.chamadas == 4


def test_falha_na_recarga_com_threads_concorrentes_serve_o_antigo_a_todas() -> None:
    """Com a recarga falhando, as 20 threads recebem o antigo e nenhuma recebe erro."""
    relogio = RelogioFalso()
    # o antigo segue vencido após cada falha, então uma thread tardia pode tentar de novo: o
    # número de tentativas varia (de 1 a 20); o que não varia é que ninguém recebe o erro
    carregador = CarregadorInstavel([True] + [False] * THREADS)
    cache = CacheTtl(carregador, ttl_s=10.0, relogio=relogio)
    antigo = cache.obter()

    relogio.agora = 11.0
    with ThreadPoolExecutor(max_workers=THREADS) as pool:
        resultados = [f.result(timeout=ESPERA_S) for f in _disparar(pool, cache)]

    assert len(resultados) == THREADS
    assert all(r is antigo for r in resultados)
    assert 2 <= carregador.chamadas <= 1 + THREADS
    assert cache.idade_s == 11.0


def test_invalidar_depois_de_falha_exige_carga_e_nao_devolve_o_antigo() -> None:
    """Após ``invalidar`` não há mais snapshot anterior: a falha da carga volta a propagar."""
    carregador = CarregadorInstavel([True, False, True])
    cache = CacheTtl(carregador, ttl_s=10.0, relogio=RelogioFalso())
    cache.obter()

    cache.invalidar()
    with pytest.raises(ErroDeCarga):
        cache.obter()
    assert cache.idade_s is None

    assert cache.obter() is carregador.valores[1]


@given(desfechos=st.lists(st.booleans(), min_size=1, max_size=30))
def test_property_10_falha_nao_envenena_o_cache(desfechos: list[bool]) -> None:
    """Para qualquer sequência de cargas, o cache serve o último sucesso e nunca guarda o erro.

    Cada chamada acontece depois do TTL, então toda chamada dispara uma carga e consome um
    desfecho. Modelo de referência: com um sucesso anterior, a falha devolve esse valor; sem
    nenhum, a falha propaga. Um sucesso troca o valor.

    **Validates: Design, Correctness Properties, Property 10**
    """
    relogio = RelogioFalso()
    carregador = CarregadorInstavel(desfechos)
    cache = CacheTtl(carregador, ttl_s=1.0, relogio=relogio)
    ultimo_sucesso: object | None = None

    for ok in desfechos:
        relogio.agora += 2.0  # vence qualquer valor guardado
        if ok:
            ultimo_sucesso = cache.obter()
            assert ultimo_sucesso is carregador.valores[-1]
        elif ultimo_sucesso is None:
            with pytest.raises(ErroDeCarga):
                cache.obter()
            assert cache.idade_s is None
        else:
            assert cache.obter() is ultimo_sucesso

    assert carregador.chamadas == len(desfechos)


LRU_TTL_S = 10.0

# Operações do LRU: guardar uma chave, obter uma chave ou avançar o relógio falso. As chaves vêm
# de um alfabeto pequeno para que haja reuso, expulsão e vencimento com frequência.
_chaves_lru = st.integers(min_value=0, max_value=5)
_operacoes_lru = st.lists(
    st.one_of(
        st.tuples(st.just("guardar"), _chaves_lru),
        st.tuples(st.just("obter"), _chaves_lru),
        st.tuples(st.just("avancar"), st.integers(min_value=0, max_value=12)),
    ),
    max_size=60,
)


@given(maximo=st.integers(min_value=1, max_value=4), operacoes=_operacoes_lru)
def test_property_16_limite_do_lru(maximo: int, operacoes: list[tuple[str, int]]) -> None:
    """Para qualquer sequência de operações, o LRU respeita o limite, a ordem e a validade.

    Modelo de referência: lista de ``(chave, valor, vence_em)`` da menos à mais usada. ``guardar``
    renova a validade e põe a chave no fim; acima de ``maximo``, sai a primeira. ``obter`` de
    chave vencida (``agora >= vence_em``) a remove; de chave vigente, a põe no fim. Uma entrada
    vencida que ninguém consultou continua ocupando lugar até sair por uso ou por expulsão.

    **Validates: Design, Correctness Properties, Property 16**
    """
    relogio = RelogioFalso()
    cache: CacheLruTtl[int, int] = CacheLruTtl(maximo=maximo, ttl_s=LRU_TTL_S, relogio=relogio)
    modelo: list[tuple[int, int, float]] = []
    contador = 0

    for operacao, argumento in operacoes:
        if operacao == "avancar":
            relogio.agora += argumento
        elif operacao == "guardar":
            contador += 1  # valor único por chamada, para distinguir uma versão da outra
            cache.guardar(argumento, contador)
            modelo = [e for e in modelo if e[0] != argumento]
            modelo.append((argumento, contador, relogio.agora + LRU_TTL_S))
            del modelo[: max(0, len(modelo) - maximo)]
        else:
            esperado: int | None = None
            existente = next((e for e in modelo if e[0] == argumento), None)
            if existente is not None:
                modelo.remove(existente)
                if relogio.agora < existente[2]:
                    modelo.append(existente)
                    esperado = existente[1]
            resultado = cache.obter(argumento)
            assert resultado == esperado
            if resultado is not None:
                # nunca devolve entrada vencida
                assert relogio.agora < next(e for e in modelo if e[0] == argumento)[2]

        assert len(cache) <= maximo
        assert len(cache) == len(modelo)


def test_lru_expulsa_a_menos_usada_e_obter_renova_o_uso() -> None:
    """Exemplo fixo: consultar ``a`` salva-o da expulsão; ``b``, a menos usada, sai."""
    cache: CacheLruTtl[str, int] = CacheLruTtl(maximo=2, ttl_s=10.0, relogio=RelogioFalso())
    cache.guardar("a", 1)
    cache.guardar("b", 2)
    assert cache.obter("a") == 1
    cache.guardar("c", 3)

    assert cache.obter("b") is None
    assert cache.obter("a") == 1
    assert cache.obter("c") == 3
    assert len(cache) == 2


def test_lru_entrada_vence_exatamente_no_ttl_e_guardar_renova() -> None:
    """Vigente até um instante antes do TTL; no TTL já vencida; ``guardar`` renova a validade."""
    relogio = RelogioFalso()
    cache: CacheLruTtl[str, int] = CacheLruTtl(maximo=2, ttl_s=10.0, relogio=relogio)
    cache.guardar("a", 1)

    relogio.agora = 9.999
    assert cache.obter("a") == 1
    cache.guardar("a", 2)  # renova: passa a valer até 19.999

    relogio.agora = 10.0
    assert cache.obter("a") == 2
    relogio.agora = 19.999
    assert cache.obter("a") == 2
    relogio.agora = 20.0
    assert cache.obter("a") is None
    assert len(cache) == 0  # a entrada vencida foi removida
