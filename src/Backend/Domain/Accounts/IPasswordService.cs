namespace VolgaAsk;

public interface IPasswordService
{
    string HashPassword(Account account, string password);

    bool Verify(Account account, string password);
}