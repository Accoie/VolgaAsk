import argparse
import asyncio

from volgaask_logging import configure_logging

from .document_review_service import DocumentReviewService
from .environment import load_review_environment
from .schemas import ReviewError


def main() -> None:
    """Запускает обезличивание или разрешённый внешний анализ."""
    parser = argparse.ArgumentParser(description="Проверка DOCX")
    parser.add_argument("source", help="Путь или ссылка на DOCX")
    parser.add_argument(
        "--allow-external",
        action="store_true",
        help="Разрешить рекомендации GigaChat по названиям полей с замечаниями",
    )
    args = parser.parse_args()
    load_review_environment()
    configure_logging()
    service = DocumentReviewService()
    try:
        if args.allow_external:
            print(asyncio.run(service.review(args.source, allow_external=args.allow_external)))
            return
        asyncio.run(service.anonymize_text(args.source))
        print("Обезличивание выполнено.")
    except (OSError, ValueError, ReviewError) as error:
        parser.exit(1, f"Проверка прервана: {error}\n")


if __name__ == "__main__":
    main()
