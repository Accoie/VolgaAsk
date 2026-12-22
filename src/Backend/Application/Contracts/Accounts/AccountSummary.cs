using VolgaAsk.Domain.Enums;

namespace VolgaAsk.Application.Contracts.Accounts;

public record AccountSummary(Guid Id, string Login, string Name, Role Role, bool IsActive, string Initials);