# SoundConnect: подробное описание системы

## 1. Назначение системы

SoundConnect — микросервисная система для работы с аудиозаписями:

1. Пользователь регистрируется или входит.
2. Загружает аудиофайл.
3. Backend сохраняет raw-файл, нормализует его в WAV, извлекает метаданные.
4. Для аудио строится embedding и chroma snapshot.
5. Пользователь выбирает свою загруженную песню и получает похожие записи.
6. По найденным совпадениям можно отправить заявку на удаление.
7. Admin может блокировать пользователей и рассматривать заявки.

Системные каталожные треки добавляются через `scripts/seed_catalog_tracks.py`. Они сохраняются с `owner_user_id = NULL`, не отображаются как личные пользовательские загрузки, но участвуют в сравнении.


## 2. Общая архитектура

Компоненты:

- `client/` — HTML/CSS/JavaScript клиент без внешних frontend-фреймворков.
- `services/api_gateway/` — единая точка входа для API.
- `services/auth_service/` — регистрация, вход, JWT, роли, пользователи.
- `services/ingestion_service/` — загрузка аудио, хранение raw/normalized файлов, запись audio_assets.
- `services/embedding_service/` — построение embeddings/chroma, поиск похожих треков.
- `services/report_service/` — отчёты совпадений, заявки на удаление, admin review.
- `infra/postgres/init/` — SQL-инициализация PostgreSQL.
- `scripts/` — служебные сценарии, например seed каталожных треков.
- `storage/` — локальное файловое хранилище raw/normalized/tmp/metadata.
- `catalog_tracks/` — входная папка для публичных треков базы сравнения.

Поток запроса:

```text
client
  -> api_gateway
    -> auth_service
    -> ingestion_service
    -> embedding_service
    -> report_service
  -> postgres
  -> storage/*
```

Gateway проверяет access token и пробрасывает внутренним сервисам:

```text
X-User-Id
X-User-Roles
```

Эти заголовки нужны для server-side ownership: пользователь видит и обрабатывает только свои данные, а публичные каталожные треки участвуют в сравнении как база.


## 3. Docker и окружение

### Dockerfile

Файл: `Dockerfile`

Отвечает за общий Python-образ для backend-сервисов и клиента.

Что делает:

- берёт `python:3.11-slim`;
- ставит системные зависимости:
  - `ffmpeg` для нормализации аудио;
  - `libsndfile1` для аудиобиблиотек;
  - `curl` для healthcheck;
- устанавливает Python-зависимости из `requirements.txt`;
- копирует проект в `/app`;
- выставляет `PYTHONPATH=/app`.

Связан с:

- `docker-compose.yml`;
- `requirements.txt`;
- всеми сервисами, которые используют один build context.

### requirements.txt

Файл: `requirements.txt`

Основные зависимости:

- `fastapi` — HTTP API сервисов;
- `uvicorn` — ASGI-сервер;
- `psycopg[binary]` — PostgreSQL driver;
- `pydantic` — схемы auth_service;
- `librosa`, `numpy`, `soundfile` — аудиообработка и признаки.

### docker-compose.yml

Файл: `docker-compose.yml`

Описывает сервисы:

- `postgres`
- `auth_service`
- `ingestion_service`
- `embedding_service`
- `report_service`
- `api_gateway`
- `client`

Важные mounts:

- `./storage:/app/storage` — общие raw/normalized/tmp файлы.
- `./catalog_tracks:/app/catalog_tracks` — папка для seed каталожных треков.
- `./scripts:/app/scripts` — служебные скрипты доступны контейнерам.
- `./infra/postgres/init:/docker-entrypoint-initdb.d` — init SQL для PostgreSQL.

Связан с:

- `.env`;
- `Dockerfile`;
- `infra/postgres/init/*`;
- `client/server.py`;
- всеми `services/*/app/main.py`.

### .env

Файл: `.env`

Хранит локальные настройки:

- `POSTGRES_HOST`
- `POSTGRES_PORT`
- `POSTGRES_DB`
- `POSTGRES_USER`
- `POSTGRES_PASSWORD`
- `JWT_SECRET`
- `JWT_ALG`

Важно:
В Docker Compose сервисы переопределяют `POSTGRES_HOST=postgres` и `POSTGRES_PORT=5432`, потому что внутри docker network Postgres доступен по имени сервиса.

### .dockerignore

Файл: `.dockerignore`

Исключает из Docker build context:

- `__pycache__/`
- `.git/`
- `.venv/`
- `storage/`
- `node_modules/`
- `.DS_Store`

Это ускоряет сборку и не запекает пользовательские аудиофайлы в image.


## 4. API Gateway

Папка: `services/api_gateway/`

Назначение:
Единая точка входа. Клиент ходит только в gateway, а gateway проксирует запросы в нужный backend-сервис.

