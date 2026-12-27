import argparse
import asyncio
import sys
import logging
from llm.volgatech import VolgatechProvider

from configs.config import ModelsConfig
from database.search import PostgresKnowledgeSearchRepository
from knowledge_database import create_db_engine
from processing.retriever import DocumentFragmentRetriever
from processing.generator import AnswerGenerator

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(message)s')
logger = logging.getLogger(__name__)


async def main(top_k: int):
    engine = create_db_engine()
    retriever = DocumentFragmentRetriever(PostgresKnowledgeSearchRepository(engine), ModelsConfig.RERANKER)
    generator = AnswerGenerator(VolgatechProvider())

    try:
        await run_chat_loop(retriever, generator, top_k)
    finally:
        engine.dispose()


async def run_chat_loop(retriever: DocumentFragmentRetriever, generator: AnswerGenerator, top_k: int):
    while True:
        try:
            question = await asyncio.to_thread(input, "\nВы: ")
            
            question = question.strip()
            if not question:
                continue
            
            if question.lower() in ("exit", "quit", "q", "выход"):
                print("Завершение работы...")
                break

            await process_question(question, top_k, retriever, generator)

        except KeyboardInterrupt:
            print("\nПрервано пользователем. Выход.")
            break
        except EOFError:
            break


async def process_question(
    question: str, 
    top_k: int, 
    retriever: DocumentFragmentRetriever,
    generator: AnswerGenerator
):
    print(f"\nВопрос: {question}")
    print("-" * 60)
    
    contexts = retriever.retrieve_contexts(question, top_k=top_k)
    
    print("[Ответ модели]:")
    async for token in generator.generate_stream(question, contexts):
        print(token, end="", flush=True)
    print("\n" + "=" * 60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Интерактивный RAG-ассистент")
    parser.add_argument("--top-k", type=int, default=5, help="Количество чанков для контекста (по умолчанию 5)")
    args = parser.parse_args()
    
    try:
        asyncio.run(main(args.top_k))
    except KeyboardInterrupt:
        print("\nПрервано пользователем.")
        sys.exit(0)
