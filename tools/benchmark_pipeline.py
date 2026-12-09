"""Mede o tempo de cada fase do pipeline de detecção.

Não baixa vídeo, não salva crops de debug e não notifica nada — só lê
um vídeo que já está em `../media/videos/` e cronometra as fases.

Uso (de dentro de `tools/`):

    python benchmark_pipeline.py                  # vídeo mais recente
    python benchmark_pipeline.py ../media/videos/2026-09-05.mp4
"""
import contextlib
import io
import os
import sys
import time

import cv2  # type: ignore

sys.path.insert(0, "../src")

from consts import TIME_LIMIT_MS, CONTEXT_MS, MAP_MONSTER_ORDER  # noqa: E402
from video_ops import (  # noqa: E402
    find_monsters_frames,
    filter_frames_with_text,
    reduce_duplicates,
    separate_monsters_group,
    assign_monsters_map,
    extract_monsters_locations,
)

VIDEOS_DIR = "../media/videos"
FIRST_MS = 80500
INTERVAL_MS = 500


def pick_latest_video() -> str:
    candidates = [
        os.path.join(VIDEOS_DIR, name)
        for name in os.listdir(VIDEOS_DIR)
        if name.endswith(".mp4")
    ]
    if not candidates:
        raise SystemExit(f"Nenhum .mp4 encontrado em '{VIDEOS_DIR}'.")
    return max(candidates, key=os.path.getmtime)


def timed(label: str, func, *args, **kwargs):
    """Roda `func`, silenciando prints, e devolve (resultado, segundos)."""
    sink = io.StringIO()
    start = time.perf_counter()
    with contextlib.redirect_stdout(sink):
        result = func(*args, **kwargs)
    elapsed = time.perf_counter() - start
    print(f"  {label}: {elapsed:.1f}s")
    return result, elapsed


def main() -> None:
    video_path = sys.argv[1] if len(sys.argv) > 1 else pick_latest_video()
    size_mb = os.path.getsize(video_path) / (1024 * 1024)
    print(f"Vídeo: {video_path} ({size_mb:.0f} MB)")
    print(f"Varredura a partir de {FIRST_MS}ms, de {INTERVAL_MS}ms em "
          f"{INTERVAL_MS}ms\n")
    print("Fases:")

    phases = []

    raw, elapsed = timed(
        "find_monsters_frames  ", find_monsters_frames,
        video_path, FIRST_MS, INTERVAL_MS,
    )
    phases.append(("find_monsters_frames", elapsed, len(raw)))

    filtered, elapsed = timed(
        "filter_frames_with_text", filter_frames_with_text, video_path, raw,
    )
    phases.append(("filter_frames_with_text", elapsed, len(filtered)))

    reduced, elapsed = timed(
        "reduce_duplicates     ", reduce_duplicates, filtered, TIME_LIMIT_MS,
    )
    phases.append(("reduce_duplicates", elapsed, len(reduced)))

    separated, elapsed = timed(
        "separate_monsters_group", separate_monsters_group,
        reduced, len(MAP_MONSTER_ORDER),
    )
    phases.append(("separate_monsters_group", elapsed, len(separated)))

    mapped, elapsed = timed(
        "assign_monsters_map   ", assign_monsters_map, separated,
    )
    phases.append(("assign_monsters_map", elapsed, len(mapped)))

    locations, elapsed = timed(
        "extract_monsters_locations", extract_monsters_locations,
        video_path, separated, CONTEXT_MS,
    )
    phases.append(("extract_monsters_locations", elapsed, len(locations)))

    total = sum(elapsed for _name, elapsed, _count in phases)

    print(f"\n{'fase':<28}{'tempo':>9}{'% total':>10}{'saída':>9}")
    print("-" * 56)
    for name, elapsed, count in phases:
        share = (elapsed / total * 100) if total else 0
        print(f"{name:<28}{elapsed:>8.1f}s{share:>9.1f}%{count:>9}")
    print("-" * 56)
    print(f"{'TOTAL (sem download)':<28}{total:>8.1f}s{100:>9.1f}%")

    capture = cv2.VideoCapture(video_path)
    total_frames = capture.get(cv2.CAP_PROP_FRAME_COUNT)
    fps = capture.get(cv2.CAP_PROP_FPS)
    capture.release()
    duration_ms = (total_frames / fps) * 1000 if fps else 0
    scan_seeks = max(0, int((duration_ms - FIRST_MS) // INTERVAL_MS))
    location_seeks = len(separated) * 2

    print(f"\nDuração do vídeo: {duration_ms / 60000:.1f} min")
    print("Seeks (cv2.CAP_PROP_POS_MSEC) por fase:")
    print(f"  find_monsters_frames       {scan_seeks:>6}")
    print(f"  filter_frames_with_text    {len(raw):>6}")
    print(f"  extract_monsters_locations {location_seeks:>6}")
    print(f"  {'TOTAL':<26}{scan_seeks + len(raw) + location_seeks:>6}")
    print("\n(o main.py real ainda soma os seeks do save_debug_crops: "
          f"{len(raw)} dos candidatos brutos + {len(separated)} dos finais)")


if __name__ == "__main__":
    main()
