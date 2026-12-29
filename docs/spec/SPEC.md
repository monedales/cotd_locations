# Creatures of the Deep — Monster Location Notifier

**Criado em**: 2026-08-21
**Última atualização**: 2026-12-28

Este arquivo descreve **como o projeto funciona hoje**. O caminho até
aqui (decisões abandonadas, incidentes, calibrações) está em
[HISTORICO.md](HISTORICO.md).

## 1. Objetivo

Detectar automaticamente o momento em que o monstro de cada um dos 8
mapas é revelado no vídeo diário do canal do Browind (YouTube) e
notificar o clã no Discord com o screenshot da localização, o nome do
mapa/monstro e o spot do dia.

## 2. Contexto do jogo

### 2.1 Mapas e monstros

O vídeo (~23-35 min) passa sempre pelos 8 mapas nesta ordem fixa. O
monstro é fixo por mapa (`MAP_MONSTER_ORDER` em `consts.py`):

| # | Mapa | Monstro |
|---|------|---------|
| 0 | Paradise Island | Shredder |
| 1 | Great Lakes | Bessie |
| 2 | Costa Rica | Don Pedro |
| 3 | Alaska | Kraken |
| 4 | Australia | Bunyip |
| 5 | Scotland | Nessie |
| 6 | Thailand | Naga |
| 7 | Amazon | Boiuna |

### 2.2 Sequência de eventos em cada mapa

1. Isca de monstro lançada → sombra circular maior na água
2. Bolhas brancas pequenas aparecem perto do barco
3. Vara é lançada sobre as bolhas
4. Balão branco de fala aparece numa região fixa da tela → **gatilho
   da captura**
5. Card de captura pós-pesca (nome, raridade, peso) → não é usado

### 2.3 Spots e ciclo de 26 dias

- Cada monstro tem alguns spots possíveis, numerados (1, 2, 3...). A
  imagem de referência de cada monstro em `media/monster_locations/`
  mostra os números no mapa.
- A comunidade representa o dia com um **código de 8 dígitos**, um
  por mapa, na ordem da tabela acima (ex: `11333133`).
- Os spots se repetem num **ciclo de 26 dias** (`SPOT_CYCLE_DAYS`):
  duas datas separadas por um múltiplo de 26 dias têm o mesmo código.
  Padrão descoberto pelo jogador Rexi e usado pelo site cloversalad.
- O cloversalad guarda, por monstro, uma data inicial e uma lista de
  26 spots; o spot do dia é `rotation[dias_desde_o_inicio % 26]`. O dia
  do jogo vira às 4h da manhã (hora local − 4h).

## 3. Como o pipeline funciona hoje

Ponto de entrada: `src/main.py`, função `run(target_date=None)`.
Precisa ser executado de dentro de `src/` (os caminhos são relativos,
`../media`, `../data`).

1. Limpeza: `cleanup_old_media(hoje)` apaga vídeos com mais de 3 dias
   e pastas de screenshots com mais de 14 dias (seção 10). Depois,
   `clean_debug_screenshots()` apaga os arquivos soltos das pastas
   `media/screenshots/AAAA-MM-DD/` de execuções anteriores.
2. Data alvo: `target_date` ou, se não vier, **hoje no fuso
   `America/Sao_Paulo`** (`today_in_pipeline_timezone`). O Browind
   posta por volta de 20-21h (BRT) o vídeo do dia seguinte, então o
   vídeo de hoje já existe desde a noite anterior.
3. `find_video_url_for_date` procura, entre os 5 últimos vídeos do
   canal, o que tem a data alvo no título.
4. `download_video` baixa em ≤480p e salva como
   `media/videos/AAAA-MM-DD.mp4` (data tirada do título).
5. Detecção: `find_monsters_frames` (geometria na ROI) →
   `filter_frames_with_text` (OCR) → `reduce_duplicates` (tempo) →
   `separate_monsters_group` (7 maiores gaps) → `assign_monsters_map`
   (ordem).
