import csv
from datetime import date
import io
import os
from pathlib import Path
import tempfile
from urllib.request import urlopen


ARCHIVE = 'https://storage.yandexcloud.net/final-project'
BATCH_RANGES = (
    (1, 1, 1), (2, 1, 5), (3, 5, 8), (4, 8, 20), (5, 20, 20),
    (6, 20, 20), (7, 20, 23), (8, 23, 24), (9, 24, 31),
)
TRANSACTION_FIELDS = (
    'operation_id', 'account_number_from', 'account_number_to', 'currency_code',
    'country', 'status', 'transaction_type', 'amount', 'transaction_dt',
)
CURRENCY_FIELDS = ('date_update', 'currency_code', 'currency_code_with', 'currency_code_div')


def transaction_objects(day):
    if day == date(2022, 11, 1):
        return ['transactions_batch_10.csv']
    if (day.year, day.month) == (2022, 10):
        batches = [f'transactions_batch_{i}.csv' for i, first, last in BATCH_RANGES
                   if first <= day.day <= last]
        if day.day == 31:
            batches.append('transactions_batch_10.csv')
        return batches
    return [f'daily/{day.isoformat()}/transactions.csv']


def source_path(key):
    cache = Path(os.environ.get('FINTECH_DATA_CACHE', '/tmp/fintech_s3_cache'))
    destination = cache / key
    if destination.is_file():
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    base = os.environ.get('FINTECH_S3_BASE', ARCHIVE).rstrip('/')
    temporary_path = None
    try:
        with urlopen(f'{base}/{key}', timeout=120) as response:
            with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as output:
                temporary_path = Path(output.name)
                while chunk := response.read(1024 * 1024):
                    output.write(chunk)
        temporary_path.replace(destination)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    return destination


def transaction_stream(day):
    day_text = day.isoformat()
    output = io.StringIO(newline='')
    writer = csv.writer(output, lineterminator='\n')
    count = 0
    for key in transaction_objects(day):
        with source_path(key).open(newline='', encoding='utf-8-sig') as source:
            for row in csv.DictReader(source):
                if row['transaction_dt'][:10] == day_text:
                    writer.writerow([row[field] for field in TRANSACTION_FIELDS] + [day_text])
                    count += 1
    output.seek(0)
    return output, count


def currency_stream(day):
    day_text = day.isoformat()
    output = io.StringIO(newline='')
    writer = csv.writer(output, lineterminator='\n')
    count = 0
    key = ('currencies_history.csv' if date(2022, 10, 1) <= day <= date(2022, 11, 1)
           else f'daily/{day_text}/currencies.csv')
    with source_path(key).open(newline='', encoding='utf-8-sig') as source:
        for row in csv.DictReader(source):
            if row['date_update'][:10] == day_text:
                rate = row.get('currency_with_div') or row['currency_code_div']
                writer.writerow((day_text, row['currency_code'], row['currency_code_with'], rate))
                count += 1
    output.seek(0)
    return output, count
