# TemplateManagement

Сервис ведёт каталог бланков МФЦ Волгатеха и управляет шаблонами от импорта до публикации. Он принимает DOCX и PDF, хранит исходники, готовит редактируемую копию, управляет компонентами и выдаёт DOCX для предпросмотра в браузере.

Backend направляет запросы `/api/templates` в TemplateManagement. IntentRouter получает кандидатов через `POST /templates/search`. DocumentGenerator и DocumentRecognizer используют `TemplateSearch` из общего пакета. Поиск ранжирует опубликованные названия по косинусному расстоянию в pgvector и возвращает до пяти кандидатов. Полный опубликованный каталог доступен отдельно.

При запуске TemplateManagement подготавливает схему каталога. Вектор создаётся в транзакции публикации и обновляется при изменении названия. В Docker модель `deepvk/USER2-base` доступна из общего каталога `storage/models/` в корне VolgaAsk. Для запуска вне Docker задайте `TEMPLATE_DSN`, `TEMPLATE_STORAGE_ROOT` и при необходимости `TEMPLATE_EMBEDDING_MODEL_PATH` с путём к `storage/models/deepvk--USER2-base`. При отсутствии локальной копии модель загружается через Hugging Face. DocumentGenerator должен использовать ту же БД и каталог файлов.

Из корня репозитория запустите сервис командой `docker compose up -d --build template-management`. Для локальной проверки установите пакет и запустите тесты.

```powershell
python -m pip install -e "./src/TemplateManagement[api,test]" --config-settings editable_mode=strict
python -m pytest -q src/TemplateManagement/tests
```
