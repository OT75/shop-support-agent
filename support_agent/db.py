import os

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row
from langgraph.checkpoint.postgres import PostgresSaver
from contextlib import contextmanager

from psycopg_pool import ConnectionPool


load_dotenv()


def get_connection(url: str | None = None) -> psycopg.Connection:
    return psycopg.connect(url or os.environ["DATABASE_URL"], row_factory=dict_row)


def get_checkpointer() -> PostgresSaver:
    conn = psycopg.connect(
        os.environ["DATABASE_URL"],
        autocommit=True,
        prepare_threshold=0,
        row_factory=dict_row,
    )
    checkpointer = PostgresSaver(conn)
    checkpointer.setup()
    return checkpointer

@contextmanager
def checkpointer_pool():
    options = {"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row}
    with ConnectionPool(os.environ["DATABASE_URL"], max_size=5, kwargs=options) as pool:
        checkpointer = PostgresSaver(pool)
        checkpointer.setup()
        yield checkpointer