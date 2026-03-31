"""Monthly reports and analytics dashboard."""
import streamlit as st
import pandas as pd
from datetime import date
from db import get_connection

st.set_page_config(page_title="Reports", page_icon="📊", layout="wide")
st.title("📊 Monthly Reports")

# ── Month / Year selector ──────────────────────────────────────────────────
today = date.today()
col1, col2 = st.columns(2)
year  = col1.number_input("Year",  min_value=2020, max_value=today.year + 1, value=today.year, step=1)
month = col2.selectbox("Month", list(range(1, 13)),
                       index=today.month - 1,
                       format_func=lambda m: date(2000, m, 1).strftime("%B"))

try:
    conn = get_connection()
    cur = conn.cursor()

    # ── Summary metrics ────────────────────────────────────────────────────
    cur.execute(
        """
        SELECT COUNT(DISTINCT t.family_id)
        FROM transactions t
        WHERE t.is_archived = false AND t.is_test_mode = false
          AND EXTRACT(YEAR  FROM t.transaction_time) = %s
          AND EXTRACT(MONTH FROM t.transaction_time) = %s;
        """,
        (year, month)
    )
    unique_families = cur.fetchone()[0]

    cur.execute(
        """
        SELECT COUNT(DISTINCT t.child_id)
        FROM transactions t
        JOIN transaction_types tt ON tt.id = t.transaction_type_id
        WHERE t.is_archived = false AND t.is_test_mode = false
          AND tt.category IN ('Diapers','Formula')
          AND EXTRACT(YEAR  FROM t.transaction_time) = %s
          AND EXTRACT(MONTH FROM t.transaction_time) = %s;
        """,
        (year, month)
    )
    unique_children = cur.fetchone()[0]

    cur.execute(
        """
        SELECT COALESCE(SUM(t.quantity), 0)
        FROM transactions t
        JOIN transaction_types tt ON tt.id = t.transaction_type_id
        WHERE t.is_archived = false AND t.is_test_mode = false
          AND tt.category = 'Diapers'
          AND EXTRACT(YEAR  FROM t.transaction_time) = %s
          AND EXTRACT(MONTH FROM t.transaction_time) = %s;
        """,
        (year, month)
    )
    total_diapers = cur.fetchone()[0]

    cur.execute(
        """
        SELECT COALESCE(SUM(t.quantity), 0)
        FROM transactions t
        JOIN transaction_types tt ON tt.id = t.transaction_type_id
        WHERE t.is_archived = false AND t.is_test_mode = false
          AND tt.category = 'Formula'
          AND EXTRACT(YEAR  FROM t.transaction_time) = %s
          AND EXTRACT(MONTH FROM t.transaction_time) = %s;
        """,
        (year, month)
    )
    total_formula = cur.fetchone()[0]

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Unique Families Served", unique_families)
    m2.metric("Unique Children Served", unique_children)
    m3.metric("Total Diapers Given", f"{total_diapers:,}")
    m4.metric("Total Formula Given", f"{total_formula:,}")

    st.divider()

    # ── Diapers by size ────────────────────────────────────────────────────
    st.subheader("Diapers Given by Size")
    cur.execute(
        """
        SELECT tt.name AS diaper_size, COALESCE(SUM(t.quantity), 0) AS qty
        FROM transactions t
        JOIN transaction_types tt ON tt.id = t.transaction_type_id
        WHERE t.is_archived = false AND t.is_test_mode = false
          AND tt.category = 'Diapers'
          AND EXTRACT(YEAR  FROM t.transaction_time) = %s
          AND EXTRACT(MONTH FROM t.transaction_time) = %s
        GROUP BY tt.name
        ORDER BY qty DESC;
        """,
        (year, month)
    )
    diaper_rows = cur.fetchall()
    if diaper_rows:
        df_diapers = pd.DataFrame(diaper_rows, columns=["Size", "Quantity"])
        st.bar_chart(df_diapers.set_index("Size"))
        st.dataframe(df_diapers, use_container_width=True, hide_index=True)
    else:
        st.info("No diaper transactions this month.")

    st.divider()

    # ── Formula by type ────────────────────────────────────────────────────
    st.subheader("Formula Given by Type")
    cur.execute(
        """
        SELECT tt.name AS formula_type, COALESCE(SUM(t.quantity), 0) AS qty
        FROM transactions t
        JOIN transaction_types tt ON tt.id = t.transaction_type_id
        WHERE t.is_archived = false AND t.is_test_mode = false
          AND tt.category = 'Formula'
          AND EXTRACT(YEAR  FROM t.transaction_time) = %s
          AND EXTRACT(MONTH FROM t.transaction_time) = %s
        GROUP BY tt.name
        ORDER BY qty DESC;
        """,
        (year, month)
    )
    formula_rows = cur.fetchall()
    if formula_rows:
        df_formula = pd.DataFrame(formula_rows, columns=["Formula Type", "Quantity"])
        st.bar_chart(df_formula.set_index("Formula Type"))
        st.dataframe(df_formula, use_container_width=True, hide_index=True)
    else:
        st.info("No formula transactions this month.")

    st.divider()

    # ── Average days between visits ────────────────────────────────────────
    st.subheader("Avg Days Between Diaper Visits (families with 2+ visits this month)")
    cur.execute(
        """
        WITH visits AS (
            SELECT t.family_id,
                   DATE(t.transaction_time) AS visit_date,
                   ROW_NUMBER() OVER (PARTITION BY t.family_id ORDER BY t.transaction_time) AS rn
            FROM transactions t
            JOIN transaction_types tt ON tt.id = t.transaction_type_id
            WHERE t.is_archived = false AND t.is_test_mode = false
              AND tt.category = 'Diapers'
              AND EXTRACT(YEAR  FROM t.transaction_time) = %s
              AND EXTRACT(MONTH FROM t.transaction_time) = %s
        ),
        gaps AS (
            SELECT v1.family_id,
                   v2.visit_date - v1.visit_date AS gap
            FROM visits v1
            JOIN visits v2 ON v1.family_id = v2.family_id AND v2.rn = v1.rn + 1
        )
        SELECT f.name, AVG(g.gap) AS avg_gap
        FROM gaps g
        JOIN families f ON f.id = g.family_id
        GROUP BY f.name
        ORDER BY avg_gap;
        """,
        (year, month)
    )
    avg_rows = cur.fetchall()
    if avg_rows:
        df_avg = pd.DataFrame(avg_rows, columns=["Family", "Avg Days Between Visits"])
        df_avg["Avg Days Between Visits"] = df_avg["Avg Days Between Visits"].apply(
            lambda x: round(float(x), 1) if x else None
        )
        st.dataframe(df_avg, use_container_width=True, hide_index=True)
    else:
        st.info("Not enough data to calculate average visit gaps.")

    st.divider()

    # ── Full transaction list ──────────────────────────────────────────────
    st.subheader("All Transactions This Month")
    cur.execute(
        """
        SELECT t.transaction_time,
               f.name AS family,
               a.first_name || ' ' || a.last_name AS adult,
               COALESCE(c.first_name || ' ' || c.last_name, '—') AS child,
               tt.category, tt.name AS type,
               t.quantity,
               CASE WHEN t.is_emergency THEN 'Yes' ELSE '' END AS emergency,
               t.note
        FROM transactions t
        JOIN families f ON f.id = t.family_id
        LEFT JOIN adults a ON a.id = t.adult_id
        LEFT JOIN children c ON c.id = t.child_id
        JOIN transaction_types tt ON tt.id = t.transaction_type_id
        WHERE t.is_archived = false AND t.is_test_mode = false
          AND EXTRACT(YEAR  FROM t.transaction_time) = %s
          AND EXTRACT(MONTH FROM t.transaction_time) = %s
        ORDER BY t.transaction_time;
        """,
        (year, month)
    )
    all_rows = cur.fetchall()
    if all_rows:
        df_all = pd.DataFrame(all_rows, columns=["Time","Family","Adult","Child","Category","Type","Qty","Emergency","Note"])
        df_all["Time"] = pd.to_datetime(df_all["Time"]).dt.strftime("%Y-%m-%d %H:%M")
        st.dataframe(df_all, use_container_width=True, hide_index=True)
    else:
        st.info("No transactions found for this month.")

    cur.close()
    conn.close()

except Exception as e:
    st.error(f"Could not load report: {e}")