### services/api_gateway/__init__.py

Пустой package marker. Позволяет импортировать `services.api_gateway`.

### services/api_gateway/app/__init__.py

Пустой package marker для приложения gateway.

### services/api_gateway/app/config.py

Отвечает за настройки gateway.

Что делает:

- читает `.env`;
- задаёт адреса upstream-сервисов:
  - `AUTH_SERVICE_URL`
  - `INGESTION_SERVICE_URL`
  - `EMBEDDING_SERVICE_URL`
  - `REPORT_SERVICE_URL`
- задаёт timeout proxy-запросов;
- задаёт CORS origins;
- читает `JWT_SECRET` и `JWT_ALG`, чтобы gateway мог проверить JWT и извлечь пользователя.

Связан с:

- `proxy.py`, который использует `settings`;
- `.env`;
- `docker-compose.yml`.

### services/api_gateway/app/proxy.py

Главный proxy-слой.

Основные части:

- `ServiceRoute` — dataclass маршрута: имя сервиса, prefix, base_url.
- `ROUTES` — таблица маршрутизации:
  - `/api/auth` -> auth_service
  - `/api/users` -> auth_service
  - `/api/v1/assets` -> ingestion_service
  - `/api/v1/embeddings` -> embedding_service
  - `/api/v1/features` -> embedding_service
  - `/api/v1/matches` -> embedding_service
  - `/api/v1/reports` -> report_service
  - `/api/v1/deletion-requests` -> report_service
  - `/api/v1/admin/deletion-requests` -> report_service

Функции:

- `resolve_service(path)` — выбирает upstream по prefix.
- `build_upstream_url(base_url, path, query_string)` — собирает URL upstream.
- `forward_headers(headers)` — удаляет hop-by-hop headers.
- `response_headers(headers)` — фильтрует headers ответа.
- `verify_access_token(token)` — проверяет JWT HS256 так же, как auth_service.
- `enrich_identity_headers(headers)` — если есть `Authorization: Bearer ...`, добавляет:
  - `X-User-Id`
  - `X-User-Roles`
- `send_upstream_request(...)` — делает HTTP-запрос через urllib.
- `proxy_request(path, request)` — асинхронная точка proxy, вызывается из main.py.

Связан с:

- `config.py`;
- `main.py`;
- `auth_service.security.jwt` логически, потому что повторяет проверку формата JWT;
- всеми backend-сервисами через HTTP.

### services/api_gateway/app/main.py

FastAPI-приложение gateway.

Endpoints:

- `GET /health` — здоровье gateway и список маршрутов.
- `GET /health/services` — проверка `/health` всех upstream-сервисов.
- `/api/{path:path}` — универсальный proxy route для GET/POST/PUT/PATCH/DELETE/OPTIONS.

Связан с:

- `proxy.ROUTES`;
- `proxy.proxy_request`;
- `config.settings`.

### services/api_gateway/README.md

Краткая инструкция по запуску gateway и список маршрутов.


## 5. Auth Service

Папка: `services/auth_service/`

Назначение:
Регистрация, вход, refresh/logout, текущий пользователь, роли, блокировка пользователей.

Особенность импортов:
Контейнер запускает сервис из `working_dir=/app/services/auth_service`, поэтому внутри auth_service используются импорты вида `from app...`.

### services/auth_service/app/main.py

Создаёт FastAPI app.

На startup:

- вызывает `ensure_schema()`;
- создаёт auth-таблицы, если их нет.

Подключает роутеры:

- `auth_router` из `api/v1/auth.py`;
- `users_router` из `api/v1/users.py`.

Debug роутеры импортированы, но закомментированы:

- `debug_users_router`;
- `sec_debug_router`.

Endpoint:

- `GET /health`.

Связан с:

- `db/session.py`;
- `api/v1/auth.py`;
- `api/v1/users.py`.

### services/auth_service/app/core/config.py

Конфигурация auth_service.

Читает:

- `DATABASE_URL`, если задан;
- иначе отдельные Postgres env;
- `JWT_SECRET`;
- `JWT_ALG`;
- `ACCESS_TTL_MIN`;
- `REFRESH_TTL_DAYS`.

Метод:

- `postgres_conninfo()` — возвращает psycopg connection string.

Связан с:

- `db/session.py`;
- `security/jwt.py`;
- `.env`;
- `docker-compose.yml`.

### services/auth_service/app/db/session.py

Отвечает за подключение к PostgreSQL и создание auth-схемы.

Содержит `AUTH_SCHEMA_SQL`, который создаёт:

- `users`;
- `roles`;
- `user_roles`;
- `refresh_tokens`;
- `login_audits`.

Функции:

- `connect_db()`;
- `ensure_schema()`;
- `ping_db()`;
- `get_db()` — FastAPI dependency, выдаёт connection и закрывает его.

