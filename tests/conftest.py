"""Configuração compartilhada por todos os testes.

O código da pipeline vive em `src/` e importa os módulos irmãos direto
(`from consts import ...`), além de usar caminhos relativos como
`../data/spot_table.json`. Para os testes enxergarem o código do mesmo
jeito que a pipeline enxerga quando roda de dentro de `src/`:

1. colocamos `src/` no `sys.path` (caminho de busca de imports);
2. antes de cada teste, mudamos o diretório atual para `src/`
   (o `monkeypatch.chdir` desfaz isso sozinho no fim do teste).
"""
import os
import sys

import pytest

SRC_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, SRC_DIR)


@pytest.fixture(autouse=True)
def run_from_src_dir(monkeypatch):
    monkeypatch.chdir(SRC_DIR)
