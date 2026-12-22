using System.Text.Json.Serialization;

using VolgaAsk.Infrastructure.Serialization;

namespace VolgaAsk.Api.Bindings;

internal static class ApiBindings
{
    internal static void AddApi(this IServiceCollection services)
    {
        services.AddControllers().AddJsonOptions(options =>
        {
            options.JsonSerializerOptions.Converters.Add(new FieldValueConverter());
            options.JsonSerializerOptions.Converters.Add(new JsonStringEnumConverter(allowIntegerValues: false));
        });
        services.AddSwaggerGen();
    }
}