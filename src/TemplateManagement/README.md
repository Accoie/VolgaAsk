# TemplateManagement

Сервис ведёт каталог бланков МФЦ Волгатеха и управляет шаблонами от импорта до публикации. Он принимает DOCX и PDF, хранит исходники, готовит редактируемую копию, управляет компонентами и выдаёт DOCX для предпросмотра в браузере.

Backend направляет запросы `/api/templates` в TemplateManagement. DocumentGenerator и DocumentRecognizer обращаются к внутреннему API через клиент TemplateContracts. Поиск ранжирует опубликованные названия по косинусному расстоянию в pgvector и возвращает до пяти кандидатов. Полный опубликованный каталог доступен отдельно.

При запуске TemplateManagement подготавливает схему каталога. Вектор создаётся в транзакции публикации и обновляется при изменении названия. Векторизацию выполняет сервис `embeddings`. Для запуска вне Docker задайте `TEMPLATE_DSN`, `TEMPLATE_STORAGE_ROOT` и запустите `docker compose up -d --wait embeddings` из корня проекта. Для DocumentGenerator и DocumentRecognizer задайте `TEMPLATE_URL` с адресом TemplateManagement.

Из корня репозитория запустите сервис командой `docker compose up -d --build template-management`. Для локальной проверки установите пакет и запустите тесты.

```powershell
python -m pip install -e ./src/llm -e ./src/TemplateContracts -e "./src/TemplateManagement[api,test]" --config-settings editable_mode=strict
python -m pytest -q src/TemplateManagement/tests
```
