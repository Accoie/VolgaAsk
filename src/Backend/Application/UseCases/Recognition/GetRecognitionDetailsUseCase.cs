using VolgaAsk.Application.Contracts.Recognition;
using VolgaAsk.Application.Ports.Recognition;
using VolgaAsk.Application.Ports.Templates;
using VolgaAsk.Application.Services.Recognition;

namespace VolgaAsk.Application.UseCases.Recognition;

public sealed class GetRecognitionDetailsUseCase(
    IRecognitionReadRepository recognitionReadRepository,
    ITemplateFieldCatalog fieldCatalog)
{
    public async Task<RecognitionDetails?> ExecuteAsync(Guid ownerId, Guid id, CancellationToken cancellationToken)
    {
        RecognitionArchiveEntry? document = await recognitionReadRepository.FindArchiveEntryAsync(ownerId, id, cancellationToken);
        if (document is null)
        {
            return null;
        }

        List<ArchivedTemplateField> fields = await fieldCatalog.GetArchivedTemplateFieldsAsync([document.Template], cancellationToken);
        return RecognitionDetailsMapper.MapRecognitionDetails(document, fields);
    }
}