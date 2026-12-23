# Frontend

[VolgaAsk](../../README.md) / [Запуск проекта](../../README.md#запуск)

Клиент VolgaAsk на React 19 и TypeScript. [Dockerfile](Dockerfile) запускает сборку Vite и помещает результат в `/dist` образа `frontend`. [Nginx](../Nginx/README.md) копирует эти файлы при сборке своего образа и отдаёт их браузеру.

## Как проходит сообщение

1. [ChatComposer](src/chat/ChatComposer.tsx) принимает текст и режим. [chatCommands](src/chat/chatCommands.ts) собирает запрос для сообщения, выбора варианта или подтверждения.
2. [useChatSession](src/chat/useChatSession.ts) создаёт чат при первом сообщении и передаёт идентификатор последней реплики в Backend. Так сервер может проверить, актуален ли выбор пользователя.
3. [chatStream](src/chat/chatStream.ts) читает события SSE и обновляет ответ на экране. После завершения потока [useChatHistory](src/chat/useChatHistory.ts) загружает сохранённые сообщения с источниками и файлами.

## Локальная разработка

Выполните из корня проекта с Node.js 22 и npm.

```powershell
Set-Location src/Frontend
npm ci
npm run build
npm run dev
```

При установке `patch-package` применяет [патч для docx-preview](patches/docx-preview+0.3.7.patch). Он исправляет отступы таблиц, применение стилей и расчёт позиций табуляции. При обновлении библиотеки проверьте патч и запустите браузерные тесты редактора.

Сборка проверяет типы и создаёт каталог `dist`. Адрес локального сервера Vite появится в терминале.

Для проверки входа, чата и загрузки файлов откройте приложение на порту `WEB_PORT`. После изменений интерфейса [пересоберите образ nginx](../Nginx/README.md#пересборка).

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
