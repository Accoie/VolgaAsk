from aio_pika import connect_robust
from aio_pika.abc import AbstractRobustConnection
from pydantic import Field, PositiveInt, SecretStr
from pydantic_settings import SettingsConfigDict
from volgaask_settings import EnvironmentOptions


class RabbitMQOptions(EnvironmentOptions):
    model_config = SettingsConfigDict(env_prefix="RABBITMQ__", frozen=True, hide_input_in_errors=True)

    host: str = Field(min_length=1)
    port: int = Field(ge=1, le=65535)
    user: str = Field(min_length=1)
    password: SecretStr = Field(min_length=1)
    heartbeat: PositiveInt = 30
    timeout: PositiveInt = 30
    reconnect_interval: PositiveInt = 5


async def connect_to_broker(options: RabbitMQOptions) -> AbstractRobustConnection:
    return await connect_robust(
        host=options.host,
        port=options.port,
        login=options.user,
        password=options.password.get_secret_value(),
        heartbeat=options.heartbeat,
        timeout=options.timeout,
        reconnect_interval=options.reconnect_interval,
        fail_fast=False,
    )
