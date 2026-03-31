"""Record and manage transactions (diapers, formula, reminders, turn-aways)."""
import streamlit as st
import pandas as pd
from datetime import date, timedelta
from db import get_connection

st.set_page_config(page_title="Transactions", page_icon="📦", layout="wide")
st.title("📦 Transactions")


def load_families():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT id, name FROM families WHERE is_archived = false ORDER BY name;")
    rows = cur.fetchall()
    cur.close(); conn.close()
    return {f"{fid} – {name}": fid for fid, name in rows}


def load_adults_for_family(family_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT id, first_name || ' ' || last_name || ' (' ||
               CASE WHEN is_primary THEN 'Primary' ELSE 'Alternate' END || ')'
        FROM adults
        WHERE family_id = %s AND is_archived = false AND is_authorized = true
        ORDER BY is_primary DESC, last_name;
        """,
        (family_id,)
    )
    rows = cur.fetchall()
    cur.close(); conn.close()
    return {label: aid for aid, label in rows}


def load_children_for_family(family_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT id, first_name || ' ' || last_name,
               date_of_birth, has_dr_note
        FROM children
        WHERE family_id = %s AND is_archived = false
        ORDER BY last_name, first_name;
        """,
        (family_id,)
    )
    rows = cur.fetchall()
    cur.close(); conn.close()
    return rows  # list of (id, name, dob, has_dr_note)


def load_transaction_types():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT id, category, name, default_normal_qty, default_emergency_qty FROM transaction_types WHERE is_active = true ORDER BY category, name;"
    )
    rows = cur.fetchall()
    cur.close(); conn.close()
    return rows  # list of (id, category, name, normal_qty, emergency_qty)


def load_receptionists():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT id, initials || ' – ' || first_name || ' ' || last_name FROM receptionists WHERE is_active = true ORDER BY initials;")
    rows = cur.fetchall()
    cur.close(); conn.close()
    return {label: rid for rid, label in rows}


def days_since_last_txn(child_id, category):
    """Return days since last non-emergency diaper/formula transaction for this child."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT MAX(t.transaction_time)
        FROM transactions t
        JOIN transaction_types tt ON tt.id = t.transaction_type_id
        WHERE t.child_id = %s
          AND tt.category = %s
          AND t.is_emergency = false
          AND t.is_archived = false;
        """,
        (child_id, category)
    )
    last = cur.fetchone()[0]
    cur.close(); conn.close()
    if last is None:
        return None
    return (date.today() - last.date()).days


def child_age_years(dob):
    today = date.today()
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


# ── Select family ──────────────────────────────────────────────────────────
families = load_families()
if not families:
    st.info("No families found. Add a family first.")
    st.stop()

selected_fam = st.selectbox("Select Family", list(families.keys()))
family_id = families[selected_fam]

# ── Tabs: Record vs View ───────────────────────────────────────────────────
tab_new, tab_history = st.tabs(["➕ Record Transaction", "📋 Transaction History"])

