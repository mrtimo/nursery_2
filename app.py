"""Home dashboard – summary metrics and recent activity."""
import streamlit as st
import pandas as pd
from db import get_connection

st.set_page_config(page_title="VCBN Diaper Tracker", page_icon="👶", layout="wide")
st.title("👶  Crisis Nursery – Diaper Tracker")
st.caption("Dashboard · current-month summary")

# ── Fetch summary counts ───────────────────────────────────────────────────
try:
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        "SELECT COUNT(*) FROM families WHERE is_archived = false AND is_test_mode = false;"
    )
    total_families = cur.fetchone()[0]

    cur.execute(
        "SELECT COUNT(*) FROM children WHERE is_archived = false;"
    )
    total_children = cur.fetchone()[0]

    cur.execute(
        """
        SELECT COUNT(*) FROM transactions t
        JOIN transaction_types tt ON tt.id = t.transaction_type_id
        WHERE t.is_archived = false
          AND t.is_test_mode = false
          AND tt.category IN ('Diapers', 'Formula')
          AND DATE_TRUNC('month', t.transaction_time) = DATE_TRUNC('month', NOW());
        """
    )
    txns_this_month = cur.fetchone()[0]

    cur.execute(
        """
        SELECT COUNT(DISTINCT t.family_id) FROM transactions t
        WHERE t.is_archived = false
          AND t.is_test_mode = false
          AND DATE_TRUNC('month', t.transaction_time) = DATE_TRUNC('month', NOW());
        """
    )
    families_served_this_month = cur.fetchone()[0]

    # Diapers given this month
    cur.execute(
        """
        SELECT COALESCE(SUM(t.quantity), 0) FROM transactions t
        JOIN transaction_types tt ON tt.id = t.transaction_type_id
        WHERE t.is_archived = false
          AND t.is_test_mode = false
          AND tt.category = 'Diapers'
          AND DATE_TRUNC('month', t.transaction_time) = DATE_TRUNC('month', NOW());
        """
    )
    diapers_this_month = cur.fetchone()[0]

    cur.close()
    conn.close()

    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("Total Families", total_families)
    col2.metric("Total Children", total_children)
    col3.metric("Families Served This Month", families_served_this_month)
    col4.metric("Transactions This Month", txns_this_month)
    col5.metric("Diapers Given This Month", f"{diapers_this_month:,}")

except Exception as e:
    st.error(f"Could not load dashboard metrics: {e}")

st.divider()

# ── Recent transactions ────────────────────────────────────────────────────
st.subheader("Recent Transactions (last 20)")
try:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT
            t.transaction_time,
            f.name              AS family,
            a.first_name || ' ' || a.last_name AS adult,
            c.first_name || ' ' || c.last_name AS child,
            tt.category,
            tt.name             AS type,
            t.quantity,
            CASE WHEN t.is_emergency THEN 'Yes' ELSE 'No' END AS emergency,
            t.note
        FROM transactions t
        JOIN families          f  ON f.id  = t.family_id
        LEFT JOIN adults       a  ON a.id  = t.adult_id
        LEFT JOIN children     c  ON c.id  = t.child_id
        JOIN transaction_types tt ON tt.id = t.transaction_type_id
        WHERE t.is_archived   = false
          AND t.is_test_mode  = false
        ORDER BY t.transaction_time DESC
        LIMIT 20;
        """
    )
    rows = cur.fetchall()
    cols = ["Time", "Family", "Adult", "Child", "Category", "Type", "Qty", "Emergency", "Note"]
    cur.close()
    conn.close()

    if rows:
        df = pd.DataFrame(rows, columns=cols)
        df["Time"] = pd.to_datetime(df["Time"]).dt.strftime("%Y-%m-%d %H:%M")
        st.dataframe(df, use_container_width=True, hide_index=True)
    else:
        st.info("No transactions recorded yet.")
except Exception as e:
    st.error(f"Could not load recent transactions: {e}")

# ── Reviews due ────────────────────────────────────────────────────────────
st.divider()
st.subheader("Family Reviews Due (overdue by 180 days)")
try:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT f.id, f.name,
               COALESCE(f.last_review_at, f.created_at) AS last_review,
               NOW() - COALESCE(f.last_review_at, f.created_at) AS days_since
        FROM families f
        WHERE f.is_archived = false
          AND f.is_test_mode = false
          AND NOW() - COALESCE(f.last_review_at, f.created_at) > INTERVAL '180 days'
        ORDER BY days_since DESC;
        """
    )
    overdue = cur.fetchall()
    cur.close()
    conn.close()

    if overdue:
        df2 = pd.DataFrame(overdue, columns=["ID", "Family", "Last Review", "Days Since"])
        df2["Last Review"] = pd.to_datetime(df2["Last Review"]).dt.strftime("%Y-%m-%d")
        df2["Days Since"] = df2["Days Since"].apply(lambda x: f"{x.days} days")
        st.warning(f"{len(overdue)} family/families have overdue reviews.")
        st.dataframe(df2, use_container_width=True, hide_index=True)
    else:
        st.success("No overdue family reviews.")
except Exception as e:
    st.error(f"Could not load review data: {e}")
