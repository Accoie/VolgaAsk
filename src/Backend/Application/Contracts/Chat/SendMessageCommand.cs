using VolgaAsk.Domain.Enums;

namespace VolgaAsk.Application.Contracts.Chat;

public record SendMessageCommand(
    string Question,
    ChatMode Mode = ChatMode.Auto,
    Guid? ReviseFile = null,
    ChatChoice? Choice = null,
    string? SelectedTemplateId = null,
    long? ExpectedTurnId = null,
    Role Role = Role.Student)
{
    public const int MaxQuestionLengthCharacters = 4000;
}