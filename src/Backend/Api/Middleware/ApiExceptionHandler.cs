using System.Data.Common;
using System.Text.Json;

using Microsoft.AspNetCore.Diagnostics;
using Microsoft.EntityFrameworkCore;

namespace VolgaAsk.Api.Middleware;

internal static class ApiExceptionHandler
{
    internal static async Task WriteErrorResponseAsync(HttpContext context)
    {
        Exception? error = context.Features.Get<IExceptionHandlerFeature>()?.Error;
        (int status, string message) = MapException(error);
        context.Response.StatusCode = status;
        context.Response.Headers["X-Request-ID"] = context.TraceIdentifier;
        await context.Response.WriteAsJsonAsync(new { detail = message, traceId = context.TraceIdentifier });
    }

    private static (int Status, string Message) MapException(Exception? error)
    {
        return error switch
        {
            BadHttpRequestException request => (request.StatusCode, "Проверьте параметры запроса."),
            DbUpdateConcurrencyException => (409, "Запись уже изменилась. Обновите страницу."),
            DbException or DbUpdateException => (503, "База данных временно недоступна."),
            TimeoutException or OperationCanceledException => (504, "Время ожидания ответа истекло."),
            HttpRequestException or JsonException or InvalidDataException => (502, "Не удалось получить ответ сервиса."),
            FileNotFoundException or DirectoryNotFoundException => (404, "Файл не найден."),
            IOException => (500, "Ошибка при работе с файлом."),
            _ => (500, "Внутренняя ошибка сервера."),
        };
    }
}