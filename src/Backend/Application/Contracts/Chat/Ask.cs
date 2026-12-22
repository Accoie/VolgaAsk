namespace VolgaAsk;

public record Ask(
    string Question,
    ChatMode Mode = ChatMode.Auto,
    Guid? ReviseFile = null,
    ChatChoice? Choice = null,
    string? SelectedTemplateId = null,
    long? ExpectedTurnId = null)
{
    public const int MaxQuestionLength = 4000;
}