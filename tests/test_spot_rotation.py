"""Confere a previsão de spots contra um retrato offline do cloversalad.

O cloversalad guarda, por monstro, uma lista de 26 posições
(`rotation`) e uma data inicial; o spot do dia é
`rotation[dias_desde_o_inicio % 26]`. Copiamos esses dados para
`fixtures/cloversalad_rotations.json` e recalculamos aqui, sem rede,
para garantir que `find_spot_code` (tabela + ciclo de 26 dias) concorda
com a fonte da comunidade num período longo.
"""
import json
import os
from datetime import date, timedelta

import pytest

from consts import MAP_MONSTER_ORDER, SPOT_CYCLE_DAYS, SPOT_TABLE_PATH
from spot_table import find_spot_code

FIXTURE_PATH = os.path.join(
    os.path.dirname(__file__), "fixtures", "cloversalad_rotations.json"
)


def load_rotations() -> list[dict]:
    with open(FIXTURE_PATH) as f:
        return json.load(f)["monsters"]


def cloversalad_code(day: date, rotations: list[dict]) -> str:
    """Código de 8 dígitos do dia, calculado do jeito do cloversalad."""
    digits = ""
    for item in rotations:
        offset = (day - date.fromisoformat(item["start_date"])).days
        digits += item["rotation"][offset % len(item["rotation"])]
    return digits


def days_between(first: date, last: date) -> list[date]:
    return [first + timedelta(days=i) for i in range((last - first).days + 1)]


@pytest.fixture
def rotations():
    return load_rotations()


@pytest.fixture
def spot_table():
    with open(SPOT_TABLE_PATH) as f:
        return json.load(f)


def test_fixture_follows_map_monster_order(rotations):
    expected = [monster for _, monster in MAP_MONSTER_ORDER]
    assert [item["monster"] for item in rotations] == expected


def test_every_rotation_has_cycle_length(rotations):
    for item in rotations:
        assert len(item["rotation"]) == SPOT_CYCLE_DAYS, item["monster"]


def test_rotation_digits_are_valid_spots(rotations):
    for item in rotations:
        for digit in item["rotation"]:
            assert 1 <= int(digit) <= item["positions"], item["monster"]


def test_known_day_matches_site(rotations):
    # Conferido à mão no site em 2026-12-08: Naga no spot 4
    assert cloversalad_code(date(2026, 12, 8), rotations) == "32122542"


def test_real_table_matches_cloversalad(rotations, spot_table):
    for date_str, code in spot_table.items():
        expected = cloversalad_code(date.fromisoformat(date_str), rotations)
        assert code == expected, date_str


def test_cycle_prediction_matches_cloversalad_for_a_year(
    rotations, spot_table
):
    # Um ano inteiro a partir da primeira data da tabela, cobrindo
    # datas fora da tabela (previstas pelo ciclo).
    first = date.fromisoformat(min(spot_table))
    for day in days_between(first, first + timedelta(days=365)):
        predicted = find_spot_code(day.isoformat(), spot_table)
        assert predicted == cloversalad_code(day, rotations), day
