"""Testes da orquestração em main.run().

Tudo que toca o mundo externo (YouTube, vídeo, disco, Discord,
sent_log) é trocado por dublês. As funções de lógica pura
(reduce_duplicates, separate_monsters_group, assign_monsters_map) rodam
de verdade, então o teste também confere que as peças se encaixam.
"""
import re

import pytest

import main
from consts import CONTEXT_MS, MAP_MONSTER_ORDER
from exceptions import MissingImageError

EVENT_TIMESTAMPS = [300000 * (i + 1) for i in range(8)]


class FakePipeline:
    def __init__(self, monkeypatch):
        self.calls = []
        self.sent = set()
        self.already_sent = set()
        self.fail_notify_on = set()
        self.fail_error = ValueError
        self.missing_context = set()  # índices de eventos sem frame de contexto
        self.missing_main = set()  # índices de eventos sem frame principal
        self.video_path = "../media/videos/2026-12-08.mp4"

        def record(name, result=None):
            def fake(*args, **kwargs):
                self.calls.append((name, args))
                return result
            return fake

        patches = {
            "cleanup_old_media": record("cleanup"),
            "clean_debug_screenshots": record("clean"),
            "find_video_url_for_date": record("find_url", "https://yt/v"),
            "download_video": record("download", self.video_path),
            "find_monsters_frames": record(
                "find_frames", [(ts, (1, 2, 3, 4)) for ts in EVENT_TIMESTAMPS]
            ),
            "save_debug_crops": record("save_crops"),
            "filter_frames_with_text": self.fake_filter,
            "extract_monsters_locations": self.fake_extract,
            "save_monster_locations": record("save_locations"),
            "send_notification": record("send_header"),
            "notify_monster": self.fake_notify,
            "is_already_sent": lambda date, idx: idx in self.already_sent,
            "mark_as_sent": lambda date, idx: self.sent.add(idx),
        }
        for name, fake in patches.items():
            monkeypatch.setattr(main, name, fake)

    def fake_filter(self, video_path, found):
        return [(ts, rect, "SOMETHING!") for ts, rect in found]

    def fake_extract(self, video_path, frames, context_ms):
        self.calls.append(("extract", (context_ms,)))
        locations = []
        for index, (ts, _rect, _text) in enumerate(frames):
            if index not in self.missing_context:
                locations.append((ts - context_ms, "ctx"))
            if index not in self.missing_main:
                locations.append((ts, "main"))
        return locations

    def fake_notify(self, map_data, paths, index, date_str):
        self.calls.append(("notify", (map_data, paths, index, date_str)))
        if index in self.fail_notify_on:
            raise self.fail_error("falha simulada")

    def names(self):
        return [name for name, _args in self.calls]

    def notify_calls(self):
        return [args for name, args in self.calls if name == "notify"]


@pytest.fixture
def pipeline(monkeypatch):
    return FakePipeline(monkeypatch)


def test_run_uses_given_target_date_to_find_video(pipeline):
    main.run("2026-12-08")

    assert ("find_url", ("2026-12-08",)) in pipeline.calls
    assert ("download", ("https://yt/v", "2026-12-08")) in pipeline.calls


def test_run_defaults_to_today_in_pipeline_timezone(pipeline, monkeypatch):
    monkeypatch.setattr(main, "today_in_pipeline_timezone", lambda: "2026-12-31")

    main.run()

    assert ("find_url", ("2026-12-31",)) in pipeline.calls


def test_run_cleans_old_media_relative_to_today_before_download(
        pipeline, monkeypatch):
    monkeypatch.setattr(main, "today_in_pipeline_timezone", lambda: "2026-12-31")

    main.run("2026-12-08")

    assert ("cleanup", ("2026-12-31",)) in pipeline.calls
    assert pipeline.names().index("cleanup") < pipeline.names().index(
        "download")


def test_run_sends_date_header_before_maps(pipeline):
    main.run("2026-12-08")

    assert ("send_header", ("December 08, 2026", [])) in pipeline.calls
    names = pipeline.names()
    assert names.index("send_header") < names.index("notify")