6. `extract_monsters_locations` pega 2 frames coloridos por evento:
   contexto (10s antes) e principal. `save_monster_locations` grava em
   `media/screenshots/AAAA-MM-DD/screenshots/<timestamp>.png`.
   Recortes de debug vão para `media/screenshots/AAAA-MM-DD/` e
   `.../final/`.
7. Notificação: uma mensagem só de texto com a data (ex:
   `"October 07, 2026"`), depois uma mensagem por mapa com
   `"{mapa} - {monstro}"`, `"Spot: {n}"` e 3 imagens (principal,
   contexto, referência do monstro). As imagens de cada mapa são
   achadas pelo **timestamp** do evento (principal = `timestamp`,
   contexto = `timestamp - CONTEXT_MS`), não pela posição na lista.
   Sem o print principal, o mapa é pulado com `error`; sem o contexto,
   vai só com principal e referência. Mapas já registrados em
   `data/sent_log.json` são pulados; uma falha de envio (`ValueError`
   ou qualquer `PipelineError`) é logada e o loop segue para o próximo
   mapa.

Diagramas: `docs/spec/pipeline_diagram.mmd` (detecção) e
`docs/spec/notification_diagram.mmd` (notificação).

## 4. Módulos e funções

### `image_ops.py` — operações genéricas de imagem

- `load_image_grayscale(path)`: lê a imagem em escala de cinza.
- `crop_fixed_region(image, y1, y2, x1, x2)`: recorte por slice.
- `find_contours_from_grayscale(image, thresh_val, max_val)`: threshold
  binário + `findContours`; devolve `(contornos, imagem_binária)`.
- `find_balloon_rect(contours, w_min, w_max, h_min, h_max)`: devolve o
  **primeiro** bounding box dentro da faixa de tamanho, ou `None`.
- `extract_balloon_text(image, rect)`: recorta o `rect` e roda o
  Tesseract.
- `show_image(image, window_name)`: janela de debug.

### `video_ops.py` — vídeo, detecção e agrupamento

- `clean_debug_screenshots(base_dir)`: remove só **arquivos** dentro de
  pastas com nome de data (`VIDEO_FOLDER_NAME_PATTERN`); preserva
  subpastas e qualquer coisa fora dessas pastas.
- `cleanup_old_media(today, ...)`: apaga `media/videos/<data>.*` com
  mais de `VIDEO_RETENTION_DAYS` dias e `media/screenshots/<data>/`
  inteira com mais de `SCREENSHOT_RETENTION_DAYS` dias. A idade vem da
  **data no nome** comparada com `today`, não da data de modificação.
  Nomes que não começam com data são preservados.
- `parse_title_date(title)`: extrai a data do título com
  `VIDEO_TITLE_DATE_PATTERN`. Aceita "Monster"/"Monsters", qualquer
  palavra depois ("Location", "Spot"...), sufixo ordinal opcional e
  vírgula opcional (`"December 8, 2026"`, `"September 9th, 2026"`).
  O mês é reconhecido pelas **3 primeiras letras** (`MONTH_ABBREVIATIONS`),
  sem diferenciar maiúsculas, então typo depois delas passa
  (`"Decembee"` → December). Título sem data, prefixo de mês
  desconhecido (`"Dceember"`) ou dia impossível →
  `VideoDateResolutionError`.
- `resolve_video_date(title, upload_date)`: data do título; o
  `upload_date` do yt-dlp é só checagem de sanidade
  (`DATE_SANITY_TOLERANCE_DAYS = 2`). Se divergir, loga `warning` e
  segue com o título.
