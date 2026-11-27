"""Pilha ASGI no Python em uso: FastAPI, Starlette, anyio e o TestClient sobre httpx2.

Com ``filterwarnings = ["error"]`` no ``pyproject.toml``, qualquer aviso da pilha falha o teste,
inclusive o ``StarletteDeprecationWarning`` que o TestClient emite quando roda sobre o ``httpx``.
"""

import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
import httpx2
from fastapi import FastAPI
from fastapi.testclient import TestClient


def _criar_app(eventos: list[str]) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        eventos.append("inicio")
        yield
        eventos.append("fim")

    app = FastAPI(lifespan=lifespan)

    @app.get("/sincrona")
    def sincrona() -> dict[str, int]:
        return {"thread": threading.get_ident()}

    @app.get("/assincrona")
    async def assincrona() -> dict[str, int]:
        return {"thread": threading.get_ident()}

    return app


def test_testclient_usa_httpx2() -> None:
    assert issubclass(TestClient, httpx2.Client)
    assert not issubclass(TestClient, httpx.Client)


def test_rotas_def_e_async_def_com_lifespan() -> None:
    eventos: list[str] = []
    with TestClient(_criar_app(eventos)) as cliente:
        assert eventos == ["inicio"]
        sincrona = cliente.get("/sincrona")
        assincrona = cliente.get("/assincrona")
    assert eventos == ["inicio", "fim"]
    assert (sincrona.status_code, assincrona.status_code) == (200, 200)
    # A rota def roda numa thread de trabalho do anyio (to_thread.run_sync) e a async def roda no
    # laço de eventos do portal (start_blocking_portal); nenhuma roda na thread do teste.
    threads = {threading.get_ident(), sincrona.json()["thread"], assincrona.json()["thread"]}
    assert len(threads) == 3
