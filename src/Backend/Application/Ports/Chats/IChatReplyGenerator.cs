using VolgaAsk.Application.Contracts.Chat;

namespace VolgaAsk.Application.Ports.Chats;

public interface IChatReplyGenerator
{
    Task<string> GenerateAsync(ChatReplyRequest request, CancellationToken cancellationToken);
}