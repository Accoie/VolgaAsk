using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;

namespace VolgaAsk;

[ApiController]
[Authorize(Roles = nameof(Role.Admin))]
[Route("api/accounts")]
public sealed class AccountsController(AccountAdministration administration) : ControllerBase
{
    [HttpGet]
    public Task<AccountPage> SearchAsync([FromQuery] AccountSearch filters, CancellationToken cancellationToken)
    {
        return administration.SearchAsync(filters, cancellationToken);
    }

    [HttpPost]
    public async Task<ActionResult<AccountInfo>> CreateAsync(CreateAccount input, CancellationToken cancellationToken)
    {
        if (input.Role is not Role role)
        {
            return BadRequest();
        }

        Registration registration = new(input.Login, input.Name, input.Password, role);
        AccountCreation result = await administration.CreateAsync(registration, cancellationToken);
        return result switch
        {
            AccountCreation.Created created => StatusCode(StatusCodes.Status201Created, created.Info),
            AccountCreation.Invalid invalid => BadRequest(invalid.Reason),
            AccountCreation.Duplicate => Conflict("Этот логин уже занят."),
            _ => throw new InvalidOperationException("Неизвестный результат регистрации."),
        };
    }

    [HttpPut("{id:guid}/access")]
    public async Task<IActionResult> SetAccessAsync(Guid id, ChangeAccess input, CancellationToken cancellationToken)
    {
        if (input.IsActive is not bool active)
        {
            return BadRequest();
        }

        AccessChange result = await administration.SetAccessAsync(User.GetAccountId(), id, active, cancellationToken);
        return Present(result);
    }

    [HttpPut("{id:guid}/role")]
    public async Task<IActionResult> SetRoleAsync(Guid id, ChangeRole input, CancellationToken cancellationToken)
    {
        if (input.Role is not Role role)
        {
            return BadRequest();
        }

        AccessChange result = await administration.SetRoleAsync(User.GetAccountId(), id, role, cancellationToken);
        return Present(result);
    }

    private IActionResult Present(AccessChange result)
    {
        return result switch
        {
            AccessChange.Revoked => Forbid(),
            AccessChange.LastAdministrator => Conflict("Должен остаться активный администратор."),
            AccessChange.Applied => NoContent(),
            AccessChange.Missing => NotFound(),
            AccessChange.SelfBlock => Conflict("Нельзя заблокировать свой аккаунт."),
            AccessChange.SelfDemotion => Conflict("Нельзя снять роль администратора с себя."),
            AccessChange.InvalidStudentLogin => Conflict(StudentLogin.Error),
            _ => throw new ArgumentOutOfRangeException(nameof(result)),
        };
    }
}