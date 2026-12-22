using System.Linq.Expressions;
using System.Reflection;
using System.Text.Json;

using Microsoft.EntityFrameworkCore;

using VolgaAsk.Domain.ValueObjects;

namespace VolgaAsk.Infrastructure.Persistence.Profiles;

internal static class ProfileFieldProjection
{
    internal static bool RequiresSource<T>(string[] keys)
    {
        return keys.Any(FieldMap<T>.Fields.ContainsKey);
    }

    internal static async Task<Dictionary<string, FieldValue>> ReadSelectedFieldsAsync<T>(
        IQueryable<T> rows,
        string[] keys,
        CancellationToken cancellationToken)
    {
        ParameterExpression row = FieldMap<T>.Row;
        Dictionary<string, Expression> fields = FieldMap<T>.Fields;
        string[] selected = keys.Distinct().Where(fields.ContainsKey).ToArray();
        if (selected.Length == 0)
        {
            return [];
        }

        NewArrayExpression values = Expression.NewArrayInit(typeof(object), selected.Select(key => ConvertToObject(fields[key])));
        Expression<Func<T, object?[]>> projection = Expression.Lambda<Func<T, object?[]>>(values, row);
        object?[] selectedValues = await rows.Select(projection).SingleAsync(cancellationToken);
        Dictionary<string, FieldValue> result = [];
        for (int index = 0; index < selected.Length; index++)
        {
            if (selectedValues[index] is { } value)
            {
                result.Add(selected[index], ConvertToFieldValue(value));
            }
        }

        return result;
    }

    private static FieldValue ConvertToFieldValue(object value)
    {
        return value switch
        {
            string text => new FieldValue(text),
            short number => new FieldValue(number),
            int number => new FieldValue(number),
            DateOnly date => new FieldValue(date.ToString("O", System.Globalization.CultureInfo.InvariantCulture)),
            _ => throw new InvalidDataException("Неподдерживаемый тип поля профиля."),
        };
    }

    private static Dictionary<string, Expression> BuildFieldExpressions(Expression row)
    {
        Dictionary<string, Expression> fields = [];
        foreach (PropertyInfo property in row.Type.GetProperties())
        {
            MemberExpression member = Expression.Property(row, property);
            if (property.IsDefined(typeof(ProfileFieldAttribute)))
            {
                fields.Add(JsonNamingPolicy.SnakeCaseLower.ConvertName(property.Name), member);
            }
            else if (property.IsDefined(typeof(ProfileSourceAttribute)))
            {
                foreach ((string name, Expression field) in BuildFieldExpressions(member))
                {
                    fields.Add(name, field);
                }
            }
        }

        return fields;
    }

    private static Expression ConvertToObject(Expression field)
    {
        // LEFT JOIN может вернуть NULL даже для обязательных полей учебной группы.
        if (field.Type.IsValueType && Nullable.GetUnderlyingType(field.Type) == null)
        {
            field = Expression.Convert(field, typeof(Nullable<>).MakeGenericType(field.Type));
        }

        return Expression.Convert(field, typeof(object));
    }

    private static class FieldMap<T>
    {
        internal static readonly ParameterExpression Row = Expression.Parameter(typeof(T), "row");
        internal static readonly Dictionary<string, Expression> Fields = BuildFieldExpressions(Row);
    }
}