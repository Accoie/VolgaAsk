using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Identity;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;

namespace VolgaAsk;

[ApiController, Authorize(Roles = nameof(Role.Admin)), Route("api/accounts")]
public sealed class AccountsController(AppDb db, PasswordHasher<Account> hasher, CredentialRules rules) : ControllerBase
{
    private const string LoginAlreadyTaken = "Этот логин уже занят.";
    private const string SelfDemotionForbidden = "Нельзя снять роль администратора с себя.";

    [HttpGet]
    public Task<List<AccountInfo>> List(CancellationToken ct) =>
        db.AccountSummaries().ToListAsync(ct);

    [HttpPost]
    public async Task<ActionResult<AccountInfo>> Create(CreateAccount input, CancellationToken ct)
    {
        var validation = rules.Validate(new Registration(input.Login, input.Name, input.Password, input.Role!.Value));
        if (!validation.IsValid)
            return BadRequest(string.Join(" ", validation.Errors.Select(x => x.ErrorMessage)));

        var account = Account.Create(input.Login, input.Password, input.Role!.Value, hasher);
        if (!await db.TryCreate(account, input.Role.Value, input.Name, ct))
            return Conflict(LoginAlreadyTaken);
        return StatusCode(201, await db.AccountSummary(account.Id, ct));
    }

    [HttpPut("{id:guid}/access")]
    public async Task<IActionResult> SetAccess(Guid id, ChangeAccess input, CancellationToken ct)
    {
        if (id == User.AccountId())
            return Conflict("Нельзя заблокировать свой аккаунт.");
        var account = await db.Accounts.FindAsync([id], ct);
        if (account is null)
            return NotFound();
        account.SetActive(input.IsActive!.Value);
        await db.SaveChangesAsync(ct);
        return NoContent();
    }

    [HttpPut("{id:guid}/role")]
    public async Task<IActionResult> SetRole(Guid id, ChangeRole input, CancellationToken ct)
    {
        var account = await db.Accounts.FindAsync([id], ct);
        if (account is null)
            return NotFound();
        await using var transaction = await db.Database.BeginTransactionAsync(ct);
        if (input.Role == Role.Student && !StudentLogin.Valid(account.Login))
            return Conflict(StudentLogin.Error);
        var current = await db.AccountSummary(id, ct);
        if (!account.ChangeRole(User.AccountId(), input.Role!.Value))
            return Conflict(SelfDemotionForbidden);
        await db.SaveChangesAsync(ct);
        await db.SetProfile(account, input.Role.Value, current.Name, ct);
        await transaction.CommitAsync(ct);
        return NoContent();
    }
}
