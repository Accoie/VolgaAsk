using VolgaAsk.Application.Ports.Knowledge;

namespace VolgaAsk.Application.UseCases.Knowledge;

public sealed class RefreshPortalCatalogUseCase(IDocumentActualizerClient actualizer)
{
    public Task ExecuteAsync(CancellationToken cancellationToken)
    {
        return actualizer.RefreshCatalogAsync(cancellationToken);
    }
}