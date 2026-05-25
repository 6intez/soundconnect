# SoundConnect Client

Клиентская часть сделана без внешних зависимостей: Python раздаёт статические файлы, а интерфейс написан на HTML, CSS и vanilla JavaScript.

## Структура модулей

```text
client/app.js                 главная страница, оболочка, роутинг, guard-логика
client/js/state.js            токены, текущий пользователь, gateway URL
client/js/api.js              fetch-обёртка для api_gateway
client/js/ui.js               общие UI-хелперы
client/js/modules/auth.js     логин, регистрация, logout, /api/users/me
client/js/modules/upload.js   загрузка аудио и запуск обработки
client/js/history.js          локальный fallback и блокировка повторных заявок
client/js/modules/results.js  история проверок, совпадения, deletion requests
client/js/modules/admin.js    пользователи и review заявок
```

## Запуск

1. Запустите backend-сервисы и `api_gateway`.
2. Из корня проекта запустите клиент:

```bash
python3 client/server.py
```

Через Docker Compose клиент можно поднять вместе со всеми сервисами:

```bash
docker compose up --build client
```

3. Откройте:

```text
http://127.0.0.1:8090
```

По умолчанию клиент ходит в gateway:

```text
http://127.0.0.1:8080
```

## Модули

### 1. Авторизация

Файлы интерфейса: `client/index.html`, `client/app.js`.

Клиент использует маршруты gateway:

```text
POST /api/auth/signup
POST /api/auth/login
POST /api/auth/logout
GET  /api/users/me
```

Первым экраном открывается главная страница с описанием возможностей сервиса. Кнопки `Авторизоваться` и `Регистрация` переводят на один экран авторизации, где видна только выбранная форма. После регистрации backend сразу возвращает токены, поэтому пользователь автоматически считается вошедшим и переносится в модуль загрузки.

После входа access/refresh tokens сохраняются в `localStorage`. До входа переходы в загрузку, результаты и админку блокируются клиентским guard-слоем.

### 2. Загрузка аудиозаписей

Маршрут backend:

```text
POST /api/v1/assets/upload/raw?filename=...&source=...
```

Клиент отправляет файл как raw binary body через gateway в `ingestion_service`. После загрузки можно автоматически выполнить:

```text
POST /api/v1/embeddings/build/{asset_id}
POST /api/v1/reports?asset_id=...&top_k=5
```

Так пользователь сразу получает обработанный asset, embedding/chroma и отчёт совпадений.

### 3. Просмотр результатов

Используемые маршруты:

```text
GET  /api/v1/assets
POST /api/v1/embeddings/build/{asset_id}
GET  /api/v1/matches/{asset_id}?limit=5
POST /api/v1/reports?asset_id=...&top_k=5
GET  /api/v1/reports/{report_id}
POST /api/v1/deletion-requests?report_id=...&report_item_id=...
```

В модуле пользователь видит не технический список всех assets, а свою историю проверок: только песни, которые backend вернул для текущего `owner_user_id`. При выборе песни клиент открывает сохранённый отчёт или создаёт новый, если отчёта ещё нет. Пользователю показывается название похожей записи, процент совпадения и кнопка `Послушать позже`, которую можно будет привязать к площадкам.

Для каждого совпадения есть заявка на удаление. После отправки кнопка блокируется локально, чтобы пользователь не отправлял повторный запрос по тому же элементу отчёта.

### 4. Админка

Клиент показывает админку только пользователям, у которых `/api/users/me` вернул роль `admin`.

Используемые маршруты:

```text
GET  /api/users
PUT  /api/users/{user_id}
GET  /api/v1/deletion-requests
GET  /api/v1/deletion-requests?status=pending_review
POST /api/v1/admin/deletion-requests/review
```

Админ может отключать и включать пользователей через `is_active`, а также смотреть заявки на удаление и менять их статус на `approved` или `rejected`.

## Важный нюанс backend

Сейчас backend строго проверяет JWT и роль `admin` на маршрутах `auth_service`, например `/api/users` и `/api/users/{user_id}`. Маршруты `report_service` для отчётов и заявок на удаление пока не требуют токен сами по себе. Клиент всё равно скрывает эти экраны до авторизации, но для production стоит добавить проверку пользователя и роли также на gateway или в `report_service`.

Backend хранит владельца в `audio_assets.owner_user_id` и `match_reports.owner_user_id`. Gateway извлекает пользователя из JWT и пробрасывает его во внутренние сервисы через `X-User-Id`.
