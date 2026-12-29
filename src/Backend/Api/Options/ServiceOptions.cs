using System.ComponentModel.DataAnnotations;

using VolgaAsk.Infrastructure.Clients;

namespace VolgaAsk.Api.Options;

internal sealed class ServiceOptions : IValidatableObject
{
    public const string SectionName = "Services";

    [Required]
    public required Uri RagUrl { get; init; }

    public required TimeSpan RagTimeout { get; init; }

    public required TimeSpan Timeout { get; init; }

    public Dictionary<string, Uri> Clients { get; init; } = new(StringComparer.OrdinalIgnoreCase);

    public IEnumerable<ValidationResult> Validate(ValidationContext validationContext)
    {
        if (!IsHttpEndpoint(RagUrl))
        {
            yield return new ValidationResult("Некорректный адрес RAG.");
        }

        foreach (string name in CoreHttpClientNames.All)
        {
            if (!Clients.TryGetValue(name, out Uri? address) || !IsHttpEndpoint(address))
            {
                yield return new ValidationResult($"Укажите HTTP-адрес сервиса {name}.");
            }
        }

        if (!IsValidTimeout(Timeout) || !IsValidTimeout(RagTimeout))
        {
            yield return new ValidationResult("Укажите допустимое время ожидания HTTP-ответа.");
        }
    }

    private static bool IsHttpEndpoint(Uri address)
    {
        return address.IsAbsoluteUri && address.Scheme is "http" or "https";
    }

    private static bool IsValidTimeout(TimeSpan timeout)
    {
        return timeout > TimeSpan.Zero && timeout.TotalMilliseconds <= int.MaxValue;
    }
}