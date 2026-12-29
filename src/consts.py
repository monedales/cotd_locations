import os

MS_PER_SECOND = 1000
MIN_TEXT_LENGTH = 10
# Aviso do jogo "<jogador> is online": mesmo balão, mas não é revelação.
# Tolera o OCR trocar espaço, "l" e "i" (ex: "is onIine", "is on1ine").
ONLINE_NOTICE_PATTERN = r"\bis\s*on[li1|][li1|]ne\b"
# Candidatos separados por até este tempo são o mesmo balão na tela.
SAME_BALLOON_GAP_MS = 1000
TIME_LIMIT_MS = 15000
CONTEXT_MS = 10000

BALLOON_ROI_X1, BALLOON_ROI_Y1 = 150, 100
BALLOON_ROI_X2, BALLOON_ROI_Y2 = 470, 170

SCREENSHOTS_DIR = "../media/screenshots"
VIDEOS_DIR = "../media/videos"
# Retenção da limpeza automática (cleanup_old_media), em dias.
VIDEO_RETENTION_DAYS = 3
SCREENSHOT_RETENTION_DAYS = 14
VIDEO_FOLDER_NAME_PATTERN = r"^\d{4}-\d{2}-\d{2}$"

MAP_MONSTER_ORDER = [
    ("Paradise Island", "Shredder"),
    ("Great Lakes", "Bessie"),
    ("Costa Rica", "Don Pedro"),
    ("Alaska", "Kraken"),
    ("Australia", "Bunyip"),
    ("Scotland", "Nessie"),
    ("Thailand", "Naga"),
    ("Amazon", "Boiuna"),
]

MONSTER_LOCATIONS_DIR = "../media/monster_locations"
MONSTER_REFERENCE_IMAGE = {
    "Shredder": "shredder.png",
    "Bessie": "bessie.jpeg",
    "Don Pedro": "donpedro.jpeg",
    "Kraken": "kraken.jpeg",
    "Bunyip": "bunyip.jpeg",
    "Nessie": "nessie.jpeg",
    "Naga": "naga.jpeg",
    "Boiuna": "boiuna.jpeg",
}

SPOT_TABLE_PATH = "../data/spot_table.json"
SPOT_CYCLE_DAYS = 26
# No cluster, a variável aponta para um volume que sobrevive ao container.
# O volume não pode ser montado em `data/`: esconderia o spot_table.json.
SENT_LOG_PATH = os.getenv("SENT_LOG_PATH") or "../data/sent_log.json"
WEBHOOK_TIMEOUT_SECONDS = 30

CHANNEL_VIDEOS_URL = "https://www.youtube.com/@BrowindChannel/videos"
CHANNEL_VIDEOS_TO_CHECK = 5
PIPELINE_TIMEZONE = "America/Sao_Paulo"


VIDEO_TITLE_DATE_PATTERN = (
    r"All Monsters? \w+ (\w+) (\d{1,2})\w{0,2},? (\d{4})"
)
# Título sem o mês (ex: "All Monster Locations 28th 2026"): só dia e ano.
MONTHLESS_TITLE_PATTERN = r"All Monsters? \w+ (\d{1,2})\w{0,2},? (\d{4})"
# Só aceitamos um título sem mês se outro vídeo da listagem, com data
# completa, estiver a no máximo esta distância da data procurada.
MONTHLESS_NEIGHBOR_MAX_DAYS = 7
DATE_SANITY_TOLERANCE_DAYS = 2
# O mês do título é reconhecido pelas 3 primeiras letras (tolera typo
# no resto, ex: "Decembee"). As 12 abreviações em inglês são distintas.
MONTH_ABBREVIATIONS = (
    "jan", "feb", "mar", "apr", "may", "jun",
    "jul", "aug", "sep", "oct", "nov", "dec",
)