Связан с:

- `core/config.py`;
- всеми API endpoints, которым нужен `Depends(get_db)`;
- repositories.

### services/auth_service/app/db/base.py

Реэкспортирует `ensure_schema`.

### services/auth_service/app/models/*.py

Dataclass-модели auth-домена:

- `user.py` — `User`: id, email, password_hash, is_active, created_at.
- `role.py` — `Role`: id, name.
- `refresh_token.py` — `RefreshToken`: id, user_id, token_hash, expires_at, revoked_at, created_at.
- `login_audit.py` — `LoginAudit`: попытка входа.
- `models/__init__.py` — собирает модели в `__all__`.

Связаны с:

- repositories, которые возвращают эти dataclass-объекты.

### services/auth_service/app/schemas/*.py

Pydantic-схемы HTTP API:

- `auth.py`
  - `SignupRequest`
  - `LoginRequest`
  - `RefreshRequest`
  - `LogoutRequest`

- `tokens.py`
  - `TokenPair`

- `users.py`
  - `UserResponse`
  - `UserUpdateRequest`

- `roles.py`
  - `RoleCreateRequest`
  - `RoleResponse`

- `schemas/__init__.py`
  - пустой package marker.

Связаны с:

- API routers;
- usecases.

### services/auth_service/app/security/password.py

Модуль хэширования паролей.

Класс:

- `PasswordHashingModule`

Методы:

- `hash_password(password)` — PBKDF2-HMAC-SHA256, 260000 iterations, random salt.
- `verify_password(password, password_hash)` — проверяет пароль через hmac.compare_digest.

Связан с:

- `usecases/auth_uc.py`;
- `usecases/user_uc.py`;
- debug security router.

### services/auth_service/app/security/jwt.py

Самописный HS256 JWT-модуль.

Функции:

- `_b64url_encode`;
- `_b64url_decode`.

Класс:

- `JwtModule`

Методы:

- `issue_access_token(user_id, roles)` — выдаёт access token с `sub`, `roles`, `type=access`, `jti`, `iat`, `exp`.
- `verify_access_token(token)`.
- `issue_refresh_token(user_id)`.
- `verify_refresh_token(token)`.
- `hash_refresh_token(token)` — SHA256 для хранения refresh-токена.

Связан с:

- `core/config.py`;
- `usecases/auth_uc.py`;
- `security/current_user.py`;
- gateway, который должен использовать тот же `JWT_SECRET`.

### services/auth_service/app/security/current_user.py

Проверка текущего пользователя по Authorization header.

Dataclass:

- `CurrentUser`: user_id, roles.

Функция:

- `get_current_user(db, authorization, jwtm, user_repo)`

Проверяет:

- наличие Bearer token;
- валидность JWT;
- существование пользователя;
- `is_active=True`;
- роли из payload.

Связан с:

- `api/v1/deps.py`;
- `repositories/user_repo.py`;
- `security/jwt.py`.

### services/auth_service/app/repositories/*.py

SQL-доступ к auth-таблицам.

`user_repo.py`

- `get_by_id`;
- `get_by_email`;
- `create`;
- `update`;
- `set_active`;
- `list_all`.

`role_repo.py`

- `get_by_name`;
- `create`;
- `assign`;
- `revoke`;
- `list_role_names_for_user`.

`token_repo.py`

- `store_refresh`;
- `get_refresh`;
- `revoke`.

`audit_repo.py`

- `write_login`.

Связаны с:

- usecases;
- db/session.py;
- models.

### services/auth_service/app/usecases/auth_uc.py

Бизнес-логика авторизации.

Класс:

- `AuthUseCases`

Методы:

- `signup`:
  - проверяет email;
  - хэширует пароль;
  - создаёт user;
  - выдаёт access/refresh;
  - сохраняет refresh hash.

- `login`:
  - проверяет user и `is_active`;
  - проверяет пароль;
  - пишет audit;
  - выдаёт tokens.

- `refresh`:
  - проверяет refresh JWT;
  - проверяет refresh hash в БД;
  - проверяет срок и revoked_at;
  - revoke старого refresh;
  - выдаёт новую пару tokens.

- `logout`:
  - revoke refresh token.

Связан с:

- repositories;
- security modules;
- schemas.

### services/auth_service/app/usecases/user_uc.py

Бизнес-логика пользователей и ролей.

Методы:

- `get_me`;
- `update_me`;
- `set_active`;
- `create_role`;
- `assign_role`;
- `revoke_role`.

Связан с:

- `api/v1/users.py`;
- `repositories/user_repo.py`;
- `repositories/role_repo.py`;
- `security/password.py`.

### services/auth_service/app/api/v1/deps.py

FastAPI dependency factory.

Создаёт:

