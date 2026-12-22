namespace VolgaAsk.Application.Contracts.Knowledge;

public sealed class KnowledgeFilter : PaginationOptions
{
    public KnowledgeSection Section { get; init; }
}