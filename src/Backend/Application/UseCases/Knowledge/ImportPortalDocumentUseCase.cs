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
        PortalDocument? catalog = await knowledgeReadRepository.FindAvailableCatalogDocumentAsync(input.CatalogDocumentId, cancellationToken);
        if (catalog != null && input.ExpectedChecksum != null && input.ExpectedChecksum != catalog.Checksum)
        {
            throw new PortalVersionChangedException();
        }

        if (catalog is null || !CanImport(input, catalog))
        {
            return null;
        }

        Guid documentId = Guid.NewGuid();
        string? checksum = await actualizer.ImportAsync(catalog.Id, documentId, input.ExpectedChecksum, cancellationToken);
        if (checksum is null)
        {
            return null;
        }

        KnowledgeDocumentRegistration registration = new(
            documentId,
            catalog.Title,
            pdfStorage.GetMetadataFileName(catalog.Filename),
            checksum,
            input.Date,
            input.EffectiveDate,
            input.TargetIds,
            catalog with { Checksum = checksum },
            input.ReplacesId);
        return await registrar.RegisterDocumentAsync(registration, cancellationToken);
    }

    private static bool CanImport(ImportPortalDocumentRequest input, PortalDocument catalog)
    {
        if (input.ReplacesId is null)
        {
            return !catalog.InLibrary && input.ExpectedChecksum is null;
        }

        return catalog.OtherCopy && input.ExpectedChecksum != null && input.TargetIds is null;
    }
}