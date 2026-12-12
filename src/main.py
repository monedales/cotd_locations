import argparse
from datetime import datetime
from zoneinfo import ZoneInfo

from consts import TIME_LIMIT_MS, CONTEXT_MS, PIPELINE_TIMEZONE
from image_ops import (
    load_image_grayscale,
    find_contours_from_grayscale,
    find_balloon_rect,
    show_image,
    extract_balloon_text,
)
from video_ops import (
    cleanup_old_media,
    clean_debug_screenshots,
    download_video,
    find_video_url_for_date,
    find_monsters_frames,
    save_debug_crops,
    filter_frames_with_text,
    reduce_duplicates,
    separate_monsters_group,
    assign_monsters_map,
    extract_monsters_locations,
    save_monster_locations,
)
from notifier import notify_monster, send_notification
from sent_log import is_already_sent, mark_as_sent
from exceptions import PipelineError
from loguru import logger
import os


def run_pipeline(path: str) -> tuple | None:
    image = load_image_grayscale(path)
    contours, thresh_img = find_contours_from_grayscale(
        image, thresh_val=150, max_val=255
    )
    rect = find_balloon_rect(
        contours,
        w_min=350, w_max=420,
        h_min=80, h_max=120,
    )
    show_image(thresh_img, "Binary Image")
    print(rect)

    if rect is not None:
        balloon_text = extract_balloon_text(image, rect)
        print(balloon_text)

    return rect


def today_in_pipeline_timezone() -> str:
    """Data de hoje (AAAA-MM-DD) no fuso do clã, não no fuso da máquina."""
    return datetime.now(ZoneInfo(PIPELINE_TIMEZONE)).strftime("%Y-%m-%d")


def run(target_date: str | None = None) -> None:
    """Roda a pipeline completa para `target_date` (padrão: hoje no fuso
    do clã): busca e baixa o vídeo, detecta os 8 eventos, salva os
    screenshots e notifica o Discord, pulando mapas já enviados.
    """
    cleanup_old_media(today_in_pipeline_timezone())
    clean_debug_screenshots()
    # "Hoje" no fuso do clã: o Browind posta ~20-21h (BRT) o vídeo do
    # dia seguinte, então o vídeo de hoje já saiu na noite anterior.
    if target_date is None:
        target_date = today_in_pipeline_timezone()
    video_url = find_video_url_for_date(target_date)
    logger.info(f"Vídeo de {target_date}: {video_url}")
    video_path = download_video(video_url, target_date)
    print(video_path)

    found_frames = find_monsters_frames(video_path, 80500, 500)
    save_debug_crops(video_path, found_frames)
    filtered_frames = filter_frames_with_text(video_path, found_frames)
    print(f"Antes do filtro: {len(found_frames)}")
    print(f"Depois do filtro: {len(filtered_frames)}")

    reduced_frames = reduce_duplicates(filtered_frames, TIME_LIMIT_MS)
    print(f"Depois do agrupamento: {len(reduced_frames)}")

    separated_frames = separate_monsters_group(reduced_frames, 8)
    print(f"Depois da separação por mapa: {len(separated_frames)}")

    mapped_frames = assign_monsters_map(separated_frames)
    print("Associação mapa/monstro:")
    for item in mapped_frames:
        print(item)

    reduced_for_crop = []
    for item in separated_frames:
        reduced_for_crop.append((item[0], item[1]))
    save_debug_crops(video_path, reduced_for_crop, subfolder="final")

    monster_locations = extract_monsters_locations(
        video_path, separated_frames, CONTEXT_MS
    )
    save_monster_locations(video_path, monster_locations,
                           subfolder="screenshots")

    video_name = os.path.splitext(os.path.basename(video_path))[0]
    screenshots_dir = f"../media/screenshots/{video_name}/screenshots"

    parsed_date = datetime.strptime(video_name, "%Y-%m-%d")
    friendly_date = parsed_date.strftime("%B %d, %Y")
    send_notification(friendly_date, [])

    saved_timestamps = {ts for ts, _frame in monster_locations}

    for index, item in enumerate(mapped_frames):
        timestamp, rect, text, map_data = item

        if is_already_sent(video_name, index):
            logger.info(
                f"Notificação do mapa {index} ({map_data}) em "
                f"'{video_name}' já enviada. Pulando."
            )
            continue

        # Cada evento gera até 2 imagens: contexto (timestamp - CONTEXT_MS)
        # e principal (timestamp). Procuramos pelo timestamp, não pela
        # posição na lista, porque se um frame falhar a lista encolhe e
        # as posições dos mapas seguintes desalinhariam.
        main_timestamp = timestamp
        context_timestamp = timestamp - CONTEXT_MS

        if main_timestamp not in saved_timestamps:
            logger.error(
                f"Sem screenshot principal do mapa {index} ({map_data}) em "
                f"'{video_name}'. Pulando a notificação deste mapa."
            )
            continue

        main_path = f"{screenshots_dir}/{main_timestamp}.png"
        context_path = None
        if context_timestamp in saved_timestamps:
            context_path = f"{screenshots_dir}/{context_timestamp}.png"

        try:
            notify_monster(
                map_data, [context_path, main_path], index, video_name
            )
            mark_as_sent(video_name, index)
        except (ValueError, PipelineError) as exc:
            logger.error(
                f"Falha ao notificar o mapa {index} ({map_data}) em "
                f"'{video_name}'. Seguindo para o próximo.\n"
                f"Motivo: {exc}"
            )
            continue


def valid_date(text: str) -> str:
    """Tipo do argumento --date: aceita só AAAA-MM-DD de verdade."""
    try:
        datetime.strptime(text, "%Y-%m-%d")
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"data inválida: '{text}' (use AAAA-MM-DD, ex: 2026-12-09)"
        )
    return text


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Detecta os monstros do vídeo do dia e avisa o Discord."
    )
    parser.add_argument(
        "--date",
        type=valid_date,
        default=None,
        help="dia do vídeo, AAAA-MM-DD (padrão: hoje no fuso do clã)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    run(args.date)


if __name__ == "__main__":
    # run_pipeline("../media/screenshots/message-coco.png")
    main()
