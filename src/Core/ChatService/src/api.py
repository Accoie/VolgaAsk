from fastapi import FastAPI
from llm.http_api import create_model_api

from .dialogue import ChatRequest, ConversationProvider, generate_chat_reply


def create_api(provider: ConversationProvider) -> FastAPI:
    api = create_model_api()

    @api.post("/chat")
    async def generate_reply(request: ChatRequest) -> str:
        return await generate_chat_reply(request, provider)

    return api
