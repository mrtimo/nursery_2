"""Manage receptionists / staff / volunteers."""
import streamlit as st
import pandas as pd
from db import get_connection

st.set_page_config(page_title="Receptionists", page_icon="🙋", layout="wide")
st.title("🙋 Receptionists & Staff")


def load_receptionists(show_inactive):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT id, first_name, last_name, initials, is_active, created_at
        FROM receptionists
        WHERE %s OR is_active = true
        ORDER BY last_name, first_name;
        """,
        (show_inactive,)
    )
    rows = cur.fetchall()
    cur.close(); conn.close()
    return rows


# ── Add Receptionist ───────────────────────────────────────────────────────
with st.expander("➕ Add Receptionist / Staff", expanded=False):
    with st.form("add_rec"):
        c1, c2, c3 = st.columns(3)
        first_name = c1.text_input("First Name *")
        last_name  = c2.text_input("Last Name *")
        initials   = c3.text_input("Initials * (e.g. RMT)")
        submitted  = st.form_submit_button("Add")

        if submitted:
            errors = []
            if not first_name.strip():
                errors.append("**First Name** is required.")
            if not last_name.strip():
                errors.append("**Last Name** is required.")
            if not initials.strip():
                errors.append("**Initials** are required.")
            if errors:
                for e in errors:
                    st.error(e)
            else:
                try:
                    conn = get_connection()
                    cur = conn.cursor()
                    cur.execute(
                        "INSERT INTO receptionists (first_name, last_name, initials) VALUES (%s, %s, %s);",
                        (first_name.strip(), last_name.strip(), initials.strip().upper())
                    )
                    conn.commit()
                    cur.close(); conn.close()
                    st.success(f"Receptionist '{first_name.strip()} {last_name.strip()}' added.")
                    st.rerun()
                except Exception as e:
                    if "unique" in str(e).lower() or "duplicate" in str(e).lower():
                        st.error(f"Initials '{initials.strip().upper()}' are already in use.")
                    else:
                        st.error(f"Database error: {e}")

st.divider()

# ── List ───────────────────────────────────────────────────────────────────
show_inactive = st.checkbox("Show inactive")
recs = load_receptionists(show_inactive)

if not recs:
    st.info("No receptionists found.")
else:
    df = pd.DataFrame(recs, columns=["ID","First","Last","Initials","Active","Created At"])
    df["Active"] = df["Active"].map({True: "✅", False: "❌"})
    df["Created At"] = pd.to_datetime(df["Created At"]).dt.strftime("%Y-%m-%d")
    st.dataframe(df, use_container_width=True, hide_index=True)

    # ── Edit ──────────────────────────────────────────────────────────────
    st.divider()
    with st.expander("✏️ Edit a Receptionist"):
        rec_map = {f"{row[0]} – {row[3]} {row[1]} {row[2]}": row[0] for row in recs}
        sel = st.selectbox("Select receptionist", list(rec_map.keys()))
        if sel:
            rid = rec_map[sel]
            conn = get_connection()
            cur = conn.cursor()
            cur.execute("SELECT first_name, last_name, initials, is_active FROM receptionists WHERE id = %s;", (rid,))
            rec = cur.fetchone()
            cur.close(); conn.close()

            with st.form("edit_rec"):
                c1, c2, c3 = st.columns(3)
                nfn  = c1.text_input("First Name *", value=rec[0])
                nln  = c2.text_input("Last Name *",  value=rec[1])
                nini = c3.text_input("Initials *",   value=rec[2])
                n_active = st.checkbox("Active", value=rec[3])
                saved = st.form_submit_button("Save Changes")

                if saved:
                    errors = []
                    if not nfn.strip():
                        errors.append("**First Name** is required.")
                    if not nln.strip():
                        errors.append("**Last Name** is required.")
                    if not nini.strip():
                        errors.append("**Initials** are required.")
                    if errors:
                        for e in errors:
                            st.error(e)
                    else:
                        try:
                            conn = get_connection()
                            cur = conn.cursor()
                            cur.execute(
                                "UPDATE receptionists SET first_name=%s, last_name=%s, initials=%s, is_active=%s WHERE id=%s;",
                                (nfn.strip(), nln.strip(), nini.strip().upper(), n_active, rid)
                            )
                            conn.commit()
                            cur.close(); conn.close()
                            st.success("Receptionist updated.")
                            st.rerun()
                        except Exception as e:
                            if "unique" in str(e).lower() or "duplicate" in str(e).lower():
                                st.error(f"Initials '{nini.strip().upper()}' are already in use.")
                            else:
                                st.error(f"Database error: {e}")

    # ── Delete ────────────────────────────────────────────────────────────
    st.divider()
    with st.expander("🗑️ Delete a Receptionist"):
        rec_map2 = {f"{row[0]} – {row[3]} {row[1]} {row[2]}": row[0] for row in recs}
        sel_del = st.selectbox("Select receptionist to delete", list(rec_map2.keys()), key="del_rec")
        st.warning("⚠️ Deleting a receptionist may affect historical transaction records.")
        confirm = st.checkbox("I understand and want to permanently delete this receptionist.")
        if st.button("Delete Receptionist", type="primary", disabled=not confirm):
            try:
                conn = get_connection()
                cur = conn.cursor()
                cur.execute("DELETE FROM receptionists WHERE id = %s;", (rec_map2[sel_del],))
                conn.commit()
                cur.close(); conn.close()
                st.success("Receptionist deleted.")
                st.rerun()
            except Exception as e:
                st.error(f"Database error: {e}")
