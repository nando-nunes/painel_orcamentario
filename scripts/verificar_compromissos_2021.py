#!/usr/bin/env python3
"""Verificação 1 de ``compromissosPagar`` (2021): varredura somente leitura por ``anoEmpenho=2021``.

Consulta ``GET /CompromissosPagar?anoEmpenho=2021`` (sem filtro de empenho) em todas as páginas
da Prefeitura, conta os compromissos pertencentes aos órgãos do escopo (``SMDHC_ESCOPO_ORGAOS``)
e compara com o que já está carregado em ``dw_smdhc.d_compromisso_pagar``.

Somente leitura: não grava nada no banco de dados.

Uso:
    .venv/bin/python scripts/verificar_compromissos_2021.py
    .venv/bin/python scripts/verificar_compromissos_2021.py --ano 2021 --concorrencia 8
    .venv/bin/python scripts/verificar_compromissos_2021.py --max-paginas 20
"""

from __future__ import annotations

import argparse
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

import httpx

from smdhc_etl.config import carregar_configuracao
from smdhc_etl.db.pools import criar_pool_escrita


class _RateLimiter:
    def __init__(self, req_por_segundo: float) -> None:
        self._intervalo = 1.0 / max(0.1, req_por_segundo)
        self._lock = threading.Lock()
        self._ultimo: float | None = None

    def aguardar(self) -> None:
        with self._lock:
            agora = time.monotonic()
            if self._ultimo is not None:
                espera = self._intervalo - (agora - self._ultimo)
                if espera > 0:
                    time.sleep(espera)
            self._ultimo = time.monotonic()


def _codigo_orgao(valor: Any) -> str:
    if valor is None:
        return ""
    texto = str(valor).strip()
    return texto.zfill(2) if texto.isdigit() and len(texto) <= 2 else texto


def _buscar_pagina(
    cliente: httpx.Client,
    limiter: _RateLimiter,
    *,
    url: str,
    headers: dict[str, str],
    ano: int,
    pagina: int,
    max_tentativas: int,
) -> tuple[int, dict[str, Any]]:
    params = {"anoEmpenho": str(ano), "numPagina": str(pagina)}
    ultimo_erro: Exception | None = None
    for tentativa in range(1, max_tentativas + 1):
        limiter.aguardar()
        try:
            resp = cliente.get(url, params=params, headers=headers)
        except httpx.RequestError as exc:
            ultimo_erro = exc
            if tentativa < max_tentativas:
                time.sleep(2 ** (tentativa - 1))
                continue
            raise
        if resp.status_code in (408, 429) or 500 <= resp.status_code <= 599:
            if tentativa < max_tentativas:
                time.sleep(2 ** (tentativa - 1))
                continue
            resp.raise_for_status()
        resp.raise_for_status()
        return pagina, resp.json()
    raise RuntimeError(f"Falha na página {pagina}") from ultimo_erro


