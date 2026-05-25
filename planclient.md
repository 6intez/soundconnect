# Клиентские модули SoundConnect

Реализация находится в папке `client/` и использует только Python, HTML, CSS и JavaScript. Клиент разделён на отдельные JS-модули:

```text
client/server.py                  Python static server
client/index.html                 HTML shell
client/styles.css                 стили
client/app.js                     главная страница, роутинг и guard-доступ
client/js/state.js                состояние сессии
client/js/api.js                  запросы к gateway
client/js/ui.js                   UI-хелперы
client/js/history.js              локальный fallback и блокировка повторных заявок
client/js/modules/auth.js         модуль авторизации
client/js/modules/upload.js       модуль загрузки
client/js/modules/results.js      модуль просмотра результатов
client/js/modules/admin.js        админка
client/README.md                  документация клиента
```

Клиент ходит только в `api_gateway`, базовый адрес по умолчанию:

```text
http://127.0.0.1:8080
```

## Как запустить

```bash
python3 client/server.py
```

Затем открыть:

```text
http://127.0.0.1:8090
```

В Docker Compose теперь добавлены отдельные backend-сервисы:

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

Запуск отдельного backend-сервиса вместе с его зависимостями:

```bash
docker compose up --build auth_service
docker compose up --build ingestion_service
docker compose up --build embedding_service
docker compose up --build report_service
docker compose up --build api_gateway
```

## 1. Модуль авторизации

Первым экраном открывается главная страница, где кратко описано, что сервис умеет делать: загрузка аудио, построение embeddings, поиск совпадений, отчёты и заявки на удаление.

С главной страницы пользователь выбирает `Авторизоваться` или `Регистрация`. На экране авторизации показывается только одна выбранная форма, а не две формы одновременно. Модуль поддерживает вход и регистрацию:

```text
POST /api/auth/login
POST /api/auth/signup
POST /api/auth/logout
GET  /api/users/me
```

После успешного входа или регистрации клиент сохраняет `access_token` и `refresh_token` в `localStorage`, запрашивает текущего пользователя через `/api/users/me` и открывает модуль загрузки. До авторизации страницы загрузки, результатов и админки недоступны.

## 2. Модуль загрузки аудиозаписей

Файл отправляется через gateway в ingestion service:

```text
POST /api/v1/assets/upload/raw?filename=...&source=...
```

После загрузки пользователь может сразу запустить обработку:

```text
POST /api/v1/embeddings/build/{asset_id}
POST /api/v1/reports?asset_id=...&top_k=5
```

В интерфейсе это сделано чекбоксами `Сразу построить embedding` и `Сразу создать отчёт совпадений`.

## 3. Модуль просмотра результатов

Модуль показывает историю проверок текущего пользователя, а не технический список всех assets. Backend фильтрует песни и отчёты по `owner_user_id`, который gateway получает из JWT и пробрасывает во внутренние сервисы. Сверху нет поля `Report ID`: пользователь выбирает свою загруженную песню и видит похожие записи.

Если для песни ещё нет отчёта, клиент создаёт его автоматически при выборе песни. Если отчёт уже создан, клиент открывает сохранённый результат:

```text
GET  /api/v1/assets
POST /api/v1/embeddings/build/{asset_id}
GET  /api/v1/matches/{asset_id}?limit=5
POST /api/v1/reports?asset_id=...&top_k=5
GET  /api/v1/reports/{report_id}
POST /api/v1/deletion-requests?report_id=...&report_item_id=...
```

В результатах показывается процент совпадения и кнопка `Послушать позже`, которая оставлена под будущие ссылки на музыкальные площадки. Заявка на удаление создаётся по конкретному элементу отчёта и содержит причину и email пользователя. После отправки кнопка блокируется, чтобы повторно не отправлять заявку по тому же совпадению.

## 4. Админка

Админка показывается только если `/api/users/me` вернул роль `admin`.

Доступные действия:

```text
GET  /api/users
PUT  /api/users/{user_id}
GET  /api/v1/deletion-requests
POST /api/v1/admin/deletion-requests/review
```

Администратор может отключать пользователей через `is_active=false`, включать обратно через `is_active=true`, смотреть заявки на удаление и переводить их в `approved` или `rejected`.

## Текущий нюанс backend

`auth_service` уже проверяет JWT и роль `admin` для `/api/users...`. При этом `report_service` сейчас не проверяет токен на маршрутах отчётов и заявок. Клиент скрывает эти страницы до входа, но для полноценной серверной защиты стоит добавить проверку авторизации в gateway или в `report_service`.

Backend хранит владельца audio assets/reports в `owner_user_id`. Для существующих старых записей значение может быть `NULL`, потому что они были созданы до миграции.

## Пополнение базы сравнения

Для системных треков, с которыми пользователи будут сравнивать свои песни, используется папка:

```text
catalog_tracks/
```

Команда:

```bash
PYTHONPATH=. python3 scripts/seed_catalog_tracks.py catalog_tracks
```

Такие записи сохраняются с `owner_user_id = NULL`, поэтому они не отображаются как личные пользовательские загрузки, но участвуют в поиске похожих треков после построения embedding/chroma.
