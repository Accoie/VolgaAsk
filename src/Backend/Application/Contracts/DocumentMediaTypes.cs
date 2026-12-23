using System.Net.Mime;

namespace VolgaAsk.Application.Contracts;

public static class DocumentMediaTypes
{
    public const string Docx = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
    public const string Utf8PlainText = MediaTypeNames.Text.Plain + "; charset=utf-8";
}