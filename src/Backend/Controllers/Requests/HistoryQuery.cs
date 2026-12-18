using System.ComponentModel.DataAnnotations;

namespace VolgaAsk;

public sealed record HistoryQuery([Range(1, 100)] int Limit = 40, long? Before = null);