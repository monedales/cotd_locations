import json
from datetime import date

from loguru import logger

from consts import MAP_MONSTER_ORDER, SPOT_CYCLE_DAYS, SPOT_TABLE_PATH
from exceptions import SpotTableError


def find_spot_code(date_str: str, table: dict[str, str]) -> str:
    """Devolve o código de 8 dígitos dos spots para `date_str`.

    Se a data estiver na tabela, usa o valor direto. Senão, prevê pelo
    ciclo: os spots se repetem a cada `SPOT_CYCLE_DAYS` dias, então
    qualquer data conhecida cuja distância até a data alvo seja
    múltipla do ciclo tem o mesmo código. Funciona para datas futuras
    e passadas (o `%` do Python sempre devolve resto >= 0).
    """
    if date_str in table:
        return table[date_str]

    try:
        target = date.fromisoformat(date_str)
    except ValueError as exc:
        raise SpotTableError(
            f"Data '{date_str}' fora do formato AAAA-MM-DD."
        ) from exc

    for known_str, code in table.items():
        days_apart = (target - date.fromisoformat(known_str)).days
        if days_apart % SPOT_CYCLE_DAYS == 0:
            logger.info(
                f"Data '{date_str}' não está na tabela; spot previsto "
                f"pelo ciclo de {SPOT_CYCLE_DAYS} dias a partir de "
                f"'{known_str}'."
            )
            return code

    raise SpotTableError(
        f"Data '{date_str}' não encontrada e nenhuma data da tabela "
        f"cai no mesmo dia do ciclo de {SPOT_CYCLE_DAYS} dias."
    )


def get_spot_for_map(
    map_index: int,
    date_str: str,
    table_path: str = SPOT_TABLE_PATH,
) -> int:
    with open(table_path, "r") as f:
        table = json.load(f)

    code = find_spot_code(date_str, table)
    if len(code) != len(MAP_MONSTER_ORDER):
        raise SpotTableError(
            f"Código de spots de '{date_str}' tem {len(code)} dígitos, "
            f"esperado {len(MAP_MONSTER_ORDER)}: '{code}'."
        )

    digit = code[map_index]
    try:
        return int(digit)
    except ValueError as exc:
        raise SpotTableError(
            f"Dígito inválido na posição {map_index} do código "
            f"'{code}' ({date_str}): '{digit}'."
        ) from exc
