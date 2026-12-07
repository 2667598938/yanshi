"""Fixed local Unix-socket database boundary for isolated synthetic development."""
from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row

SYNTHETIC_DSN = 'host=/tmp/yanshi-a1-pg-socket dbname=yanshi_a1_synthetic user=yanshi_a1'

@contextmanager
def transaction():
    with psycopg.connect(SYNTHETIC_DSN, row_factory=dict_row) as connection:
        connection.execute("SET LOCAL search_path=yanshi_a1,pg_catalog")
        connection.execute("SET LOCAL timezone='UTC'")
        target=connection.execute('SELECT current_database() AS db,current_user AS actor').fetchone()
        if target!={'db':'yanshi_a1_synthetic','actor':'yanshi_a1'}:
            raise RuntimeError('Synthetic database boundary failed')
        yield connection
