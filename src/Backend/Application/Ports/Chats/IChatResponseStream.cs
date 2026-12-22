using VolgaAsk.Application.Contracts.Chat;

namespace VolgaAsk.Application.Ports.Chats;

public interface IChatResponseStream
{
    void Start();

    Task WriteAsync(string text, CancellationToken cancellationToken);

    Task CompleteAsync(ChatSummary chat, CancellationToken cancellationToken);

    Task FailAsync(Exception error, CancellationToken cancellationToken);
}