namespace VolgaAsk.Infrastructure.Persistence.Profiles;

public sealed class DocumentProfileReader(ApplicationDbContext db, IConfiguration configuration, AccountSessions sessions) : IDocumentProfile
{
    public async Task<Dictionary<string, FieldValue>> LoadAsync(Guid owner, string[] keys, CancellationToken cancellationToken)
    {
        Dictionary<string, FieldValue> result = await db.GetDocumentValuesAsync(sessions.GetCurrentAccount(owner), keys, cancellationToken);
        foreach (string key in result.Keys)
        {
            result[key] = MapValue(key, result[key]);
        }

        return result;
    }

    private FieldValue MapValue(string key, FieldValue value)
    {
        if (value.Text is null)
        {
            return value;
        }

        IConfigurationSection choices = configuration.GetSection("ProfileChoices").GetSection(key);
        string? mapped = choices.GetChildren().FirstOrDefault(option => option.Key == value.Text)?.Value;
        return mapped == null ? value : new FieldValue(mapped);
    }
}