def _extrair_lista(payload: dict[str, Any]) -> list[dict[str, Any]]:
    for chave in ("lstCompromisso", "lstCompromissosPagar"):
        valor = payload.get(chave)
        if isinstance(valor, list):
            return valor
    for chave, valor in payload.items():
        if chave.casefold() != "metadados" and isinstance(valor, list):
            return valor
    return []


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Conta compromissosPagar de um ano na API-SOF para os órgãos do escopo."
    )
    parser.add_argument(
        "--ano", type=int, default=2021, help="anoEmpenho a consultar (padrão: 2021)"
    )
    parser.add_argument(
        "--concorrencia", type=int, default=8, help="Requisições simultâneas (padrão: 8)"
    )
    parser.add_argument(
        "--req-por-segundo", type=float, default=8.0, help="Taxa máxima req/s (padrão: 8)"
    )
    parser.add_argument(
        "--timeout", type=float, default=60.0, help="Timeout por página em s (padrão: 60)"
    )
    parser.add_argument(
        "--max-tentativas", type=int, default=4, help="Tentativas por página (padrão: 4)"
    )
    parser.add_argument(
        "--max-paginas",
        type=int,
        default=None,
        help="Limita a quantidade de páginas consultadas (útil para teste rápido).",
    )
    args = parser.parse_args()

    cfg = carregar_configuracao()
    orgaos_escopo = {_codigo_orgao(o) for o in cfg.escopo_orgaos}
    url = f"{cfg.sof_api_base_url}/CompromissosPagar"
    headers = {"Authorization": f"Bearer {cfg.token_sof()}", "Accept": "application/json"}
    limiter = _RateLimiter(args.req_por_segundo)

    print(
        f"Consultando {url}?anoEmpenho={args.ano} "
        f"(órgãos={sorted(orgaos_escopo)}, concorrência={args.concorrencia}, "
        f"req/s={args.req_por_segundo}, timeout={args.timeout}s)...",
        flush=True,
    )

    inicio = time.monotonic()
    total_prefeitura = 0
    total_escopo = 0
    por_orgao: Counter[str] = Counter()
    por_tipo_doc: Counter[str] = Counter()
    empenhos_api: set[tuple[str, int]] = set()
    paginas_erro: list[tuple[int, str]] = []

    def contabilizar(payload: dict[str, Any]) -> None:
        nonlocal total_prefeitura, total_escopo
        itens = _extrair_lista(payload)
        total_prefeitura += len(itens)
        for item in itens:
            orgao = _codigo_orgao(item.get("codigoOrgao"))
            if orgao not in orgaos_escopo:
                continue
            total_escopo += 1
            por_orgao[orgao] += 1
            por_tipo_doc[str(item.get("tipoDocumento") or "(sem tipo)")] += 1
            num_emp = item.get("numeroEmpenho")
            if num_emp is not None and str(num_emp).strip().isdigit():
                empenhos_api.add((orgao, int(str(num_emp).strip())))

    with httpx.Client(
        timeout=args.timeout,
        limits=httpx.Limits(
            max_connections=max(20, args.concorrencia * 2),
            max_keepalive_connections=max(10, args.concorrencia),
        ),
    ) as cliente:
        _, p1 = _buscar_pagina(
            cliente,
            limiter,
            url=url,
            headers=headers,
            ano=args.ano,
            pagina=1,
            max_tentativas=args.max_tentativas,
        )
        metadados = p1.get("metadados") or {}
        qtd_paginas = int(metadados.get("qtdPaginas") or 0)
        limite_paginas = min(qtd_paginas, args.max_paginas) if args.max_paginas else qtd_paginas
        print(
            f"Página 1 OK: status={metadados.get('status')!r}, qtdPaginas={qtd_paginas} "
            f"(consultando até {limite_paginas}).",
            flush=True,
        )
        contabilizar(p1)

        concluidas = 1
        if limite_paginas > 1:
            with ThreadPoolExecutor(max_workers=args.concorrencia) as pool:
                futuros = {
                    pool.submit(
                        _buscar_pagina,
                        cliente,
                        limiter,
                        url=url,
                        headers=headers,
                        ano=args.ano,
                        pagina=pag,
                        max_tentativas=args.max_tentativas,
                    ): pag
                    for pag in range(2, limite_paginas + 1)
                }
                for futuro in as_completed(futuros):
                    pag = futuros[futuro]
                    try:
                        _, dados = futuro.result()
                        contabilizar(dados)
                    except Exception as exc:
                        paginas_erro.append((pag, f"{type(exc).__name__}: {exc}"))
                    concluidas += 1
                    if concluidas % 200 == 0 or concluidas == limite_paginas:
                        decorrido = time.monotonic() - inicio
                        print(
                            f"Progresso: {concluidas}/{limite_paginas} páginas em {decorrido:.1f}s "
                            f"(escopo={total_escopo}, erros={len(paginas_erro)})",
                            flush=True,
                        )

    # Compara com o que já existe no banco para o mesmo anoEmpenho.
    empenhos_banco: set[tuple[str, int]] = set()
    total_banco = 0
    with (
        criar_pool_escrita(cfg) as pool_db,
        pool_db.connection() as conn,
        conn.cursor() as cur,
    ):
        cur.execute(
            """
            SELECT COUNT(*), COUNT(DISTINCT dc.sk_empenho)
            FROM dw_smdhc.d_compromisso_pagar dc
            WHERE dc.ano_empenho = %s
            """,
            (args.ano,),
        )
        row = cur.fetchone()
        total_banco = int(row[0]) if row else 0

        cur.execute(
            """
            SELECT DISTINCT o.cod_orgao, e.cod_empenho
            FROM dw_smdhc.d_compromisso_pagar dc
            JOIN dw_smdhc.d_orgao o ON o.sk_orgao = dc.sk_orgao
            JOIN dw_smdhc.d_empenho e ON e.sk_empenho = dc.sk_empenho
            WHERE dc.ano_empenho = %s
            """,
            (args.ano,),
        )
        empenhos_banco = {(_codigo_orgao(r[0]), int(r[1])) for r in cur.fetchall()}

    duracao = time.monotonic() - inicio
    print("\n===== RESUMO VERIFICAÇÃO 1 (CompromissosPagar) =====")
    print(f"Ano consultado:              {args.ano}")
    print(f"Páginas consultadas:         {concluidas}/{qtd_paginas} (erros: {len(paginas_erro)})")
    print(f"Tempo total:                 {duracao:.1f}s")
    print(f"Total Prefeitura (API):      {total_prefeitura}")
    print(f"Total nos 4 órgãos (API):    {total_escopo}")
    print(f"Total já no DW (banco):      {total_banco}")
    print(f"Empenhos distintos (API):    {len(empenhos_api)}")
    print(f"Empenhos distintos (banco):  {len(empenhos_banco)}")
    print(f"Empenhos na API fora do DW:  {len(empenhos_api - empenhos_banco)}")
    print("Por órgão (API):", dict(sorted(por_orgao.items())))
    print("Por tipoDocumento (API):", dict(por_tipo_doc.most_common()))
    if paginas_erro:
        print("Primeiras páginas com erro:", paginas_erro[:10])
    return 1 if paginas_erro else 0


if __name__ == "__main__":
    sys.exit(main())
