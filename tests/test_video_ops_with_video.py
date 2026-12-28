"""Testes de video_ops que abrem um vídeo de verdade.

Em vez do vídeo do Browind (grande, muda todo dia, sem gabarito), cada
teste FABRICA um vídeo minúsculo com OpenCV: quadros pretos, e só em
alguns trechos desenhamos um retângulo branco do tamanho do balão dentro
da ROI. Como fomos nós que desenhamos, sabemos a resposta esperada.

Linha do tempo do vídeo sintético (10 fps, 5 segundos):
    0.0s - 2.0s  preto
    2.0s - 3.0s  "balão" (retângulo branco 250x50) dentro da ROI
    3.0s - 4.0s  preto
    4.0s - 5.0s  retângulo pequeno demais (ruído que deve ser ignorado)
"""
import os

import cv2  # type: ignore
import numpy as np
import pytest
import yt_dlp

import video_ops
from consts import BALLOON_ROI_X1, BALLOON_ROI_Y1
from exceptions import VideoDateResolutionError, VideoDownloadError
from video_ops import (
    download_video,
    drop_online_notices,
    extract_monsters_locations,
    filter_frames_with_text,
    find_monsters_frames,
    is_online_notice,
    save_debug_crops,
    save_monster_locations,
)

FPS = 10
WIDTH, HEIGHT = 640, 360
DURATION_S = 5

# balão desenhado 30px pra direita e 10px pra baixo do canto da ROI
BALLOON_X = BALLOON_ROI_X1 + 30
BALLOON_Y = BALLOON_ROI_Y1 + 10
BALLOON_W, BALLOON_H = 250, 50
BALLOON_RECT = (BALLOON_X, BALLOON_Y, BALLOON_W, BALLOON_H)


def draw_rect(frame, x, y, width, height):
    cv2.rectangle(
        frame, (x, y), (x + width - 1, y + height - 1), (255, 255, 255), -1
    )


def build_frame(second):
    frame = np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8)
    if 2.0 <= second < 3.0:
        draw_rect(frame, BALLOON_X, BALLOON_Y, BALLOON_W, BALLOON_H)
    elif 4.0 <= second < 5.0:
        draw_rect(frame, BALLOON_X, BALLOON_Y, 60, 20)
    return frame


@pytest.fixture
def workdir(tmp_path, monkeypatch):
    """Pasta temporária no papel de `src/`.

    O código salva em caminhos relativos como `../media/screenshots`;
    rodando de `tmp_path/src`, tudo cai em `tmp_path/media` e a pasta
    `media/` real do projeto nunca é tocada.
    """
    src = tmp_path / "src"
    src.mkdir()
    monkeypatch.chdir(src)
    return tmp_path


@pytest.fixture
def synthetic_video(tmp_path):
    path = str(tmp_path / "2026-12-08.mp4")
    writer = cv2.VideoWriter(
        path, cv2.VideoWriter_fourcc(*"mp4v"), FPS, (WIDTH, HEIGHT)
    )
    assert writer.isOpened(), "OpenCV não conseguiu criar o vídeo de teste"
    for index in range(FPS * DURATION_S):
        writer.write(build_frame(index / FPS))
    writer.release()
    return path


# ---------- find_monsters_frames ----------

def test_find_monsters_frames_finds_balloon_only_where_it_was_drawn(
    synthetic_video,
):
    found = find_monsters_frames(synthetic_video, first_ms=0, intval_ms=500)

    assert [ts for ts, _rect in found] == [2000, 2500]


def test_find_monsters_frames_converts_rect_back_to_full_frame(
    synthetic_video,
):
    found = find_monsters_frames(synthetic_video, first_ms=0, intval_ms=500)

    for _ts, rect in found:
        assert rect == BALLOON_RECT


def test_find_monsters_frames_respects_first_ms(synthetic_video):
    found = find_monsters_frames(synthetic_video, first_ms=2500, intval_ms=500)

    assert [ts for ts, _rect in found] == [2500]


