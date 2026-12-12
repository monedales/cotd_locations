"""Testes de download_video sem rede: yt_dlp.YoutubeDL vira um dublê
que devolve metadados prontos e só registra os downloads pedidos."""
import os

import pytest
from loguru import logger

import video_ops
from exceptions import VideoDateResolutionError, VideoDownloadError
from video_ops import download_video

URL = "https://www.youtube.com/watch?v=abc"
TYPO_TITLE = (
    "All Monster Location Decembee 11th 2026 - Creatures of the Deep: "
    "Fishing #monster"
)
GOOD_TITLE = "All Monster Locations December 11th, 2026 - Creatures"


class FakeYoutubeDL:
    info: dict = {}
    downloads: list = []

    def __init__(self, options=None):
        self.options = options

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def extract_info(self, url, download=False):
        return FakeYoutubeDL.info

    def download(self, urls):
        FakeYoutubeDL.downloads.append((urls, self.options["outtmpl"]))


@pytest.fixture
def fake_ydl(monkeypatch, tmp_path):
    # download_video usa "../media/videos": roda dentro de tmp_path/src
    (tmp_path / "src").mkdir()
    monkeypatch.chdir(tmp_path / "src")
    FakeYoutubeDL.info = {"title": GOOD_TITLE, "upload_date": "20261210"}
    FakeYoutubeDL.downloads = []
    monkeypatch.setattr(video_ops.yt_dlp, "YoutubeDL", FakeYoutubeDL)
    return FakeYoutubeDL


@pytest.fixture
def warnings():
    messages = []
    handler_id = logger.add(lambda m: messages.append(str(m)), level="WARNING")
    yield messages
    logger.remove(handler_id)


def test_uses_expected_date_and_ignores_typo_in_page_title(fake_ydl, warnings):
    fake_ydl.info = {"title": "All Monster Location Xyzember 11th 2026"}

    path = download_video(URL, "2026-12-11")

    assert path == "../media/videos/2026-12-11.mp4"
    assert fake_ydl.downloads == [([URL], "../media/videos/2026-12-11.%(ext)s")]
    assert any("sem data legível" in m for m in warnings)


def test_warns_when_page_title_disagrees_with_expected_date(
        fake_ydl, warnings):
    path = download_video(URL, "2026-12-12")

    assert path == "../media/videos/2026-12-12.mp4"
    assert any("diz 2026-12-11" in m for m in warnings)


def test_stays_quiet_when_page_title_matches_expected_date(
        fake_ydl, warnings):
    fake_ydl.info = {"title": TYPO_TITLE}  # prefixo "Dec" basta

    download_video(URL, "2026-12-11")

    assert warnings == []


def test_expected_date_does_not_need_upload_date(fake_ydl):
    fake_ydl.info = {"title": GOOD_TITLE}

    assert download_video(URL, "2026-12-11").endswith("2026-12-11.mp4")


def test_without_expected_date_resolves_from_page_title(fake_ydl):
    assert download_video(URL) == "../media/videos/2026-12-11.mp4"


def test_without_expected_date_still_fails_on_unreadable_title(fake_ydl):
    fake_ydl.info = {"title": "Donut Hunt", "upload_date": "20261210"}

    with pytest.raises(VideoDateResolutionError):
        download_video(URL)


def test_without_expected_date_requires_upload_date(fake_ydl):
    fake_ydl.info = {"title": GOOD_TITLE}

    with pytest.raises(VideoDownloadError):
        download_video(URL)


def test_skips_download_when_file_already_exists(fake_ydl):
    os.makedirs("../media/videos")
    open("../media/videos/2026-12-11.mp4", "w").close()

    download_video(URL, "2026-12-11")

    assert fake_ydl.downloads == []
