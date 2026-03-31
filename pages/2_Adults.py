"""Manage Adults – primary and alternate caregivers."""
import streamlit as st
import pandas as pd
from db import get_connection

st.set_page_config(page_title="Adults", page_icon="👤", layout="wide")
st.title("👤 Adults")

SEX_OPTIONS       = ["", "Male", "Female", "Non-binary", "Other/Not Specified"]
RELATION_OPTIONS  = ["", "Mother", "Father", "Grandmother", "Grandfather", "Aunt", "Uncle", "Friend", "Caseworker", "Other"]
LANGUAGE_OPTIONS  = ["", "English", "Spanish", "Arabic", "Russian", "Vietnamese", "Somali", "Other"]
ETHNICITY_OPTIONS = ["", "African-American", "Asian", "Caucasian", "Eastern European",
                     "Hispanic", "Middle Eastern", "Native American/Indigenous",
                     "Pacific Islander", "Multiethnic/Multiracial", "Other/Not Identified"]
ID_TYPE_OPTIONS   = ["", "Driver's License", "State ID", "Student ID", "Tribal ID",
                     "Passport", "Birth Certificate", "Government Paperwork", "Other"]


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


def load_adults(family_id, show_archived, search):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT a.id, a.first_name, a.last_name,
               CASE WHEN a.is_primary THEN 'Primary' ELSE 'Alternate' END AS role,
               CASE WHEN a.is_authorized THEN '✅' ELSE '🚫' END AS authorized,
               a.primary_phone, a.relation_to_family, a.ethnicity, a.is_archived
        FROM adults a
        WHERE a.family_id = %s
          AND (%s OR a.is_archived = false)
          AND (a.first_name ILIKE %s OR a.last_name ILIKE %s)
        ORDER BY a.is_primary DESC, a.last_name;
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

selected_family_label = st.selectbox("Select Family", list(families.keys()))
family_id = families[selected_family_label]

# ── Add Adult ──────────────────────────────────────────────────────────────
with st.expander("➕ Add Adult to This Family", expanded=False):
    receptionists = load_receptionists()
    with st.form("add_adult"):
        st.markdown("**Basic Info**")
        c1, c2 = st.columns(2)
        first_name = c1.text_input("First Name *")
        last_name  = c2.text_input("Last Name *")

        c3, c4 = st.columns(2)
        is_primary = c3.checkbox("Primary Adult")
        is_authorized = c4.checkbox("Authorized to pick up", value=True)

        relation = st.selectbox("Relationship to Family", RELATION_OPTIONS)

        st.markdown("**Primary Adult Fields** *(only required for primary adults)*")
        c5, c6 = st.columns(2)
        sex          = c5.selectbox("Sex", SEX_OPTIONS)
        dob          = c6.date_input("Date of Birth", value=None)
        c7, c8 = st.columns(2)
        phone        = c7.text_input("Phone Number")
        id_type      = c8.selectbox("Photo ID Type", ID_TYPE_OPTIONS)
        c9, c10 = st.columns(2)
        language     = c9.selectbox("Language", LANGUAGE_OPTIONS)
        ethnicity    = c10.selectbox("Ethnicity", ETHNICITY_OPTIONS)

        rec = st.selectbox("Receptionist *", list(receptionists.keys()))
        submitted = st.form_submit_button("Add Adult")

        if submitted:
            errors = []
            if not first_name.strip():
                errors.append("**First Name** is required.")
            if not last_name.strip():
                errors.append("**Last Name** is required.")
            if phone and not phone.strip().replace("-", "").replace("(", "").replace(")", "").replace(" ", "").isdigit():
                errors.append("**Phone Number** must contain only digits and formatting characters.")
            if errors:
                for e in errors:
                    st.error(e)
            else:
                try:
                    conn = get_connection()
                    cur = conn.cursor()
                    cur.execute(
                        """
                        INSERT INTO adults
                          (family_id, first_name, last_name, is_primary, is_authorized,
                           sex, relation_to_family, primary_phone, language, ethnicity,
                           date_of_birth, id_type, created_by)
                        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s);
                        """,
                        (family_id, first_name.strip(), last_name.strip(),
                         is_primary, is_authorized,
                         sex or None, relation or None,
                         phone.strip() or None, language or None, ethnicity or None,
                         dob, id_type or None, receptionists[rec])
                    )
                    conn.commit()
                    cur.close(); conn.close()
                    st.success(f"Adult '{first_name.strip()} {last_name.strip()}' added.")
                    st.rerun()
                except Exception as e:
                    st.error(f"Database error: {e}")

st.divider()

# ── Search & List ──────────────────────────────────────────────────────────
c_s, c_a = st.columns([3, 1])
search      = c_s.text_input("Search adults by name", "")
show_arch   = c_a.checkbox("Show archived")

