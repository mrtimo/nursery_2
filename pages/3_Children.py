"""Manage Children – create, read, update, delete."""
import streamlit as st
import pandas as pd
from datetime import date
from db import get_connection

st.set_page_config(page_title="Children", page_icon="🧒", layout="wide")
st.title("🧒 Children")

SEX_OPTIONS       = ["", "Male", "Female", "Non-binary", "Other/Not Specified"]
ETHNICITY_OPTIONS = ["", "African-American", "Asian", "Caucasian", "Eastern European",
                     "Hispanic", "Middle Eastern", "Native American/Indigenous",
                     "Pacific Islander", "Multiethnic/Multiracial", "Other/Not Identified"]
DOC_TYPE_OPTIONS  = ["", "Birth Certificate", "Passport", "Health Insurance Card",
                     "After-visit Summary", "Government Paperwork", "Other"]


def age_category(dob):
    today = date.today()
    months = (today.year - dob.year) * 12 + today.month - dob.month
    if months < 12:
        return "🔵 Infant (0–12 mo)"
    years = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
    if years < 4:
        return "🟢 Child (1–4 yrs)"
    return "🔴 Graduate (4+)"


def load_families():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT id, name FROM families WHERE is_archived = false ORDER BY name;")
    rows = cur.fetchall()
    cur.close(); conn.close()
    return {f"{fid} – {name}": fid for fid, name in rows}


def load_receptionists():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT id, initials || ' – ' || first_name || ' ' || last_name FROM receptionists WHERE is_active = true ORDER BY initials;")
    rows = cur.fetchall()
    cur.close(); conn.close()
    return {label: rid for rid, label in rows}


