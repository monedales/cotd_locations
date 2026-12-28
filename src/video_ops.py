import cv2  # type: ignore
import yt_dlp
from datetime import datetime
import os
import re
import shutil
from loguru import logger

from consts import (
    MS_PER_SECOND,
    MIN_TEXT_LENGTH,
    ONLINE_NOTICE_PATTERN,
    SAME_BALLOON_GAP_MS,
    BALLOON_ROI_X1,
    BALLOON_ROI_Y1,
    BALLOON_ROI_X2,
    BALLOON_ROI_Y2,
    SCREENSHOTS_DIR,
    VIDEOS_DIR,
    VIDEO_RETENTION_DAYS,
    SCREENSHOT_RETENTION_DAYS,
    VIDEO_FOLDER_NAME_PATTERN,
    MAP_MONSTER_ORDER,
    VIDEO_TITLE_DATE_PATTERN,
    DATE_SANITY_TOLERANCE_DAYS,
    MONTH_ABBREVIATIONS,
    MONTHLESS_TITLE_PATTERN,
    MONTHLESS_NEIGHBOR_MAX_DAYS,
    CHANNEL_VIDEOS_URL,
    CHANNEL_VIDEOS_TO_CHECK,
)
from data_types import TimestampData, TimestampTextData, TimestampImageData, TimestampMapData
from exceptions import (
    EventCountMismatchError,
    InsufficientEventsError,
    VideoDownloadError,
    VideoDateResolutionError,
    VideoNotFoundError,
)
from image_ops import (
    crop_fixed_region,
    find_contours_from_grayscale,
    find_balloon_rect,
    extract_balloon_text,
)


def clean_debug_screenshots(base_dir: str = SCREENSHOTS_DIR) -> None:
    if not os.path.isdir(base_dir):
        return
    for entry in os.listdir(base_dir):
        entry_path = os.path.join(base_dir, entry)
        is_video_folder = re.fullmatch(VIDEO_FOLDER_NAME_PATTERN, entry)
        if os.path.isdir(entry_path) and is_video_folder:
            for inner_entry in os.listdir(entry_path):
                inner_path = os.path.join(entry_path, inner_entry)
                if os.path.isfile(inner_path):
                    os.remove(inner_path)


def _date_from_media_name(name: str) -> datetime | None:
    """Data (AAAA-MM-DD) que nomeia um vídeo ou pasta de screenshots.

    Aceita "2026-12-08", "2026-12-08.mp4" e "2026-12-08.mp4.part".
    Devolve None se o nome não começar por uma data válida.
    """
    date_part = name.split(".", 1)[0]
    if not re.fullmatch(VIDEO_FOLDER_NAME_PATTERN, date_part):
        return None
    try:
        return datetime.strptime(date_part, "%Y-%m-%d")
    except ValueError:
        return None


def _is_older_than(name: str, today: datetime, days: int) -> bool:
    media_date = _date_from_media_name(name)
    if media_date is None:
        return False
    return (today - media_date).days > days


def cleanup_old_media(
        today: str,
        videos_dir: str = VIDEOS_DIR,
        screenshots_dir: str = SCREENSHOTS_DIR,
        video_retention_days: int = VIDEO_RETENTION_DAYS,
        screenshot_retention_days: int = SCREENSHOT_RETENTION_DAYS,
        ) -> None:
    """Apaga vídeos e pastas de screenshots antigos para não acumular.

    A idade vem da data no NOME (não do mtime): apaga o que tiver mais
    de `*_retention_days` dias em relação a `today` (AAAA-MM-DD). Só
    mexe em nomes que começam com uma data; o resto é preservado.
    """
    today_date = datetime.strptime(today, "%Y-%m-%d")

    if os.path.isdir(videos_dir):
        for entry in os.listdir(videos_dir):
            entry_path = os.path.join(videos_dir, entry)
            if os.path.isfile(entry_path) and _is_older_than(
                    entry, today_date, video_retention_days):
                os.remove(entry_path)
                logger.info(f"Limpeza: vídeo antigo removido '{entry_path}'.")

    if os.path.isdir(screenshots_dir):
        for entry in os.listdir(screenshots_dir):
            entry_path = os.path.join(screenshots_dir, entry)
            is_video_folder = re.fullmatch(VIDEO_FOLDER_NAME_PATTERN, entry)
            if os.path.isdir(entry_path) and is_video_folder and \
                    _is_older_than(entry, today_date,
                                   screenshot_retention_days):
                shutil.rmtree(entry_path)
                logger.info(
                    f"Limpeza: screenshots antigos removidos '{entry_path}'."
                )


