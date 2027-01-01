"""Настройки прикладных логов Core."""

import logging
from typing import Literal

from volgaask_settings import EnvironmentOptions

_core_logger = logging.getLogger("volgaask")


class LoggingOptions(EnvironmentOptions, env_ignore_empty=True):
    core_log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"


def configure_logging() -> None:
    options = LoggingOptions.from_environment()
    logging.basicConfig(format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s")
    _core_logger.setLevel(options.core_log_level)


def get_logger(module_name: str) -> logging.Logger:
    return _core_logger.getChild(module_name)