- `find_video_url_for_date(target_date, channel_url, max_videos)`:
  lista o canal com `extract_flat` (só título e id, sem baixar),
  ignora títulos sem data, devolve a URL do vídeo da data alvo. Se
  nenhum título tiver a data completa, aceita um **sem o mês** (`"All
  Monster Locations 28th 2026"`) quando dia e ano batem **e** outro
  vídeo da listagem, com data completa, está a até
  `MONTHLESS_NEIGHBOR_MAX_DAYS` dias da data alvo; loga `warning`.
  Nenhum vídeo da data → `VideoNotFoundError`; erro do yt-dlp →
  `VideoDownloadError`.
- `download_video(url, expected_date=None)`: lê metadados e decide a
  data. Com `expected_date` (o que `run` passa, vindo da busca no
  canal), usa essa data e só **avisa** se o título da página divergir
  ou não tiver data legível; nem precisa de `upload_date`. Sem ela,
  resolve pelo título da página com `resolve_video_date`. Depois
  baixa `bestvideo[height<=480]+bestaudio` com merge para `.mp4`. Se o
  arquivo da data já existe, **não baixa de novo**.
- `find_monsters_frames(video_path, first_ms, intval_ms)`: a cada
  `intval_ms`, lê o frame, recorta a ROI, procura o balão e devolve
  `(timestamp, rect)` já em coordenadas do frame inteiro. Hoje é
  chamada com `first_ms=80500`, `intval_ms=500`.
- `filter_frames_with_text(video_path, found_frames)`: roda OCR em cada
  candidato, mantém os com pelo menos `MIN_TEXT_LENGTH` caracteres e
  passa o resultado por `drop_online_notices`.
- `is_online_notice(text)` / `drop_online_notices(frames)`: descartam o
  aviso `"<jogador> is online"`, que usa o mesmo balão da revelação. O
  jogo escreve o texto aos poucos, então o **balão inteiro** (frames
  com até `SAME_BALLOON_GAP_MS` entre si) sai se qualquer frame dele
  tiver o aviso.
- `reduce_duplicates(frames, time_limit_ms)`: agrupa candidatos
  seguidos com diferença ≤ `time_limit_ms` em relação ao último do
  grupo; devolve o último de cada grupo. Lista vazia → lista vazia.
- `separate_monsters_group(frames, monsters)`: usa os `monsters - 1`
  maiores intervalos de tempo como cortes e devolve o último item de
  cada grupo, garantindo exatamente `monsters` eventos. Menos eventos
  que `monsters` → `InsufficientEventsError`.
- `assign_monsters_map(frames)`: associa cada evento, por posição, ao
  par de `MAP_MONSTER_ORDER`. Quantidade diferente de 8 →
  `EventCountMismatchError`.
- `extract_monsters_locations(video_path, frames, context_ms)`: para
  cada evento devolve `(timestamp - context_ms, frame)` e
  `(timestamp, frame)`, nessa ordem.
- `save_debug_crops(...)` / `save_monster_locations(...)`: gravam
  recortes de debug e frames finais em PNG.

### `spot_table.py` — spot do dia

- `find_spot_code(date_str, table)`: usa a data da tabela se existir;
  senão procura uma data conhecida a um múltiplo de 26 dias (funciona
  para o futuro e o passado). Sem correspondência ou data malformada →
  `SpotTableError`.
- `get_spot_for_map(map_index, date_str, table_path)`: lê
  `data/spot_table.json`, valida que o código tem 8 dígitos e devolve o
  dígito do mapa como `int`.
- `data/spot_table.json`: `{"AAAA-MM-DD": "8 dígitos"}`, importado à mão
  da planilha da comunidade (Sabrina). Hoje cobre 2026-08-21 a
  2026-11-30; depois disso a previsão pelo ciclo cobre tudo.

### `notifier.py` — Discord

- `get_webhook_url()`: lê `DISCORD_WEBHOOK_URL` do `.env`; ausente →
  `ValueError`.
