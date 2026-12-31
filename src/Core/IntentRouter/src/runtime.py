from fastapi import FastAPI
from llm.volgatech import VolgatechProvider

from .api import create_api

model = VolgatechProvider()
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(create_api(model.request_json, model.model))
