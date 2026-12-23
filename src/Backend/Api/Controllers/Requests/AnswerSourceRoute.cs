namespace VolgaAsk.Api.Controllers.Requests;

public sealed record AnswerSourceRoute(Guid ChatId, long TurnId, Guid DocumentId);