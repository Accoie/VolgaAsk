# Nginx

[VolgaAsk](../../README.md) / [Запуск проекта](../../README.md#запуск)

Сервис `nginx` принимает запросы на `127.0.0.1:${WEB_PORT}`. Маршруты заданы в [nginx.conf](nginx.conf).

| Путь | Получатель | Назначение |
| --- | --- | --- |
| `/api`, `/swagger` и вложенные пути | [backend:8080](../Backend/README.md) | API и документация. Буферизация отключена для потоковых ответов чата. |
| Остальные пути | nginx | Статические файлы React. Для клиентских маршрутов nginx отдаёт `index.html`. |

Для входа действует ограничение в 60 запросов в минуту с одного IP с допуском кратковременных всплесков. Максимальный размер тела запроса составляет 49 МиБ.

## Пересборка

Compose собирает [Frontend](../Frontend/README.md) и передаёт образ `frontend` в [Dockerfile nginx](Dockerfile) через `additional_contexts`. Из него копируется только каталог `/dist`. У `frontend` задано `scale: 0`, поэтому отдельный контейнер для интерфейса не запускается.

После изменений интерфейса или конфигурации nginx выполните из каталога `src` при запущенном Backend следующие команды.

```powershell
docker compose build nginx
docker compose up -d --no-deps nginx
docker compose exec nginx nginx -t
```
