from collections import Counter
import os

import pandas as pd
import plotly.express as px
import psycopg2
import redis
import streamlit as st
from streamlit_autorefresh import st_autorefresh

REDIS_HOST = os.getenv("REDIS_HOST", "redis")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_STREAM_NAME = os.getenv("REDIS_STREAM_NAME", "word_occurrences")

POSTGRES_HOST = os.getenv("POSTGRES_HOST", "postgres")
POSTGRES_PORT = int(os.getenv("POSTGRES_PORT", "5432"))
POSTGRES_DB = os.getenv("POSTGRES_DB", "github_miner")
POSTGRES_USER = os.getenv("POSTGRES_USER", "postgres")
POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD", "postgres")

DB_TABLES = ("repositories", "words", "occurrences", "raw_functions")
LANGUAGE_COLORS = {
    "Python": "#2E86AB",
    "Java": "#F28E2B",
    "Other": "#9AA0A6",
}


def normalize_language(language: str | None) -> str:
    if not language:
        return "Other"
    normalized = language.strip().lower()
    if normalized == "python":
        return "Python"
    if normalized == "java":
        return "Java"
    return "Other"


@st.cache_resource
def get_redis_client() -> redis.Redis:
    return redis.Redis(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)


@st.cache_resource
def get_pg_connection():
    return psycopg2.connect(
        host=POSTGRES_HOST,
        port=POSTGRES_PORT,
        dbname=POSTGRES_DB,
        user=POSTGRES_USER,
        password=POSTGRES_PASSWORD,
    )


def init_state() -> None:
    if "rt_counter" not in st.session_state:
        st.session_state.rt_counter = Counter()
    if "rt_counter_lang" not in st.session_state:
        st.session_state.rt_counter_lang = Counter()
    if "last_stream_id" not in st.session_state:
        st.session_state.last_stream_id = "0-0"


def consume_realtime_events(client: redis.Redis) -> int:
    events_consumed = 0
    response = client.xread(
        {REDIS_STREAM_NAME: st.session_state.last_stream_id},
        block=50,
        count=500,
    )

    if not response:
        return events_consumed

    for _, events in response:
        for event_id, payload in events:
            word = payload.get("word")
            count = int(payload.get("count", "1"))
            language = payload.get("language", "Unknown")
            if not word:
                continue

            st.session_state.rt_counter[word] += count
            st.session_state.rt_counter_lang[(word, language)] += count
            st.session_state.last_stream_id = event_id
            events_consumed += 1

    return events_consumed


def query_historical_top_words(top_n: int) -> pd.DataFrame:
    conn = get_pg_connection()
    sql = """
        SELECT w.word, SUM(o.count) AS total_count
        FROM occurrences o
        JOIN words w ON w.id = o.word_id
        GROUP BY w.word
        ORDER BY total_count DESC
        LIMIT %s
    """
    return pd.read_sql_query(sql, conn, params=(top_n,))


def query_historical_top_words_by_language(top_n: int) -> pd.DataFrame:
    conn = get_pg_connection()
    sql = """
        WITH word_lang AS (
            SELECT
                w.word,
                CASE
                    WHEN lower(coalesce(r.language, '')) = 'python' THEN 'Python'
                    WHEN lower(coalesce(r.language, '')) = 'java' THEN 'Java'
                    ELSE 'Other'
                END AS language,
                SUM(o.count) AS total_count
            FROM occurrences o
            JOIN words w ON w.id = o.word_id
            JOIN repositories r ON r.id = o.repository_id
            GROUP BY w.word, language
        ),
        top_words AS (
            SELECT word, SUM(total_count) AS total
            FROM word_lang
            GROUP BY word
            ORDER BY total DESC
            LIMIT %s
        )
        SELECT wl.word, wl.language, wl.total_count
        FROM word_lang wl
        JOIN top_words tw ON tw.word = wl.word
        ORDER BY wl.total_count DESC
    """
    return pd.read_sql_query(sql, conn, params=(top_n,))


def query_historical_timeline(top_n: int) -> pd.DataFrame:
    conn = get_pg_connection()
    sql = """
        WITH top_words AS (
            SELECT w.id, w.word
            FROM occurrences o
            JOIN words w ON w.id = o.word_id
            GROUP BY w.id, w.word
            ORDER BY SUM(o.count) DESC
            LIMIT %s
        )
        SELECT
            date_trunc('minute', o.extracted_at) AS minute,
            tw.word,
            SUM(o.count) AS total_count
        FROM occurrences o
        JOIN top_words tw ON tw.id = o.word_id
        GROUP BY minute, tw.word
        ORDER BY minute ASC, total_count DESC
    """
    return pd.read_sql_query(sql, conn, params=(top_n,))


def query_table_count(table_name: str) -> int:
    if table_name not in DB_TABLES:
        return 0

    conn = get_pg_connection()
    sql = f"SELECT COUNT(*) AS total FROM {table_name}"
    df = pd.read_sql_query(sql, conn)
    return int(df.iloc[0]["total"])


def query_table_preview(table_name: str, limit: int) -> pd.DataFrame:
    if table_name not in DB_TABLES:
        return pd.DataFrame()

    conn = get_pg_connection()
    sql = f"SELECT * FROM {table_name} ORDER BY id DESC LIMIT %s"
    return pd.read_sql_query(sql, conn, params=(limit,))


