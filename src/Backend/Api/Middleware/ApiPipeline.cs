namespace VolgaAsk.Api.Middleware;

internal static class ApiPipeline
{
    internal static void UseApiPipeline(this WebApplication app)
    {
        app.UseExceptionHandler(handler => handler.Run(ApiExceptionHandler.WriteErrorResponseAsync));
        app.UseRouting();
        app.UseRateLimiter();
        app.UseAuthentication();
        app.UseAuthorization();
        app.UseSwagger();
        app.UseSwaggerUI();
        app.MapControllers();
    }
}