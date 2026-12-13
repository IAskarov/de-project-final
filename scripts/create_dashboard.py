"""Создаёт дашборд проекта в учебном Metabase 0.41."""
import argparse
from getpass import getpass
import json
import os
import re
from urllib.error import HTTPError
from urllib.request import Request, urlopen


TITLE = 'Оборот международных переводов'
FILTERS = [
    {'id': 'report-date', 'name': 'Период', 'slug': 'date', 'type': 'date/all-options'},
    {'id': 'report-currency', 'name': 'Валюта', 'slug': 'currency', 'type': 'category'},
]
CARDS = (
    ('Оборот за выбранный период', 'Объём переводов в USD по выбранным датам и валютам.',
     'scalar', 'SUM(amount_total) AS turnover_usd', '', (0, 0, 6, 3), [], ['turnover_usd']),
    ('Динамика суммы переводов', 'Дневной оборот в USD с разбивкой по исходным валютам.',
     'line', 'date_update AS day, currency_from AS currency, SUM(amount_total) AS amount_usd',
     'GROUP BY 1, 2 ORDER BY 1, 2', (3, 0, 18, 5), ['day', 'currency'], ['amount_usd']),
    ('Транзакций на активный аккаунт', 'Среднее по дню и исходной валюте.',
     'line', 'date_update AS day, currency_from AS currency, MAX(avg_transactions_per_account) AS transactions_per_account',
     'GROUP BY 1, 2 ORDER BY 1, 2', (8, 0, 9, 5), ['day', 'currency'], ['transactions_per_account']),
    ('Активные аккаунты', 'Уникальные аккаунты отправителей внутри каждой валюты и дня.',
     'line', 'date_update AS day, currency_from AS currency, MAX(cnt_accounts_make_transactions) AS accounts',
     'GROUP BY 1, 2 ORDER BY 1, 2', (8, 9, 9, 5), ['day', 'currency'], ['accounts']),
)
TOTAL_TREND = (
    'Общий оборот по дням', 'Дневной оборот в USD по всем выбранным валютам.',
    'line', 'date_update AS day, SUM(amount_total) AS turnover_usd',
    'GROUP BY 1 ORDER BY 1', (0, 6, 12, 3), ['day'], ['turnover_usd'],
)


class Metabase:
    def __init__(self, base_url, username, password):
        self.base_url = base_url.rstrip('/')
        self.session = None
        self.session = self.request('POST', '/api/session',
                                    {'username': username, 'password': password})['id']

    def request(self, method, path, payload=None):
        headers = {'Content-Type': 'application/json'}
        if self.session:
            headers['X-Metabase-Session'] = self.session
        data = json.dumps(payload).encode() if payload is not None else None
        request = Request(self.base_url + path, data=data, headers=headers, method=method)
        try:
            with urlopen(request, timeout=90) as response:
                return json.load(response)
        except HTTPError as error:
            message = error.read().decode(errors='replace') if path != '/api/session' else error.reason
            raise RuntimeError(f'{method} {path}: HTTP {error.code} {message}') from None


def create_dashboard(api, database, schema):
    if not re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*', schema):
        raise ValueError('Недопустимое имя схемы Vertica')
    dashboards = api.request('GET', '/api/dashboard')
    for dashboard in dashboards:
        if dashboard['name'] == TITLE and not dashboard.get('archived'):
            return dashboard['id']

    metadata = api.request('GET', f'/api/database/{database}/metadata')
    table = next((t for t in metadata['tables']
                  if t['name'].lower() == 'global_metrics' and t['schema'].lower() == schema.lower()), None)
    if table is None:
        raise RuntimeError('Metabase ещё не обнаружил таблицу global_metrics в указанной схеме')
    fields = {f['name'].lower(): f['id'] for f in table['fields']}
    tags = {}
    for key, field, widget in (('date', 'date_update', 'date/all-options'),
                               ('currency', 'currency_from', 'category')):
        tags[key] = {
            'id': f'filter-{key}', 'name': key, 'display-name': widget, 'type': 'dimension',
            'dimension': ['field', fields[field], None], 'widget-type': widget,
        }

    dashboard = api.request('POST', '/api/dashboard', {
        'name': TITLE, 'description': 'Дневная аналитика завершённых переводов по данным Vertica.',
        'parameters': FILTERS,
    })
    dashboard_id = dashboard['id']
    cards = []
    for name, description, display, columns, group_by, position, dimensions, metrics in (*CARDS, TOTAL_TREND):
        row, col, width, height = position
        query = (f'SELECT {columns} FROM {schema}.global_metrics WHERE 1=1 '
                 '[[AND {{date}}]] [[AND {{currency}}]] ' + group_by)
        visual = {'graph.dimensions': dimensions, 'graph.metrics': metrics}
        if 'usd' in metrics[0]:
            visual['column_settings'] = {
                json.dumps(['name', metrics[0]], separators=(',', ':')):
                    {'number_style': 'currency', 'currency': 'USD', 'decimals': 2},
            }
        query_result = api.request('POST', '/api/dataset', {
            'database': database, 'type': 'native',
            'native': {'query': query, 'template-tags': tags},
        })
        if query_result.get('status') != 'completed':
            raise RuntimeError(f'Запрос {name}: {query_result.get("error", query_result.get("status"))}')
        card = api.request('POST', '/api/card', {
            'name': name, 'description': description, 'display': display,
            'dataset_query': {'database': database, 'type': 'native',
                              'native': {'query': query, 'template-tags': tags}},
            'visualization_settings': visual,
        })
        attached = api.request('POST', f'/api/dashboard/{dashboard_id}/cards', {'cardId': card['id']})
        mappings = [
            {'parameter_id': f'report-{key}', 'card_id': card['id'],
             'target': ['dimension', ['template-tag', key]]}
            for key in ('date', 'currency')
        ]
        cards.append({'id': attached['id'], 'card_id': card['id'], 'row': row, 'col': col,
                      'sizeX': width, 'sizeY': height, 'parameter_mappings': mappings,
                      'visualization_settings': {}})
    api.request('PUT', f'/api/dashboard/{dashboard_id}/cards', {'cards': cards})
    api.request('PUT', f'/api/dashboard/{dashboard_id}', {'parameters': FILTERS})
    return dashboard_id


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', default='http://127.0.0.1:8998')
    parser.add_argument('--user', required=True)
    parser.add_argument('--database', type=int, required=True)
    parser.add_argument('--schema', required=True)
    args = parser.parse_args()
    password = os.environ.get('METABASE_PASSWORD') or getpass('Пароль Metabase: ')
    api = Metabase(args.url, args.user, password)
    dashboard = create_dashboard(api, args.database, args.schema)
    print(f'{args.url.rstrip("/")}/dashboard/{dashboard}')


if __name__ == '__main__':
    main()
