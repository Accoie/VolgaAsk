using System.ComponentModel.DataAnnotations;

using VolgaAsk.Application.Contracts;

namespace VolgaAsk.Api.Controllers.Requests;

public sealed record ChatHistoryQuery([Range(1, PaginationOptions.MaximumLimit)] int Limit = PaginationOptions.HistoryLimit, long? Before = null);