adults = load_adults(family_id, show_arch, search)

if not adults:
    st.info("No adults found for this family.")
else:
    cols = ["ID", "First", "Last", "Role", "Authorized", "Phone", "Relation", "Ethnicity", "Archived"]
    df = pd.DataFrame(adults, columns=cols)
    st.dataframe(df, use_container_width=True, hide_index=True)

    # ── Edit ──────────────────────────────────────────────────────────────
    st.divider()
    with st.expander("✏️ Edit an Adult"):
        adult_map = {f"{row[0]} – {row[1]} {row[2]}": row[0] for row in adults}
        sel_adult = st.selectbox("Select adult to edit", list(adult_map.keys()))
        if sel_adult:
            aid = adult_map[sel_adult]
            conn = get_connection()
            cur = conn.cursor()
            cur.execute(
                """
                SELECT first_name, last_name, is_primary, is_authorized, is_archived,
                       sex, relation_to_family, primary_phone, language, ethnicity,
                       date_of_birth, id_type
                FROM adults WHERE id = %s;
                """,
                (aid,)
            )
            adult = cur.fetchone()
            cur.close(); conn.close()

            receptionists = load_receptionists()
            with st.form("edit_adult"):
                c1, c2 = st.columns(2)
                nfn = c1.text_input("First Name *", value=adult[0])
                nln = c2.text_input("Last Name *",  value=adult[1])
                c3, c4 = st.columns(2)
                n_primary = c3.checkbox("Primary Adult", value=adult[2])
                n_auth    = c4.checkbox("Authorized",    value=adult[3])
                n_arch    = st.checkbox("Archived", value=adult[4])

                n_rel   = st.selectbox("Relation", RELATION_OPTIONS,
                                       index=RELATION_OPTIONS.index(adult[6]) if adult[6] in RELATION_OPTIONS else 0)
                c5, c6 = st.columns(2)
                n_sex   = c5.selectbox("Sex", SEX_OPTIONS,
                                       index=SEX_OPTIONS.index(adult[5]) if adult[5] in SEX_OPTIONS else 0)
                n_dob   = c6.date_input("Date of Birth", value=adult[10])
                c7, c8 = st.columns(2)
                n_phone = c7.text_input("Phone", value=adult[7] or "")
                n_idtype = c8.selectbox("Photo ID Type", ID_TYPE_OPTIONS,
                                        index=ID_TYPE_OPTIONS.index(adult[11]) if adult[11] in ID_TYPE_OPTIONS else 0)
                c9, c10 = st.columns(2)
                n_lang  = c9.selectbox("Language", LANGUAGE_OPTIONS,
                                       index=LANGUAGE_OPTIONS.index(adult[8]) if adult[8] in LANGUAGE_OPTIONS else 0)
                n_eth   = c10.selectbox("Ethnicity", ETHNICITY_OPTIONS,
                                        index=ETHNICITY_OPTIONS.index(adult[9]) if adult[9] in ETHNICITY_OPTIONS else 0)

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
                                UPDATE adults
                                SET first_name = %s, last_name = %s,
                                    is_primary = %s, is_authorized = %s, is_archived = %s,
                                    sex = %s, relation_to_family = %s, primary_phone = %s,
                                    language = %s, ethnicity = %s,
                                    date_of_birth = %s, id_type = %s,
                                    updated_at = NOW(), updated_by = %s
                                WHERE id = %s;
                                """,
                                (nfn.strip(), nln.strip(),
                                 n_primary, n_auth, n_arch,
                                 n_sex or None, n_rel or None,
                                 n_phone.strip() or None, n_lang or None, n_eth or None,
                                 n_dob, n_idtype or None,
                                 receptionists[n_rec], aid)
                            )
                            conn.commit()
                            cur.close(); conn.close()
                            st.success("Adult updated.")
                            st.rerun()
                        except Exception as e:
                            st.error(f"Database error: {e}")

    # ── Delete ────────────────────────────────────────────────────────────
    st.divider()
    with st.expander("🗑️ Delete an Adult"):
        adult_map2 = {f"{row[0]} – {row[1]} {row[2]}": row[0] for row in adults}
        sel_del = st.selectbox("Select adult to delete", list(adult_map2.keys()), key="del_adult")
        st.warning("⚠️ This will permanently delete the adult and all their associated transactions.")
        confirm = st.checkbox("I understand and want to permanently delete this adult.")
        if st.button("Delete Adult", type="primary", disabled=not confirm):
            try:
                conn = get_connection()
                cur = conn.cursor()
                cur.execute("DELETE FROM adults WHERE id = %s;", (adult_map2[sel_del],))
                conn.commit()
                cur.close(); conn.close()
                st.success("Adult deleted.")
                st.rerun()
            except Exception as e:
                st.error(f"Database error: {e}")
