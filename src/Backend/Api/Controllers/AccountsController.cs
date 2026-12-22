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
            AccountCreationResult.Duplicate => Conflict("Этот логин уже занят."),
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

        AccountAccessChangeResult result = await changeAccountAccess.ExecuteAsync(User.GetAccountId(), id, isActive, cancellationToken);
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

        AccountAccessChangeResult result = await changeAccountRole.ExecuteAsync(User.GetAccountId(), id, role, cancellationToken);
        return CreateAccessChangeResponse(result);
    }

    private IActionResult CreateAccessChangeResponse(AccountAccessChangeResult result)
    {
        return result switch
        {
            AccountAccessChangeResult.Revoked => Forbid(),
            AccountAccessChangeResult.LastAdministrator => Conflict("Должен остаться активный администратор."),
            AccountAccessChangeResult.Applied => NoContent(),
            AccountAccessChangeResult.Missing => NotFound(),
            AccountAccessChangeResult.SelfBlock => Conflict("Нельзя заблокировать свой аккаунт."),
            AccountAccessChangeResult.SelfDemotion => Conflict("Нельзя снять роль администратора с себя."),
            AccountAccessChangeResult.InvalidStudentLogin => Conflict(StudentLogin.Error),
            _ => throw new ArgumentOutOfRangeException(nameof(result)),
        };
    }
}