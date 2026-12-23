using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Enums;

namespace VolgaAsk.Domain.ValueObjects.Accounts;

public sealed record AccountAccessChange(Guid AdministratorId, Account Account, Role? NewRole = null);