- `JwtModule`;
- `PasswordHashingModule`;
- repositories;
- usecases.

Также содержит:

- `current_user_dep`;
- `require_admin()`.

Связан с:

- auth/users routers;
- security/current_user.py.

### services/auth_service/app/api/v1/auth.py

HTTP роутер `/api/auth`.

Endpoints:

- `POST /api/auth/signup`;
- `POST /api/auth/login`;
- `POST /api/auth/refresh`;
- `POST /api/auth/logout`.

Связан с:

- `AuthUseCases`;
- schemas auth/tokens;
- `get_db`;
- `current_user_dep` для logout.

### services/auth_service/app/api/v1/users.py

HTTP роутер `/api/users`.

Endpoints:

- `GET /api/users/me`;
- `PATCH /api/users/me`;
- `GET /api/users` admin only;
- `PUT /api/users/{user_id}` admin only, блокировка/разблокировка;
- `POST /api/users/roles` admin only;
- `POST /api/users/roles/{user_id}/assign/{role_name}` admin only;
- `POST /api/users/roles/{user_id}/revoke/{role_name}` admin only.

Связан с:

- `UserManagementUseCases`;
- `require_admin`;
- `UserRepository`.

### services/auth_service/app/api/v1/debug_users.py

Debug-router для seed пользователя. В `main.py` не подключён.

Endpoint:

- `POST /api/debug/users/seed`.

### services/auth_service/app/api/v1/security_debug.py

Debug-router для проверки security-функций. В `main.py` не подключён.

Endpoints:

- hash password;
- verify password;
- issue token;
- verify access;
- verify refresh.

### services/auth_service/app/api/__init__.py и api/v1/__init__.py

Package markers.


## 6. Ingestion Service

Папка: `services/ingestion_service/`

Назначение:
Приём аудиофайлов, сохранение raw-файла, нормализация, ffprobe, запись `audio_assets`.

### services/ingestion_service/app/config.py

Настройки ingestion.

Определяет:

- `BASE_DIR`;
- `STORAGE_DIR`;
- `RAW_DIR`;
- `NORMALIZED_DIR`;
- `METADATA_DIR`;
- `TMP_DIR`;
- allowed extensions;
- max file size;
- target sample rate 22050;
- target channels 1;
- Postgres env.

Методы:

- `postgres_conninfo()`;
- `ensure_directories()`.

Связан с:

- storage/preprocessing/repository/main/upload_service.

### services/ingestion_service/app/audio_asset.py

Dataclass `AudioAsset`.

Поля:

- asset_id;
- original_filename;
- stored_filename;
- format;
- source;
- size_bytes;
- sha256;
- storage_path;
- normalized_path;
- duration_seconds;
- sample_rate;
- channels;
- status;
- owner_user_id.

Методы:

- `from_stored_file(...)`;
- `apply_preprocessing_result(...)`.

Связан с:

- `storage_service.StoredAudioFile`;
- `upload_service`;
- `postgres_audio_asset_repository`.

### services/ingestion_service/app/storage_service.py

Файловое raw-хранилище.

Dataclass:

- `StoredAudioFile`.

Класс:

- `LocalAudioStorage`

Метод:

- `save_raw_file(source_path, original_filename)`:
  - проверяет существование файла;
  - проверяет расширение;
  - проверяет размер;
  - создаёт UUID asset_id;
  - копирует в `storage/raw`;
  - считает sha256;
  - возвращает StoredAudioFile.

Связан с:

- `config.Settings`;
- `upload_service`;
- `scripts/seed_catalog_tracks.py`.

### services/ingestion_service/app/audio_preprocessing_service.py

Нормализация и probe аудио.

Класс:

- `AudioPreprocessingService`

Методы:

- `build_normalized_path(asset_id)`;
- `convert_to_normalized_wav(input_path, asset_id)`:
  - запускает ffmpeg;
  - приводит к 22050 Hz;
  - приводит к 1 каналу;
  - пишет WAV в `storage/normalized`.

- `probe_audio(file_path)`:
  - запускает ffprobe;
  - возвращает duration, sample_rate, channels, codec_name.

Связан с:

- `upload_service`;
- системным ffmpeg/ffprobe.

### services/ingestion_service/app/postgres_audio_asset_repository.py

Repository для `audio_assets`.

Методы:

- `ping`;
- `save(asset)`:
  - insert/update audio_assets;
  - сохраняет owner_user_id.

- `get(asset_id)`;
- `list_all(owner_user_id=None, is_admin=False)`:
  - обычный пользователь видит только свои assets;
  - admin может видеть шире.

Связан с:

- `audio_asset.py`;
- `config.py`;
- `main.py`;
- `upload_service.py`.

### services/ingestion_service/app/upload_service.py

Use case загрузки аудио.

Dataclass:

- `UploadAudioResult`.

