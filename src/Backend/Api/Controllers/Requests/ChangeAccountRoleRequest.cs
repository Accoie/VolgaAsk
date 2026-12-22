using System.ComponentModel.DataAnnotations;

using VolgaAsk.Domain.Enums;

namespace VolgaAsk.Api.Controllers.Requests;

public record ChangeAccountRoleRequest([Required] Role? Role);