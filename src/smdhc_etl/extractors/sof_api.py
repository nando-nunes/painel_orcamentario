"""``ClienteSofApi``: cliente HTTP da API-SOF v4.

GET paginado por ``numPagina`` até ``qtdPaginas``, JSON lido com ``parse_float=Decimal``, token
só no header (nunca em log nem em ``url_sem_credencial``), 3 tentativas com backoff e limite de
requisições por segundo.
"""
