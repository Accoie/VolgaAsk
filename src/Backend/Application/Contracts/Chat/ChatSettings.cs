namespace VolgaAsk.Application.Contracts.Chat;

public sealed class ChatSettings
{
    public int HistoryLimit { get; init; } = 8;

    public int HistoryCharacters { get; init; } = 12000;

    public TimeSpan AnswerTimeout { get; init; } = TimeSpan.FromMinutes(10);

    public TimeSpan LockGracePeriod { get; init; } = TimeSpan.FromMinutes(1);

    public void Validate()
    {
        if (HistoryLimit <= 0 || HistoryCharacters <= 0)
        {
            throw new InvalidOperationException("Лимиты истории должны быть положительными.");
        }

        if (AnswerTimeout <= TimeSpan.Zero || LockGracePeriod <= TimeSpan.Zero)
        {
            throw new InvalidOperationException("Интервалы обработки чата должны быть положительными.");
        }
    }
}