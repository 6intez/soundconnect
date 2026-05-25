# SoundConnect

Микросервисный backend и простой клиент для загрузки аудио, построения embeddings, поиска совпадений, отчётов и заявок на удаление.

## Docker Compose

В `docker-compose.yml` описаны отдельные сервисы:

```text
postgres
auth_service
ingestion_service
embedding_service
report_service
api_gateway
client
```

Запуск всего проекта:

```bash
docker compose up --build
```

Запуск отдельного сервиса с зависимостями:

```bash
docker compose up --build auth_service
docker compose up --build ingestion_service
docker compose up --build embedding_service
docker compose up --build report_service
docker compose up --build api_gateway
docker compose up --build client
```

Порты по умолчанию:

```text
client            http://127.0.0.1:8090
api_gateway       http://127.0.0.1:8080
ingestion_service http://127.0.0.1:8000
auth_service      http://127.0.0.1:8001
embedding_service http://127.0.0.1:8002
report_service    http://127.0.0.1:8003
postgres          127.0.0.1:5433
```

Клиентская часть разделена на модули в `client/js/modules/`: `auth`, `upload`, `results`, `admin`.

## Ownership

Gateway проверяет JWT и пробрасывает во внутренние сервисы:

```text
X-User-Id
X-User-Roles
```

`ingestion_service` сохраняет владельца аудио в `audio_assets.owner_user_id`, `report_service` сохраняет владельца отчёта в `match_reports.owner_user_id`, а пользовательские списки assets/reports фильтруются по текущему владельцу. Admin-пользователи могут видеть данные шире там, где это разрешено backend-логикой.

## Пополнение базы сравнения

Каталожные треки, с которыми будут сравниваться пользовательские загрузки, можно складывать в `catalog_tracks/`. Затем запустить seed-скрипт:

```bash
PYTHONPATH=. python3 scripts/seed_catalog_tracks.py catalog_tracks
```

Скрипт:

```text
1. берёт mp3/wav/flac/ogg/m4a файлы;
2. загружает их в audio_assets с owner_user_id = NULL;
3. нормализует аудио через ffmpeg;
4. строит embedding;
5. строит chroma snapshot;
6. пропускает уже добавленные каталожные дубликаты по sha256.
```

Если нужно импортировать файл повторно, добавьте `--force`:

```bash
PYTHONPATH=. python3 scripts/seed_catalog_tracks.py catalog_tracks --force
```

Через Docker Compose:

```bash
docker compose run --rm api_gateway python scripts/seed_catalog_tracks.py catalog_tracks
```
