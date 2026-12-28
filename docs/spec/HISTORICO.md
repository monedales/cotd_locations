# Histórico de decisões e incidentes

Registro de como o projeto chegou ao estado descrito em
[SPEC.md](SPEC.md): o que foi tentado, o que mudou e por quê. Em ordem
cronológica.

## Fases

| Fase | O que foi feito | Status |
|---|---|---|
| 0 | Setup: venv, Tesseract via brew, libs | feita |
| 1 | Recorte fixo + OCR em prints estáticos | feita |
| 2 | Detecção geométrica do balão em prints | feita |
| 3 | yt-dlp + varredura do vídeo real | feita |
| 4 | Mapa/monstro por ordem sequencial | feita |
| 4.1 | Contexto, data pelo título, tabela de spots | feita |
| 5 | Notificação no Discord | feita |
| 6 | Suíte de testes | feita (2026-12-08) |

## 2026-08-21 — Fases 1 e 2: prints estáticos

- Coordenadas fixas funcionaram, mas se mostraram frágeis em
  resoluções diferentes. Isso motivou a detecção geométrica.
- Pipeline geométrico (cinza → threshold → contornos → bounding box
  com filtro de tamanho → OCR) validado em 3 prints (2 com balão,
  1 sem). Limitação: pega o **primeiro** contorno que cabe na faixa.
- `run_pipeline(path)` em `main.py` é o que sobrou dessa fase.

## 2026-08-22 — Fase 3: vídeo real

- Testes foram adiados de propósito: validar contra o vídeo real
  primeiro, porque o código ia mudar muito.
- **Calibração por proporção falhou**: escalar a faixa de tamanho dos
  prints em alta resolução para 480p deu valores errados. Solução:
  medir contornos reais em frames do vídeo (`tools/debug_roi.py`). Esse
  virou o método padrão de recalibração.
- **Muitos falsos positivos** com busca no frame inteiro (HUD, nametag,
  minigame, rocha, transição de cena). Solução: ROI fixa antes da
  detecção.
- **OCR voltou como filtro**: candidatos sem texto legível
  (`< MIN_TEXT_LENGTH`) são descartados.
- **Trade-off do intervalo**: 5000-8000ms pula o balão (visível só
  1-2s); 500ms acerta mas gera muita duplicata. Ficou 500ms +
  agrupamento por tempo.
- Rodada completa: 88 candidatos → 42 após OCR → 10 após agrupamento
  (`TIME_LIMIT_MS = 15000`). Os 8 mapas apareceram; sobraram 1 falso
  positivo (tela de escolha de isca) e 1 duplicata real de Thailand
  ("pescou errado, pescou de novo", espaçada além do limite). Decidido
  não mexer no `TIME_LIMIT_MS` e resolver na Fase 4.

## 2026-08-22 a 08-24 — Fase 4: mapa por ordem

- **Plano original abandonado**: detectar o card de captura, OCR do
  nome e fuzzy matching. Como o monstro é fixo por mapa, a posição do
  evento basta, e evita calibrar uma ROI nova.
- `separate_monsters_group` (corte pelos 7 maiores gaps) +
  `assign_monsters_map`: **8/8 corretos em 3 rodadas completas**. O
  ruído residual sempre ficou perto de um evento real e foi absorvido.
- Risco aceito: um falso positivo isolado poderia ocupar a vaga de um
  mapa. O filtro de "palavras reais" foi cogitado e não implementado.

## 2026-08 — Fase 4.1: contexto e data

- **Screenshot de contexto**: testado 12000ms e 10000ms. 12s às vezes
  caía na tela de escolha de isca; ficou `CONTEXT_MS = 10000`. Em mapas
  de água genérica (Costa Rica, Alaska, Australia) o contexto ainda não
  ajuda; a imagem de referência do monstro cobre isso.
