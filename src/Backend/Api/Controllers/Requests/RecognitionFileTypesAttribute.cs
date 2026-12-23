using Microsoft.AspNetCore.Mvc;

using VolgaAsk.Application.Contracts.Recognition;

namespace VolgaAsk.Api.Controllers.Requests;

[AttributeUsage(AttributeTargets.Method)]
internal sealed class RecognitionFileTypesAttribute : ConsumesAttribute
{
    public RecognitionFileTypesAttribute()
        : base(RecognitionMediaTypes.Supported.First(), RecognitionMediaTypes.Supported.Skip(1).ToArray())
    {
    }
}