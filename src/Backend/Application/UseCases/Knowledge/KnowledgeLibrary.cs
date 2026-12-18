namespace VolgaAsk;

public sealed class KnowledgeLibrary(IKnowledgeRepository repository, IKnowledgeQueries catalogQueries, IPdfFiles files, IPortalDocuments portal)
{
    public async Task<Guid?> ImportAsync(PortalImport input, CancellationToken cancellationToken)
    {
        PortalDocument? catalog = await catalogQueries.FindAvailableCatalogDocumentAsync(input.CatalogId, cancellationToken);
        if (catalog is null)
        {
            return null;
        }

        Guid id = Guid.NewGuid();
        string checksum = await portal.DownloadAsync(id, catalog.Url, cancellationToken);
        PdfRegistration registration = new(
            id,
            catalog.Title,
            files.GetMetadataFilename(catalog.Filename),
            checksum,
            input.Date,
            input.EffectiveDate,
            input.TargetIds,
            catalog);
        return await RegisterAsync(registration, cancellationToken);
    }

    public async Task<Guid?> UploadAsync(PdfUpload upload, CancellationToken cancellationToken)
    {
        Guid id = Guid.NewGuid();
        string checksum = await files.SaveAsync(id, upload.Content, cancellationToken);
        PdfRegistration registration = new(
            id,
            upload.Title.Trim(),
            files.GetMetadataFilename(upload.Filename),
            checksum,
            upload.Date,
            upload.EffectiveDate,
            upload.TargetIds);
        return await RegisterAsync(registration, cancellationToken);
    }

    public Task<List<AmendmentTarget>> GetTargetsAsync(ListWindow window, CancellationToken cancellationToken)
    {
        return catalogQueries.GetTargetsAsync(window, cancellationToken);
    }

    public async Task<KnowledgePage> GetPageAsync(KnowledgeFilter filter, CancellationToken cancellationToken)
    {
        KnowledgePage page = await catalogQueries.GetPageAsync(filter, cancellationToken);
        if (filter.Section == KnowledgeSection.Library)
        {
            return page;
        }

        PortalSync? sync = await catalogQueries.FindLastSyncAsync(cancellationToken);
        return page with { Sync = sync };
    }

    public Task<List<KbDocument>> GetDocumentsAsync(ListWindow window, CancellationToken cancellationToken)
    {
        return catalogQueries.GetDocumentsAsync(window, cancellationToken);
    }

    public async Task<CatalogListing> GetCatalogAsync(ListWindow window, CancellationToken cancellationToken)
    {
        List<PortalDocument> documents = await catalogQueries.GetCatalogAsync(window, cancellationToken);
        PortalSync? sync = await catalogQueries.FindLastSyncAsync(cancellationToken);
        return new CatalogListing(documents, sync);
    }

    public async Task<PdfContent?> PreviewAsync(Guid id, CancellationToken cancellationToken)
    {
        PortalDocument? entry = await catalogQueries.FindAvailableCatalogDocumentAsync(id, cancellationToken);
        if (entry == null)
        {
            return null;
        }

        Stream content = await portal.PreviewAsync(entry.Url, cancellationToken);
        return new(content, files.GetDownloadName(entry.Filename));
    }

    public async Task<PdfContent?> OpenAsync(Guid id, CancellationToken cancellationToken)
    {
        string? filename = await catalogQueries.FindFilenameAsync(id, cancellationToken);
        if (filename == null)
        {
            return null;
        }

        return new PdfContent(files.Open(id), files.GetDownloadName(filename));
    }

    public async Task<bool> DeleteAsync(Guid id, CancellationToken cancellationToken)
    {
        return await repository.DeleteAsync(id, cancellationToken) == 1;
    }

    private async Task<Guid?> RegisterAsync(PdfRegistration registration, CancellationToken cancellationToken)
    {
        try
        {
            if (await repository.RegisterAsync(registration, cancellationToken))
            {
                return registration.Id;
            }
        }
        catch
        {
            await repository.CleanupFailedRegistrationAsync(registration.Id);
            throw;
        }

        files.Delete(registration.Id);
        return null;
    }
}