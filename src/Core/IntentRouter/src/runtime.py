from fastapi import FastAPI
from llm.volgatech import VolgatechProvider
from volgaask_logging import configure_logging

from .api import create_api

configure_logging()
model = VolgatechProvider()
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(create_api(model.request_json, model.model))
