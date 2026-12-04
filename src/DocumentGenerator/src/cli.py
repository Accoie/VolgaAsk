from .dialog.session import DialogSession, DialogState
from .service import DocumentGenerator


def main() -> None:
    """Запускает диалог в терминале."""
    generator = DocumentGenerator()
    print("VolgaAsk Document Generator")
    if not generator.registry.list_templates():
        print("Нет опубликованных бланков. Открой раздел управления шаблонами.")
        return
    print("Какое заявление нужно оформить? Для выхода напиши «отмена».")
    session = DialogSession()
    try:
        while session.state not in {DialogState.CANCELLED, DialogState.GENERATED}:
            message = input("Вы: ")
            generator.advance(session, message)
            print("DG:", session.message)
    except (EOFError, KeyboardInterrupt):
        print("\nДиалог завершён.")


if __name__ == "__main__":
    main()
