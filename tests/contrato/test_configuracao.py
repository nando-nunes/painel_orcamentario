"""Contrato de ``smdhc_etl.config.Configuracao``: defaults, leitura do ambiente, segredos e erros.

Os testes não dependem da máquina: toda variável ``SMDHC_*`` é removida do ambiente e as
instâncias são criadas com ``_env_file=None`` (ou ``carregar_configuracao()`` dentro de um
diretório temporário sem ``.env``).
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from pydantic import ValidationError

from smdhc_etl.config import Configuracao, carregar_configuracao
from smdhc_etl.errors import ErroConfiguracao

RAIZ = Path(__file__).resolve().parents[2]
ENV_EXEMPLO = RAIZ / ".env.example"

SEGREDOS = {
    "SMDHC_DB_ESCRITA_SENHA": "sentinela-escrita-7f3a91",
    "SMDHC_DB_LEITURA_SENHA": "sentinela-leitura-2c8d04",
    "SMDHC_SOF_API_TOKEN": "sentinela-token-9b1e65",
}


@pytest.fixture(autouse=True)
def _ambiente_limpo(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove as variáveis ``SMDHC_*`` do ambiente real da máquina."""
    for nome in [n for n in os.environ if n.startswith("SMDHC_")]:
        monkeypatch.delenv(nome)


@pytest.fixture
def com_segredos(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """Define os quatro segredos com valores sentinela únicos."""
    for nome, valor in SEGREDOS.items():
        monkeypatch.setenv(nome, valor)
    return SEGREDOS


def _chaves_do_arquivo(caminho: Path) -> list[str]:
    """Chaves ``NOME=`` (não comentadas) de um arquivo ``.env``."""
    return [
        linha.split("=", 1)[0].strip()
        for linha in caminho.read_text(encoding="utf-8").splitlines()
        if linha.strip() and not linha.lstrip().startswith("#") and "=" in linha
    ]


# --- Defaults -------------------------------------------------------------------------------


def test_defaults_batem_com_o_plano() -> None:
    cfg = Configuracao(_env_file=None)

    assert cfg.ambiente == "desenvolvimento"
    assert cfg.fuso == "America/Sao_Paulo"
    assert cfg.db_porta == 5432
    assert cfg.db_sslmode == "disable"
    assert (cfg.db_pool_min, cfg.db_pool_max) == (2, 10)
    assert cfg.db_statement_timeout_ms == 30000
    assert cfg.sof_api_base_url == "https://gateway.apilib.prefeitura.sp.gov.br/sf/sof/v4"
    assert cfg.sof_api_timeout_s == 30
    assert cfg.sof_api_max_tentativas == 3
    assert cfg.sof_api_requisicoes_por_segundo == 5
    assert cfg.sof_api_concorrencia == 4
    assert cfg.escopo_empresa == "01"
    assert cfg.escopo_orgaos == ("08", "34", "78", "90")
    assert cfg.painel_diretorio == Path(".")
    assert (cfg.api_host, cfg.api_porta) == ("127.0.0.1", 8000)
    assert cfg.api_cors_origens == []
    assert cfg.operador_local == "operador-local@prefeitura.sp.gov.br"
    assert cfg.dashboard_cache_ttl_s == 1800


def test_segredos_sao_none_por_default() -> None:
    cfg = Configuracao(_env_file=None)

    assert cfg.db_escrita_senha is None
    assert cfg.db_leitura_senha is None
    assert cfg.sof_api_token is None


def test_dados_de_conexao_nao_tem_padrao_no_codigo() -> None:
    cfg = Configuracao(_env_file=None)

    assert cfg.db_host is None
    assert cfg.db_nome is None
    assert cfg.db_escrita_usuario is None
    assert cfg.db_leitura_usuario is None


@pytest.mark.parametrize(
    ("acessor", "variavel"),
    [
        ("host_banco", "SMDHC_DB_HOST"),
        ("nome_banco", "SMDHC_DB_NOME"),
        ("usuario_escrita", "SMDHC_DB_ESCRITA_USUARIO"),
        ("usuario_leitura", "SMDHC_DB_LEITURA_USUARIO"),
    ],
)
def test_dados_de_conexao_ausentes_levantam_erro_citando_so_o_nome(
    acessor: str, variavel: str
) -> None:
    cfg = Configuracao(_env_file=None)

    with pytest.raises(ErroConfiguracao) as excecao:
        getattr(cfg, acessor)()

    assert variavel in str(excecao.value)


def test_dados_de_conexao_vindos_do_ambiente_sao_devolvidos(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SMDHC_DB_HOST", "banco-ficticio.test")
    monkeypatch.setenv("SMDHC_DB_NOME", "banco_ficticio")
    monkeypatch.setenv("SMDHC_DB_ESCRITA_USUARIO", "usuario_escrita_ficticio")
    monkeypatch.setenv("SMDHC_DB_LEITURA_USUARIO", "usuario_leitura_ficticio")
    cfg = Configuracao(_env_file=None)

    assert cfg.host_banco() == "banco-ficticio.test"
    assert cfg.nome_banco() == "banco_ficticio"
    assert cfg.usuario_escrita() == "usuario_escrita_ficticio"
    assert cfg.usuario_leitura() == "usuario_leitura_ficticio"


# --- Leitura de listas do ambiente ----------------------------------------------------------


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [('["08","34","78","90"]', ("08", "34", "78", "90")), ('["08"]', ("08",))],
)
def test_escopo_orgaos_json_vira_tupla(
    monkeypatch: pytest.MonkeyPatch, valor: str, esperado: tuple[str, ...]
) -> None:
    monkeypatch.setenv("SMDHC_ESCOPO_ORGAOS", valor)

    assert Configuracao(_env_file=None).escopo_orgaos == esperado


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [("[]", []), ('["http://localhost:5173"]', ["http://localhost:5173"])],
)
def test_cors_origens_json_vira_lista(
    monkeypatch: pytest.MonkeyPatch, valor: str, esperado: list[str]
) -> None:
    monkeypatch.setenv("SMDHC_API_CORS_ORIGENS", valor)

    assert Configuracao(_env_file=None).api_cors_origens == esperado


