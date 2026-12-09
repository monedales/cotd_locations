import os

import pytest
from loguru import logger

from exceptions import VideoDateResolutionError
from video_ops import clean_debug_screenshots, resolve_video_date


def test_removes_files_from_existing_video_folder(tmp_path):
    video_folder = tmp_path / "2026-08-20"
    video_folder.mkdir()
    (video_folder / "80500.png").write_text("fake image data")

    clean_debug_screenshots(str(tmp_path))

    assert video_folder.is_dir()
    assert os.listdir(video_folder) == []


def test_leaves_already_empty_video_folder_untouched(tmp_path):
    video_folder = tmp_path / "2026-08-20"
    video_folder.mkdir()

    clean_debug_screenshots(str(tmp_path))

    assert video_folder.is_dir()
    assert os.listdir(video_folder) == []


def test_does_nothing_when_base_dir_does_not_exist(tmp_path):
    missing_dir = tmp_path / "screenshots"

    clean_debug_screenshots(str(missing_dir))

    assert not missing_dir.exists()


def test_preserves_entries_that_are_not_video_folders(tmp_path):
    video_folder = tmp_path / "2026-08-20"
    video_folder.mkdir()
    (video_folder / "80500.png").write_text("fake image data")

    fixture_file = tmp_path / "message-coco.png"
    fixture_file.write_text("static fixture, not debug output")

    roi_scan_folder = tmp_path / "roi_scan"
    roi_scan_folder.mkdir()
    (roi_scan_folder / "205000.png").write_text("debug_roi.py output")

    clean_debug_screenshots(str(tmp_path))

    assert os.listdir(video_folder) == []
    assert fixture_file.read_text() == "static fixture, not debug output"
    assert os.listdir(roi_scan_folder) == ["205000.png"]


def test_preserves_subfolders_inside_video_folder(tmp_path):
    video_folder = tmp_path / "2026-08-20"
    video_folder.mkdir()
    (video_folder / "80500.png").write_text("raw debug crop")

    final_folder = video_folder / "final"
    final_folder.mkdir()
    (final_folder / "80500.png").write_text("final debug crop")

    screenshots_folder = video_folder / "screenshots"
    screenshots_folder.mkdir()
    (screenshots_folder / "80500.png").write_text("final monster location")

    clean_debug_screenshots(str(tmp_path))

    assert sorted(os.listdir(video_folder)) == ["final", "screenshots"]
    assert (final_folder / "80500.png").read_text() == "final debug crop"
    assert (screenshots_folder / "80500.png").read_text() == \
        "final monster location"


@pytest.mark.parametrize(
    "title, expected_date",
    [
        (
            "All Monster Location September 4th 2026 - "
            "Creatures of the Deep: Fishing",
            "2026-09-04",
        ),
        (
            "All Monster Location September 3rd 2026 - "
            "Creatures of the Deep: Fishing",
            "2026-09-03",
        ),
        (
            "All Monster Location January 1st 2027 - "
            "Creatures of the Deep: Fishing",
            "2027-01-01",
        ),
        (
            "All Monster Location May 2nd 2026 - "
            "Creatures of the Deep: Fishing",
            "2026-05-02",
        ),
        (
            "All Monster Location May 21st 2026 - "
            "Creatures of the Deep: Fishing",
            "2026-05-21",
        ),
        (
            "All Monster Location May 11th 2026 - "
            "Creatures of the Deep: Fishing",
            "2026-05-11",
        ),
        (
            "All Monster Spot October 7th 2026 - "
            "Creatures of the Deep: Fishing #monsterspot",
            "2026-10-07",
        ),
    ],
)
def test_resolve_video_date_extracts_date_from_title(title, expected_date):
    upload_date = expected_date.replace("-", "")

    result = resolve_video_date(title, upload_date)

    assert result == expected_date


def test_resolve_video_date_raises_when_title_has_no_recognizable_date():
    title = "Creatures of the Deep - Monster Locations Today!"

    with pytest.raises(VideoDateResolutionError):
        resolve_video_date(title, "20260904")


def test_resolve_video_date_raises_when_month_name_is_invalid():
    title = (
        "All Monster Location Frostember 4th 2026 - "
        "Creatures of the Deep: Fishing"
    )

    with pytest.raises(VideoDateResolutionError):
        resolve_video_date(title, "20260904")


def test_resolve_video_date_trusts_title_and_warns_on_large_divergence():
    title = (
        "All Monster Location September 4th 2026 - "
        "Creatures of the Deep: Fishing"
    )
    messages = []
    handler_id = logger.add(lambda msg: messages.append(str(msg)), level="WARNING")

    try:
        result = resolve_video_date(title, "20260810")
    finally:
        logger.remove(handler_id)

    assert result == "2026-09-04"
    assert any("diverge" in message for message in messages)


def test_resolve_video_date_stays_quiet_within_tolerance():
    title = (
        "All Monster Location September 4th 2026 - "
        "Creatures of the Deep: Fishing"
    )
    messages = []
    handler_id = logger.add(lambda msg: messages.append(str(msg)), level="WARNING")

    try:
        result = resolve_video_date(title, "20260903")
    finally:
        logger.remove(handler_id)

    assert result == "2026-09-04"
    assert messages == []
