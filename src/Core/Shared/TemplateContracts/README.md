# TemplateContracts

[VolgaAsk](../../../../README.md) / [Запуск проекта](../../../../README.md#запуск)

Пакет `template_contracts` задаёт общие правила для [редактора](../../TemplateManagement/README.md), [генератора](../../DocumentGenerator/README.md) и [распознавания](../../DocumentRecognizer/README.md). Пакет устанавливается вместе с потребителем и не требует отдельного контейнера.

| Код | Ответственность |
| --- | --- |
| [Клиент каталога](template_contracts/catalog.py) | Поиск опубликованных шаблонов и загрузка выбранной редакции |
| [Модели](template_contracts/template_models/) | Шаблон, поля, типы, ограничения и операции редактирования |
| [Проверка полей](template_contracts/field_validation.py) | Проверка значения по типу и ограничениям поля |
| [Редактор DOCX](template_contracts/docx_editor.py) | Применение изменений к структуре документа |
| [Части DOCX](template_contracts/docx_parts.py) | Доступ к частям файла Word |

При добавлении типа поля проверьте его сохранение в редакторе, заполнение в диалоге и ручное исправление после распознавания. Правила проверки, общие для этих сценариев, меняйте в пакете.

## Проверка

Выполните из корня проекта в отдельном окружении Python 3.11+.

```powershell
python -m pip install -e ./src/Core/Shared/Settings -e "./src/Core/Shared/TemplateContracts[test]"
python -m pytest -q src/Core/Shared/TemplateContracts/tests
```