def resolve_video_date(title: str, upload_date: str) -> str:
    """Determina a data (YYYY-MM-DD) que o vídeo representa.

    Fonte principal: a data escrita no próprio título do vídeo (ex:
    "All Monster Location September 4th 2026 - Creatures of the Deep:
    Fishing"), porque é a mesma referência de calendário usada pela
    comunidade para prever os códigos em `spot_table.json`. O
    `upload_date` (metadado do yt-dlp) é usado só como checagem de
    sanidade: se divergir demais do que o título diz, loga um aviso
    (mas ainda confia no título) em vez de falhar silenciosamente como
    a heurística antiga de "upload_date + 1 dia" fazia.
    """
    title_date = parse_title_date(title)

    upload_date_parsed = datetime.strptime(upload_date, "%Y%m%d")
    days_apart = abs((title_date - upload_date_parsed).days)
    if days_apart > DATE_SANITY_TOLERANCE_DAYS:
        logger.warning(
            f"Data extraída do título "
            f"({title_date.strftime('%Y-%m-%d')}) diverge do upload_date "
            f"({upload_date_parsed.strftime('%Y-%m-%d')}) em "
            f"{days_apart} dia(s) — mais que a tolerância de "
            f"{DATE_SANITY_TOLERANCE_DAYS}. Título: '{title}'. Seguindo "
            f"com a data do título."
        )

    return title_date.strftime("%Y-%m-%d")


def parse_title_date(title: str) -> datetime:
    """Extrai a data escrita no título do vídeo (ex: 'All Monster
    Location September 4th 2026 - ...'). Levanta
    `VideoDateResolutionError` se o título não tiver data reconhecível.
    """
    match = re.search(VIDEO_TITLE_DATE_PATTERN, title)
    if not match:
        raise VideoDateResolutionError(
            f"Não foi possível extrair a data do título do vídeo: "
            f"'{title}'. Esperado um padrão como 'All Monster Location "
            f"September 4th 2026 - ...' (ou 'All Monster Spot ...')."
        )

    month_name, day, year = match.groups()
    month_prefix = month_name[:3].lower()
    try:
        if month_prefix not in MONTH_ABBREVIATIONS:
            raise ValueError(f"mês desconhecido: '{month_name}'")
        month = MONTH_ABBREVIATIONS.index(month_prefix) + 1
        title_date = datetime(int(year), month, int(day))
    except ValueError as exc:
        raise VideoDateResolutionError(
            f"Título '{title}' tem uma data em formato não reconhecido "
            f"('{month_name} {day} {year}')."
        ) from exc

    return title_date


def _monthless_title_matches(title: str, target: datetime) -> bool:
    """True se o título traz só dia e ano (sem mês) e eles batem com
    `target` (ex: "All Monster Locations 28th 2026 - ...").
    """
    match = re.search(MONTHLESS_TITLE_PATTERN, title)
    if not match:
        return False
    day, year = match.groups()
    return int(day) == target.day and int(year) == target.year