- **Data do vídeo, primeira versão**: nomeava pelo dia local de
  execução. Depois passou a usar `upload_date + 1 dia` (o
  `upload_date` vem ~1 dia atrás do título, visto com
  `tools/debug_video_info.py`). Risco aceito na época: postagem de
  madrugada quebraria a regra.
- **Tabela de spots**: Sabrina enviou mais de um mês de dados (1 data
  duplicada corrigida na importação). Na época, o cálculo do ciclo foi
  considerado desnecessário.

## 2026-08-30 a 08-31 — Fase 5: Discord

- Teste num servidor pessoal com webhook próprio ("Captain Hook"), em
  vez de mock, para validar a API de verdade sem risco no canal do clã.
- No servidor do clã faltava a permissão "Gerenciar Webhooks"; o dono
  deu admin à Mona. Canal `monster-location` criado.
- Ordem das 3 imagens escolhida por preferência visual: principal,
  contexto, referência.
- `notify_monster` não reordena imagens: ordenar timestamps como texto
  inverteria contexto e principal (`"108000" < "98000"`).
- Cabeçalho de data: reaproveita `send_notification(data, [])`.
- Sem exceção própria de webhook: `ValueError` para HTTP/rede e
  `MissingImageError` para arquivo.

### Incidente 2026-08-31: timeout no envio

- Na primeira rodada completa, Australia (Bunyip) deu
  `httpx.ReadTimeout` e o programa parou; Scotland, Thailand e Amazon
  não foram enviados. A mensagem da Australia **tinha chegado** no
  Discord: só a resposta demorou mais que os 5s padrão do `httpx`.
- Correção: `WEBHOOK_TIMEOUT_SECONDS = 30`; loop resiliente (`try/except
  ValueError` por mapa); idempotência com `sent_log.py`.
- Efeito colateral esperado: na primeira execução com o `sent_log`, as
  8 notificações foram reenviadas, porque não havia registro anterior.

## 2026-09-05 — Data pelo título

### Incidente 2026-09-04: vídeo do dia errado

- A notificação saiu com o spot certo, mas com screenshots de outro
  mapa/dia. O pipeline rodou na noite do dia 03, a regra `+1 dia`
  nomeou o vídeo do dia 03 como `2026-09-04.mp4`; no dia 04 o arquivo
  já existia e o download foi **pulado em silêncio**. Evidência:
  `2026-09-03.mp4` nunca existiu e o `2026-09-04.mp4` tinha data de
  modificação do dia 03.
- Correção: `resolve_video_date` usa a data do **título** e deixa o
  `upload_date` só como checagem (tolerância de 2 dias, com `warning`).
  Título sem data → `VideoDateResolutionError`.
- Princípio que saiu daqui: seguir com a fonte mais confiável e avisar;
  abortar só sem fonte confiável; nunca falhar em silêncio.
- Primeiros testes (`src/test_video_ops.py`, 15 testes) para
  `clean_debug_screenshots` e `resolve_video_date`.

## 2026-10-07 — Última postagem no clã

Saiu com o cabeçalho `October 07, 2026` e os 8 mapas com spot. A
`VIDEO_URL` ainda era editada à mão todo dia.

## 2026-12-08 — Retomada

- **Ciclo é de 26 dias, não 27**: a comunidade falava em 27, mas as
  diferenças entre datas da tabela batem com 26 (72/72 pares), e o
  cloversalad usa listas de 26. `find_spot_code` passou a prever pelo
  ciclo quando a data não está na tabela. Tabela local estendida até
  2026-11-30.
- **Vídeo do dia automático**: `VIDEO_URL` removida.
  `find_video_url_for_date` procura nos 5 últimos vídeos do canal o que
  tem a data de hoje (fuso de São Paulo) no título. Regex do título
  passou a aceitar vírgula ("December 8, 2026").
