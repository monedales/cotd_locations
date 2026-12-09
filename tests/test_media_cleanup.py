"""Testes da limpeza automática de media/ (`cleanup_old_media`).

Tudo acontece dentro de `tmp_path`: criamos pastas falsas de vídeos e de
screenshots e conferimos o que sobra. A idade vem da data no nome, então
os testes não dependem do relógio nem do mtime dos arquivos.
"""
import os

import pytest

from video_ops import cleanup_old_media

TODAY = "2026-12-09"


@pytest.fixture
def media(tmp_path):
    videos = tmp_path / "videos"
    screenshots = tmp_path / "screenshots"
    videos.mkdir()
    screenshots.mkdir()
    return videos, screenshots


def run_cleanup(videos, screenshots, **kwargs):
    cleanup_old_media(TODAY, str(videos), str(screenshots), **kwargs)


def make_video(videos, name):
    (videos / name).write_text("fake video")


def make_screenshot_folder(screenshots, name):
    folder = screenshots / name
    (folder / "final").mkdir(parents=True)
    (folder / "final" / "80500.png").write_text("crop")
    (folder / "screenshots").mkdir()
    (folder / "screenshots" / "80500.png").write_text("frame")
    return folder


def test_removes_video_older_than_retention(media):
    videos, screenshots = media
    make_video(videos, "2026-12-05.mp4")  # 4 dias

    run_cleanup(videos, screenshots)

    assert os.listdir(videos) == []


def test_keeps_video_exactly_at_retention_limit(media):
    videos, screenshots = media
    make_video(videos, "2026-12-06.mp4")  # 3 dias

    run_cleanup(videos, screenshots)

    assert os.listdir(videos) == ["2026-12-06.mp4"]


def test_keeps_todays_video(media):
    videos, screenshots = media
    make_video(videos, "2026-12-09.mp4")

    run_cleanup(videos, screenshots)

    assert os.listdir(videos) == ["2026-12-09.mp4"]


def test_removes_leftover_partial_download(media):
    videos, screenshots = media
    make_video(videos, "2026-11-01.mp4.part")

    run_cleanup(videos, screenshots)

    assert os.listdir(videos) == []


def test_preserves_video_files_without_date_name(media):
    videos, screenshots = media
    make_video(videos, "exemplo.mp4")
    make_video(videos, "2026-13-45.mp4")  # parece data, mas é inválida

    run_cleanup(videos, screenshots)

    assert sorted(os.listdir(videos)) == ["2026-13-45.mp4", "exemplo.mp4"]


def test_removes_screenshot_folder_older_than_retention(media):
    videos, screenshots = media
    make_screenshot_folder(screenshots, "2026-11-24")  # 15 dias

    run_cleanup(videos, screenshots)

    assert os.listdir(screenshots) == []


def test_keeps_screenshot_folder_exactly_at_retention_limit(media):
    videos, screenshots = media
    folder = make_screenshot_folder(screenshots, "2026-11-25")  # 14 dias

    run_cleanup(videos, screenshots)

    assert os.listdir(screenshots) == ["2026-11-25"]
    assert (folder / "final" / "80500.png").read_text() == "crop"


def test_video_and_screenshot_retentions_are_independent(media):
    videos, screenshots = media
    make_video(videos, "2026-12-01.mp4")  # 8 dias: vídeo sai
    make_screenshot_folder(screenshots, "2026-12-01")  # screenshot fica

    run_cleanup(videos, screenshots)

    assert os.listdir(videos) == []
    assert os.listdir(screenshots) == ["2026-12-01"]


def test_preserves_non_date_entries_in_screenshots(media):
    videos, screenshots = media
    (screenshots / "message-coco.png").write_text("imagem de doc")
    (screenshots / "roi_scan").mkdir()
    (screenshots / "2026-01-01.png").write_text("arquivo, não pasta")

    run_cleanup(videos, screenshots)

    assert sorted(os.listdir(screenshots)) == [
        "2026-01-01.png", "message-coco.png", "roi_scan"
    ]


def test_custom_retention_values_are_respected(media):
    videos, screenshots = media
    make_video(videos, "2026-12-08.mp4")  # 1 dia
    make_screenshot_folder(screenshots, "2026-12-07")  # 2 dias

    run_cleanup(videos, screenshots,
                video_retention_days=0, screenshot_retention_days=1)

    assert os.listdir(videos) == []
    assert os.listdir(screenshots) == []


def test_does_nothing_when_folders_do_not_exist(tmp_path):
    missing_videos = tmp_path / "videos"
    missing_screenshots = tmp_path / "screenshots"

    cleanup_old_media(TODAY, str(missing_videos), str(missing_screenshots))

    assert not missing_videos.exists()
    assert not missing_screenshots.exists()
