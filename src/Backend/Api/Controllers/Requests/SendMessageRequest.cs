using System.ComponentModel.DataAnnotations;

using VolgaAsk.Application.Contracts.Chat;

namespace VolgaAsk.Api.Controllers.Requests;

public record SendMessageRequest(
    [Required, MaxLength(SendMessageCommand.MaxQuestionLengthCharacters)] string Question,
    ChatMode Mode = ChatMode.Auto,
    Guid? ReviseFile = null,
    ChatChoice? Choice = null,
    string? SelectedTemplateId = null,
    long? ExpectedTurnId = null);