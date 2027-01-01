# Запуск VolgaAsk

[Обзор проекта](../README.md) / [Первый вход](#первый-вход) / [Публикация через tuna](#публикация-через-tuna-в-docker)

Понадобятся Docker с поддержкой Linux-контейнеров, современный Docker Compose v2 с поддержкой `include`, доступ к реестрам образов, моделям и API Волгатеха. Начните в корне репозитория. После перехода в `src` выполняйте все команды Docker Compose из этого каталога.

## 1. Настройте окружение

При обновлении со старой версии перенесите корневой `.env` в `src/.env` до создания файла из образца. Каталог `storage` остаётся в корне репозитория.

```powershell
Set-Location src
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Заполните обязательные поля [образца](.env.example) в локальном `src/.env`. Секреты храните вне Git.

Уровень логов Core задаёт `CORE_LOG_LEVEL` в `src/.env`. По умолчанию используется `INFO`. Также доступны `DEBUG`, `WARNING`, `ERROR` и `CRITICAL`. Настройка относится только к сообщениям приложения.

Сервисы подключают только нужные им группы настроек через `env_file`. В [rabbitmq.env](env/rabbitmq.env) и [volgatech.env](env/volgatech.env) хранятся ссылки на переменные из `src/.env`. Вводить значения в этих двух файлах не нужно. Например, `RABBITMQ_USER` из `src/.env` передаётся в контейнер как `RABBITMQ__USER`. В Backend это свойство `RabbitMqOptions.User`, а в Python — `RabbitMQOptions.user`.

| Переменные | Что указать |
| --- | --- |
| `WEB_PORT` | Свободный порт интерфейса, например `8080` |
| `APP_DB_PASSWORD`, `RAG_DB_PASSWORD` | Отдельные пароли для основной БД и базы знаний |
| `RABBITMQ_USER`, `RABBITMQ_PASSWORD` | Логин и пароль брокера задач |
| `ADMIN_LOGIN`, `ADMIN_NAME`, `ADMIN_PASSWORD` | Логин, имя и пароль первого администратора |
| `VOLGATECH_BASE_URL`, `VOLGATECH_API_KEY` | Адрес API Волгатеха и выданный ключ |
| `VOLGATECH_MODEL` | Модель для чата, маршрутизации, заполнения документов и обезличивания перед внешней проверкой |
| `VOLGATECH_DOCUMENT_MODEL`, `VOLGATECH_RECOGNITION_MODEL` | Модели для оценки читаемости PDF и извлечения полей заявлений соответственно |
| `VOLGAASK_VOLUME_PREFIX`, `VOLGAASK_EXTERNAL_VOLUMES` | Для новой установки, например, `volgaask` и `false`. Значение `true` предполагает заранее созданные внешние тома |

Перед обновлением сделайте резервную копию обеих БД и каталога `storage`. Сохраните имена томов и пароли БД.

## 2. Запустите сервисы

```powershell
docker compose config --quiet
docker compose up -d --build
```

Чат использует API Волгатеха. При первом запуске загрузка моделей может занять время.

## 3. Проверьте запуск

```powershell
docker compose ps -a
docker compose logs --tail 80 nginx backend document-indexer
```

Откройте [интерфейс](http://127.0.0.1:8080/) на порту `WEB_PORT`. После входа описание API доступно по пути `/swagger`.

Для остановки с сохранением данных выполните `docker compose stop`.

## Первый вход

При первом запуске Backend создаёт администратора по параметрам `ADMIN_LOGIN`, `ADMIN_NAME` и `ADMIN_PASSWORD`. Для этого логин должен быть свободен, а в системе не должно быть активного администратора. Изменение `.env` не меняет пароль существующей записи.

После входа создайте учётные записи в панели администратора. Для ответов с источниками добавьте PDF в базу знаний и дождитесь завершения индексации. Для оформления заявлений опубликуйте [шаблон](Core/TemplateManagement/README.md). Готовый DOCX можно скачать сразу или отдельно [проверить в GigaChat](Core/DocumentReview/README.md).

## Публикация через tuna в Docker

Сначала запустите VolgaAsk. Основной проект создаёт сеть `volgaask_publication`, в которую из приложения входит только Nginx.

Для публикации скопируйте `src/Tuna/.env.example` в `src/Tuna/.env`. Укажите [ключ tuna](https://my.tuna.am/api_keys?lang=ru) с правом запуска туннелей в `TUNA_API_KEY` и имя закреплённого поддомена без доменной зоны в `TUNA_SUBDOMAIN`.

Из папки `src/Tuna` выполните `docker compose up -d`. Адрес появится в `docker compose logs tuna`. После запуска Docker туннель восстановится автоматически. Для запуска при входе в Windows включите автозапуск Docker Desktop.

Команда `docker compose down` в `src/Tuna` закрывает публикацию. Сайт остаётся доступным локально. Сборка и запуск из `src` не управляют туннелем.

Публичный адрес открывает разделы согласно ролям VolgaAsk. Swagger закрыт. Используйте тестовые данные и уникальные пароли.
