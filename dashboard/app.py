"""Streamlit view of the CloudGuard DynamoDB results table. Read-only; never writes."""
import os
from collections import Counter
from datetime import datetime, timezone

import boto3
import pandas as pd
import streamlit as st

FIELDS = ['transaction_id', 'run_id', 'score', 'prediction', 'model_version', 'sent_at', 'processed_at']
# Scores sit either very close to 0 or very close to 1; two decimals would read as a flat 1.00.
COLUMNS = {'score': {'format': '%.9f'}}
MAX_ITEMS = 25000

st.set_page_config(page_title='CloudGuard', layout='wide')

@st.cache_data(ttl=5, show_spinner=False)
def scan(table_name, region, max_items=MAX_ITEMS):
    """Paginated scan. Scan order is unspecified, so the caller must sort."""
    table = boto3.resource('dynamodb', region_name=region).Table(table_name)
    items, start_key = [], None
    while True:
        response = table.scan(**({'ExclusiveStartKey': start_key} if start_key else {}))
        items.extend(response.get('Items', []))
        start_key = response.get('LastEvaluatedKey')
        if not start_key or len(items) >= max_items:
            break
    return items[:max_items], bool(start_key)

def frame(items):
    rows = {}
    for item in items:
        row = {key: item.get(key) for key in FIELDS}
        row['score'] = float(row['score']) if row['score'] is not None else None
        row['prediction'] = int(row['prediction']) if row['prediction'] is not None else None
        # run_id is a Phase 3 addition; fall back to the transaction-id prefix as a run label.
        row['run_id'] = row['run_id'] or (row['transaction_id'].rsplit('-', 1)[0]
                                          if '-' in row['transaction_id'] else '(unlabelled)')
        # One item per transaction_id: a retried delivery overwrites the same key.
        rows[row['transaction_id']] = row
    data = pd.DataFrame(list(rows.values()), columns=FIELDS)
    if data.empty:
        return data
    data['processed_at'] = pd.to_datetime(data['processed_at'], format='ISO8601', utc=True, errors='coerce')
    return data.sort_values('processed_at', ascending=False, na_position='last')

with st.sidebar:
    st.header('Source')
    table_name = st.text_input('DynamoDB table', os.environ.get('CLOUDGUARD_TABLE', ''))
    region = st.text_input('Region', os.environ.get('AWS_REGION', 'us-east-1'))
    profile = os.environ.get('AWS_PROFILE', '(default credentials)')
    st.caption(f'Credentials: AWS_PROFILE={profile}. Needs dynamodb:Scan on this table only.')
    live = st.checkbox('Auto-refresh', value=True)
    if st.button('Refresh now'):
        scan.clear()

st.title('CloudGuard — streaming inference monitor')
st.caption('Replay of held-out historical ULB transactions. `prediction=1` is a **model flag**, '
           'not a confirmed fraud, and scores are not calibrated probabilities.')

if not table_name:
    st.info('Enter the stack output `TableName` in the sidebar, or set CLOUDGUARD_TABLE.')
    st.stop()

@st.fragment(run_every=5 if live else None)
def view():
    try:
        items, truncated = scan(table_name, region)
    except Exception as error:
        st.error(f'Scan failed: {error}')
        return
    data = frame(items)
    if data.empty:
        st.warning('Table is empty. Send transactions with scripts/replay.py.')
        return
    if truncated:
        # Scan order is unspecified, so a truncated read is an arbitrary subset:
        # per-run counts and rates below describe what was loaded, not the table.
        st.warning(f'Loaded the first {MAX_ITEMS:,} items. DynamoDB scan order is unspecified, '
                   'so this is an arbitrary subset and every count and rate below describes '
                   'only what was loaded. Filter to one run, or raise MAX_ITEMS.')

    runs = sorted(data['run_id'].dropna().unique())
    chosen = st.multiselect('Runs (keep curated demo and natural-prevalence runs separate)',
                            runs, default=runs)
    view_data = data[data['run_id'].isin(chosen)]
    if view_data.empty:
        st.warning('No transactions in the selected runs.')
        return

    flagged = int((view_data['prediction'] == 1).sum())
    latest = view_data['processed_at'].max()
    age = (datetime.now(timezone.utc) - latest.to_pydatetime()).total_seconds() if pd.notna(latest) else None
    # Vega renders tz-aware values in the browser's zone; drop the tz so the chart
    # shows the same UTC wall-clock time as the tables below.
    per_minute = (view_data['processed_at'].dt.floor('min').dt.tz_localize(None)
                  .value_counts().sort_index())

    columns = st.columns(4)
    columns[0].metric('Unique transactions', len(view_data))
    columns[1].metric('Model-flagged', flagged)
    columns[2].metric('Model-flagged rate', f'{flagged / len(view_data):.2%}')
    columns[3].metric('Last processed', f'{age:.0f}s ago' if age is not None else '—')
    st.caption('Counts are deduplicated by `transaction_id`, so they exclude retried deliveries and '
               'are not Lambda invocation counts. The flagged rate is not a fraud prevalence estimate.')

    st.subheader(f'Alerts — prediction = 1 ({flagged})')
    alerts = view_data[view_data['prediction'] == 1]
    st.dataframe(alerts if not alerts.empty else pd.DataFrame(columns=FIELDS),
                 width='stretch', hide_index=True, column_config=COLUMNS)

    st.subheader('Processed per minute')
    st.bar_chart(per_minute, x_label='processed_at (UTC)', y_label='transactions')

    st.subheader('Recent transactions')
    st.dataframe(view_data.head(200), width='stretch', hide_index=True, column_config=COLUMNS)
    st.caption('`processed_at` is recorded before the DynamoDB write returns, so it is not a '
               'write-completion time and must not be used as an end-to-end latency result.')

view()