Класс:

- `UploadAudioService`

Метод:

- `upload_audio(source_path, original_filename, source, owner_user_id)`:
  - сохраняет raw-файл;
  - создаёт AudioAsset;
  - нормализует WAV;
  - делает ffprobe;
  - применяет результат preprocessing;
  - сохраняет в Postgres.

Связан с:

- storage_service;
- audio_preprocessing_service;
- postgres repository.

### services/ingestion_service/app/metadata_service.py

Сервис записи metadata JSON на диск.

Использует:

- dataclasses.asdict;
- datetime;
- json.

В текущем API основной persist идёт через Postgres, поэтому этот файл скорее вспомогательный/наследуемый.

### services/ingestion_service/app/main.py

FastAPI app ingestion_service.

Startup:

- создаёт storage directories;
- добавляет owner schema, если нужно.

Helpers:

- `build_repository`;
- `build_upload_service`;
- `ensure_owner_schema`;
- `parse_user_id`;
- `is_admin`;
- `require_user`;

Endpoints:

- `GET /health`;
- `GET /ui/upload`;
- `GET /ui/upload-test`;
- `GET /api/v1/assets`:
  - требует `X-User-Id`;
  - фильтрует assets по owner_user_id;
  - admin может видеть шире.

- `GET /api/v1/assets/{asset_id}`:
  - проверяет owner.

- `POST /api/v1/assets/upload/raw?filename=...&source=...`:
  - требует `X-User-Id`;
  - читает binary body;
  - вызывает UploadAudioService;
  - возвращает asset metadata.

Связан с:

- api_gateway, который пробрасывает `X-User-Id`;
- upload_service;
- repository;
- storage.

### static/upload.html и static/upload_test.html

Старые/служебные HTML-страницы для ручного теста загрузки. Основной клиент сейчас находится в `client/`.

### __init__.py файлы

Package markers.


## 7. Embedding Service

Папка: `services/embedding_service/`

Назначение:
Построение аудио-векторов, chroma-признаков, поиск похожих треков.

### services/embedding_service/app/db.py

Postgres connection helper.

Функции:

- `load_env_file`;
- `build_conninfo`;
- `ping_db`.

Связан с:

- всеми repository/helper файлами embedding/report, которые подключаются к Postgres.

### services/embedding_service/app/audio_assets.py

Reader для `audio_assets`.

Функция:

- `get_audio_asset(asset_id)`.

Возвращает metadata asset, включая `owner_user_id`.

Связан с:

- asset_validation;
- embedding main;
- report_service;
- seed script.

### services/embedding_service/app/audio_processing.py

Аудио feature extraction через librosa.

Функции:

- inspection normalized audio;
- baseline embedding vector;
- chroma snapshot.

Использует normalized WAV из `audio_assets.normalized_path`.

Связан с:

- embedding_service.py;
- chroma_service.py;
- main.py.

### services/embedding_service/app/audio_embeddings.py

Repository для `audio_embeddings`.

Функции:

- `save_audio_embedding(asset_id, vector, embedding_model, embedding_version)`:
  - upsert embedding vector.

- `find_similar_embeddings(...)`:
  - ищет похожие через pgvector cosine distance;
  - фильтрует видимость кандидатов:
    - публичные catalog tracks: `owner_user_id IS NULL`;
    - свои треки: `owner_user_id = current_user_id`;
    - admin может видеть все private assets.

Связан с:

- embedding_service.py;
- matches_service.py;
- Postgres pgvector.

### services/embedding_service/app/audio_features.py

Repository для `audio_feature_snapshots`.

Функции:

- `save_audio_feature_snapshot`;
- `get_audio_feature_snapshot`.

Связан с:

- chroma_service.py;
- report/matches через compare chroma.

### services/embedding_service/app/chroma_service.py

Сервис chroma-признаков.

Функции:

- `save_chroma_snapshot(asset)`:
  - считает chroma;
  - сохраняет JSONB payload.

- `get_chroma_snapshot(asset_id)`;
- `compare_chroma_snapshots(left_asset_id, right_asset_id)`:
  - сравнивает chroma_mean;
  - возвращает mean_abs_diff и similarity_score.

Связан с:

- audio_features.py;
- audio_processing.py;
- matches_service.py.

### services/embedding_service/app/embedding_jobs.py

Repository для `embedding_jobs`.

Функции:

- `create_embedding_job`;
- `mark_embedding_job_processing`;
- `mark_embedding_job_completed`;
- `mark_embedding_job_failed`.

Связан с:

- embedding main endpoint `POST /api/v1/embeddings/build/{asset_id}`.

### services/embedding_service/app/embedding_service.py

Use case слой для baseline embedding.

Функции:

- `preview_baseline_embedding`;
- `save_baseline_embedding`;
- `get_similar_embeddings`.

