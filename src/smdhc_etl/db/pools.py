"""Pools de conexão (psycopg_pool), criados com ``open=False``.

Escrita: login membro de ``service_role``. Leitura: login membro de ``authenticated``, com
``default_transaction_read_only=on``. A senha vai em ``kwargs``, nunca na string de conexão.
"""