def find_video_url_for_date(
    target_date: str,
    channel_url: str = CHANNEL_VIDEOS_URL,
    max_videos: int = CHANNEL_VIDEOS_TO_CHECK,
) -> str:
    """Procura, entre os últimos `max_videos` uploads do canal, o vídeo
    cujo título tem a data `target_date` (AAAA-MM-DD) e devolve a URL.

    Usa `extract_flat` para só listar os vídeos (título + id), sem
    baixar nada nem abrir a página de cada um. Títulos sem data
    reconhecível (ex: vídeos de outro assunto) são ignorados.

    Se nenhum título tiver a data completa, aceita um sem o mês cujo dia
    e ano batam, desde que outro vídeo da listagem com data completa
    esteja perto de `target_date`. Sem essa checagem, procurar 28/11
    acharia o vídeo "28th 2026" de dezembro.
    """
    options = {
        "extract_flat": True,
        "playlistend": max_videos,
        "quiet": True,
    }
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(channel_url, download=False)
    except yt_dlp.utils.DownloadError as exc:
        raise VideoDownloadError(
            f"Falha ao listar os vídeos do canal '{channel_url}'.\n"
            f"Erro original: {exc}"
        ) from exc

    entries = (info or {}).get("entries") or []
    titles_seen = []
    target = datetime.strptime(target_date, "%Y-%m-%d")
    monthless_entry = None
    has_close_neighbor = False
    for entry in entries[:max_videos]:
        title = entry.get("title") or ""
        titles_seen.append(title)
        try:
            title_date = parse_title_date(title)
        except VideoDateResolutionError:
            if monthless_entry is None and \
                    _monthless_title_matches(title, target):
                monthless_entry = entry
            continue
        if title_date == target:
            return f"https://www.youtube.com/watch?v={entry['id']}"
        if abs((title_date - target).days) <= MONTHLESS_NEIGHBOR_MAX_DAYS:
            has_close_neighbor = True

    if monthless_entry is not None and has_close_neighbor:
        logger.warning(
            f"Título sem o mês: '{monthless_entry['title']}'. Dia e ano "
            f"batem com {target_date} e há vídeos de datas próximas na "
            f"listagem. Seguindo com ele."
        )
        return f"https://www.youtube.com/watch?v={monthless_entry['id']}"

    raise VideoNotFoundError(
        f"Nenhum dos últimos {max_videos} vídeos de '{channel_url}' é "
        f"do dia {target_date}. Títulos vistos: {titles_seen}"
    )


def _warn_if_title_disagrees(title: str, expected_date: str) -> None:
    """Confere o título da página do vídeo contra a data já conhecida
    (vinda da busca no canal). Só avisa: quem manda é `expected_date`.
    """
    try:
        title_date = parse_title_date(title).strftime("%Y-%m-%d")
    except VideoDateResolutionError as exc:
        logger.warning(
            f"Título da página do vídeo sem data legível; seguindo com "
            f"{expected_date} (da busca no canal). Motivo: {exc}"
        )
        return
    if title_date != expected_date:
        logger.warning(
            f"Título da página do vídeo diz {title_date}, mas a busca no "
            f"canal achou {expected_date}. Seguindo com {expected_date}. "
            f"Título: '{title}'."
        )


def download_video(url: str, expected_date: str | None = None) -> str:
    """Baixa o vídeo para `../media/videos/AAAA-MM-DD.mp4`.

    Se `expected_date` vier (a data que `find_video_url_for_date` já
    resolveu pelo título da listagem), ela é usada e o título da página
    só é conferido com aviso. Sem ela, a data sai do título da página.
    """
    try:
        with yt_dlp.YoutubeDL() as ydl:
            info = ydl.extract_info(url, download=False)
    except yt_dlp.utils.DownloadError as exc:
        raise VideoDownloadError(
            f"Falha ao consultar metadados do vídeo '{url}'.\n"
            f"Erro original: {exc}"
        ) from exc

    title = info.get("title", "")
    if expected_date is not None:
        _warn_if_title_disagrees(title, expected_date)
        date_str = expected_date
    else:
        upload_date = info.get("upload_date")
        if upload_date is None:
            raise VideoDownloadError(
                f"O vídeo '{url}' não possui data de upload disponível "
                f"nos metadados retornados pelo yt-dlp."
            )
        date_str = resolve_video_date(title, upload_date)

    output_path = ("../media/videos/" + date_str + ".mp4")

    options = {
        "format": "bestvideo[height<=480]+bestaudio/best[height<=480]",
        "merge_output_format": "mp4",
        "outtmpl": "../media/videos/" + date_str + ".%(ext)s",
    }
    if not os.path.exists(output_path):
        try:
            with yt_dlp.YoutubeDL(options) as ydl:
                ydl.download([url])
        except yt_dlp.utils.DownloadError as exc:
            raise VideoDownloadError(
                f"Falha ao baixar o vídeo '{url}'.\n"
                f"Erro original: {exc}"
            ) from exc

    return output_path


