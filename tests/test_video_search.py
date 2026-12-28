from datetime import datetime

import pytest
import yt_dlp

import video_ops
from exceptions import (
    VideoDateResolutionError,
    VideoDownloadError,
    VideoNotFoundError,
)
from video_ops import find_video_url_for_date, parse_title_date

# Títulos reais do canal (2026-12-08): o formato varia de um dia pro outro
REAL_TITLES = [
    ("All Monster Location December 7th 2026 - Creatures of the Deep: "
     "Fishing #monster ", "2026-12-07"),
    ("All Monster Locations December 8, 2026 - Creatures of the Deep: "
     "Fishing #monster", "2026-12-08"),
    ("All Monster Locations December 9th, 2026 - Creatures of the Deep: "
     "fishing #monsterhunter", "2026-12-09"),
    ("All Monster Spot September 21st 2026 - ...", "2026-09-21"),
]


@pytest.mark.parametrize("title, expected", REAL_TITLES)
def test_parse_title_date_handles_real_title_variants(title, expected):
    assert parse_title_date(title) == datetime.fromisoformat(expected)


def test_parse_title_date_rejects_unrelated_title():
    with pytest.raises(VideoDateResolutionError):
        parse_title_date("| Day 2 | ADRENALINE RUSH! Donut Hunt #donuthunt")


class FakeYoutubeDL:
    """Substitui o yt_dlp.YoutubeDL: devolve uma listagem pronta em vez
    de acessar a internet, e guarda as opções recebidas."""
    entries: list = []
    error: Exception | None = None
    last_options: dict | None = None

    def __init__(self, options=None):
        FakeYoutubeDL.last_options = options

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def extract_info(self, url, download=False):
        if FakeYoutubeDL.error:
            raise FakeYoutubeDL.error
        return {"entries": FakeYoutubeDL.entries}


@pytest.fixture
def fake_ydl(monkeypatch):
    FakeYoutubeDL.entries = [
        {"id": "donut2", "title": "| Day 2 | Donut Hunt #donuthunt"},
        {"id": "dec09", "title": REAL_TITLES[2][0]},
        {"id": "dec08", "title": REAL_TITLES[1][0]},
        {"id": "dec07", "title": REAL_TITLES[0][0]},
    ]
    FakeYoutubeDL.error = None
    monkeypatch.setattr(video_ops.yt_dlp, "YoutubeDL", FakeYoutubeDL)
    return FakeYoutubeDL


def test_returns_url_of_video_matching_target_date(fake_ydl):
    url = find_video_url_for_date("2026-12-08")
    assert url == "https://www.youtube.com/watch?v=dec08"


def test_skips_newer_video_of_next_day(fake_ydl):
    # O vídeo do dia 09 sai na noite do dia 08: não pode ser escolhido
    assert find_video_url_for_date("2026-12-07").endswith("dec07")


def test_only_lists_without_downloading(fake_ydl):
    find_video_url_for_date("2026-12-08", max_videos=5)
    assert fake_ydl.last_options["extract_flat"] is True
    assert fake_ydl.last_options["playlistend"] == 5


def test_respects_max_videos_limit(fake_ydl):
    with pytest.raises(VideoNotFoundError):
        find_video_url_for_date("2026-12-07", max_videos=3)


def test_raises_when_no_video_for_date(fake_ydl):
    with pytest.raises(VideoNotFoundError, match="2026-12-10"):
        find_video_url_for_date("2026-12-10")


def test_wraps_yt_dlp_errors(fake_ydl):
    fake_ydl.error = yt_dlp.utils.DownloadError("sem rede")
    with pytest.raises(VideoDownloadError):
        find_video_url_for_date("2026-12-08")


@pytest.mark.parametrize(
    "title, expected",
    [
        # typo real do Browind em 11/12/2026
        ("All Monster Location Decembee 11th 2026 - Creatures of the Deep: "
         "Fishing #monster", "2026-12-11"),
        ("All Monster Location december 1st 2026 - x", "2026-12-01"),
        ("All Monster Location Sept 9th, 2026 - x", "2026-09-09"),
    ],
)
def test_parse_title_date_tolerates_typo_after_month_prefix(title, expected):
    assert parse_title_date(title) == datetime.fromisoformat(expected)


@pytest.mark.parametrize(
    "title",
    [
        "All Monster Location Dceember 11th 2026 - x",  # typo no prefixo
        "All Monster Location February 30th 2026 - x",  # dia inexistente
    ],
)
def test_parse_title_date_rejects_unknown_prefix_or_impossible_day(title):
    with pytest.raises(VideoDateResolutionError):
        parse_title_date(title)


def test_finds_video_even_when_listing_title_has_month_typo(fake_ydl):
    fake_ydl.entries = [
        {"id": "dec11", "title": "All Monster Location Decembee 11th 2026 - x"},
    ]
    assert find_video_url_for_date("2026-12-11") == (
        "https://www.youtube.com/watch?v=dec11"
    )


# Listagem real do canal em 28/12/2026: o vídeo do dia veio sem o mês
MONTHLESS_LISTING = [
    {"id": "donut", "title": "PUSH LEVEL 216-238! DONUT HUNT"},
    {"id": "dec28", "title": "All Monster Locations 28th 2026 - Creatures "
                             "of the Deep: Fishing #monsterhunter"},
    {"id": "dec27", "title": "All Monster Locations December 27th, 2026 - "
                             "Creatures of the Deep: Fishing #monster"},
    {"id": "dec26", "title": "All Monster Locations December 26, 2026 - "
                             "Creatures of the Deep: Fishing"},
]


def test_finds_video_when_title_has_no_month(fake_ydl):
    fake_ydl.entries = MONTHLESS_LISTING
    assert find_video_url_for_date("2026-12-28").endswith("v=dec28")


@pytest.mark.parametrize(
    "target_date",
    [
        "2026-11-28",  # mesmo dia, outro mês
        "2025-12-28",  # mesmo dia e mês, outro ano
        "2026-12-29",  # outro dia
    ],
)
def test_monthless_title_is_not_used_for_other_dates(fake_ydl, target_date):
    fake_ydl.entries = MONTHLESS_LISTING
    with pytest.raises(VideoNotFoundError):
        find_video_url_for_date(target_date)


def test_monthless_title_needs_a_dated_neighbor(fake_ydl):
    fake_ydl.entries = MONTHLESS_LISTING[:2]
    with pytest.raises(VideoNotFoundError):
        find_video_url_for_date("2026-12-28")


def test_full_date_wins_over_monthless_title(fake_ydl):
    fake_ydl.entries = MONTHLESS_LISTING[:2] + [
        {"id": "full", "title": "All Monster Locations December 28th, 2026"},
    ]
    assert find_video_url_for_date("2026-12-28").endswith("v=full")
