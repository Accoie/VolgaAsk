using System.ComponentModel.DataAnnotations;

using VolgaAsk.Domain.Enums;

namespace VolgaAsk.Api.Controllers.Requests;

public record CreateAccountRequest(string Login, string Name, string Password, [Required] Role? Role);