namespace VolgaAsk;

public sealed class AccountAdministration(IAccountRepository accounts, IPasswordService passwords, IRegistrationValidator validator)
{
    public Task<AccountPage> SearchAsync(AccountSearch search, CancellationToken cancellationToken)
    {
        return accounts.SearchAsync(search, cancellationToken);
    }

    public async Task<AccountCreation> CreateAsync(Registration input, CancellationToken cancellationToken)
    {
        string? error = validator.GetValidationError(input);
        if (error is not null)
        {
            return new AccountCreation.Invalid(error);
        }

        Account account = Account.Create(input.Login, input.Password, input.Role, passwords);
        if (!await accounts.TryCreateAsync(account, input.Role, input.Name, cancellationToken))
        {
            return new AccountCreation.Duplicate();
        }

        AccountInfo summary = await accounts.GetSummaryAsync(account, cancellationToken);
        return new AccountCreation.Created(summary);
    }

    public async Task<AccessChange> SetAccessAsync(Guid actor, Guid id, bool active, CancellationToken cancellationToken)
    {
        if (actor == id)
        {
            return AccessChange.SelfBlock;
        }

        await using IAccessTransaction transaction = await accounts.BeginAccessChangeAsync(cancellationToken);
        Account? account = await accounts.FindAsync(id, cancellationToken);
        if (account is null)
        {
            return AccessChange.Missing;
        }

        account.SetActive(active);
        return await transaction.CommitAsync(actor, account, null, cancellationToken);
    }

    public async Task<AccessChange> SetRoleAsync(Guid actor, Guid id, Role role, CancellationToken cancellationToken)
    {
        await using IAccessTransaction transaction = await accounts.BeginAccessChangeAsync(cancellationToken);
        Account? account = await accounts.FindAsync(id, cancellationToken);
        if (account is null)
        {
            return AccessChange.Missing;
        }

        if (role == Role.Student && !StudentLogin.IsValid(account.Login))
        {
            return AccessChange.InvalidStudentLogin;
        }

        if (!account.ChangeRole(actor, role))
        {
            return AccessChange.SelfDemotion;
        }

        return await transaction.CommitAsync(actor, account, role, cancellationToken);
    }
}