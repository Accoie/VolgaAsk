using Microsoft.EntityFrameworkCore;

using VolgaAsk.Application.Contracts;
using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Chats;
using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Infrastructure.Persistence.Chats;

public sealed class ChatHistoryRepository(ApplicationDbContext db) : IChatHistoryRepository
{
    public Task<List<ChatSummary>> ListChatsAsync(Guid ownerId, PaginationOptions window, CancellationToken cancellationToken)
    {
        IQueryable<Chat> chats = db.QueryOwnedChats(ownerId);
        if (!string.IsNullOrWhiteSpace(window.Search))
        {
            string pattern = SearchPatternBuilder.BuildContainsPattern(window.Search);
            chats = chats.Where(chat => EF.Functions.ILike(chat.Title, pattern, SearchPatternBuilder.Escape));
        }

        return chats.OrderByDescending(chat => chat.UpdatedAt).ThenByDescending(chat => chat.Id)
            .Skip(window.Offset).Take(window.Limit)
            .Select(chat => new ChatSummary(chat.Id, chat.Title, chat.UpdatedAt)).ToListAsync(cancellationToken);
    }

    public async Task<ChatHistoryPage?> FindChatHistoryAsync(
        ChatKey key,
        ChatHistoryWindow page,
        CancellationToken cancellationToken)
    {
        IQueryable<Chat> ownedChat = db.QueryOwnedChats(key.OwnerId).Where(chat => chat.Id == key.ChatId);
        return await ownedChat.Select(chat => new ChatHistoryPage(
            page.Before == null ? chat.Draft : null,
            page.Before == null && chat.Draft == null ? chat.ActiveFileId : null,
            chat.Turns.Where(turn => page.Before == null || turn.Id < page.Before)
                .OrderByDescending(turn => turn.Id).Take(page.Limit)
                .Select(turn => new ChatHistoryEntry(
                    turn.Id,
                    turn.Question,
                    turn.Answer,
                    turn.FileId,
                    turn.DocumentTitle,
                    turn.Report,
                    turn.ReviewState,
                    turn.AwaitingConfirmation,
                    turn.Sources,
                    turn.Kind == QuestionKind.TemplateCatalog)).ToList())).SingleOrDefaultAsync(cancellationToken);
    }
}