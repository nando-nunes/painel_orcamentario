"""API HTTP de leitura do dashboard (FastAPI), escutando em 127.0.0.1."""

from smdhc_etl.api.app import create_app

__all__ = ["create_app"]
