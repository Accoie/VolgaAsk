from fastapi import FastAPI

from .exception_handlers import register_model_exception_handlers


def create_model_api() -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    register_model_exception_handlers(app)
    return app
