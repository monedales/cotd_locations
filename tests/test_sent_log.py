"""Testes do sent_log usando um arquivo temporário.

O módulo lê o caminho de `SENT_LOG_PATH`; com o `monkeypatch` trocamos
esse valor por um arquivo dentro de `tmp_path` (pasta temporária que o
pytest cria e apaga), assim o `data/sent_log.json` real nunca é tocado.
"""
import json
import runpy

import pytest

import sent_log
from sent_log import is_already_sent, load_sent_log, mark_as_sent


@pytest.fixture
def log_path(tmp_path, monkeypatch):
    path = tmp_path / "sent_log.json"
    monkeypatch.setattr(sent_log, "SENT_LOG_PATH", str(path))
    return path


def test_load_sent_log_returns_empty_dict_when_file_missing(log_path):
    assert load_sent_log() == {}


def test_is_already_sent_false_when_nothing_was_sent(log_path):
    assert is_already_sent("2026-12-08", 0) is False


def test_mark_as_sent_then_is_already_sent(log_path):
    mark_as_sent("2026-12-08", 3)

    assert is_already_sent("2026-12-08", 3) is True
    assert is_already_sent("2026-12-08", 4) is False
    assert is_already_sent("2026-12-09", 3) is False


def test_mark_as_sent_does_not_duplicate_index(log_path):
    mark_as_sent("2026-12-08", 3)
    mark_as_sent("2026-12-08", 3)

    assert json.loads(log_path.read_text()) == {"2026-12-08": [3]}


def test_mark_as_sent_keeps_other_dates(log_path):
    log_path.write_text(json.dumps({"2026-12-07": [0, 1]}))

    mark_as_sent("2026-12-08", 5)

    assert json.loads(log_path.read_text()) == {
        "2026-12-07": [0, 1],
        "2026-12-08": [5],
    }


def read_path_from_consts():
    """Executa consts.py do zero, relendo a variável de ambiente."""
    return runpy.run_path("consts.py")["SENT_LOG_PATH"]


def test_sent_log_path_comes_from_environment(monkeypatch):
    monkeypatch.setenv("SENT_LOG_PATH", "/state/sent_log.json")

    assert read_path_from_consts() == "/state/sent_log.json"


@pytest.mark.parametrize("value", [None, ""])
def test_sent_log_path_default_without_variable(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("SENT_LOG_PATH", raising=False)
    else:
        monkeypatch.setenv("SENT_LOG_PATH", value)

    assert read_path_from_consts() == "../data/sent_log.json"
