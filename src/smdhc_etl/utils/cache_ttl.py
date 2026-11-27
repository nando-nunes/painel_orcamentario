"""Caches em memória com validade (TTL), sem I/O e sem dependência do domínio.

- ``CacheTtl``: guarda um único valor caro de calcular. Carrega na primeira chamada e de novo
  depois do TTL. Só uma thread carrega por vez; quem chega durante uma recarga recebe o valor
  antigo, sem esperar. Uma falha na carga nunca é guardada e nunca apaga o valor anterior.
- ``CacheLruTtl``: até ``maximo`` entradas, expulsa a menos usada, cada entrada com validade
  ``ttl_s``.

Os dois aceitam um ``relogio`` injetável (padrão ``time.monotonic``), para os testes não
dependerem de ``sleep``.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Hashable
from dataclasses import dataclass

_log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class _Guardado[T]:
    """Valor publicado e o instante da carga, trocados juntos numa só atribuição."""

    conteudo: T
    carregado_em: float


class CacheTtl[T]:
    """Um único valor. Carrega na primeira chamada e de novo depois do TTL."""

    def __init__(
        self,
        carregar: Callable[[], T],
        *,
        ttl_s: float,
        relogio: Callable[[], float] = time.monotonic,
    ) -> None:
        if ttl_s <= 0:
            raise ValueError("ttl_s deve ser maior que zero")
        self._carregar = carregar
        self._ttl_s = ttl_s
        self._relogio = relogio
        self._trava = threading.Lock()
        self._guardado: _Guardado[T] | None = None

    def obter(self) -> T:
        """Devolve o valor vigente, carregando ou recarregando quando preciso.

        - Valor dentro do TTL: devolve sem trava.
        - Sem valor: todas as threads esperam a mesma carga única.
        - Valor vencido: uma thread recarrega; as demais devolvem o valor antigo sem esperar.
        - Falha na carga: propaga o erro se não há valor anterior; havendo, mantém o anterior.
        """
        guardado = self._guardado  # leitura atômica da referência
        if guardado is not None and self._relogio() - guardado.carregado_em < self._ttl_s:
            return guardado.conteudo

        if guardado is None:
            with self._trava:
                return self._carregar_se_preciso(manter_antigo_em_erro=False)

        if self._trava.acquire(blocking=False):
            try:
                return self._carregar_se_preciso(manter_antigo_em_erro=True)
            finally:
                self._trava.release()
        return guardado.conteudo

    def invalidar(self) -> None:
        """Descarta o valor; a próxima chamada recarrega."""
        with self._trava:
            self._guardado = None

    @property
    def idade_s(self) -> float | None:
        """Segundos desde a última carga bem-sucedida; ``None`` sem valor."""
        guardado = self._guardado
        if guardado is None:
            return None
        return self._relogio() - guardado.carregado_em

    def _carregar_se_preciso(self, *, manter_antigo_em_erro: bool) -> T:
        """Executa a carga com a trava já adquirida pelo chamador."""
        atual = self._guardado
        if atual is not None and self._relogio() - atual.carregado_em < self._ttl_s:
            return atual.conteudo  # outra thread acabou de carregar
        try:
            novo = self._carregar()
        except Exception:
            if manter_antigo_em_erro and atual is not None:
                _log.warning("recarga do cache falhou; mantendo o valor anterior", exc_info=True)
                return atual.conteudo
            raise  # nada é guardado; a próxima chamada tenta de novo
        self._guardado = _Guardado(novo, self._relogio())
        return novo


class CacheLruTtl[K: Hashable, V]:
    """Até ``maximo`` entradas; expulsa a menos usada. Cada entrada vale ``ttl_s``."""

    def __init__(
        self,
        *,
        maximo: int,
        ttl_s: float,
        relogio: Callable[[], float] = time.monotonic,
    ) -> None:
        if maximo < 1:
            raise ValueError("maximo deve ser pelo menos 1")
        if ttl_s <= 0:
            raise ValueError("ttl_s deve ser maior que zero")
        self._maximo = maximo
        self._ttl_s = ttl_s
        self._relogio = relogio
        self._trava = threading.Lock()
        # chave -> (valor, instante em que a entrada vence); a ordem é da menos à mais usada
        self._entradas: OrderedDict[K, tuple[V, float]] = OrderedDict()

    def obter(self, chave: K) -> V | None:
        """Devolve o valor vigente da chave, ou ``None`` se ausente ou vencido.

        Entrada vencida é removida. Um acerto marca a entrada como a mais usada.
        """
        with self._trava:
            entrada = self._entradas.get(chave)
            if entrada is None:
                return None
            valor, vence_em = entrada
            if self._relogio() >= vence_em:
                del self._entradas[chave]
                return None
            self._entradas.move_to_end(chave)
            return valor

    def guardar(self, chave: K, valor: V) -> None:
        """Guarda o valor com validade renovada; ao exceder ``maximo``, expulsa a menos usada."""
        with self._trava:
            self._entradas[chave] = (valor, self._relogio() + self._ttl_s)
            self._entradas.move_to_end(chave)
            while len(self._entradas) > self._maximo:
                self._entradas.popitem(last=False)

    def __len__(self) -> int:
        with self._trava:
            return len(self._entradas)
