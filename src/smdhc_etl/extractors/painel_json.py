"""Leitor de arquivos JSON do SOF (PAINEL)."""

from datetime import date


class LeitorArquivoPainel:
    """Leitor de arquivos JSON do SOF, com inferência de endpoint e data de extração."""

    def inferir_endpoint(self, caminho: str) -> str:
        """Inferir o endpoint a partir do caminho do arquivo."""
        raise NotImplementedError

    def data_extracao(self, caminho: str) -> date:
        """Inferir a data de extração a partir do caminho do arquivo."""
        raise NotImplementedError
