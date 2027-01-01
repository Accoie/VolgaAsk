namespace VolgaAsk.Application.Contracts.Chat;

public sealed record ChatReplyRequest(string Question, ConversationTurn[] History);