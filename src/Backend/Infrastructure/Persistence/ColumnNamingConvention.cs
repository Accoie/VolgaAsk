using System.Text.Json;

using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Metadata;

namespace VolgaAsk.Infrastructure.Persistence;

internal static class ColumnNamingConvention
{
    internal static void ApplySnakeCaseColumnNames(ModelBuilder model, string? schema)
    {
        foreach (IMutableEntityType entity in model.Model.GetEntityTypes().Where(entity => entity.GetSchema() == schema))
        {
            foreach (IMutableProperty property in entity.GetProperties())
            {
                property.SetColumnName(JsonNamingPolicy.SnakeCaseLower.ConvertName(property.Name));
            }
        }
    }
}