- `send_notification(message, image_paths)`: POST `multipart/form-data`
  com `payload_json` e `files[i]`, timeout de `WEBHOOK_TIMEOUT_SECONDS`.
  Imagem ausente → `MissingImageError`; erro HTTP ou de conexão →
  `ValueError` com contexto.
- `notify_monster(map_data, event_image_paths, map_index, date_str)`:
  recebe as imagens do evento **na ordem [contexto, principal]** (não
  reordena). O contexto pode ser `None` quando o frame não foi lido.
  Monta a mensagem, tenta o spot (se falhar, loga aviso e envia sem a
  linha de spot) e envia `[principal, contexto, referência]`, sem os
  `None`.

### `sent_log.py` — idempotência

- `load_sent_log()`, `is_already_sent(date_str, map_index)`,
  `mark_as_sent(date_str, map_index)` sobre `data/sent_log.json`
  (`{"AAAA-MM-DD": [índices já enviados]}`). A variável de ambiente
  `SENT_LOG_PATH` troca o caminho (usada no cluster). Um mapa só é marcado
  depois que o Discord respondeu 2xx.

### `main.py` — orquestração

- `run(target_date=None)`: fluxo da seção 3.
- `today_in_pipeline_timezone()`: data de hoje em `PIPELINE_TIMEZONE`.
- `run_pipeline(path)`: versão antiga sobre **imagem estática** (com
  faixa de tamanho de prints em alta resolução), usada só para debug.

### `tools/` — scripts de apoio (fora do pipeline)

- `debug_roi.py`: desenha a ROI num frame real, varre janelas de tempo
  e lista contornos brutos para medir o balão. Usado para recalibrar.
- `debug_video_info.py`: mostra todos os metadados do yt-dlp sem baixar.
- `benchmark_pipeline.py`: cronometra cada fase da detecção num vídeo
  já baixado, sem notificar.

## 5. Tipos, exceções e tratamento de erro

**Tipos** (`data_types.py`): `Rect`, `MapData`, `TimestampData`,
`TimestampTextData`, `TimestampImageData`, `TimestampMapData`. O
arquivo não se chama `types.py` para não colidir com a biblioteca
padrão.

**Exceções** (`exceptions.py`): base `PipelineError` (guarda
`message`) e 8 subclasses sem campos extras:

| Exceção | Onde nasce | O que acontece |
|---|---|---|
| `VideoNotFoundError` | `find_video_url_for_date` | interrompe |
| `VideoDownloadError` | listagem/metadados/download | interrompe |
| `VideoDateResolutionError` | título sem data | interrompe |
| `InsufficientEventsError` | < 8 eventos após dedup | interrompe |
| `EventCountMismatchError` | `assign_monsters_map` ≠ 8 | interrompe |
| `SpotTableError` | spot não encontrado | aviso, envia sem spot |
| `MissingImageError` | imagem ausente no envio | `error`, pula o mapa |
| `FrameReadError` | definida, não usada hoje | — |

**Regra de severidade**: falha de leitura de frame na varredura ampla
(`find_monsters_frames`, `filter_frames_with_text`, `save_debug_crops`)
→ `warning` e segue (é 1 de ~88 tentativas). Em
`extract_monsters_locations`, falha no frame de contexto → `warning`;
no frame principal → `error` e o evento fica sem screenshot. Regra
geral: seguir com a fonte mais confiável e avisar; abortar só quando
não sobra fonte confiável. Nunca falhar em silêncio.

**Logging**: `loguru` no terminal, sem arquivo de log.

## 6. Constantes e calibração (`consts.py`)

Calibração medida em frames reais do vídeo **480p**. Se a resolução
mudar, recalibrar com `tools/debug_roi.py`.

