using VolgaAsk.Application.Contracts.Knowledge;
using VolgaAsk.Application.Ports.Knowledge;
using VolgaAsk.Application.Services.Knowledge;
using VolgaAsk.Domain.ValueObjects.Knowledge;

namespace VolgaAsk.Application.UseCases.Knowledge;

public sealed class ImportPortalDocumentUseCase(
    IKnowledgeReadRepository knowledgeReadRepository,
    IPdfFileStorage pdfStorage,
    IPortalPdfClient portalDocuments,
    KnowledgeDocumentRegistrar registrar)
{
    public async Task<Guid?> ExecuteAsync(ImportPortalDocumentRequest input, CancellationToken cancellationToken)
    {
        PortalDocument? catalog = await knowledgeReadRepository.FindAvailableCatalogDocumentAsync(input.CatalogId, cancellationToken);
        if (catalog is null)
        {
            return null;
        }

        Guid id = Guid.NewGuid();
        string checksum = await portalDocuments.DownloadAndStorePdfAsync(id, catalog.Url, cancellationToken);
        KnowledgeDocumentRegistration registration = new(
            id,
            catalog.Title,
            pdfStorage.GetMetadataFileName(catalog.Filename),
            checksum,
            input.Date,
            input.EffectiveDate,
            input.TargetIds,
            catalog);
        return await registrar.RegisterDocumentAsync(registration, cancellationToken);
    }
}