- `main.py` virou `run(target_date=None)`.
- **Testes** movidos para `tests/` na raiz: 106 testes, 95% de
  cobertura, vídeo sintético, fixture do cloversalad. Os testes acharam
  e corrigiram: `reduce_duplicates([])` quebrava; `EventCountMismatchError`
  criada para `assign_monsters_map`.
- k8s, mencionado antes como destino, era só ideia. Plano atual:
  agendado no PC; talvez um servidor no futuro.
- Documentação reorganizada: SPEC (estado atual) separada deste
  histórico, e ambas passam a ser versionadas.
- **Media e limpeza**: antes `media/` inteira e `docs/spec` eram
  ignoradas, porque o desenvolvimento acumulava muito arquivo. Agora
  só vídeos e screenshots do pipeline são ignorados;
  `media/monster_locations/` e os prints de desenvolvimento (movidos
  para `docs/images/`, para o README) são versionados. O print
  `map-picking` foi apagado. Nova `cleanup_old_media`: vídeos saem
  depois de 3 dias, screenshots depois de 14 dias.
- **2 bugs do envio corrigidos**: (1) o loop só capturava
  `ValueError`, então um `MissingImageError` derrubava o envio dos
  mapas seguintes; agora captura `PipelineError` também. (2) as
  imagens eram achadas pela posição (`index*2`, `index*2+1`); se um
  frame de contexto falhasse, todos os mapas seguintes recebiam a
  imagem errada. Agora são achadas pelo timestamp, e o contexto é
  opcional.

## 2026-12-11 — Incidente "Decembee"

- A rodada da manhã quebrou com `VideoDateResolutionError`: o título
  da página do vídeo dizia "Decembee 11th 2026". A busca tinha achado
  o vídeo porque o título da **listagem** do canal já estava certo
  ("December 11th, 2026"); a falha veio da segunda leitura, em
  `download_video`. `--date` não ajudava, porque o título era relido
  de qualquer jeito.
- Opções avaliadas: (A) reusar a data da busca no download; (B) mês
  tolerante pelo prefixo de 3 letras; (C) cair no `upload_date`.
  C descartada: o `upload_date` é a véspera (20261210) e a SPEC já
  tinha rejeitado a heurística "upload_date + 1". Escolhida **A + B**.
- `parse_title_date` passou a casar o mês pelas 3 primeiras letras
  (`MONTH_ABBREVIATIONS`); `download_video(url, expected_date)` usa a
  data da busca e só avisa se o título da página divergir.
- Testes: novo `tests/test_video_download.py` e casos de typo em
  `test_video_search.py`; 144 testes passando. A pipeline do dia rodou
  em seguida.

## 2026-12-28 — Dockerfile, título sem mês e "is online"

- Destino definido: CronJob no cluster do Laury, com a imagem no Docker
  Hub. O Dockerfile foi montado em passos, rodando a cada mudança e
  deixando o erro dizer o que faltava: `libGL.so.1`, `ffmpeg`,
  `tesseract`, Deno.
- Dúvidas antigas resolvidas: o OpenCV do `pip` decodifica AV1 no
  container, e o YouTube aceitou o download de dentro dele (na rede da
  Mona; na do cluster falta testar).
- **Título sem mês**: o vídeo do dia veio como "All Monster Locations
  28th 2026" e a busca não o achou. Passou a aceitar dia + ano, com um
  vídeo vizinho de data completa por perto. Sem o vizinho, procurar
  28/11 acharia o vídeo de 28/12.
- **"is online"**: o print do Alaska caiu em "RAFLI MSS is online". A
  primeira versão filtrava frame a frame e deixou passar "RAFLI MSS is
  0", porque o texto aparece aos poucos; agora sai o balão inteiro.
  Conferido no vídeo do dia: Alaska passou para "Patience ..." e os
  outros 7 mapas não mudaram.
- A Australia caiu na loja de varas. Fica para depois do Docker.
- 160 testes passando, no Mac e no container. Rodada completa postada no
  canal de teste.
