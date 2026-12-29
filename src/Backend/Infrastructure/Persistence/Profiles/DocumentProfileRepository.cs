using VolgaAsk.Application.Ports.Documents;
using VolgaAsk.Application.Services.Accounts;
using VolgaAsk.Domain.ValueObjects;
using VolgaAsk.Infrastructure.Options;

namespace VolgaAsk.Infrastructure.Persistence.Profiles;

public sealed class DocumentProfileRepository(
    ApplicationDbContext db,
    IOptions<UniversityOptions> university,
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

        if (university.Value.ProfileChoices.TryGetValue(key, out Dictionary<string, string>? choices) &&
            choices.TryGetValue(value.Text, out string? mapped))
        {
            return new FieldValue(mapped);
        }

        return value;
    }
}