Связан с:

- audio_processing;
- audio_embeddings.

### services/embedding_service/app/matches_service.py

Комбинированный matching.

Функция:

- `get_matches_for_asset(asset_id, limit, visible_owner_user_id, include_all_private)`.

Логика:

1. Берёт похожие embeddings.
2. Для каждого candidate сравнивает chroma snapshots.
3. Считает:
   - vector_similarity_score = 1 - cosine_distance;
   - chroma_similarity_score;
   - final_match_score = average(vector, chroma).
4. Сортирует по final_match_score.

Связан с:

- embedding_service.get_similar_embeddings;
- chroma_service.compare_chroma_snapshots;
- report_service.create_report.

### services/embedding_service/app/asset_validation.py

Проверка asset перед embedding/chroma.

Функция:

- `validate_preprocessed_asset(asset_id)`:
  - asset существует;
  - status == preprocessed;
  - normalized_path не пустой;
  - normalized file существует.

Связан с:

- main endpoints.

### services/embedding_service/app/main.py

FastAPI app embedding_service.

Startup:

- добавляет owner schema для audio_assets, если нужно.

Helpers:

- parse/require user;
- admin check;
- asset ownership check;
- `validate_accessible_preprocessed_asset`.

Endpoints:

- `GET /health`;
- `GET /api/v1/embeddings/source-assets/{asset_id}`;
- `POST /api/v1/embeddings/build/{asset_id}`;
- `GET /api/v1/embeddings/inspect/{asset_id}`;
- `GET /api/v1/embeddings/preview-vector/{asset_id}`;
- `POST /api/v1/embeddings/store-vector/{asset_id}`;
- `GET /api/v1/embeddings/similar/{asset_id}`;
- `POST /api/v1/features/store-chroma/{asset_id}`;
- `GET /api/v1/features/compare-chroma`;
- `GET /api/v1/embeddings/rerank/{asset_id}`;
- `GET /api/v1/matches/{asset_id}`.

Все пользовательские операции проверяют `X-User-Id` и owner access.

### services/embedding_service/app/repositories/audio_asset_reader_repository.py

Дополнительный repository-файл для чтения audio assets. Похоже на ранний/альтернативный слой. Основной текущий код использует `audio_assets.py`.

### services/embedding_service/app/repositories/embedding_job_repository.py

Дополнительный repository-файл для embedding jobs. Основной текущий код использует `embedding_jobs.py`.

### services/embedding_service/app/services/embedding_build_service.py

Дополнительный service-файл для сборки embedding. Основной текущий API использует функции из `main.py`, `embedding_service.py`, `chroma_service.py`, `embedding_jobs.py`.

### __init__.py файлы

Package markers.


## 8. Report Service

Папка: `services/report_service/`

Назначение:
Создаёт отчёты совпадений, хранит items отчёта, принимает deletion requests, отдаёт admin review workflow.

### services/report_service/app/main.py

Весь report_service сейчас находится в одном файле.

Startup:

- `ensure_owner_schema()` добавляет:
  - `audio_assets.owner_user_id`;
  - `match_reports.owner_user_id`;
  - `deletion_requests.requester_user_id`.

Helpers:

- `parse_user_id`;
- `is_admin`;
- `require_user`;
- `assert_asset_access`;
- `assert_report_access`;
- `ping_db`.

Report functions:

- `create_match_report(source_asset_id, owner_user_id, top_k, analysis_duration_ms)`;
- `create_match_report_item(...)`;
- `get_match_report(report_id)`;
- `list_match_reports(owner_user_id, admin)`;
- `list_match_report_items(report_id)`;
- `get_match_report_item(report_item_id)`;
- `enrich_report_item_with_asset_info(report_item)`.

Deletion functions:

- `create_deletion_request(...)`;
- `list_deletion_requests(status, requester_user_id, admin)`;
- `update_deletion_request_status(...)`.

Endpoints:

- `GET /health`.

- `POST /api/v1/reports?asset_id=...&top_k=...`
  - требует `X-User-Id`;
  - проверяет, что source asset принадлежит пользователю или user admin;
  - вызывает `get_matches_for_asset`;
  - сохраняет report и items;
  - возвращает report, source_asset, items.

- `GET /api/v1/reports`
  - возвращает отчёты текущего пользователя;
  - admin может видеть шире.

- `GET /api/v1/reports/{report_id}`
  - проверяет owner отчёта.

- `POST /api/v1/deletion-requests`
  - проверяет owner отчёта;
  - создаёт заявку;
  - на conflict по report_item_id возвращает существующую/актуальную запись.

- `GET /api/v1/deletion-requests`
  - обычный пользователь видит свои заявки;
  - admin может видеть шире.

- `POST /api/v1/admin/deletion-requests/review`
  - требует роль admin;
  - меняет status на approved/rejected.

