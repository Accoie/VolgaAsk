using VolgaAsk.Application.Contracts.Chat;

namespace VolgaAsk.Application.Ports.Chats;

public interface IChatSnapshotRepository
{
    Task<ChatSnapshot> LoadLockedChatSnapshotAsync(ChatWriteLock writeLock, CancellationToken cancellationToken);
}