# ══════════════════════════════════════════════════════════════════════════
with tab_new:
    adults    = load_adults_for_family(family_id)
    children  = load_children_for_family(family_id)
    tx_types  = load_transaction_types()
    recs      = load_receptionists()

    if not adults:
        st.warning("No authorized adults on this family. Please add an adult first.")
        st.stop()

    with st.form("record_txn"):
        adult_label  = st.selectbox("Adult Present *", list(adults.keys()))
        adult_id     = adults[adult_label]

        # Build child selector (with eligibility hints)
        child_options = {}
        for cid, cname, dob, dr_note in children:
            age = child_age_years(dob)
            days = days_since_last_txn(cid, "Diapers")
            status = ""
            if age >= 4 and not dr_note:
                status = " 🔴 ineligible"
            elif age >= 4 and dr_note:
                status = " 🟡 dr note on file"
            elif days is not None and days < 30:
                status = f" ⏳ {days}d since last visit"
            child_options[f"{cname}{status}"] = cid
        child_options["(No child – reminder/turn-away)"] = None

        child_label = st.selectbox("Child *", list(child_options.keys()))
        child_id    = child_options[child_label]

        # Transaction type grouped by category
        tt_map = {}
        for tid, cat, name, nqty, eqty in tx_types:
            label = f"[{cat}] {name}"
            tt_map[label] = (tid, nqty, eqty)

        txn_label = st.selectbox("Transaction Type *", list(tt_map.keys()))
        txn_id, default_normal, default_emergency = tt_map[txn_label]

        c1, c2 = st.columns(2)
        is_emergency = c1.checkbox(
            "Emergency Transaction (does NOT reset 30-day clock)",
            help="Smaller supply; family's 30-day window is preserved."
        )
        default_qty = default_emergency if is_emergency else default_normal
        quantity = c2.number_input(
            "Quantity", min_value=0, value=default_qty or 0, step=1
        )

        txn_time = st.date_input("Transaction Date *", value=date.today())
        note     = st.text_area("Note (optional)")
        rec      = st.selectbox("Receptionist *", list(recs.keys()))

        submitted = st.form_submit_button("Record Transaction")

        if submitted:
            errors = []

            # Eligibility checks (warnings, not hard blocks per business rules)
            if child_id:
                child_info = next((c for c in children if c[0] == child_id), None)
                if child_info:
                    dob, dr_note = child_info[2], child_info[3]
                    age = child_age_years(dob)
                    cat_label = txn_label.split("]")[0][1:]
                    if cat_label == "Formula" and age >= 1:
                        errors.append("⛔ Formula is only allowed for children under 12 months. This is a licensing requirement and cannot be overridden.")
                    if cat_label == "Diapers" and age >= 4 and not dr_note:
                        st.warning("⚠️ This child is over 4 with no doctor's note. Recording transaction per receptionist discretion.")
                    days = days_since_last_txn(child_id, cat_label)
                    if days is not None and days < 30 and not is_emergency:
                        st.warning(f"⚠️ Last {cat_label.lower()} transaction was {days} days ago (< 30 days). Recording as receptionist override.")

            if quantity < 0:
                errors.append("**Quantity** cannot be negative.")

            if errors:
                for e in errors:
                    st.error(e)
            else:
                try:
                    from datetime import datetime
                    txn_dt = datetime.combine(txn_time, datetime.min.time())
                    conn = get_connection()
                    cur = conn.cursor()
                    cur.execute(
                        """
                        INSERT INTO transactions
                          (family_id, adult_id, child_id, transaction_type_id,
                           receptionist_id, quantity, is_emergency, is_test_mode,
                           note, transaction_time, created_by)
                        VALUES (%s,%s,%s,%s,%s,%s,%s,
                                (SELECT is_test_mode FROM families WHERE id = %s),
                                %s,%s,%s);
                        """,
                        (family_id, adult_id, child_id, txn_id,
                         recs[rec], quantity if default_normal is not None else None,
                         is_emergency, family_id,
                         note.strip() or None, txn_dt, recs[rec])
                    )
                    conn.commit()
                    cur.close(); conn.close()
                    st.success("Transaction recorded successfully.")
                    st.rerun()
                except Exception as e:
                    st.error(f"Database error: {e}")

