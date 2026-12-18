using System.ComponentModel.DataAnnotations;

namespace VolgaAsk;

public record ChangeAccess([Required] bool? IsActive);