def test_find_monsters_frames_returns_empty_without_balloon(synthetic_video):
    found = find_monsters_frames(synthetic_video, first_ms=3000, intval_ms=500)

    assert found == []


# ---------- filter_frames_with_text ----------

def test_filter_frames_with_text_keeps_only_readable_text(
    synthetic_video, monkeypatch,
):
    texts = {"call": 0}
    answers = ["  SOMETHING BIG!  \n", "x\n"]

    def fake_extract(gray_frame, rect):
        assert gray_frame.ndim == 2  # recebe o frame já em cinza
        answer = answers[texts["call"]]
        texts["call"] += 1
        return answer

    monkeypatch.setattr(video_ops, "extract_balloon_text", fake_extract)
    candidates = [(2000, BALLOON_RECT), (2500, BALLOON_RECT)]

    result = filter_frames_with_text(synthetic_video, candidates)

    assert result == [(2000, BALLOON_RECT, "SOMETHING BIG!")]


def test_filter_frames_with_text_discards_online_notice(
    synthetic_video, monkeypatch,
):
    answers = iter(["There must be SOMETHING!", "RAFLI MSS is online"])
    monkeypatch.setattr(
        video_ops, "extract_balloon_text", lambda frame, rect: next(answers)
    )
    candidates = [(500, BALLOON_RECT), (2500, BALLOON_RECT)]

    result = filter_frames_with_text(synthetic_video, candidates)

    assert result == [(500, BALLOON_RECT, "There must be SOMETHING!")]


@pytest.mark.parametrize(
    "text, expected",
    [
        ("RAFLI MSS is online", True),  # caso real de 28/12/2026
        ("RAFLI MSS\nis online", True),
        ("Player IS ONIINE", True),
        ("Player is on1ine", True),
        ("There must be SOMETHING!", False),
        ("Ok, now we're waiting patiently", False),
        ("The fish is on the line", False),
    ],
)
def test_is_online_notice(text, expected):
    assert is_online_notice(text) is expected


def test_drop_online_notices_removes_whole_balloon():
    # caso real: o 1º frame do balão ainda estava com o texto incompleto
    patience = (814500, BALLOON_RECT, "Patience ...")
    after = (828500, BALLOON_RECT, "There must be SOMETHING!")
    frames = [
        patience,
        (824500, BALLOON_RECT, "RAFLI MSS is 0"),
        (825000, BALLOON_RECT, "RAFLI MSS is online"),
        (825500, BALLOON_RECT, "RAFLI MSS is online"),
        after,
    ]

    assert drop_online_notices(frames) == [patience, after]


def test_drop_online_notices_accepts_empty_list():
    assert drop_online_notices([]) == []


def test_filter_frames_with_text_skips_unreadable_frame(
    synthetic_video, monkeypatch,
):
    monkeypatch.setattr(
        video_ops, "extract_balloon_text", lambda frame, rect: "texto longo ok"
    )
    candidates = [(2000, BALLOON_RECT), (60000, BALLOON_RECT)]

    result = filter_frames_with_text(synthetic_video, candidates)

    assert [item[0] for item in result] == [2000]


# ---------- extract_monsters_locations ----------