Связан с:

- embedding_service.db.build_conninfo;
- embedding_service.audio_assets.get_audio_asset;
- embedding_service.matches_service.get_matches_for_asset;
- api_gateway identity headers.


## 9. Client

Папка: `client/`

Назначение:
Пользовательский интерфейс без React/Vite. Используются только HTML, CSS, JavaScript modules и Python static server.

### client/server.py

Python static server.

Особенности:

- раздаёт файлы из `client/`;
- отключает cache через `Cache-Control: no-store`;
- для неизвестных GET путей отдаёт `index.html`.

Связан с:

- `docker-compose.yml` service `client`;
- `client/index.html`.

### client/index.html

HTML shell приложения.

Секции:

- sidebar navigation;
- session box;
- `homeView`;
- `authView`;
- `uploadView`;
- `resultsView`;
- `adminView`.

Подключает:

```html
<script type="module" src="./app.js"></script>
```

Связан с:

- `app.js`;
- `styles.css`.

### client/styles.css

Все стили клиента.

Описывает:

- layout shell;
- sidebar;
- panels;
- home hero;
- auth forms;
- upload view;
- request cards;
- match cards;
- admin tables;
- responsive правила.

### client/app.js

Главный frontend module.

Отвечает за:

- titles;
- route switching;
- session rendering;
- guard access:
  - anonymous: home/auth only;
  - authenticated: upload/results;
  - admin: admin;
- подключение модулей:
  - auth;
  - upload;
  - results;
  - admin.

Связан с:

- `state.js`;
- `ui.js`;
- modules.

### client/js/state.js

Глобальное состояние клиента.

Хранит:

- текущий route;
- gateway URL;
- tokens из localStorage;
- user из localStorage;
- lastReport.

Метод:

- `save()` — сохраняет tokens/user в localStorage.

### client/js/api.js

Fetch wrapper.

Функции:

- `api(path, options)`:
  - добавляет Authorization Bearer;
  - парсит JSON/text;
  - бросает Error на non-2xx.

- `apiJson(path, method, body)`.

Связан с:

- всеми frontend modules.

### client/js/ui.js

UI helpers.

Функции:

- `qs`;
- `qsa`;
- `showToast`;
- `escapeHtml`;
- `fmtNumber`.

### client/js/history.js

Локальный fallback.

Раньше использовался как основная история, сейчас основная история берётся с backend через owner_user_id.

Оставшиеся задачи:

- fallback, если backend-запрос истории упал;
- локальная блокировка повторных deletion request кнопок.

Функции:

- `getMyRequests`;
- `upsertAssetRequest`;
- `upsertReportRequest`;
- `markDeletionRequest`;
- `hasDeletionRequest`.

### client/js/modules/auth.js

Модуль авторизации.

Функции:

- `loadMe`;
- `logout`;
- `bindAuthModule`;
- private `handleAuth`;
- private `setAuthMode`.

Поведение:

- home buttons открывают login/signup;
- signup автоматически сохраняет tokens и ведёт в upload;
- logout чистит localStorage.

API:

- `POST /api/auth/login`;
- `POST /api/auth/signup`;
- `POST /api/auth/logout`;
- `GET /api/users/me`.

### client/js/modules/upload.js

Модуль загрузки.

Функции:

- `bindUploadModule`;
- private `uploadAudio`;
- private `appendStatus`.

API:

- `POST /api/v1/assets/upload/raw?filename=...&source=...`;
- `POST /api/v1/embeddings/build/{asset_id}`;
- `POST /api/v1/reports?asset_id=...&top_k=5`.

После успешной загрузки пишет asset/report в локальный fallback.

### client/js/modules/results.js

Модуль результатов.

Функции:

- `refreshAssets`;
- `renderReport`;
- private `mergeAssetsAndReports`;
- private `renderMyRequests`;
- private `openRequest`;
- private `createDeletionRequest`.

API:

- `GET /api/v1/assets`;
- `GET /api/v1/reports`;
- `GET /api/v1/reports/{report_id}`;
- `POST /api/v1/reports?asset_id=...&top_k=5`;
- `POST /api/v1/deletion-requests`.

Поведение:

- показывает только мои проверки с backend;
- не показывает Report ID пользователю;
- при выборе песни показывает похожие записи;
- показывает процент совпадения;
- имеет disabled кнопку `Послушать позже`;
- блокирует повторную заявку на удаление.

### client/js/modules/admin.js

Модуль админки.

Функции:

- `refreshUsers`;
- `refreshDeletionRequests`;
- `bindAdminModule`;
- private `toggleUser`;
- private `reviewDeletionRequest`.

API:

- `GET /api/users`;
- `PUT /api/users/{user_id}`;
- `GET /api/v1/deletion-requests`;
- `POST /api/v1/admin/deletion-requests/review`.