def query_recent_occurrences(limit: int) -> pd.DataFrame:
    conn = get_pg_connection()
    sql = """
        SELECT
            o.id,
            w.word,
            r.name AS repository,
            r.language,
            o.count,
            o.extracted_at
        FROM occurrences o
        JOIN words w ON w.id = o.word_id
        JOIN repositories r ON r.id = o.repository_id
        ORDER BY o.extracted_at DESC
        LIMIT %s
    """
    return pd.read_sql_query(sql, conn, params=(limit,))


def render_realtime(top_n: int) -> None:
    counter: Counter = st.session_state.rt_counter
    if not counter:
        st.info("Aun no hay eventos en tiempo real. Esperando datos del miner...")
        return

    rows = counter.most_common(top_n)
    top_words = {word for word, _ in rows}
    by_lang = [
        {
            "word": word,
            "language": normalize_language(language),
            "count": count,
        }
        for (word, language), count in st.session_state.rt_counter_lang.items()
        if word in top_words
    ]
    df = pd.DataFrame(by_lang)
    if df.empty:
        st.info("Aun no hay desglose por lenguaje para graficar.")
        return

    df = (
        df.groupby(["word", "language"], as_index=False)["count"]
        .sum()
        .sort_values("count", ascending=False)
    )
    fig = px.bar(
        df,
        x="count",
        y="word",
        color="language",
        color_discrete_map=LANGUAGE_COLORS,
        orientation="h",
        title="Top palabras en tiempo real (Python vs Java)",
        labels={"count": "Frecuencia", "word": "Palabra"},
    )
    fig.update_layout(
        yaxis={"categoryorder": "total ascending"},
        barmode="stack",
        height=600,
        legend_title_text="Lenguaje",
    )
    st.plotly_chart(fig, use_container_width=True)

    with st.expander("Detalle por lenguaje (top palabras)", expanded=False):
        if by_lang:
            lang_df = pd.DataFrame(by_lang).sort_values("count", ascending=False).head(top_n)
            st.dataframe(lang_df, use_container_width=True)


def render_historical(top_n: int, show_timeline: bool) -> None:
    top_df = query_historical_top_words(top_n)
    if top_df.empty:
        st.info("Aun no hay datos historicos en PostgreSQL.")
        return

    top_by_language_df = query_historical_top_words_by_language(top_n)
    fig = px.bar(
        top_by_language_df.sort_values("total_count", ascending=True),
        x="total_count",
        y="word",
        color="language",
        color_discrete_map=LANGUAGE_COLORS,
        orientation="h",
        title="Top palabras historicas (Python vs Java)",
        labels={"total_count": "Frecuencia", "word": "Palabra"},
    )
    fig.update_layout(height=600, barmode="stack", legend_title_text="Lenguaje")
    st.plotly_chart(fig, use_container_width=True)

    if show_timeline:
        timeline_df = query_historical_timeline(min(top_n, 15))
        if not timeline_df.empty:
            timeline = px.line(
                timeline_df,
                x="minute",
                y="total_count",
                color="word",
                markers=True,
                title="Evolucion temporal por minuto",
                labels={"minute": "Tiempo", "total_count": "Frecuencia"},
            )
            st.plotly_chart(timeline, use_container_width=True)


def render_database_view(default_limit: int) -> None:
    st.subheader("Estado de almacenamiento en PostgreSQL")

    count_cols = st.columns(len(DB_TABLES))
    for idx, table_name in enumerate(DB_TABLES):
        count_cols[idx].metric(f"Filas en {table_name}", query_table_count(table_name))

    st.markdown("### Ultimas ocurrencias con joins")
    recent_df = query_recent_occurrences(default_limit)
    if recent_df.empty:
        st.info("Aun no hay ocurrencias guardadas en la base de datos.")
    else:
        st.dataframe(recent_df, use_container_width=True)

    st.markdown("### Explorador de tablas")
    table_col, limit_col = st.columns([2, 1])
    with table_col:
        selected_table = st.selectbox("Tabla", DB_TABLES)
    with limit_col:
        preview_limit = st.slider("Filas a mostrar", min_value=10, max_value=200, value=default_limit, step=10)

    preview_df = query_table_preview(selected_table, preview_limit)
    if preview_df.empty:
        st.info(f"La tabla {selected_table} esta vacia.")
    else:
        st.dataframe(preview_df, use_container_width=True)


def main() -> None:
    st.set_page_config(page_title="GitHub Miner Dashboard", layout="wide")
    init_state()

    st.title("Mineria de funciones Python y Java en GitHub")
    st.caption("Arquitectura productor-consumidor: Miner -> Redis (real-time) -> Streamlit, con persistencia en PostgreSQL")

    col1, col2, col3 = st.columns([2, 1, 1])
    with col1:
        mode = st.radio("Modo", ["Tiempo real", "Historico", "Base de datos"], horizontal=True)
    with col2:
        top_n = st.slider("Top N", min_value=5, max_value=50, value=20, step=1)
    with col3:
        refresh_seconds = st.selectbox("Refresh (seg)", [1, 2], index=0)

    st_autorefresh(interval=refresh_seconds * 1000, key="refresh")

    redis_client = get_redis_client()
    consumed = consume_realtime_events(redis_client)

    metrics_col1, metrics_col2 = st.columns(2)
    metrics_col1.metric("Eventos consumidos en este refresh", consumed)
    metrics_col2.metric("Palabras unicas en memoria", len(st.session_state.rt_counter))

    if mode == "Tiempo real":
        render_realtime(top_n)
    elif mode == "Historico":
        show_timeline = st.toggle("Mostrar evolucion temporal", value=True)
        render_historical(top_n, show_timeline)
    else:
        render_database_view(default_limit=50)


if __name__ == "__main__":
    main()
