using Microsoft.AspNetCore.Authentication;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Microsoft.AspNetCore.RateLimiting;

using VolgaAsk.Api.Authentication;
using VolgaAsk.Application.Contracts.Accounts;
using VolgaAsk.Application.Services.Accounts;
using VolgaAsk.Application.UseCases.Accounts;

namespace VolgaAsk.Api.Controllers;

[ApiController]
[Route("api/auth")]
public sealed class AuthController(CurrentAccountContext currentAccount) : ControllerBase
{
    [AllowAnonymous]
    [EnableRateLimiting(SessionAuthentication.LoginPolicy)]
    [HttpPost("login")]
    public async Task<ActionResult<AccountSummary>> SignInAsync(
        [FromServices] SignInAccountUseCase signInAccount,
        SignInRequest input,
        CancellationToken cancellationToken)
    {
        if (await signInAccount.ExecuteAsync(input, cancellationToken) is not { } session)
        {
            return Unauthorized();
        }

        await HttpContext.SignInAsync(session.CreatePrincipal());
        return session.Account;
    }

    [HttpGet("me")]
    public AccountSummary GetCurrentAccount()
    {
        return currentAccount.GetRequiredAccount(User.GetAccountId());
    }

    [HttpGet("profile")]
    [ResponseCache(NoStore = true, Location = ResponseCacheLocation.None)]
    public Task<UserProfile> GetProfileAsync(
        [FromServices] GetAccountProfileUseCase getAccountProfile,
        CancellationToken cancellationToken)
    {
        return getAccountProfile.ExecuteAsync(User.GetAccountId(), cancellationToken);
    }

    [HttpPost("logout")]
    public async Task<IActionResult> SignOutAsync()
    {
        await HttpContext.SignOutAsync();
        return NoContent();
    }
}