Доступен только если `/api/users/me` вернул роль `admin`.

### client/README.md

Документация клиента.


## 10. Infra SQL

Папка: `infra/postgres/init/`

### 001_audio_assets.sql

Создаёт `audio_assets` без owner field в начальной схеме.

### 002_embeddings_schema.sql

Создаёт:

- extension vector;
- `embedding_jobs`;
- `audio_embeddings`;
- `audio_feature_snapshots`.

### 003_report_service_schema.sql

Создаёт:

- `match_reports`;
- `match_report_items`;
- `deletion_requests`.

### 004_owner_fields.sql

Миграция ownership.

Добавляет:

- `audio_assets.owner_user_id`;
- `match_reports.owner_user_id`;
- `deletion_requests.requester_user_id`.

Создаёт индексы по этим полям.


## 11. Scripts

### scripts/seed_catalog_tracks.py

Seed публичной базы сравнения.

Использование:

```bash
docker compose run --rm api_gateway python scripts/seed_catalog_tracks.py catalog_tracks
```

Что делает:

1. Ищет `.mp3`, `.wav`, `.flac`, `.ogg`, `.m4a`.
2. Проверяет дубликаты каталога по sha256.
3. Загружает файл через внутренний UploadAudioService.
4. Сохраняет `owner_user_id = NULL`.
5. Нормализует аудио.
6. Строит baseline embedding.
7. Строит chroma snapshot.

Связан с:

- ingestion_service storage/upload/preprocessing/repository;
- embedding_service embedding/chroma;
- Postgres.

### catalog_tracks/.gitkeep

Пустой marker, чтобы папка `catalog_tracks/` была в репозитории. Сами аудиофайлы можно добавлять локально.


## 12. Storage

Папка: `storage/`

Назначение:
Локальное файловое хранилище.

Подпапки:

- `storage/raw` — исходные файлы;
- `storage/normalized` — нормализованные WAV;
- `storage/tmp` — временные загрузки;
- `storage/metadata` — JSON metadata, если используется metadata_service.

В Docker монтируется как:

```text
./storage:/app/storage
```


## 13. Основные пользовательские сценарии

### Регистрация

```text
client auth.js
  -> POST /api/auth/signup
  -> api_gateway
  -> auth_service api/v1/auth.py
  -> AuthUseCases.signup
  -> UserRepository.create
  -> JwtModule.issue_access_token / issue_refresh_token
  -> TokenRepository.store_refresh
```

### Вход

```text
client auth.js
  -> POST /api/auth/login
  -> auth_service
  -> AuthUseCases.login
  -> UserRepository.get_by_email
  -> PasswordHashingModule.verify_password
  -> AuditRepository.write_login
  -> JwtModule tokens
```

### Загрузка аудио

```text
client upload.js
  -> POST /api/v1/assets/upload/raw
  -> api_gateway verifies JWT and adds X-User-Id
  -> ingestion_service main.upload_audio_raw
  -> UploadAudioService.upload_audio
  -> LocalAudioStorage.save_raw_file
  -> AudioPreprocessingService.convert_to_normalized_wav
  -> AudioPreprocessingService.probe_audio
  -> PostgresAudioAssetRepository.save
  -> audio_assets.owner_user_id = current user
```

### Построение embedding

```text
client upload.js
  -> POST /api/v1/embeddings/build/{asset_id}
  -> embedding_service main.build_embedding
  -> validate owner
  -> create embedding job
  -> save_baseline_embedding
  -> save_chroma_snapshot
  -> mark job completed
```

### Создание отчёта

```text
client results.js or upload.js
  -> POST /api/v1/reports?asset_id=...
  -> report_service create_report
  -> validate source asset owner
  -> get_matches_for_asset
  -> find_similar_embeddings visible to user
  -> compare_chroma_snapshots
  -> create match_report
  -> create match_report_items
```

### Просмотр результатов

```text
client results.js
  -> GET /api/v1/assets
  -> GET /api/v1/reports
  -> user selects own uploaded track
  -> GET /api/v1/reports/{report_id}
  -> render similar tracks with percent score
```

### Заявка на удаление

```text
client results.js
  -> POST /api/v1/deletion-requests
  -> report_service validates report owner
  -> create_deletion_request
  -> deletion_requests.requester_user_id = current user
```

### Admin review

```text
client admin.js
  -> POST /api/v1/admin/deletion-requests/review
  -> report_service checks X-User-Roles contains admin
  -> update_deletion_request_status
```


## 14. Сгенерированные файлы, которые не являются логикой

В проекте есть `__pycache__/*.pyc`. Это скомпилированные Python bytecode-файлы, создаются автоматически при запуске/проверке Python. Они не являются исходным кодом системы и не должны рассматриваться как отдельные логические модули.
