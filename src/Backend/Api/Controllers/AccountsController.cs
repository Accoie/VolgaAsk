using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;

using VolgaAsk.Api.Authentication;
using VolgaAsk.Api.Controllers.Requests;
using VolgaAsk.Application.Contracts.Accounts;
using VolgaAsk.Application.UseCases.Accounts;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.Rules;

namespace VolgaAsk.Api.Controllers;

[ApiController]
[Authorize(Roles = nameof(Role.Admin))]
[Route("api/accounts")]
public sealed class AccountsController : ControllerBase
{
    private const string DuplicateLogin = "Этот логин уже занят.";
    private const string LastAdministrator = "Должен остаться активный администратор.";
    private const string CannotBlockSelf = "Нельзя заблокировать свой аккаунт.";
    private const string CannotDemoteSelf = "Нельзя снять роль администратора с себя.";

    [HttpGet]
    public Task<AccountPage> SearchAccountsAsync(
        [FromServices] SearchAccountsUseCase searchAccounts,
        [FromQuery] AccountSearchCriteria filters,
        CancellationToken cancellationToken)
    {
        return searchAccounts.ExecuteAsync(filters, cancellationToken);
    }

    [HttpPost]
    public async Task<ActionResult<AccountSummary>> CreateAccountAsync(
        [FromServices] CreateAccountUseCase createAccount,
        CreateAccountRequest input,
        CancellationToken cancellationToken)
    {
        if (input.Role is not Role role)
        {
            return BadRequest();
        }

        AccountRegistration registration = new(input.Login, input.Name, input.Password, role);
        AccountCreationResult result = await createAccount.ExecuteAsync(registration, cancellationToken);
        return result switch
        {
            AccountCreationResult.Created created => StatusCode(StatusCodes.Status201Created, created.Account),
            AccountCreationResult.Invalid invalid => BadRequest(invalid.Reason),
            AccountCreationResult.Duplicate => Conflict(DuplicateLogin),
            _ => throw new InvalidOperationException("Неизвестный результат регистрации."),
        };
    }

    [HttpPut("{id:guid}/access")]
    public async Task<IActionResult> ChangeAccountAccessAsync(
        [FromServices] ChangeAccountAccessUseCase changeAccountAccess,
        Guid id,
        ChangeAccountAccessRequest input,
        CancellationToken cancellationToken)
    {
        if (input.IsActive is not bool isActive)
        {
            return BadRequest();
        }

        AccountChangeTarget target = new(User.GetAccountId(), id);
        AccountAccessChangeResult result = await changeAccountAccess.ExecuteAsync(target, isActive, cancellationToken);
        return CreateAccessChangeResponse(result);
    }

    [HttpPut("{id:guid}/role")]
    public async Task<IActionResult> ChangeAccountRoleAsync(
        [FromServices] ChangeAccountRoleUseCase changeAccountRole,
        Guid id,
        ChangeAccountRoleRequest input,
        CancellationToken cancellationToken)
    {
        if (input.Role is not Role role)
        {
            return BadRequest();
        }

        AccountChangeTarget target = new(User.GetAccountId(), id);
        AccountAccessChangeResult result = await changeAccountRole.ExecuteAsync(target, role, cancellationToken);
        return CreateAccessChangeResponse(result);
    }

    private IActionResult CreateAccessChangeResponse(AccountAccessChangeResult result)
    {
        return result switch
        {
            AccountAccessChangeResult.Revoked => Forbid(),
            AccountAccessChangeResult.LastAdministrator => Conflict(LastAdministrator),
            AccountAccessChangeResult.Applied => NoContent(),
            AccountAccessChangeResult.Missing => NotFound(),
            AccountAccessChangeResult.SelfBlock => Conflict(CannotBlockSelf),
            AccountAccessChangeResult.SelfDemotion => Conflict(CannotDemoteSelf),
            AccountAccessChangeResult.InvalidStudentLogin => Conflict(StudentLogin.Error),
            _ => throw new ArgumentOutOfRangeException(nameof(result)),
        };
    }
}