def test_run_notifies_all_maps_in_order_with_right_paths(pipeline):
    main.run("2026-12-08")

    calls = pipeline.notify_calls()
    assert [c[0] for c in calls] == MAP_MONSTER_ORDER
    assert [c[2] for c in calls] == list(range(8))
    shots = "../media/screenshots/2026-12-08/screenshots"
    first_ts = EVENT_TIMESTAMPS[0]
    assert calls[0][1] == [
        f"{shots}/{first_ts - CONTEXT_MS}.png",
        f"{shots}/{first_ts}.png",
    ]
    assert all(c[3] == "2026-12-08" for c in calls)
    assert pipeline.sent == set(range(8))


def test_run_skips_maps_already_sent(pipeline):
    pipeline.already_sent = {0, 1, 2}

    main.run("2026-12-08")

    assert [c[2] for c in pipeline.notify_calls()] == [3, 4, 5, 6, 7]


def test_run_continues_when_one_notification_fails(pipeline):
    pipeline.fail_notify_on = {2}

    main.run("2026-12-08")

    assert len(pipeline.notify_calls()) == 8
    assert pipeline.sent == set(range(8)) - {2}


def test_run_passes_context_ms_to_extraction(pipeline):
    main.run("2026-12-08")

    assert ("extract", (CONTEXT_MS,)) in pipeline.calls


def test_today_in_pipeline_timezone_has_iso_format():
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", main.today_in_pipeline_timezone())


def test_run_continues_when_an_image_is_missing(pipeline):
    # MissingImageError não é ValueError: antes derrubava o loop inteiro
    pipeline.fail_notify_on = {2}
    pipeline.fail_error = MissingImageError

    main.run("2026-12-08")

    assert len(pipeline.notify_calls()) == 8
    assert pipeline.sent == set(range(8)) - {2}


SHOTS = "../media/screenshots/2026-12-08/screenshots"


def expected_paths(index, with_context=True):
    ts = EVENT_TIMESTAMPS[index]
    context = f"{SHOTS}/{ts - CONTEXT_MS}.png" if with_context else None
    return [context, f"{SHOTS}/{ts}.png"]


def test_run_keeps_images_aligned_when_a_context_frame_fails(pipeline):
    pipeline.missing_context = {2}

    main.run("2026-12-08")

    calls = pipeline.notify_calls()
    assert len(calls) == 8
    assert calls[2][1] == expected_paths(2, with_context=False)
    for index in [0, 1, 3, 4, 5, 6, 7]:
        assert calls[index][1] == expected_paths(index), index


def test_run_skips_map_without_main_frame_and_keeps_others_aligned(pipeline):
    pipeline.missing_main = {4}

    main.run("2026-12-08")

    calls = pipeline.notify_calls()
    assert [c[2] for c in calls] == [0, 1, 2, 3, 5, 6, 7]
    for _map, paths, index, _date in calls:
        assert paths == expected_paths(index), index
    assert 4 not in pipeline.sent


# --- linha de comando (--date) ---------------------------------------


def test_main_sem_date_usa_o_padrao_de_run(monkeypatch):
    received = []
    monkeypatch.setattr(main, "run", lambda target_date: received.append(target_date))
    main.main([])
    assert received == [None]


def test_main_com_date_repassa_a_data_para_run(monkeypatch):
    received = []
    monkeypatch.setattr(main, "run", lambda target_date: received.append(target_date))
    main.main(["--date", "2026-12-09"])
    assert received == ["2026-12-09"]


@pytest.mark.parametrize("bad", ["09/12/2026", "2026-13-01", "2026-02-30", "ontem"])
def test_main_recusa_data_invalida_sem_rodar(monkeypatch, capsys, bad):
    received = []
    monkeypatch.setattr(main, "run", lambda target_date: received.append(target_date))
    with pytest.raises(SystemExit) as exc:
        main.main(["--date", bad])
    assert exc.value.code == 2
    assert received == []
    assert "data inválida" in capsys.readouterr().err
