namespace VolgaAsk;

public sealed class ChatFiles(IChatAttachments attachments, IKnowledgeQueries catalog, IPdfFiles pdfs, IDocumentFiles files)
{
    public async Task<string?> FindSourceFileAsync(ChatKey key, long turnId, Guid documentId, CancellationToken cancellationToken)
    {
        AnswerSource[]? saved = await attachments.GetSourcesAsync(key.Owner, key.Id, turnId, cancellationToken);
        AnswerSource? source = saved?.FirstOrDefault(entry =>
            !string.IsNullOrWhiteSpace(entry.Title) && Guid.TryParse(entry.DocumentId, out Guid id) && id == documentId);
        if (source is null || !await catalog.IsAvailableVersionAsync(documentId, source.Version, cancellationToken))
        {
            return null;
        }

        return pdfs.Find(documentId);
    }

    public async Task<(string Path, string Filename)?> FindDownloadAsync(Guid owner, Guid chatId, Guid fileId, CancellationToken cancellationToken)
    {
        string? title = await attachments.FindTitleAsync(owner, chatId, fileId, cancellationToken);
        if (title is null || files.Find(chatId, fileId) is not string path)
        {
            return null;
        }

        return (path, title + ".docx");
    }

    public Task<ReviewStatus?> RequestReviewAsync(ChatKey key, Guid fileId, CancellationToken cancellationToken)
    {
        if (files.Find(key.Id, fileId) is null)
        {
            return Task.FromResult<ReviewStatus?>(null);
        }

        return attachments.RequestReviewAsync(key, fileId, cancellationToken);
    }

    public Task<ReviewStatus?> FindReviewAsync(Guid owner, Guid chatId, Guid fileId, CancellationToken cancellationToken)
    {
        return attachments.FindReviewAsync(owner, chatId, fileId, cancellationToken);
    }
}