# ══════════════════════════════════════════════════════════════════════════
with tab_history:
    st.subheader("Transaction History for This Family")

    c_f, c_t, c_a = st.columns(3)
    filter_cat = c_f.selectbox("Filter by category", ["All", "Diapers", "Formula", "Reminder", "Turn-away"])
    show_arch  = c_t.checkbox("Show archived/test")
    search_child = c_a.text_input("Filter by child name", "")

    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT t.id,
               t.transaction_time,
               a.first_name || ' ' || a.last_name AS adult,
               COALESCE(c.first_name || ' ' || c.last_name, '—') AS child,
               tt.category,
               tt.name AS type,
               t.quantity,
               CASE WHEN t.is_emergency THEN 'Yes' ELSE 'No' END AS emergency,
               t.is_archived,
               t.is_test_mode,
               t.note
        FROM transactions t
        LEFT JOIN adults            a  ON a.id  = t.adult_id
        LEFT JOIN children          c  ON c.id  = t.child_id
        JOIN  transaction_types     tt ON tt.id = t.transaction_type_id
        WHERE t.family_id = %s
          AND (%s OR (t.is_archived = false AND t.is_test_mode = false))
          AND (%s OR tt.category = %s)
          AND (c.first_name ILIKE %s OR c.last_name ILIKE %s OR %s = '')
        ORDER BY t.transaction_time DESC;
        """,
        (family_id,
         show_arch,
         filter_cat == "All", filter_cat,
         f"%{search_child}%", f"%{search_child}%", search_child)
    )
    rows = cur.fetchall()
    cur.close(); conn.close()

    if not rows:
        st.info("No transactions found.")
    else:
        df = pd.DataFrame(rows, columns=["ID","Time","Adult","Child","Category","Type","Qty","Emergency","Archived","Test","Note"])
        df["Time"] = pd.to_datetime(df["Time"]).dt.strftime("%Y-%m-%d %H:%M")
        st.dataframe(df, use_container_width=True, hide_index=True)

        # ── Edit a transaction ─────────────────────────────────────────────
        st.divider()
        with st.expander("✏️ Edit a Transaction"):
            txn_options = {f"{row[0]} – {row[4]} {row[5]} ({row[1]})": row[0] for row in rows}
            sel_txn = st.selectbox("Select transaction", list(txn_options.keys()))
            if sel_txn:
                tid = txn_options[sel_txn]
                conn = get_connection()
                cur = conn.cursor()
                cur.execute(
                    "SELECT quantity, is_emergency, is_archived, note, transaction_time FROM transactions WHERE id = %s;",
                    (tid,)
                )
                txn = cur.fetchone()
                cur.close(); conn.close()

                recs = load_receptionists()
                with st.form("edit_txn"):
                    n_qty  = st.number_input("Quantity", min_value=0, value=txn[0] or 0)
                    n_emrg = st.checkbox("Emergency", value=txn[1])
                    n_arch = st.checkbox("Archived", value=txn[2])
                    n_note = st.text_area("Note", value=txn[3] or "")
                    n_rec  = st.selectbox("Updated by *", list(recs.keys()))
                    save   = st.form_submit_button("Save Changes")
                    if save:
                        try:
                            conn = get_connection()
                            cur = conn.cursor()
                            cur.execute(
                                """
                                UPDATE transactions
                                SET quantity = %s, is_emergency = %s, is_archived = %s,
                                    note = %s, updated_at = NOW(), updated_by = %s
                                WHERE id = %s;
                                """,
                                (n_qty, n_emrg, n_arch, n_note.strip() or None,
                                 recs[n_rec], tid)
                            )
                            conn.commit()
                            cur.close(); conn.close()
                            st.success("Transaction updated.")
                            st.rerun()
                        except Exception as e:
                            st.error(f"Database error: {e}")

        # ── Delete a transaction ───────────────────────────────────────────
        st.divider()
        with st.expander("🗑️ Delete a Transaction"):
            txn_options2 = {f"{row[0]} – {row[4]} {row[5]} ({row[1]})": row[0] for row in rows}
            sel_del = st.selectbox("Select transaction to delete", list(txn_options2.keys()), key="del_txn")
            st.warning("⚠️ This permanently deletes the transaction record.")
            confirm = st.checkbox("I understand and want to permanently delete this transaction.")
            if st.button("Delete Transaction", type="primary", disabled=not confirm):
                try:
                    conn = get_connection()
                    cur = conn.cursor()
                    cur.execute("DELETE FROM transactions WHERE id = %s;", (txn_options2[sel_del],))
                    conn.commit()
                    cur.close(); conn.close()
                    st.success("Transaction deleted.")
                    st.rerun()
                except Exception as e:
                    st.error(f"Database error: {e}")
