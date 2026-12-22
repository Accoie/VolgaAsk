using VolgaAsk.Domain.ValueObjects;

namespace VolgaAsk.Application.Ports.Documents;

public interface IDocumentProfileRepository
{
    Task<Dictionary<string, FieldValue>> LoadFieldValuesAsync(Guid ownerId, string[] keys, CancellationToken cancellationToken);
}