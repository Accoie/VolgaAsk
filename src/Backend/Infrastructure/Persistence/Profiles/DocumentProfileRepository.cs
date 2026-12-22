using VolgaAsk.Application.Ports.Documents;
using VolgaAsk.Application.Services.Accounts;
using VolgaAsk.Domain.ValueObjects;

namespace VolgaAsk.Infrastructure.Persistence.Profiles;

public sealed class DocumentProfileRepository(
    ApplicationDbContext db,
    IConfiguration configuration,
    CurrentAccountContext currentAccount) : IDocumentProfileRepository
{
    public async Task<Dictionary<string, FieldValue>> LoadFieldValuesAsync(
        Guid ownerId,
        string[] keys,
        CancellationToken cancellationToken)
    {
        Dictionary<string, FieldValue> result = await db.GetAutofillValuesAsync(currentAccount.GetRequiredAccount(ownerId), keys, cancellationToken);
        foreach (string key in result.Keys)
        {
            result[key] = MapProfileValue(key, result[key]);
        }

        return result;
    }

    private FieldValue MapProfileValue(string key, FieldValue value)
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