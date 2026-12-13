from datetime import date
import logging
from pathlib import Path
import re

from .source import CURRENCY_FIELDS, TRANSACTION_FIELDS, currency_stream, transaction_stream


SQL_DIR = Path(__file__).resolve().parents[2] / 'sql'
LOGGER = logging.getLogger(__name__)


def settings():
    import os
    from airflow.hooks.base import BaseHook

    c = BaseHook.get_connection('fintech_vertica')
    prefix = os.environ.get('FINTECH_SCHEMA_PREFIX', c.login or '').upper()
    if not re.fullmatch(r'[A-Z_][A-Z_0-9]*', prefix):
        raise ValueError('Укажите допустимое имя префикса FINTECH_SCHEMA_PREFIX')
    schemas = {'staging': f'{prefix}__STAGING', 'dwh': f'{prefix}__DWH'}
    config = dict(host=c.host, port=c.port or 5433, database=c.schema or 'dwh',
                  user=c.login, password=c.password, connection_timeout=15)
    return schemas, config


def run_day(context):
    configured_day = context['dag_run'].conf.get('business_date')
    if configured_day:
        return date.fromisoformat(configured_day)
    return context['data_interval_start'].date()


def copy_rows(cursor, table, columns, stream):
    cursor.copy(
        f"COPY {table} ({', '.join(columns)}) FROM STDIN "
        "DELIMITER ',' ENCLOSED BY '\"' NULL AS '' ABORT ON ERROR NO COMMIT",
        stream,
    )


def initialize(connection, schemas):
    sql = (SQL_DIR / '01_create_tables.sql').read_text(encoding='utf-8').format(**schemas)
    cursor = connection.cursor()
    for statement in sql.split(';'):
        if statement.strip():
            cursor.execute(statement)
    connection.commit()


def load_day(connection, schemas, day):
    staging = schemas['staging']
    with_rates, course_count = currency_stream(day)
    with_transactions, transaction_count = transaction_stream(day)
    cursor = connection.cursor()
    tables = (
        ('currencies', 'date_update', CURRENCY_FIELDS, with_rates, course_count),
        ('transactions', 'transaction_date', TRANSACTION_FIELDS + ('transaction_date',),
         with_transactions, transaction_count),
    )
    try:
        for table, date_field, columns, stream, expected in tables:
            qualified = f'{staging}.{table}'
            cursor.execute(f'DELETE FROM {qualified} WHERE {date_field} = %s', (day,))
            if expected:
                copy_rows(cursor, qualified, columns, stream)
            cursor.execute(f'SELECT COUNT(*) FROM {qualified} WHERE {date_field} = %s', (day,))
            if cursor.fetchone()[0] != expected:
                raise RuntimeError(f'{day}: число строк {table} не совпало с источником')
        cursor.execute(f'DELETE FROM {staging}.loaded_days WHERE business_date = %s', (day,))
        cursor.execute(
            f'INSERT INTO {staging}.loaded_days VALUES (%s, %s, %s, CURRENT_TIMESTAMP)',
            (day, transaction_count, course_count),
        )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        with_rates.close()
        with_transactions.close()
    LOGGER.info('%s: загружены %d транзакций и %d курсов', day, transaction_count, course_count)


def ready(connection, schemas, day):
    cursor = connection.cursor()
    cursor.execute(
        f"SELECT 1 FROM {schemas['staging']}.loaded_days WHERE business_date = %s", (day,)
    )
    return cursor.fetchone() is not None


def refresh_day(connection, schemas, day):
    table = f"{schemas['dwh']}.global_metrics"
    cursor = connection.cursor()
    sql = (SQL_DIR / '02_global_metrics.sql').read_text(encoding='utf-8').format(**schemas)
    try:
        cursor.execute(sql, (day, day, day))
        metrics = cursor.fetchall()
        missing_rates = [row[1] for row in metrics if row[2] is None]
        if missing_rates:
            raise ValueError(f'{day}: отсутствует однозначный курс в USD для {missing_rates}')
        cursor.execute(f'DELETE FROM {table} WHERE date_update = %s', (day,))
        for row in metrics:
            cursor.execute(f'INSERT INTO {table} VALUES (%s, %s, %s, %s, %s, %s)', row)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    LOGGER.info('%s: опубликовано %d строк витрины', day, len(metrics))