| Constante | Valor | Para quê |
|---|---|---|
| `BALLOON_ROI_*` | (150,100) a (470,170) | região onde o balão aparece |
| faixa do balão (em `find_monsters_frames`) | largura 220-300, altura 45-80 | filtro geométrico |
| threshold | 150 / 255 | binarização |
| `MIN_TEXT_LENGTH` | 10 | OCR mínimo para aceitar candidato |
| `ONLINE_NOTICE_PATTERN` | regex | aviso `"is online"`, tolera erro de OCR |
| `SAME_BALLOON_GAP_MS` | 1000 | frames do mesmo balão na tela |
| `TIME_LIMIT_MS` | 15000 | agrupamento por tempo |
| `CONTEXT_MS` | 10000 | screenshot de contexto |
| `first_ms` / `intval_ms` (em `run()`) | 80500 / 500 | início e passo da varredura |
| `SPOT_CYCLE_DAYS` | 26 | ciclo dos spots |
| `WEBHOOK_TIMEOUT_SECONDS` | 30 | timeout do POST |
| `CHANNEL_VIDEOS_URL` | `@BrowindChannel/videos` | canal |
| `CHANNEL_VIDEOS_TO_CHECK` | 5 | vídeos olhados na busca |
| `PIPELINE_TIMEZONE` | `America/Sao_Paulo` | "hoje" do clã |
| `DATE_SANITY_TOLERANCE_DAYS` | 2 | título vs `upload_date` |
| `MONTH_ABBREVIATIONS` | `("jan", …, "dec")` | mês do título pelo prefixo |
| `MONTHLESS_TITLE_PATTERN` | regex | título só com dia e ano |
| `MONTHLESS_NEIGHBOR_MAX_DAYS` | 7 | distância do vídeo vizinho que confirma o mês |
| `MONSTER_REFERENCE_IMAGE` | dict monstro → arquivo | extensões variam |
| `VIDEOS_DIR` | `../media/videos` | onde ficam os vídeos baixados |
| `VIDEO_RETENTION_DAYS` | 3 | idade máxima de um vídeo |
| `SCREENSHOT_RETENTION_DAYS` | 14 | idade máxima de uma pasta de screenshots |

## 7. Integração Discord

- **Webhook**, não bot: só precisa de um POST, não exige processo
  24/7 nem token. Limitação: só escreve, não lê o canal.
- Webhook real do clã no canal `monster-location`; o de teste fica num
  servidor pessoal ("Captain Hook"). URL no `.env`
  (`DISCORD_WEBHOOK_URL`), `.env.example` versionado.
- Limite da idempotência: se o Discord entregar a mensagem mas a
  resposta não chegar (timeout), o mapa não é marcado e será reenviado
  na próxima execução. Resolver de verdade exigiria ler o canal, ou
  seja, um bot.
- Evolução futura: migrar para bot (aprendizado de OAuth2, permissões,
  processo longo).

## 8. Decisões técnicas

- **OpenCV** em vez de Pillow, para aprender uma biblioteca só.
- **Detecção geométrica** do balão (contornos + tamanho), sem depender
  de idioma. **OCR** serve só como filtro de validação.
- **Mapa/monstro pela ordem** dos eventos, não por OCR do card de
  captura: o monstro é fixo por mapa.
- **`cv2.VideoCapture`** em vez de `ffmpeg-python`: o frame já chega
  como array.
- **Data do vídeo pelo título**, não pelo `upload_date`: o título usa o
  mesmo calendário da comunidade e não depende de fuso.
- **Vídeo do dia por busca no canal** (título = data de hoje em BRT),
  não por URL fixa.
- **Data lida uma vez só, na busca**: o título da listagem do canal e o
  da página do vídeo podem diferir (um corrigido, outro com typo). A
  data achada na busca é passada para `download_video`; o título da
  página vira só conferência. Fallback para `upload_date` descartado:
  ele é a véspera (o vídeo sai ~20-21h BRT do dia anterior).
- **Spot pela tabela + ciclo de 26 dias**, sem depender de alguém
  atualizar a tabela.
- **`httpx` síncrono**: o pipeline é todo síncrono.
- **Segredos** em `.env` + `python-dotenv`.

