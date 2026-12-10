# 🐟 Creatures of the Deep: Monster Location Notifier

Every day, the YouTuber Browind posts a video visiting the 8 maps of
*Creatures of the Deep* and revealing where each legendary monster is
hiding. This project watches that video for you: a Python pipeline
finds the exact moment each monster is revealed, grabs the screenshots,
adds the spot of the day, and posts everything to a Discord channel
for my clan, so nobody needs to watch 30 minutes of video.

![Discord notification example](docs/images/discord_example.png)

## How it works

### 1. Find today's video

The pipeline lists the channel's last 5 uploads and picks the one
whose **title** has today's date in São Paulo time (for example,
*"All Monster Location December 8, 2026"*). The title is the source of
truth for the date: YouTube's upload date is off by about a day,
which once made the pipeline process yesterday's video.

### 2. Spot the reveal moment

On every map, the same sequence happens: the bait makes a large
circular shadow, small white bubbles appear near the boat, the rod is
cast, and a **white speech balloon** pops up. That balloon is the
trigger.

| Bait shadow and bubbles | Reveal balloon (the trigger) |
|---|---|
| ![bubbles](docs/images/bubbles.png) | ![reveal balloon](docs/images/message-coco2.png) |

### 3. Look only where the balloon appears

Scanning the full frame produced many false positives (HUD numbers,
other players' nametags, the fishing minigame bar, rocks). So the
search is limited to a fixed **Region of Interest** (yellow box),
measured on real 480p frames.

![ROI on a real frame](docs/images/roi_test.png)

Inside the ROI, the frame goes to grayscale, then to pure black and
white (threshold). The balloon becomes a white rectangle, and a
contour of the right size is a candidate.

| Grayscale ROI | After threshold |
|---|---|
| ![gray](docs/images/roi_gray_test.png) | ![binary](docs/images/roi_binary_test.png) |

### 4. Filter and deduplicate

The video is sampled every 500 ms, so one reveal produces many
candidates. Candidates without readable text (OCR with Tesseract) are
discarded, close candidates are grouped into one event, and the video
is split at the 7 largest time gaps, which always leaves exactly 8
events. One map can show more than one balloon in the same event:

![another balloon in the same event](docs/images/message-coco.png)

### 5. Name the map and the monster

The first idea was to read the monster's name from the catch card
with OCR. It turned out to be unnecessary: each map always has the
same monster, and the video always visits the maps in the same order.
So the 1st event is Paradise Island (Shredder), the 2nd is Great Lakes
(Bessie), and so on.

![catch card, not used](docs/images/monster-bessie.png)

### 6. Add the spot of the day

Each monster has a few numbered spots, and they repeat in a **26-day
cycle**. The pipeline looks up the date in a community table
(`data/spot_table.json`) and, when the date is not there, predicts it
from the cycle.

### 7. Post to Discord

A date header, then one message per map with the name, the spot and 3
images: the reveal screenshot, a context screenshot from 10 seconds
before, and the monster's reference map. Some screenshots still come
out wrong (other in-game balloons look the same), which is why the
spot and the reference map always go along: they let players find the
monster anyway.

## Pipeline

### Detection & extraction

```mermaid
flowchart TD
    S["run(target_date)"] --> C1["cleanup_old_media<br/>(videos > 3 days, screenshots > 14 days)"]
    C1 --> C2["clean_debug_screenshots<br/>(loose debug crops)"]
    C2 --> T["target date<br/>(today in America/Sao_Paulo)"]
    T --> V["find_video_url_for_date<br/>(last 5 channel videos, date in title)"]
    V --> A["download_video<br/>(≤480p, named by title date)"]
    A --> B["find_monsters_frames<br/>(geometric detection in the ROI)"]
    B --> C["filter_frames_with_text<br/>(OCR text filter)"]
    C --> D["reduce_duplicates<br/>(time-proximity dedup)"]
    D --> E["separate_monsters_group<br/>(split at the 7 largest gaps)"]
    E --> F["assign_monsters_map<br/>(sequential map/monster assignment)"]
    F --> G["extract_monsters_locations<br/>(main + context frame, 10s before)"]
    G --> H["save_monster_locations<br/>(saved to disk)"]

    style S fill:#ece4f7,color:#3b2a54
    style H fill:#ece4f7,color:#3b2a54
```

### Notification

```mermaid
flowchart TD
    H["send_notification(date, [])<br/>(date header)"] --> L{"for each of the 8 maps"}
    L --> Q{"is_already_sent?"}
    Q -- yes --> L
    Q -- no --> P{"main screenshot<br/>found by timestamp?"}
    P -- no --> L
    P -- yes --> N["notify_monster<br/>(main, context if any, reference)"]
    N --> J["get_spot_for_map"]
    J --> K["find_spot_code<br/>(table, else 26-day cycle)"]
    K --> X["send_notification<br/>(Discord webhook)"]
    X -- "2xx" --> M["mark_as_sent"]
    X -- "error" --> E["log error"]
    M --> L
    E --> L

    style H fill:#ece4f7,color:#3b2a54
    style X fill:#ece4f7,color:#3b2a54
```

Re-running the pipeline is **idempotent**: `data/sent_log.json`
records each map only after Discord confirms it, so a second run skips
what already went through. A timeout that happens *after* Discord
received the message can still cause a duplicate, since the client
never gets that confirmation.

## Setup

Step by step to run the pipeline on your own machine (macOS or Linux).

### 1. Get the code

```bash
git clone https://github.com/monedales/cotd_locations.git
cd cotd_locations
```

### 2. Install the system tools

You need Python 3.14, Tesseract (OCR), ffmpeg (joins video and audio
after the download) and a JavaScript runtime (yt-dlp needs one to
download from YouTube; deno is its default).

macOS (Homebrew):

```bash
brew install python@3.14 tesseract ffmpeg deno
```

Ubuntu/Debian:

```bash
sudo apt install tesseract-ocr ffmpeg
curl -fsSL https://deno.land/install.sh | sh     # or: npm install -g deno
```

### 3. Create the virtual env and install the Python packages

From the project root:

```bash
python3.14 -m venv .venv
.venv/bin/python3.14 -m pip install -r requirements.txt
```

### 4. Configure the Discord webhook

```bash
cp .env.example .env
```

Open `.env` and paste the webhook URL after `DISCORD_WEBHOOK_URL=`.
Ask the clan admin for it in private: anyone with this URL can post in
the channel, so never commit `.env` or paste the URL in public.

### 5. Check that everything works

```bash
.venv/bin/python3.14 -m pytest
```

All tests should pass. They don't touch the network or Discord.

### 6. Run it

The code uses relative paths, so run it from inside `src/`:

```bash
cd src
../.venv/bin/python3.14 main.py                     # today's video (clan time zone)
../.venv/bin/python3.14 main.py --date 2026-12-09   # a specific day
../.venv/bin/python3.14 main.py --help              # options
```

Browind usually posts the next day's video around 8-9 PM (Brasília
time), so after that you can already run it for the next day with
`--date`. If the video for that date isn't on the channel yet, the run
stops with `VideoNotFoundError` and nothing is posted.

