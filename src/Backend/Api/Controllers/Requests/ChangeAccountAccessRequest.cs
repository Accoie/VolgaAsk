using System.ComponentModel.DataAnnotations;

namespace VolgaAsk.Api.Controllers.Requests;

public record ChangeAccountAccessRequest([Required] bool? IsActive);