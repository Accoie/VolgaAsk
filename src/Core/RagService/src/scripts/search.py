import argparse
import json
import logging

from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError

from configs.config import ModelsConfig
from database.search import PostgresKnowledgeSearchRepository
from knowledge_database import create_db_engine
from processing.retriever import DocumentFragmentRetriever


logger = logging.getLogger(__name__)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Search indexed document chunks.")
    parser.add_argument("query", help="Text to search for")
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()

    if args.top_k < 1:
        parser.error("--top-k must be at least 1")

    return args


def _create_retriever(engine: Engine) -> DocumentFragmentRetriever:
    return DocumentFragmentRetriever(PostgresKnowledgeSearchRepository(engine), ModelsConfig.RERANKER)


def _search(engine: Engine, query: str, top_k: int) -> list[dict[str, object]]:
    retriever = _create_retriever(engine)
    chunks = retriever.search(question=query, top_k=top_k)
    return [chunk.to_dict() for chunk in chunks]


def main() -> int:
    args = _parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    engine = create_db_engine()

    try:
        results = _search(engine, args.query, args.top_k)
    except OperationalError as error:
        logger.error("PostgreSQL недоступен: %s", error.orig)
        return 1
    except Exception as error:
        logger.error("Search failed: %s", error)
        return 1
    finally:
        engine.dispose()

    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())