def find_monsters_frames(
        video_path: str,
        first_ms: int,
        intval_ms: int
        ) -> TimestampData:
    capture = cv2.VideoCapture(video_path)
    frame_width = capture.get(cv2.CAP_PROP_FRAME_WIDTH)
    frame_height = capture.get(cv2.CAP_PROP_FRAME_HEIGHT)
    print(f"Frame size (width x height): {frame_width} x {frame_height}")
    total_frames = capture.get(cv2.CAP_PROP_FRAME_COUNT)
    fps = capture.get(cv2.CAP_PROP_FPS)
    duration_sec = total_frames / fps
    duration_ms = duration_sec * MS_PER_SECOND
    print(f"Accurate Frame Count: {total_frames}")
    print(f"Accurate second count: {duration_sec}")
    current_ms = first_ms
    found_frames = []
    while (current_ms < duration_ms):
        capture.set(cv2.CAP_PROP_POS_MSEC, current_ms)
        succeed, frame = capture.read()
        if not succeed:
            logger.warning(
                f"Falha ao ler o frame em {current_ms}ms do vídeo "
                f"'{video_path}' durante a varredura. Pulando."
            )
            current_ms = current_ms + intval_ms
            continue
        gray_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        roi_frame = crop_fixed_region(
            gray_frame,
            BALLOON_ROI_Y1, BALLOON_ROI_Y2,
            BALLOON_ROI_X1, BALLOON_ROI_X2,
        )
        contours, thresh_img = find_contours_from_grayscale(
            roi_frame, thresh_val=150, max_val=255
        )
        roi_rect = find_balloon_rect(
            contours,
            w_min=220, w_max=300,
            h_min=45, h_max=80,
        )
        if roi_rect is not None:
            roi_x, roi_y, width, height = roi_rect
            rect = (
                roi_x + BALLOON_ROI_X1,
                roi_y + BALLOON_ROI_Y1,
                width, height,
            )
            found_frames.append((current_ms, rect))
        current_ms = current_ms + intval_ms
    capture.release()
    print(found_frames)
    return found_frames


def is_online_notice(text: str) -> bool:
    """True se o texto é o aviso "<jogador> is online" do jogo."""
    return re.search(ONLINE_NOTICE_PATTERN, text, re.IGNORECASE) is not None


def drop_online_notices(frames: TimestampTextData) -> TimestampTextData:
    """Remove os balões de aviso "<jogador> is online".

    O balão escreve o texto aos poucos, então o primeiro frame pode ter
    só "RAFLI MSS is o". Por isso o balão inteiro é descartado (frames
    seguidos, com até `SAME_BALLOON_GAP_MS` entre eles) quando qualquer
    frame dele tem o aviso completo.
    """
    balloons: list[TimestampTextData] = []
    for item in frames:
        if balloons and \
                item[0] - balloons[-1][-1][0] <= SAME_BALLOON_GAP_MS:
            balloons[-1].append(item)
        else:
            balloons.append([item])

    kept_frames = []
    for balloon in balloons:
        if any(is_online_notice(text) for _ts, _rect, text in balloon):
            logger.info(
                f"Balão em {balloon[0][0]}ms descartado: aviso de jogador "
                f"online ('{balloon[-1][2]}')."
            )
            continue
        kept_frames.extend(balloon)
    return kept_frames


def filter_frames_with_text(
        video_path: str,
        found_frames: TimestampData
        ) -> TimestampTextData:
    capture = cv2.VideoCapture(video_path)
    filtered_frames = []
    for timestamp_ms, rect in found_frames:
        capture.set(cv2.CAP_PROP_POS_MSEC, timestamp_ms)
        succeed, frame = capture.read()
        if not succeed:
            logger.warning(
                f"Falha ao ler o frame em {timestamp_ms}ms do vídeo "
                f"'{video_path}' durante o filtro de texto. Pulando."
            )
            continue
        gray_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        text = extract_balloon_text(gray_frame, rect)
        cleaned_text = text.strip()
        if len(cleaned_text) >= MIN_TEXT_LENGTH:
            filtered_frames.append((timestamp_ms, rect, cleaned_text))
    capture.release()
    return drop_online_notices(filtered_frames)


def save_debug_crops(
        video_path: str,
        found_frames: TimestampData,
        subfolder: str = ""
        ) -> None:
    video_name = os.path.splitext(os.path.basename(video_path))[0]
    output_dir = f"../media/screenshots/{video_name}"
    if subfolder:
        output_dir = f"{output_dir}/{subfolder}"
    os.makedirs(output_dir, exist_ok=True)

    capture = cv2.VideoCapture(video_path)
    for timestamp_ms, rect in found_frames:
        capture.set(cv2.CAP_PROP_POS_MSEC, timestamp_ms)
        succeed, frame = capture.read()
        if not succeed:
            logger.warning(
                f"Falha ao ler o frame em {timestamp_ms}ms do vídeo "
                f"'{video_path}' ao salvar recorte de debug. Pulando."
            )
            continue
        x, y, width, height = rect
        crop = crop_fixed_region(frame, y, y + height, x, x + width)
        filename = f"{output_dir}/{timestamp_ms}.png"
        cv2.imwrite(filename, crop)
    capture.release()


