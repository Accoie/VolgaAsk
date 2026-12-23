using VolgaAsk.Application.Contracts.Knowledge;
using VolgaAsk.Application.Ports.Knowledge;
using VolgaAsk.Application.Services.Knowledge;
using VolgaAsk.Domain.ValueObjects.Knowledge;

namespace VolgaAsk.Application.UseCases.Knowledge;

public sealed class ImportPortalDocumentUseCase(
    IKnowledgeReadRepository knowledgeReadRepository,
    IDocumentActualizerClient actualizer,
    IPdfFileStorage pdfStorage,
    KnowledgeDocumentRegistrar registrar)
{
    public async Task<Guid?> ExecuteAsync(ImportPortalDocumentRequest input, CancellationToken cancellationToken)
    {
        PortalDocument? catalog = await knowledgeReadRepository.FindAvailableCatalogDocumentAsync(input.CatalogId, cancellationToken);
        if (catalog?.Checksum is null || catalog.InLibrary)
        {
            return null;
        }

        Guid documentId = Guid.NewGuid();
        bool saved = await actualizer.ImportAsync(catalog.Id, documentId, catalog.Checksum, cancellationToken);
        if (!saved)
        {
            return null;
        }

        KnowledgeDocumentRegistration registration = new(
            documentId,
            catalog.Title,
            pdfStorage.GetMetadataFileName(catalog.Filename),
            catalog.Checksum,
            input.Date,
            input.EffectiveDate,
            input.TargetIds,
            catalog);
        return await registrar.RegisterDocumentAsync(registration, cancellationToken);
    }
}