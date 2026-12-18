namespace VolgaAsk;

public interface IChatOutput
{
    void Start();

    Task WriteAsync(string text, CancellationToken cancellationToken);

    Task CompleteAsync(ChatInfo chat, CancellationToken cancellationToken);

    Task FailAsync(Exception error, CancellationToken cancellationToken);
}