# Frontend

[VolgaAsk](../../README.md) · [Запуск проекта](../../README.md#запуск)

Клиент VolgaAsk на React 19 и TypeScript. Сборку выполняет Vite. В Compose контейнер `web` отдаёт статические файлы и проксирует `/api` и `/swagger` в [Backend](../Backend/README.md).

## Локальная разработка

Выполните из корня проекта с Node.js 22 и npm.

```powershell
Set-Location src/Frontend
npm ci
npm run build
npm run dev
```

При установке запускается [подготовка разметки DOCX](scripts/docx-layout.mjs). Сборка проверяет типы и создаёт каталог `dist`. Адрес локального сервера Vite появится в терминале.

> [!NOTE]
> У Vite нет настроенного прокси для API. Для проверки входа, чата и работы с файлами используйте запущенный проект через `WEB_PORT`. После изменения клиента выполните из корня `docker compose up -d --build --no-deps web` при работающем Backend.

## Проверка изменений

В каталоге `src/Frontend` запустите `npm run typecheck` и `npm test`. Для проверки редактора DOCX в браузере выполните `npx playwright install chromium` один раз, затем `npm run test:browser`. Если Chrome уже установлен, можно вместо установки Chromium задать `$env:PLAYWRIGHT_CHANNEL = 'chrome'` в PowerShell. Браузерные тесты запускают Vite и подменяют ответы API.

## Карта интерфейса

| Каталог | Что искать |
| --- | --- |
| [workspace](src/workspace/) | Навигация и основной экран |
| [chat](src/chat/) | История, поток ответа, варианты выбора и источники |
| [accounts](src/accounts/) | Авторизация, профиль и управление доступом |
| [documents](src/documents/) | Документы базы знаний и каталог портала |
| [templates](src/templates/) | Редактор шаблонов и компонентов |
| [recognition](src/recognition/) | Загрузка и сверка заявлений |
| [shared](src/shared/) | Общие элементы интерфейса |
