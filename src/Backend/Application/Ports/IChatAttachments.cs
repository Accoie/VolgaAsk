namespace VolgaAsk;

public interface IChatAttachments
{
    Task<AnswerSource[]?> GetSourcesAsync(Guid owner, Guid chatId, long turnId, CancellationToken cancellationToken);

    Task<ReviewStatus?> RequestReviewAsync(ChatKey key, Guid fileId, CancellationToken cancellationToken);

    Task<ReviewStatus?> FindReviewAsync(Guid owner, Guid chatId, Guid fileId, CancellationToken cancellationToken);

    Task<string?> FindTitleAsync(Guid owner, Guid chatId, Guid fileId, CancellationToken cancellationToken);
}