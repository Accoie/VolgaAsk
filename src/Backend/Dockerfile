FROM mcr.microsoft.com/dotnet/sdk:10.0 AS build
WORKDIR /code
COPY Directory.Build.props ./
COPY Api/*.csproj Api/
COPY Domain/*.csproj Domain/
COPY Application/*.csproj Application/
COPY Infrastructure/*.csproj Infrastructure/
RUN dotnet restore Api/VolgaAsk.Api.csproj
COPY . .
RUN dotnet publish Api/VolgaAsk.Api.csproj -c Release --no-restore -o /out

FROM mcr.microsoft.com/dotnet/aspnet:10.0
WORKDIR /app
COPY --from=build /out .
RUN mkdir -p /app/keys && chown app:app /app/keys
USER app
ENTRYPOINT ["dotnet", "VolgaAsk.Api.dll"]
