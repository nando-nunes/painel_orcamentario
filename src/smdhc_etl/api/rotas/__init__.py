"""Rotas HTTP da API. Não importam ``smdhc_etl.db``, ``psycopg`` nem ``sqlalchemy`` diretamente."""

from smdhc_etl.api.rotas import saude, views

__all__ = ["saude", "views"]
