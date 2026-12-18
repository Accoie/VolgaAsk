using System.ComponentModel.DataAnnotations;

namespace VolgaAsk;

public record CreateAccount(string Login, string Name, string Password, [Required] Role? Role);