def load_children(family_id, show_archived, search):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT c.id, c.first_name, c.last_name, c.date_of_birth,
               c.sex, c.doc_type, c.has_dr_note, c.ethnicity, c.is_archived
        FROM children c
        WHERE c.family_id = %s
          AND (%s OR c.is_archived = false)
          AND (c.first_name ILIKE %s OR c.last_name ILIKE %s)
        ORDER BY c.last_name, c.first_name;
        """,
        (family_id, show_archived, f"%{search}%", f"%{search}%")
    )
    rows = cur.fetchall()
    cur.close(); conn.close()
    return rows


# ── Select family ──────────────────────────────────────────────────────────
families = load_families()
if not families:
    st.info("No families found. Please add a family first.")
    st.stop()

selected_fam = st.selectbox("Select Family", list(families.keys()))
family_id = families[selected_fam]

# ── Add Child ──────────────────────────────────────────────────────────────
with st.expander("➕ Add Child to This Family", expanded=False):
    receptionists = load_receptionists()
    with st.form("add_child"):
        c1, c2 = st.columns(2)
        first_name = c1.text_input("First Name *")
        last_name  = c2.text_input("Last Name *")
        c3, c4 = st.columns(2)
        sex    = c3.selectbox("Sex", SEX_OPTIONS)
        dob    = c4.date_input("Date of Birth *", value=None, min_value=date(2000, 1, 1), max_value=date.today())
        c5, c6 = st.columns(2)
        doc_type   = c5.selectbox("DOB Documentation Type", DOC_TYPE_OPTIONS)
        ethnicity  = c6.selectbox("Ethnicity", ETHNICITY_OPTIONS)
        has_dr_note = st.checkbox("Has Doctor's Note (age exemption)")
        rec = st.selectbox("Receptionist *", list(receptionists.keys()))
        submitted = st.form_submit_button("Add Child")

        if submitted:
            errors = []
            if not first_name.strip():
                errors.append("**First Name** is required.")
            if not last_name.strip():
                errors.append("**Last Name** is required.")
            if dob is None:
                errors.append("**Date of Birth** is required.")
            if errors:
                for e in errors:
                    st.error(e)
            else:
                try:
                    conn = get_connection()
                    cur = conn.cursor()
                    cur.execute(
                        """
                        INSERT INTO children
                          (family_id, first_name, last_name, sex, date_of_birth,
                           doc_type, has_dr_note, ethnicity, created_by)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s);
                        """,
                        (family_id, first_name.strip(), last_name.strip(),
                         sex or None, dob,
                         doc_type or None, has_dr_note, ethnicity or None,
                         receptionists[rec])
                    )
                    conn.commit()
                    cur.close(); conn.close()
                    st.success(f"Child '{first_name.strip()} {last_name.strip()}' added.")
                    st.rerun()
                except Exception as e:
                    st.error(f"Database error: {e}")

st.divider()

# ── Search & List ──────────────────────────────────────────────────────────
c_s, c_a = st.columns([3, 1])
search    = c_s.text_input("Search children by name", "")
show_arch = c_a.checkbox("Show archived")

children = load_children(family_id, show_arch, search)

if not children:
    st.info("No children found for this family.")
else:
    display_rows = []
    for row in children:
        cid, fn, ln, dob, sex, doc, dr, eth, arch = row
        age_cat = age_category(dob) if dob else "—"
        display_rows.append((cid, fn, ln, str(dob), age_cat, sex, doc,
                              "✅" if dr else "—", eth, "Yes" if arch else "No"))

    cols = ["ID", "First", "Last", "DOB", "Age Category", "Sex", "Doc Type", "Dr Note", "Ethnicity", "Archived"]
    df = pd.DataFrame(display_rows, columns=cols)
    st.dataframe(df, use_container_width=True, hide_index=True)

    # ── Eligibility callouts ───────────────────────────────────────────────
    for row in children:
        cid, fn, ln, dob, *_ = row
        if dob:
            years = (date.today() - dob).days // 365
            if years >= 4 and not row[6]:  # no dr note
                st.warning(f"⚠️ {fn} {ln} is over 4 and has no doctor's note on file.")
            dob_doc = row[5]
            if not dob_doc:
                st.info(f"ℹ️ {fn} {ln} is missing DOB documentation — please collect at next visit.")

    # ── Edit ──────────────────────────────────────────────────────────────
    st.divider()
    with st.expander("✏️ Edit a Child"):
        child_map = {f"{row[0]} – {row[1]} {row[2]}": row[0] for row in children}
        sel_child = st.selectbox("Select child to edit", list(child_map.keys()))
        if sel_child:
            cid = child_map[sel_child]
            conn = get_connection()
            cur = conn.cursor()
            cur.execute(
                "SELECT first_name, last_name, sex, date_of_birth, doc_type, has_dr_note, ethnicity, is_archived FROM children WHERE id = %s;",
                (cid,)
            )
            child = cur.fetchone()
            cur.close(); conn.close()

            receptionists = load_receptionists()
            with st.form("edit_child"):
                c1, c2 = st.columns(2)
                nfn = c1.text_input("First Name *", value=child[0])
                nln = c2.text_input("Last Name *",  value=child[1])
                c3, c4 = st.columns(2)
                n_sex = c3.selectbox("Sex", SEX_OPTIONS,
                                     index=SEX_OPTIONS.index(child[2]) if child[2] in SEX_OPTIONS else 0)
                n_dob = c4.date_input("Date of Birth *", value=child[3])
                c5, c6 = st.columns(2)
                n_doc = c5.selectbox("DOB Documentation", DOC_TYPE_OPTIONS,
                                     index=DOC_TYPE_OPTIONS.index(child[4]) if child[4] in DOC_TYPE_OPTIONS else 0)
                n_eth = c6.selectbox("Ethnicity", ETHNICITY_OPTIONS,
                                     index=ETHNICITY_OPTIONS.index(child[6]) if child[6] in ETHNICITY_OPTIONS else 0)
                n_dr_note = st.checkbox("Has Doctor's Note", value=child[5])
                n_arch    = st.checkbox("Archived", value=child[7])
                n_rec = st.selectbox("Updated by *", list(receptionists.keys()))
                saved = st.form_submit_button("Save Changes")

                if saved:
                    errors = []
                    if not nfn.strip():
                        errors.append("**First Name** is required.")
                    if not nln.strip():
                        errors.append("**Last Name** is required.")
                    if errors:
                        for e in errors:
                            st.error(e)
                    else:
                        try:
                            conn = get_connection()
                            cur = conn.cursor()
                            cur.execute(
                                """
                                UPDATE children
                                SET first_name = %s, last_name = %s, sex = %s,
                                    date_of_birth = %s, doc_type = %s,
                                    has_dr_note = %s, ethnicity = %s,
                                    is_archived = %s,
                                    updated_at = NOW(), updated_by = %s
                                WHERE id = %s;
                                """,
                                (nfn.strip(), nln.strip(), n_sex or None,
                                 n_dob, n_doc or None,
                                 n_dr_note, n_eth or None, n_arch,
                                 receptionists[n_rec], cid)
                            )
                            conn.commit()
                            cur.close(); conn.close()
                            st.success("Child updated.")
                            st.rerun()
                        except Exception as e:
                            st.error(f"Database error: {e}")

    # ── Delete ────────────────────────────────────────────────────────────
    st.divider()
    with st.expander("🗑️ Delete a Child"):
        child_map2 = {f"{row[0]} – {row[1]} {row[2]}": row[0] for row in children}
        sel_del = st.selectbox("Select child to delete", list(child_map2.keys()), key="del_child")
        st.warning("⚠️ This will permanently delete the child and all their transactions.")
        confirm = st.checkbox("I understand and want to permanently delete this child.")
        if st.button("Delete Child", type="primary", disabled=not confirm):
            try:
                conn = get_connection()
                cur = conn.cursor()
                cur.execute("DELETE FROM children WHERE id = %s;", (child_map2[sel_del],))
                conn.commit()
                cur.close(); conn.close()
                st.success("Child deleted.")
                st.rerun()
            except Exception as e:
                st.error(f"Database error: {e}")
