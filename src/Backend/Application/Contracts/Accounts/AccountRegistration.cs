using VolgaAsk.Domain.Enums;

namespace VolgaAsk.Application.Contracts.Accounts;

public record AccountRegistration(string Login, string Name, string Password, Role Role);