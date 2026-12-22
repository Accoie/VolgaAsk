using VolgaAsk.Application.Contracts.Knowledge;
using VolgaAsk.Application.Ports.Knowledge;
using VolgaAsk.Application.Services.Knowledge;
using VolgaAsk.Domain.ValueObjects.Knowledge;

namespace VolgaAsk.Application.UseCases.Knowledge;

public sealed class UploadKnowledgeDocumentUseCase(IPdfFileStorage pdfStorage, KnowledgeDocumentRegistrar registrar)
{
    public async Task<Guid?> ExecuteAsync(KnowledgeDocumentUpload upload, CancellationToken cancellationToken)
    {
        Guid id = Guid.NewGuid();
        string checksum = await pdfStorage.SavePdfAndComputeChecksumAsync(id, upload.Content, cancellationToken);
        KnowledgeDocumentRegistration registration = new(
            id,
            upload.Title.Trim(),
            pdfStorage.GetMetadataFileName(upload.Filename),
            checksum,
            upload.Date,
            upload.EffectiveDate,
            upload.TargetIds);
        return await registrar.RegisterDocumentAsync(registration, cancellationToken);
    }
}