def extract_monsters_locations(
        video_path: str,
        frames: TimestampTextData,
        context_ms: int
        ) -> TimestampImageData:
    capture = cv2.VideoCapture(video_path)
    locations = []
    for timestamp_ms, _rect, _text in frames:
        context_timestamp_ms = timestamp_ms - context_ms
        capture.set(cv2.CAP_PROP_POS_MSEC, context_timestamp_ms)
        succeed, context_frame = capture.read()
        if succeed:
            locations.append((context_timestamp_ms, context_frame))
        else:
            logger.warning(
                f"Falha ao ler o frame de contexto em "
                f"{context_timestamp_ms}ms do vídeo '{video_path}'. "
                f"Notificação seguirá sem a imagem de contexto deste evento."
            )
        capture.set(cv2.CAP_PROP_POS_MSEC, timestamp_ms)
        succeed, frame = capture.read()
        if not succeed:
            logger.error(
                f"Falha ao ler o frame principal em {timestamp_ms}ms do "
                f"vídeo '{video_path}'. Este evento não terá screenshot "
                f"final para notificação."
            )
            continue
        locations.append((timestamp_ms, frame))
    capture.release()
    return locations


def save_monster_locations(
        video_path: str,
        locations: TimestampImageData,
        subfolder: str = ""
        ) -> None:
    video_name = os.path.splitext(os.path.basename(video_path))[0]
    output_dir = f"../media/screenshots/{video_name}"
    if subfolder:
        output_dir = f"{output_dir}/{subfolder}"
    os.makedirs(output_dir, exist_ok=True)

    for timestamp_ms, frame in locations:
        filename = f"{output_dir}/{timestamp_ms}.png"
        cv2.imwrite(filename, frame)


def reduce_duplicates(
        frames: TimestampTextData,
        time_limit_ms: int
        ) -> TimestampTextData:
    if not frames:
        return []
    groups = []
    current_group = [frames[0]]

    for item in frames[1:]:
        last_timestamp = current_group[-1][0]
        if item[0] - last_timestamp <= time_limit_ms:
            current_group.append(item)
        else:
            groups.append(current_group)
            current_group = [item]

    groups.append(current_group)

    reduced_frames = []
    for group in groups:
        reduced_frames.append(group[-1])

    return reduced_frames


def separate_monsters_group(frames: TimestampTextData,
                            monsters: int) -> TimestampTextData:
    len_list = len(frames)
    if len_list < monsters:
        raise InsufficientEventsError(
            f"Eram esperados pelo menos {monsters} eventos para separar "
            f"por mapa, mas só {len_list} foram encontrados após o "
            f"filtro e a deduplicação."
        )
    time_gap = []
    for i in range(1, len_list):
        gap = frames[i][0] - frames[i-1][0]
        time_gap.append((gap, i))
    sorted_gaps = sorted(time_gap, reverse=True)
    cuts = monsters - 1
    top_gaps = sorted_gaps[:cuts]
    cut_pos = []
    for item in top_gaps:
        cut_pos.append(item[1])
    sorted_cut_pos = sorted(cut_pos)
    boundaries = [0] + sorted_cut_pos + [len_list]
    groups = []
    for idx in range(monsters):
        start = boundaries[idx]
        end = boundaries[idx + 1]
        piece = frames[start:end]
        groups.append(piece)
    final_frames = []
    for group in groups:
        final_frames.append(group[-1])
    return final_frames


def assign_monsters_map(frames: TimestampTextData) -> TimestampMapData:
    expected = len(MAP_MONSTER_ORDER)
    if len(frames) != expected:
        raise EventCountMismatchError(
            f"Eram esperados exatamente {expected} eventos para associar "
            f"aos mapas, mas {len(frames)} foram recebidos."
        )
    result = []
    for i, item in enumerate(frames):
        map_data = MAP_MONSTER_ORDER[i]
        timestamp, rect, text = item
        result.append((timestamp, rect, text, map_data))
    return result
