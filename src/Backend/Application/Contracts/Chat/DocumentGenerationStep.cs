using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.ValueObjects.Documents;

namespace VolgaAsk.Application.Contracts.Chat;

public record DocumentGenerationStep(string Answer, DocumentSession Session, DialogState State, GeneratedFile? File, string[]? RequestedKeys = null);