def test_variaveis_escalares_sao_convertidas(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SMDHC_DB_PORTA", "6543")
    monkeypatch.setenv("SMDHC_SOF_API_TIMEOUT_S", "12.5")
    monkeypatch.setenv("SMDHC_PAINEL_DIRETORIO", "/dados/painel")
    monkeypatch.setenv("SMDHC_SOF_API_BASE_URL", "https://exemplo.test/sof/v4/")

    cfg = Configuracao(_env_file=None)

    assert cfg.db_porta == 6543
    assert cfg.sof_api_timeout_s == 12.5
    assert cfg.painel_diretorio == Path("/dados/painel")
    assert cfg.sof_api_base_url == "https://exemplo.test/sof/v4"


# --- Segredos não vazam ---------------------------------------------------------------------


def test_segredos_nao_aparecem_em_nenhuma_saida(com_segredos: dict[str, str]) -> None:
    cfg = Configuracao(_env_file=None)
    saidas = {
        "repr": repr(cfg),
        "str": str(cfg),
        "model_dump": str(cfg.model_dump()),
        "model_dump_json_mode": str(cfg.model_dump(mode="json")),
        "model_dump_json": cfg.model_dump_json(),
    }

    for nome_saida, texto in saidas.items():
        for nome_segredo, valor in com_segredos.items():
            assert valor not in texto, f"{nome_segredo} vazou em {nome_saida}"


def test_segredos_aparecem_mascarados_na_saida(com_segredos: dict[str, str]) -> None:
    assert "**********" in repr(Configuracao(_env_file=None))


# --- Credenciais exigidas sob demanda -------------------------------------------------------


def _acessores(cfg: Configuracao) -> dict[str, object]:
    return {
        "SMDHC_DB_ESCRITA_SENHA": cfg.credenciais_escrita,
        "SMDHC_DB_LEITURA_SENHA": cfg.credenciais_leitura,
        "SMDHC_SOF_API_TOKEN": cfg.token_sof,
    }


@pytest.mark.parametrize("variavel", list(SEGREDOS))
def test_sem_senhas_instancia_mas_acessor_levanta_erro_configuracao(variavel: str) -> None:
    cfg = Configuracao(_env_file=None)

    with pytest.raises(ErroConfiguracao) as excecao:
        _acessores(cfg)[variavel]()  # type: ignore[operator]

    assert variavel in str(excecao.value)


def test_mensagem_de_credencial_ausente_nao_contem_segredos(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Só a escrita está definida; a mensagem da leitura não pode citar o valor da escrita.
    monkeypatch.setenv("SMDHC_DB_ESCRITA_SENHA", SEGREDOS["SMDHC_DB_ESCRITA_SENHA"])
    cfg = Configuracao(_env_file=None)

    with pytest.raises(ErroConfiguracao) as excecao:
        cfg.credenciais_leitura()

    assert SEGREDOS["SMDHC_DB_ESCRITA_SENHA"] not in str(excecao.value)


def test_com_senhas_devolve_os_valores(
    com_segredos: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SMDHC_DB_ESCRITA_USUARIO", "usuario_escrita_ficticio")
    monkeypatch.setenv("SMDHC_DB_LEITURA_USUARIO", "usuario_leitura_ficticio")
    cfg = Configuracao(_env_file=None)

    assert cfg.credenciais_escrita() == (
        "usuario_escrita_ficticio",
        com_segredos["SMDHC_DB_ESCRITA_SENHA"],
    )
    assert cfg.credenciais_leitura() == (
        "usuario_leitura_ficticio",
        com_segredos["SMDHC_DB_LEITURA_SENHA"],
    )
    assert cfg.token_sof() == com_segredos["SMDHC_SOF_API_TOKEN"]


def test_senha_vazia_conta_como_ausente(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SMDHC_DB_ESCRITA_SENHA", "")
    cfg = Configuracao(_env_file=None)

    assert cfg.db_escrita_senha is None
    with pytest.raises(ErroConfiguracao, match="SMDHC_DB_ESCRITA_SENHA"):
        cfg.credenciais_escrita()


def test_segredo_vazio_passado_ao_construtor_conta_como_ausente() -> None:
    cfg = Configuracao(_env_file=None, sof_api_token="")

    assert cfg.sof_api_token is None


# --- .env.example ---------------------------------------------------------------------------


def test_env_example_tem_exatamente_os_campos_de_configuracao() -> None:
    esperadas = {f"SMDHC_{campo.upper()}" for campo in Configuracao.model_fields}
    chaves = _chaves_do_arquivo(ENV_EXEMPLO)

    assert len(chaves) == len(set(chaves)), "chave repetida no .env.example"
    assert set(chaves) == esperadas


def test_env_example_documenta_o_diretorio_da_ec2_so_em_comentario() -> None:
    linhas = ENV_EXEMPLO.read_text(encoding="utf-8").splitlines()
    assert "SMDHC_PAINEL_DIRETORIO=." in linhas
    assert any(linha.startswith("#") and "/home/ubuntu" in linha for linha in linhas), (
        "o /home/ubuntu deve estar documentado em comentário"
    )
    assert not any(not linha.startswith("#") and "/home/ubuntu" in linha for linha in linhas)


def test_env_example_carregado_reproduz_os_defaults() -> None:
    do_arquivo = Configuracao(_env_file=ENV_EXEMPLO)
    padrao = Configuracao(_env_file=None)

    assert do_arquivo == padrao
    assert do_arquivo.db_escrita_senha is None
    assert do_arquivo.db_leitura_senha is None
    assert do_arquivo.sof_api_token is None


# --- Validações -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "parametros",
    [
        {"db_pool_min": 5, "db_pool_max": 3},
        {"fuso": "Marte/Olympus_Mons"},
        {"db_sslmode": "talvez"},
        {"db_porta": 0},
        {"api_porta": 0},
        {"dashboard_cache_ttl_s": 0.5},
        {"escopo_orgaos": ("8",)},
        {"escopo_orgaos": ("08", "08")},
        {"escopo_empresa": "1"},
        {"sof_api_base_url": "ftp://exemplo.test"},
    ],
    ids=lambda p: next(iter(p)) + "=" + str(next(iter(p.values()))),
)
def test_valores_invalidos_sao_recusados(parametros: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Configuracao(_env_file=None, **parametros)  # type: ignore[arg-type]


def test_orgao_com_um_digito_vindo_do_ambiente_e_recusado(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SMDHC_ESCOPO_ORGAOS", '["8"]')

    with pytest.raises(ValidationError):
        Configuracao(_env_file=None)


def test_instancia_e_imutavel() -> None:
    cfg = Configuracao(_env_file=None)

    with pytest.raises(ValidationError):
        cfg.db_porta = 1  # type: ignore[misc]


# --- carregar_configuracao ------------------------------------------------------------------


def test_carregar_configuracao_sem_env_devolve_defaults(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)

    assert carregar_configuracao() == Configuracao(_env_file=None)


def test_carregar_configuracao_le_o_env_do_diretorio_corrente(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / ".env").write_text("SMDHC_DB_PORTA=6543\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    assert carregar_configuracao().db_porta == 6543


@pytest.mark.parametrize(
    ("variavel", "valor_invalido", "campo"),
    [
        ("SMDHC_FUSO", "Marte/Valor-Secreto-123", "SMDHC_FUSO"),
        ("SMDHC_DB_SSLMODE", "Valor-Secreto-123", "SMDHC_DB_SSLMODE"),
        ("SMDHC_DB_PORTA", "0", "SMDHC_DB_PORTA"),
        ("SMDHC_ESCOPO_ORGAOS", '["Valor-Secreto-123"]', "SMDHC_ESCOPO_ORGAOS"),
    ],
)
def test_carregar_configuracao_converte_erro_sem_vazar_valores(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    com_segredos: dict[str, str],
    variavel: str,
    valor_invalido: str,
    campo: str,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv(variavel, valor_invalido)

    with pytest.raises(ErroConfiguracao) as excecao:
        carregar_configuracao()

    mensagem = str(excecao.value)
    assert campo in mensagem
    assert "Valor-Secreto-123" not in mensagem
    for valor in com_segredos.values():
        assert valor not in mensagem


def test_carregar_configuracao_pool_invertido_levanta_erro_configuracao(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SMDHC_DB_POOL_MIN", "20")

    with pytest.raises(ErroConfiguracao, match="db_pool_min"):
        carregar_configuracao()


def test_env_file_informado_e_lido_de_outro_diretorio(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    arquivo = tmp_path / "config.env"
    arquivo.write_text("SMDHC_DB_PORTA=6543\n", encoding="utf-8")
    diretorio_vazio = tmp_path / "outro"
    diretorio_vazio.mkdir()
    monkeypatch.chdir(diretorio_vazio)
    monkeypatch.setenv("SMDHC_ENV_FILE", str(arquivo))

    assert carregar_configuracao().db_porta == 6543


def test_env_file_inexistente_levanta_erro_sem_exibir_o_caminho_inteiro(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("SMDHC_ENV_FILE", str(tmp_path / "nao_existe.env"))

    with pytest.raises(ErroConfiguracao, match="SMDHC_ENV_FILE"):
        carregar_configuracao()


def test_env_file_vazio_usa_o_env_do_diretorio_corrente(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / ".env").write_text("SMDHC_DB_PORTA=6543\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SMDHC_ENV_FILE", "")

    assert carregar_configuracao().db_porta == 6543
