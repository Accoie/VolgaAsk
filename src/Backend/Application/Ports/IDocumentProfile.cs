namespace VolgaAsk;

public interface IDocumentProfile
{
    Task<Dictionary<string, FieldValue>> LoadAsync(Guid owner, string[] keys, CancellationToken cancellationToken);
}