## 9. Testes

- Ficam em `tests/` na raiz; `pytest.ini` aponta `testpaths = tests`.
  `tests/conftest.py` põe `src/` no `sys.path` e faz `chdir` para
  `src/` em cada teste.
- Rodar da raiz: `.venv/bin/python3.14 -m pytest`.
- Regras: sem rede, sem Tesseract real, sem Discord real. yt-dlp,
  `httpx.post`, `load_dotenv` e o OCR são trocados por dublês.
- Funções que abrem vídeo usam um **vídeo sintético** gerado no teste,
  com um balão desenhado em momentos conhecidos.
- `tests/fixtures/cloversalad_rotations.json`: retrato offline das
  rotações do cloversalad; os testes conferem que a tabela e a previsão
  por ciclo batem com ele por um ano.
- Estado em 2026-12-28: 163 testes passando, no Mac e no
  container (a limpeza de media fica em `tests/test_media_cleanup.py`).
  Cobertura medida em 2026-12-08: 95%.
- Para testar `logger.warning` do loguru, usar um sink temporário
  (`logger.add(...)` / `logger.remove(id)`), não `capsys`.

**Casos ainda não cobertos** (precisariam de prints reais do jogo;
não há plano de extrair esses frames agora):

- Balão do pássaro (aviso de monstro) não deve ser confundido com o
  balão de revelação.
- Balão pequeno do player não deve disparar.
- Alaska com iceberg branco, sem balão, não deve disparar; iceberg
  junto com o balão do pássaro é o caso mais difícil.
- Telas de menu abertas por cima do jogo, ex: tela de iscas (`Lures`)
  ou loja de varas (Australia em 2026-12-28). Ideia a validar em mais
  vídeos: descartar o retângulo que encosta na borda direita da ROI.
- Outros falsos positivos já vistos em vídeo: números do HUD, nametag
  de outro jogador, barra do minigame, textura de rocha, transição
  entre mapas.

### Prints errados: limitação aceita

Mesmo com ROI, OCR e agrupamento, alguns prints saem errados (vários
na postagem de 2026-10-07). Não há como garantir 100%. Por isso cada
notificação traz, além do print principal, o **spot do dia** (que não
depende do vídeo) e a **imagem de contexto** (10s antes) junto da
referência do monstro: com isso a pessoa consegue se localizar mesmo
quando o print principal está errado.

## 10. Media, versionamento e limpeza

**O que é versionado em `media/`:**

- `media/monster_locations/`: imagens de referência dos monstros,
  usadas em toda notificação. Versionada.
- `media/videos/` e `media/screenshots/`: saída do pipeline. **Não**
  versionadas e limpas automaticamente.

**Imagens de documentação** (`docs/images/`, versionadas): prints de
desenvolvimento que explicam a lógica e vão ilustrar o README:
`bubbles.png`, `message-coco.png`, `message-coco2.png`,
`monster-bessie.png`, `roi_test.png`, `roi_gray_test.png`,
`roi_binary_test.png`.

**Limpeza automática** (`cleanup_old_media`, no início de cada
`run()`):

| O quê | Apagado depois de |
|---|---|
| `media/videos/<data>.*` | 3 dias (`VIDEO_RETENTION_DAYS`) |
| `media/screenshots/<data>/` | 14 dias (`SCREENSHOT_RETENTION_DAYS`) |

A idade é a diferença entre a data no nome e hoje em
`America/Sao_Paulo`. Arquivos e pastas sem data no nome nunca são
apagados.

**`.gitignore`** (versionado): ignora só `media/videos/`,
`media/screenshots/`, `.venv/`, `__pycache__/`, `.pytest_cache/`,
`.env`, `.claude/` e `data/sent_log.json`. A documentação (`docs/`,
incluindo esta SPEC) é versionada.

**Adiado**: fixtures de testes com prints reais do jogo (ver casos não
cobertos na seção 9).

