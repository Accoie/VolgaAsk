using VolgaAsk.Domain.Enums;

namespace VolgaAsk.Application.Contracts.Chat;

public sealed record DocumentReviewStatus(ReviewState State, string? Report);