A full run downloads the video (~70 MB), takes a few minutes and posts
to Discord. Old videos (older than 3 days) and screenshots (older than
14 days) are deleted automatically at the start of each run.

> **Running from more than one machine:** each machine keeps its own
> `data/sent_log.json` (it is not versioned), so it only knows what *it*
> already posted. If two people run the same day, Discord gets the
> posts twice. Agree on who runs each day.

### Tests

From the project root:

```bash
python3.14 -m pytest
```

The tests never touch the network, Discord or the real Tesseract:
yt-dlp, the webhook and OCR are replaced by test doubles, and the
video functions run on a small synthetic video generated during the
test.

## Project Structure

```
cotd_locations/
├── src/
│   ├── main.py            entry point: run() executes the full pipeline
│   ├── video_ops.py       video search/download, scanning, dedup,
│   │                      map assignment, media cleanup
│   ├── image_ops.py       generic image ops (crop, contours, OCR)
│   ├── notifier.py        Discord webhook notification
│   ├── spot_table.py      spot of the day (table + 26-day cycle)
│   ├── sent_log.py        tracks confirmed notifications
│   ├── exceptions.py      pipeline exception hierarchy
│   ├── data_types.py      shared type aliases
│   └── consts.py          calibration and configuration constants
│
├── tests/                 pytest suite (+ fixtures/)
│
├── tools/
│   ├── debug_roi.py           ROI/contour calibration helper
│   ├── debug_video_info.py    inspects yt-dlp metadata
│   └── benchmark_pipeline.py  times each detection phase
│
├── data/
│   ├── spot_table.json    daily spot codes shared by the community
│   └── sent_log.json      runtime state (gitignored)
│
├── media/
│   ├── monster_locations/ reference map of each monster
│   ├── videos/            downloaded videos (gitignored, auto-cleaned)
│   └── screenshots/       pipeline output (gitignored, auto-cleaned)
│
└── docs/
    ├── images/            images used in this README
    └── spec/              technical spec (Portuguese), history, diagrams
```

