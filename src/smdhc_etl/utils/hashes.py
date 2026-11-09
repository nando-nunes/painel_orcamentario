"""JSON canônico, SHA-512 e HMAC.

``json_canonico`` (UTF-8, chaves ordenadas, sem espaços, Decimal em notação fixa, sem NaN),
``sha512_hex``, ``hash_parametros``, ``hash_payload``, ``hash_registro`` e ``hash_atributos``
(todos devolvem ``HashSha512``) e ``hmac_documento`` (HMAC-SHA512 para ``hash_cpf_portador``).
"""
