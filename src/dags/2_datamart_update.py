from datetime import timedelta

from airflow import DAG
from airflow.operators.python import PythonOperator
from airflow.sensors.python import PythonSensor
import pendulum

from fintech.warehouse import ready, refresh_day, run_day, settings


def staging_ready(**context):
    from vertica_python import connect

    schemas, config = settings()
    with connect(**config) as connection:
        return ready(connection, schemas, run_day(context))


def update_day(**context):
    from vertica_python import connect

    schemas, config = settings()
    with connect(**config) as connection:
        refresh_day(connection, schemas, run_day(context))


with DAG(
    dag_id='fintech_2_datamart_update',
    description='Дневные метрики STAGING → Vertica global_metrics',
    start_date=pendulum.datetime(2022, 10, 1, tz='UTC'),
    schedule_interval='@daily',
    catchup=False,
    max_active_runs=1,
    default_args={'retries': 2, 'retry_delay': timedelta(minutes=5)},
    tags=['fintech', 'practicum'],
) as dag:
    wait = PythonSensor(
        task_id='wait_for_staging_day', python_callable=staging_ready,
        mode='reschedule', poke_interval=30, timeout=3600,
    )
    publish = PythonOperator(task_id='publish_metrics_day', python_callable=update_day)
    wait >> publish
