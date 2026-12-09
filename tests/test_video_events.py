"""Testes da lógica pura de eventos em video_ops (sem abrir vídeo).

Cobre os casos da seção 4 da SPEC: agrupamento por tempo
(`reduce_duplicates`), segunda camada de deduplicação por gap
(`separate_monsters_group`) e associação por ordem (`assign_monsters_map`).
Os candidatos são tuplas `(timestamp_ms, rect, texto)` inventadas.
"""
import pytest

from consts import MAP_MONSTER_ORDER, TIME_LIMIT_MS
from exceptions import EventCountMismatchError, InsufficientEventsError
from video_ops import (
    assign_monsters_map,
    reduce_duplicates,
    separate_monsters_group,
)

RECT = (200, 110, 250, 60)


def make_frames(timestamps):
    return [(ts, RECT, f"texto {ts}") for ts in timestamps]


def timestamps_of(frames):
    return [item[0] for item in frames]


# ---------- reduce_duplicates ----------

def test_reduce_duplicates_groups_close_candidates_into_one():
    frames = make_frames([1000, 1500, 2000, 2500])

    result = reduce_duplicates(frames, TIME_LIMIT_MS)

    # representante do grupo é o último item
    assert timestamps_of(result) == [2500]


def test_reduce_duplicates_keeps_far_apart_events_separate():
    frames = make_frames([1000, 1500, 60000, 60500, 200000])

    result = reduce_duplicates(frames, TIME_LIMIT_MS)

    assert timestamps_of(result) == [1500, 60500, 200000]


def test_reduce_duplicates_compares_with_last_item_of_group():
    # cada passo é <= limite, então tudo vira um grupo só, mesmo que o
    # primeiro e o último estejam a 30s de distância
    frames = make_frames([0, 10000, 20000, 30000])

    result = reduce_duplicates(frames, 15000)

    assert timestamps_of(result) == [30000]


def test_reduce_duplicates_gap_equal_to_limit_stays_in_group():
    frames = make_frames([0, 15000])

    result = reduce_duplicates(frames, 15000)

    assert timestamps_of(result) == [15000]


def test_reduce_duplicates_single_item():
    frames = make_frames([42])

    assert reduce_duplicates(frames, TIME_LIMIT_MS) == frames


def test_reduce_duplicates_empty_list_returns_empty_list():
    assert reduce_duplicates([], TIME_LIMIT_MS) == []


# ---------- separate_monsters_group ----------

def test_separate_monsters_group_with_exactly_n_events_returns_all():
    frames = make_frames([100000 * i for i in range(1, 9)])

    result = separate_monsters_group(frames, 8)

    assert result == frames


def test_separate_monsters_group_absorbs_spaced_real_duplicate():
    # 8 mapas a cada ~4 min; Thailand (7º) teve 2 eventos a 40s de
    # distância (> TIME_LIMIT_MS), padrão "pescou errado, pescou de novo"
    maps = [240000 * i for i in range(1, 9)]
    thailand_retry = maps[6] + 40000
    timestamps = sorted(maps + [thailand_retry])

    result = separate_monsters_group(make_frames(timestamps), 8)

    assert len(result) == 8
    # o representante de Thailand é o último evento do grupo
    assert timestamps_of(result)[6] == thailand_retry
    assert maps[6] not in timestamps_of(result)


def test_separate_monsters_group_keeps_chronological_order():
    timestamps = [10, 20, 500, 510, 1000, 2000, 3000, 4000, 5000, 6000]

    result = separate_monsters_group(make_frames(timestamps), 8)

    assert timestamps_of(result) == sorted(timestamps_of(result))
    assert timestamps_of(result) == [20, 510, 1000, 2000, 3000, 4000, 5000, 6000]


def test_separate_monsters_group_raises_with_too_few_events():
    frames = make_frames([1000, 2000, 3000])

    with pytest.raises(InsufficientEventsError):
        separate_monsters_group(frames, 8)


# ---------- assign_monsters_map ----------

def test_assign_monsters_map_follows_fixed_map_order():
    frames = make_frames([100000 * i for i in range(1, 9)])

    result = assign_monsters_map(frames)

    assert [item[3] for item in result] == MAP_MONSTER_ORDER
    assert result[0] == (100000, RECT, "texto 100000",
                         ("Paradise Island", "Shredder"))
    assert result[7][3] == ("Amazon", "Boiuna")


@pytest.mark.parametrize("count", [0, 7, 9, 10])
def test_assign_monsters_map_raises_when_count_is_not_eight(count):
    frames = make_frames([1000 * (i + 1) for i in range(count)])

    with pytest.raises(EventCountMismatchError, match="recebidos"):
        assign_monsters_map(frames)


def test_full_grouping_chain_gives_one_event_per_map():
    # cada mapa gera uma rajada de candidatos a cada 500ms (como na
    # varredura real), e um mapa tem um segundo balão logo depois
    timestamps = []
    for i in range(8):
        start = 300000 * (i + 1)
        timestamps += [start, start + 500, start + 1000]
    timestamps += [300000 * 3 + 8000]  # "Patience..." no mesmo evento
    timestamps.sort()

    reduced = reduce_duplicates(make_frames(timestamps), TIME_LIMIT_MS)
    separated = separate_monsters_group(reduced, 8)
    mapped = assign_monsters_map(separated)

    assert len(mapped) == 8
    assert [item[3] for item in mapped] == MAP_MONSTER_ORDER
