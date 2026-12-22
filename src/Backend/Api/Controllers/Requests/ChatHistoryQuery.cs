using System.ComponentModel.DataAnnotations;

namespace VolgaAsk.Api.Controllers.Requests;

public sealed record ChatHistoryQuery([Range(1, 100)] int Limit = 40, long? Before = null);