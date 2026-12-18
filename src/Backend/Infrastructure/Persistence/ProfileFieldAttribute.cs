namespace VolgaAsk.Infrastructure.Persistence;

/// <summary>Разрешает использовать свойство для автозаполнения документов.</summary>
[AttributeUsage(AttributeTargets.Property)]
internal sealed class ProfileFieldAttribute : Attribute
{
}