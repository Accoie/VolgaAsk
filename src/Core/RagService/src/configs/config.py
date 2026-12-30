from pathlib import Path

from pydantic import Field, PositiveInt
from pydantic_settings import SettingsConfigDict
from volgaask_settings import EnvironmentOptions

PROJECT_ROOT = Path(__file__).resolve().parents[2]
STORAGE_ROOT = (PROJECT_ROOT / "../../../storage").resolve()
EDGE_RERANKER = "sshalimov04/ru-reranker-edge-150m"


class ModelOptions(EnvironmentOptions):
    model_config = SettingsConfigDict(env_prefix="LOCAL_", frozen=True)

    models_dir: Path = STORAGE_ROOT / "models"


class RerankerOptions(EnvironmentOptions):
    model_config = SettingsConfigDict(env_prefix="RERANKER_", frozen=True, env_ignore_empty=True)

    model: str = Field(default=EDGE_RERANKER, min_length=1)
    candidate_multiplier: PositiveInt = 4
    focused: bool = True

    @property
    def use_excerpts(self) -> bool:
        return self.focused and self.model == EDGE_RERANKER
