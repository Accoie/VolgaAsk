using System.Net.Http.Json;

using VolgaAsk.Application.Contracts.Recognition;
using VolgaAsk.Application.Ports.Templates;

namespace VolgaAsk.Infrastructure.Clients;

public sealed class TemplateFieldCatalog(IHttpClientFactory clients, IConfiguration configuration) : ITemplateFieldCatalog
{
    public async Task<List<ArchivedTemplateField>> GetArchivedTemplateFieldsAsync(
        TemplateVersion[] versions,
        CancellationToken cancellationToken)
    {
        using HttpClient client = clients.CreateClient(CoreHttpClientNames.TemplateManagement);
        using HttpResponseMessage response = await client.PostAsJsonAsync("templates/archive/fields", versions, cancellationToken);
        response.EnsureSuccessStatusCode();
        string nameSource = configuration["University:ApplicantNameSource"] ?? throw new InvalidOperationException("Set University:ApplicantNameSource.");
        List<CatalogField> fields = await response.Content.ReadFromJsonAsync<List<CatalogField>>(cancellationToken: cancellationToken)
            ?? throw new InvalidDataException("Каталог не вернул определения полей.");
        return fields.Select(field => new ArchivedTemplateField(
            field.TemplateId,
            field.Revision,
            field.Title,
            field.Key,
            field.Caption,
            field.ProfileKey == nameSource)).ToList();
    }

    private sealed record CatalogField(
        string TemplateId,
        int Revision,
        string Title,
        string Key,
        string Caption,
        string? ProfileKey);
}