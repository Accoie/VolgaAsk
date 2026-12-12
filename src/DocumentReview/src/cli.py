import argparse

from .schemas import ReviewError
from .document_review_service import DocumentReviewService


def main() -> None:
    """Запускает обезличивание или разрешённый внешний анализ."""
    parser = argparse.ArgumentParser(description="Проверка DOCX")
    parser.add_argument("source", help="Путь или ссылка на DOCX")
    parser.add_argument("--allow-external", action="store_true", help="Разрешить отправку копии в GigaChat")
    args = parser.parse_args()
    service = DocumentReviewService()
    try:
        if args.allow_external:
            print(service.review(args.source, allow_external=True))
            return
        print(service.check(args.source))
    except (OSError, ValueError, ReviewError) as error:
        parser.exit(1, f"Проверка прервана: {error}\n")


if __name__ == "__main__":
    main()
