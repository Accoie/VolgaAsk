using VolgaAsk.Domain.Entities;

namespace VolgaAsk.Domain.Services;

public interface IPasswordService
{
    string HashPassword(Account account, string password);

    bool VerifyPassword(Account account, string password);
}