## 11. Container (Docker)

O `Dockerfile` na raiz gera uma imagem com tudo que a pipeline precisa.

- Base `python:3.14` (versão fixa, igual à do `.venv`; `latest` muda
  sozinha).
- Pacotes do sistema: `libgl1` (OpenCV), `ffmpeg` (o yt-dlp junta
  imagem e som) e `tesseract-ocr`. O Deno, runtime JS do yt-dlp, é
  copiado da imagem oficial `denoland/deno`.
- `PYTHONUNBUFFERED=1`: os `print` aparecem no log na hora.
- As camadas vão do que menos muda pro que mais muda: `apt`, Deno,
  `requirements.txt` + `pip`, código. Mexer no código não reinstala nada.
- `WORKDIR /app/src` antes do `ENTRYPOINT`, por causa dos caminhos
  relativos `../media` e `../data`.
- O **webhook nunca entra na imagem**: `.env` está no `.dockerignore` e
  a variável é passada na execução. No `.env`, a URL fica **sem aspas**,
  porque o `docker run --env-file` não as remove.
- O `data/sent_log.json` também fica fora. Sem volume, cada container
  começa sem registro, e rodar duas vezes posta duas vezes. No cluster,
  `SENT_LOG_PATH` aponta para um volume montado em `/state`. Não montar
  em `/app/data`: esconderia o `spot_table.json`.

```bash
docker build -t cotd .
docker run --rm --env-file .env cotd                       # posta no Discord
docker run --rm cotd --date 2026-12-27                     # argumentos do main.py
docker run --rm -w /app --entrypoint python cotd -m pytest # testes
```

O cluster de destino é `amd64` e o Mac é `arm64`: a imagem publicada
precisa de `--platform linux/amd64`.

## 12. Status e próximos passos

- [x] Detecção dos 8 eventos no vídeo real
- [x] Associação mapa/monstro por ordem
- [x] Screenshot de contexto
- [x] Notificação no Discord com cabeçalho de data, spot e 3 imagens
      (última postagem no clã: 2026-10-07)
- [x] Idempotência por `sent_log.json`
- [x] Data pelo título e busca do vídeo do dia no canal
- [x] Spot previsto pelo ciclo de 26 dias
- [x] Suíte de testes unitários
- [x] Limpeza automática de vídeos e screenshots antigos
- [x] Dockerfile: rodada completa no container, postada no canal de
      teste (2026-12-28)
- [ ] Publicar a imagem no Docker Hub e criar o CronJob no cluster do
      Laury (Secret do webhook, volume do `sent_log.json`, horário)
- [ ] Filtrar telas de menu (ver seção 9)
- [ ] README visual usando as imagens de `docs/images/`
- [ ] Rodar o pipeline completo de novo com as mudanças de 2026-12-08
- [ ] Execução agendada diária (agendado no PC; talvez um servidor no
      futuro)
- [ ] Cache do resultado da detecção, para testar a notificação sem
      reprocessar o vídeo
- [ ] Leitura sequencial em `find_monsters_frames` em vez de `set()` a
      cada passo, se o tempo de execução incomodar
- [ ] Filtro de qualidade de texto, se um falso positivo isolado chegar
      a ocupar a vaga de um mapa
- [ ] Endurecer o reuso silencioso de vídeo já baixado em
      `download_video`

## 13. Glossário

- **Balão de revelação**: balão branco de fala que aparece numa região
  fixa da tela depois que a vara cai nas bolhas; gatilho da captura.
- **ROI (Region of Interest)**: região fixa onde a busca geométrica é
  feita, para evitar falsos positivos de outras partes da tela.
- **Spot**: posição numerada onde o monstro aparece num mapa naquele
  dia.
- **Código de spots**: 8 dígitos, um por mapa, na ordem da seção 2.1.
- **Isca de monstro / bolhas / card de captura**: ver seção 2.2.
