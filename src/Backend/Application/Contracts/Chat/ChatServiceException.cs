namespace VolgaAsk;

public sealed class ChatServiceException : Exception
{
    public ChatServiceException()
    {
    }

    public ChatServiceException(string message)
        : base(message)
    {
    }

    public ChatServiceException(string message, Exception innerException)
        : base(message, innerException)
    {
    }
}