## Glossary

- **yt-dlp**: tool (used here as a Python library) to list and
  download YouTube videos and read their metadata
- **OCR (Optical Character Recognition)**: reading text from images
  (here via Tesseract, to check the balloon has real text)
- **ROI (Region of Interest)**: a fixed region of the screen where the
  search is restricted, to avoid false positives elsewhere
- **Threshold (binary thresholding)**: turning a grayscale image into
  pure black and white based on a brightness cutoff
- **Geometric detection**: finding shapes by contour size and
  proportion, without fixed pixel coordinates
- **Deduplication**: keeping one detection per real event
- **Spot**: the numbered position where a monster is on a given day;
  spots repeat every 26 days
- **Webhook**: a URL that lets an app post into a Discord channel
  without a full bot
- **Idempotency**: an operation that is safe to repeat; here, running
  the pipeline twice for the same day sends nothing new

## Resources

- [OpenCV](https://opencv.org/): image processing and contour detection
- [Tesseract](https://github.com/tesseract-ocr/tesseract) /
  [pytesseract](https://github.com/madmaze/pytesseract): OCR
- [yt-dlp](https://github.com/yt-dlp/yt-dlp): video search and download
- [ffmpeg](https://ffmpeg.org/): merges video and audio after download
- [httpx](https://www.python-httpx.org/): Discord webhook requests
- [python-dotenv](https://github.com/theskumar/python-dotenv): loads
  the webhook URL from `.env`
- [loguru](https://github.com/Delgan/loguru): logging
- [pytest](https://pytest.org/): tests

## Status

- [x] Balloon detection on real videos (ROI + OCR filter + dedup)
- [x] Map/monster assignment by sequential order
- [x] Discord notification with date header, spot and 3 images
- [x] Idempotent re-runs (`sent_log.json`)
- [x] Automatic search for today's video
- [x] Spot prediction from the 26-day cycle
- [x] Automatic cleanup of old videos and screenshots
- [x] Unit test suite (pytest)
- [ ] Daily scheduled run
- [ ] Architecture restructuring (under study): the pipeline has grown
      into one long synchronous run; splitting frame capture from
      processing, possibly with Redis and a message queue such as
      RabbitMQ, is being explored as a learning step

## Credits

- **[Browind](https://www.youtube.com/@BrowindChannel)**, for posting
  the daily monster location videos that this whole project depends on
- **Rexi**, the player who discovered that the monster spots repeat in
  a cycle, and shared it with the community
- **[cloversalad](https://cloversalad.com/)**, whose spot rotation data
  is used to check the cycle prediction in the tests
- **Sabrina**, from game community, who put together the spot table
  spreadsheet

This is a fan project for my clan, not affiliated with the game or its
developers.
