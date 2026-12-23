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
            DbUpdateConcurrencyException => (StatusCodes.Status409Conflict, "Запись уже изменилась. Обновите страницу."),
            DbException or DbUpdateException => (StatusCodes.Status503ServiceUnavailable, "База данных временно недоступна."),
            TimeoutException or OperationCanceledException => (StatusCodes.Status504GatewayTimeout, "Время ожидания ответа истекло."),
            HttpRequestException or JsonException or InvalidDataException => (StatusCodes.Status502BadGateway, "Не удалось получить ответ сервиса."),
            FileNotFoundException or DirectoryNotFoundException => (StatusCodes.Status404NotFound, "Файл не найден."),
            IOException => (StatusCodes.Status500InternalServerError, "Ошибка при работе с файлом."),
            _ => (StatusCodes.Status500InternalServerError, "Внутренняя ошибка сервера."),
        };
    }
}