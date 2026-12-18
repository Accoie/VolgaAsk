namespace VolgaAsk;

public record AccountInfo(Guid Id, string Login, string Name, Role Role, bool IsActive, string Initials);