def test_extract_monsters_locations_returns_context_then_main(
    synthetic_video,
):
    frames = [(2500, BALLOON_RECT, "SOMETHING BIG!")]

    locations = extract_monsters_locations(synthetic_video, frames, 1000)

    assert [ts for ts, _frame in locations] == [1500, 2500]
    context_frame, main_frame = locations[0][1], locations[1][1]
    assert context_frame.shape == (HEIGHT, WIDTH, 3)
    # contexto (1.5s) é preto; principal (2.5s) tem o balão branco
    assert context_frame.max() < 50
    x, y, w, h = BALLOON_RECT
    assert main_frame[y + h // 2, x + w // 2].min() > 200


def test_extract_monsters_locations_skips_event_when_main_frame_fails(
    synthetic_video,
):
    frames = [(60000, BALLOON_RECT, "fora do vídeo")]

    locations = extract_monsters_locations(synthetic_video, frames, 1000)

    assert all(ts != 60000 for ts, _frame in locations)


# ---------- save_debug_crops / save_monster_locations ----------

def test_save_debug_crops_writes_balloon_crop(workdir, synthetic_video):
    save_debug_crops(synthetic_video, [(2500, BALLOON_RECT)], subfolder="final")

    crop_path = workdir / "media/screenshots/2026-12-08/final/2500.png"
    assert crop_path.is_file()
    crop = cv2.imread(str(crop_path))
    assert crop.shape == (BALLOON_H, BALLOON_W, 3)


def test_save_monster_locations_writes_one_png_per_location(workdir):
    frame = np.zeros((10, 10, 3), dtype=np.uint8)

    save_monster_locations(
        "qualquer/2026-12-08.mp4", [(1500, frame), (2500, frame)],
        subfolder="screenshots",
    )

    out_dir = workdir / "media/screenshots/2026-12-08/screenshots"
    assert sorted(os.listdir(out_dir)) == ["1500.png", "2500.png"]


# ---------- download_video (yt-dlp trocado por dublê) ----------

class FakeYoutubeDL:
    """Imita o `yt_dlp.YoutubeDL` usado como `with ... as ydl`."""

    info = {}
    downloads = []
    fail_on = None  # "info" ou "download"

    def __init__(self, options=None):
        self.options = options

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def extract_info(self, url, download=False):
        if FakeYoutubeDL.fail_on == "info":
            raise yt_dlp.utils.DownloadError("falha simulada")
        return FakeYoutubeDL.info

    def download(self, urls):
        if FakeYoutubeDL.fail_on == "download":
            raise yt_dlp.utils.DownloadError("falha simulada")
        FakeYoutubeDL.downloads.append((urls, self.options))


@pytest.fixture
def fake_ydl(monkeypatch):
    FakeYoutubeDL.info = {
        "title": "All Monster Location December 8th 2026 - "
                 "Creatures of the Deep: Fishing",
        "upload_date": "20261208",
    }
    FakeYoutubeDL.downloads = []
    FakeYoutubeDL.fail_on = None
    monkeypatch.setattr(video_ops.yt_dlp, "YoutubeDL", FakeYoutubeDL)
    return FakeYoutubeDL


def test_download_video_names_file_by_title_date(workdir, fake_ydl):
    path = download_video("https://youtube.test/v")

    assert path == "../media/videos/2026-12-08.mp4"
    urls, options = fake_ydl.downloads[0]
    assert urls == ["https://youtube.test/v"]
    assert options["outtmpl"] == "../media/videos/2026-12-08.%(ext)s"
    assert options["merge_output_format"] == "mp4"


def test_download_video_skips_download_when_file_exists(workdir, fake_ydl):
    videos = workdir / "media/videos"
    videos.mkdir(parents=True)
    (videos / "2026-12-08.mp4").write_bytes(b"ja baixado")

    path = download_video("https://youtube.test/v")

    assert path == "../media/videos/2026-12-08.mp4"
    assert fake_ydl.downloads == []


def test_download_video_raises_when_upload_date_missing(workdir, fake_ydl):
    fake_ydl.info = {"title": "All Monster Location December 8th 2026"}

    with pytest.raises(VideoDownloadError):
        download_video("https://youtube.test/v")


def test_download_video_raises_when_title_has_no_date(workdir, fake_ydl):
    fake_ydl.info = {"title": "Outro vídeo qualquer", "upload_date": "20261208"}

    with pytest.raises(VideoDateResolutionError):
        download_video("https://youtube.test/v")


@pytest.mark.parametrize("stage", ["info", "download"])
def test_download_video_wraps_yt_dlp_errors(workdir, fake_ydl, stage):
    fake_ydl.fail_on = stage

    with pytest.raises(VideoDownloadError):
        download_video("https://youtube.test/v")
