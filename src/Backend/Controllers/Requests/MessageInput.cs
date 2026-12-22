using System.ComponentModel.DataAnnotations;

namespace VolgaAsk;

public record MessageInput(
    [Required, MaxLength(Ask.MaxQuestionLength)] string Question,
    ChatMode Mode = ChatMode.Auto,
    Guid? ReviseFile = null,
    ChatChoice? Choice = null,
    string? SelectedTemplateId = null,
    long? ExpectedTurnId = null);