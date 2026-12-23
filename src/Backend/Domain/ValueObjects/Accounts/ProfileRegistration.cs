using VolgaAsk.Domain.Enums;

namespace VolgaAsk.Domain.ValueObjects.Accounts;

public sealed record ProfileRegistration(string Name, Role Role);