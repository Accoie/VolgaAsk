from llm.volgatech import VolgatechProvider
from volgaask_logging import configure_logging

from .api import create_api

configure_logging()
provider = VolgatechProvider()
app = create_api(provider.request_json)
