from datetime import timedelta

from airflow import DAG
from airflow.operators.python import PythonOperator
import pendulum

from fintech.warehouse import initialize, load_day, run_day, settings


def import_day(**context):
    from vertica_python import connect

    schemas, config = settings()
    with connect(**config) as connection:
        initialize(connection, schemas)
        load_day(connection, schemas, run_day(context))


with DAG(
    dag_id='fintech_1_data_import',
    description='Ежедневные транзакции и курсы S3 → Vertica STAGING',
    start_date=pendulum.datetime(2022, 10, 1, tz='UTC'),
    schedule_interval='@daily',
    catchup=False,
    max_active_runs=1,
    default_args={'retries': 2, 'retry_delay': timedelta(minutes=5)},
    tags=['fintech', 'practicum'],
) as dag:
    PythonOperator(task_id='load_staging_day', python_callable=import_day)
