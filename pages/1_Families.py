"""Manage Families – Create, Read, Update, Delete, Notes."""
import streamlit as st
import pandas as pd
from db import get_connection

st.set_page_config(page_title="Families", page_icon="🏠", layout="wide")
st.title("🏠 Families")

INCOME_BRACKETS = [
    "", "0–4,999", "5,000–9,999", "10,000–19,999",
    "20,000–29,999", "30,000–39,999", "40,000–49,999", "50,000+"
]


def load_receptionists():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT id, initials || ' – ' || first_name || ' ' || last_name FROM receptionists WHERE is_active = true ORDER BY initials;")
    rows = cur.fetchall()
    cur.close(); conn.close()
    return {label: rid for rid, label in rows}


def load_families(show_archived, search):
    conn = get_connection()
    cur = conn.cursor()
    q = """
        SELECT f.id, f.name, f.zip_code, f.income_bracket,
               f.is_test_mode, f.is_archived,
               COALESCE(f.last_review_at::text, '—') AS last_review,
               r.initials AS reviewed_by,
               f.created_at
        FROM families f
        LEFT JOIN receptionists r ON r.id = f.reviewed_by
        WHERE (%s OR f.is_archived = false)
          AND f.name ILIKE %s
        ORDER BY f.name;
    """
    cur.execute(q, (show_archived, f"%{search}%"))
    rows = cur.fetchall()
    cur.close(); conn.close()
    return rows


# ── Add Family ─────────────────────────────────────────────────────────────
with st.expander("➕ Add New Family", expanded=False):
    receptionists = load_receptionists()
    if not receptionists:
        st.warning("No active receptionists found. Add one on the Receptionists page first.")
    else:
        with st.form("add_family"):
            name = st.text_input("Family Name *", help="Usually the last name of the account holder")
            col1, col2 = st.columns(2)
            zip_code = col1.text_input("Zip Code")
            income = col2.selectbox("Household Income Bracket", INCOME_BRACKETS)
            is_test = st.checkbox("Test Mode (training/troubleshooting)")
            receptionist = st.selectbox("Receptionist *", list(receptionists.keys()))
            submitted = st.form_submit_button("Add Family")

            if submitted:
                errors = []
                if not name.strip():
                    errors.append("**Family Name** is required.")
                if zip_code and not zip_code.strip().isdigit():
                    errors.append("**Zip Code** must be numeric.")
                if errors:
                    for e in errors:
                        st.error(e)
                else:
                    try:
                        conn = get_connection()
                        cur = conn.cursor()
                        cur.execute(
                            """
                            INSERT INTO families (name, zip_code, income_bracket, is_test_mode, created_by)
                            VALUES (%s, %s, %s, %s, %s);
                            """,
                            (name.strip(), zip_code.strip() or None,
                             income or None, is_test, receptionists[receptionist])
                        )
                        conn.commit()
                        cur.close(); conn.close()
                        st.success(f"Family '{name.strip()}' added.")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Database error: {e}")

st.divider()

# ── Search & List ──────────────────────────────────────────────────────────
col_s, col_t = st.columns([3, 1])
search = col_s.text_input("Search families by name", "")
show_archived = col_t.checkbox("Show archived")

families = load_families(show_archived, search)

if not families:
    st.info("No families found.")
