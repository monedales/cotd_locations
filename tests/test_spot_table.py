import json
from datetime import date, timedelta

import pytest

from consts import SPOT_CYCLE_DAYS, SPOT_TABLE_PATH
from exceptions import SpotTableError
from spot_table import find_spot_code, get_spot_for_map

TABLE = {"2026-11-30": "34144524", "2026-11-29": "21233233"}


def test_returns_code_directly_when_date_is_in_table():
    assert find_spot_code("2026-11-30", TABLE) == "34144524"


def test_predicts_future_date_one_cycle_ahead():
    assert find_spot_code("2026-12-26", TABLE) == "34144524"


def test_predicts_future_date_several_cycles_ahead():
    future = date(2026, 11, 30) + timedelta(days=4 * SPOT_CYCLE_DAYS)
    assert future.isoformat() == "2027-03-14"
    assert find_spot_code(future.isoformat(), TABLE) == "34144524"


def test_predicts_past_date_before_first_known_date():
    assert find_spot_code("2026-11-03", TABLE) == "21233233"  # -1 ciclo


def test_raises_when_no_known_date_matches_cycle_day():
    with pytest.raises(SpotTableError):
        find_spot_code("2026-12-01", TABLE)


def test_raises_on_malformed_date():
    with pytest.raises(SpotTableError):
        find_spot_code("08/12/2026", TABLE)


def test_real_table_is_consistent_with_cycle():
    # Toda data real conhecida deve ser prevista corretamente pelas
    # outras: tira a data da tabela e confere se o ciclo acerta.
    with open(SPOT_TABLE_PATH) as f:
        table = json.load(f)
    for date_str, code in table.items():
        others = {k: v for k, v in table.items() if k != date_str}
        try:
            predicted = find_spot_code(date_str, others)
        except SpotTableError:
            continue  # nenhuma outra data no mesmo dia do ciclo
        assert predicted == code, date_str


def test_get_spot_for_map_uses_cycle(tmp_path):
    path = tmp_path / "table.json"
    path.write_text(json.dumps(TABLE))
    future = date(2026, 11, 30) + timedelta(days=SPOT_CYCLE_DAYS)
    assert get_spot_for_map(6, future.isoformat(), str(path)) == 2


def test_get_spot_for_map_rejects_wrong_length_code(tmp_path):
    path = tmp_path / "table.json"
    path.write_text(json.dumps({"2026-11-30": "123"}))
    with pytest.raises(SpotTableError):
        get_spot_for_map(0, "2026-11-30", str(path))
