namespace VolgaAsk.Application.Contracts.Knowledge;

public sealed class PortalVersionChangedException : Exception
{
    public PortalVersionChangedException()
    {
    }

    public PortalVersionChangedException(string message)
        : base(message)
    {
    }

    public PortalVersionChangedException(string message, Exception innerException)
        : base(message, innerException)
    {
    }
}