else:
    cols = ["ID", "Name", "Zip", "Income Bracket", "Test Mode", "Archived", "Last Review", "Reviewed By", "Created At"]
    df = pd.DataFrame(families, columns=cols)
    st.dataframe(df, use_container_width=True, hide_index=True)

    st.divider()
    # ── Edit ──────────────────────────────────────────────────────────────
    with st.expander("✏️ Edit a Family"):
        fam_map = {f"{row[0]} – {row[1]}": row[0] for row in families}
        selected = st.selectbox("Select family to edit", list(fam_map.keys()))
        if selected:
            fid = fam_map[selected]
            conn = get_connection()
            cur = conn.cursor()
            cur.execute("SELECT name, zip_code, income_bracket, is_test_mode, is_archived FROM families WHERE id = %s;", (fid,))
            fam = cur.fetchone()
            cur.close(); conn.close()

            receptionists = load_receptionists()
            with st.form("edit_family"):
                new_name = st.text_input("Family Name *", value=fam[0])
                c1, c2 = st.columns(2)
                new_zip = c1.text_input("Zip Code", value=fam[1] or "")
                income_idx = INCOME_BRACKETS.index(fam[2]) if fam[2] in INCOME_BRACKETS else 0
                new_income = c2.selectbox("Income Bracket", INCOME_BRACKETS, index=income_idx)
                new_test = st.checkbox("Test Mode", value=fam[3])
                new_archived = st.checkbox("Archived", value=fam[4])
                rec = st.selectbox("Updated by *", list(receptionists.keys()))
                saved = st.form_submit_button("Save Changes")

                if saved:
                    errors = []
                    if not new_name.strip():
                        errors.append("**Family Name** is required.")
                    if new_zip and not new_zip.strip().isdigit():
                        errors.append("**Zip Code** must be numeric.")
                    if errors:
                        for e in errors:
                            st.error(e)
                    else:
                        try:
                            conn = get_connection()
                            cur = conn.cursor()
                            cur.execute(
                                """
                                UPDATE families
                                SET name = %s, zip_code = %s, income_bracket = %s,
                                    is_test_mode = %s, is_archived = %s,
                                    updated_at = NOW(), updated_by = %s
                                WHERE id = %s;
                                """,
                                (new_name.strip(), new_zip.strip() or None,
                                 new_income or None, new_test, new_archived,
                                 receptionists[rec], fid)
                            )
                            conn.commit()
                            cur.close(); conn.close()
                            st.success("Family updated.")
                            st.rerun()
                        except Exception as e:
                            st.error(f"Database error: {e}")

    # ── Notes ─────────────────────────────────────────────────────────────
    st.divider()
    with st.expander("📝 Family Notes"):
        fam_map2 = {f"{row[0]} – {row[1]}": row[0] for row in families}
        sel_note_fam = st.selectbox("Select family for notes", list(fam_map2.keys()), key="note_fam")
        if sel_note_fam:
            fnid = fam_map2[sel_note_fam]

            # Show existing notes
            conn = get_connection()
            cur = conn.cursor()
            cur.execute(
                """
                SELECT fn.id, fn.note_text, fn.created_at, r.initials,
                       fn.is_archived
                FROM family_notes fn
                LEFT JOIN receptionists r ON r.id = fn.created_by
                WHERE fn.family_id = %s
                ORDER BY fn.created_at DESC;
                """,
                (fnid,)
            )
            notes = cur.fetchall()
            cur.close(); conn.close()

            if notes:
                for note in notes:
                    nid, text, ts, initials, archived = note
                    label = "~~ARCHIVED~~ " if archived else ""
                    with st.container(border=True):
                        st.markdown(f"{label}**{initials or '?'}** · {ts.strftime('%Y-%m-%d %H:%M')}")
                        st.write(text)
                        c1, c2 = st.columns(2)
                        if not archived:
                            if c1.button("Archive", key=f"arc_note_{nid}"):
                                conn = get_connection()
                                cur = conn.cursor()
                                cur.execute("UPDATE family_notes SET is_archived = true WHERE id = %s;", (nid,))
                                conn.commit()
                                cur.close(); conn.close()
                                st.rerun()
                        else:
                            if c1.button("Restore", key=f"restore_note_{nid}"):
                                conn = get_connection()
                                cur = conn.cursor()
                                cur.execute("UPDATE family_notes SET is_archived = false WHERE id = %s;", (nid,))
                                conn.commit()
                                cur.close(); conn.close()
                                st.rerun()
            else:
                st.info("No notes for this family.")

            # Add note
            receptionists = load_receptionists()
            with st.form("add_note"):
                note_text = st.text_area("New Note *")
                note_rec = st.selectbox("Receptionist *", list(receptionists.keys()), key="note_rec")
                add_note = st.form_submit_button("Add Note")
                if add_note:
                    if not note_text.strip():
                        st.error("**Note text** is required.")
                    else:
                        try:
                            conn = get_connection()
                            cur = conn.cursor()
                            cur.execute(
                                "INSERT INTO family_notes (family_id, note_text, created_by) VALUES (%s, %s, %s);",
                                (fnid, note_text.strip(), receptionists[note_rec])
                            )
                            conn.commit()
                            cur.close(); conn.close()
                            st.success("Note added.")
                            st.rerun()
                        except Exception as e:
                            st.error(f"Database error: {e}")

    # ── Delete ────────────────────────────────────────────────────────────
    st.divider()
    with st.expander("🗑️ Delete a Family"):
        fam_map3 = {f"{row[0]} – {row[1]}": row[0] for row in families}
        sel_del = st.selectbox("Select family to delete", list(fam_map3.keys()), key="del_fam")
        st.warning("⚠️ Deleting a family also deletes all associated adults, children, notes, and transactions.")
        confirm = st.checkbox("I understand and want to permanently delete this family.")
        if st.button("Delete Family", type="primary", disabled=not confirm):
            try:
                conn = get_connection()
                cur = conn.cursor()
                cur.execute("DELETE FROM families WHERE id = %s;", (fam_map3[sel_del],))
                conn.commit()
                cur.close(); conn.close()
                st.success("Family deleted.")
                st.rerun()
            except Exception as e:
                st.error(f"Database error: {e}")
