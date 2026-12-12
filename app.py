import csv
import hashlib
import html
import io
import json
import os
from datetime import datetime
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

ROOT = Path(__file__).parent
load_dotenv(ROOT / ".env")

from extractor import extract_bill, usd_cost_to_eur

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
USD_TO_EUR = float(os.getenv("USD_TO_EUR", "0.92"))
INPUT_RATE = float(os.getenv("INPUT_PRICE_PER_MILLION", "0.30"))
OUTPUT_RATE = float(os.getenv("OUTPUT_PRICE_PER_MILLION", "2.50"))


HISTORY_PATH = ROOT / "results" / "history.jsonl"


def validate_form_fields(full_name, address, postal_code, city, supply_number):
    """Lightweight checks; do not enforce one provider-specific supply-number format."""
    issues = []
    if len(full_name.strip()) < 4 or not any(ch.isalpha() for ch in full_name):
        issues.append("Ελέγξτε το ονοματεπώνυμο.")
    if len(address.strip()) < 3 or not any(ch.isdigit() for ch in address):
        issues.append("Η διεύθυνση συνήθως πρέπει να περιλαμβάνει οδό και αριθμό.")
    postal_digits = "".join(ch for ch in postal_code if ch.isdigit())
    if len(postal_digits) != 5:
        issues.append("Ο ελληνικός ταχυδρομικός κώδικας πρέπει να περιλαμβάνει 5 ψηφία.")
    if len(city.strip()) < 2:
        issues.append("Ελέγξτε την πόλη / περιοχή.")
    supply_digits = "".join(ch for ch in supply_number if ch.isdigit())
    if len(supply_digits) < 8:
        issues.append("Ο αριθμός παροχής φαίνεται σύντομος. Ελέγξτε τον στο πρωτότυπο.")
    return issues


def append_history_entry(entry):
    """Persist only non-personal audit metadata; never store extracted customer fields."""
    HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    with HISTORY_PATH.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def read_history():
    if not HISTORY_PATH.exists():
        return []
    entries = []
    for line in HISTORY_PATH.read_text(encoding="utf-8").splitlines():
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return entries[-100:]


def history_csv(entries):
    buffer = io.StringIO()
    columns = [
        "timestamp", "filename", "provider", "status",
        "response_time_seconds", "input_tokens", "output_tokens",
        "free_tier_actual_cost_usd", "paid_tier_equivalent_cost_usd",
    ]
    writer = csv.DictWriter(buffer, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(entries)
    return buffer.getvalue().encode("utf-8-sig")

st.set_page_config(
    page_title="Electricity Bill Extractor",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown("""
<style>
    :root { --eb-accent: #e6b84a; --eb-muted: #9aa4b2; }
    .block-container { max-width: 1180px; padding-top: 2rem; padding-bottom: 3rem; }
    [data-testid="stHeader"] { background: transparent; }
    .hero {
        padding: 1.65rem 1.8rem; border-radius: 22px; margin-bottom: 1.1rem;
        background: linear-gradient(120deg, rgba(230,184,74,.18), rgba(61,91,130,.20));
        border: 1px solid rgba(230,184,74,.25);
    }
    .hero-kicker { color: var(--eb-accent); font-size: .78rem; font-weight: 750;
        letter-spacing: .13em; text-transform: uppercase; margin-bottom: .45rem; }
    .hero h1 { margin: 0; font-size: clamp(2rem, 4vw, 3rem); line-height: 1.1; }
    .hero p { color: var(--eb-muted); margin: .65rem 0 0 0; font-size: 1.02rem; }
    .section-label { color: var(--eb-accent); font-size: .76rem; font-weight: 750;
        letter-spacing: .12em; text-transform: uppercase; margin: .35rem 0 .45rem 0; }
    .metric-card {
        border: 1px solid rgba(140,150,165,.25); border-radius: 15px;
        padding: .9rem 1rem; min-height: 95px;
        background: rgba(130,140,155,.055);
    }
    .metric-label { color: var(--eb-muted); font-size: .78rem; margin-bottom: .3rem; }
    .metric-value { font-size: 1.38rem; font-weight: 750; line-height: 1.2; }
    .small-note { color: var(--eb-muted); font-size: .82rem; }
    .step-pill {
        display: inline-block; border: 1px solid rgba(230,184,74,.35);
        background: rgba(230,184,74,.10); color: var(--eb-accent);
        border-radius: 999px; padding: .28rem .7rem; font-size: .78rem; font-weight: 700;
    }
    div[data-testid="stFileUploader"] {
        border: 1px dashed rgba(230,184,74,.55); border-radius: 16px;
        padding: .55rem; background: rgba(130,140,155,.035);
    }
    div.stButton > button, div.stFormSubmitButton > button {
        border-radius: 11px; font-weight: 700; min-height: 2.8rem;
    }
    div[data-testid="stTextInput"] input { border-radius: 10px; }
    div[data-testid="stExpander"] { border-radius: 12px; }
    .footer-note { color: var(--eb-muted); font-size: .78rem; text-align: center;
        padding-top: 1.4rem; }
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div class="hero">
  <div class="hero-kicker">AI document processing · Demo</div>
  <h1>⚡ Electricity Bill Extractor</h1>
  <p>Αυτόματη ανάγνωση λογαριασμών ρεύματος και εξαγωγή στοιχείων παροχής με Google Gemini.</p>
</div>
""", unsafe_allow_html=True)

# Keep the prototype's limitations visible and explicit.
notice_col, privacy_col = st.columns([1.2, 1])
with notice_col:
    st.info("**Ανθρώπινος έλεγχος:** Τα στοιχεία είναι προσχέδιο. Ελέγξτε τα με τον πρωτότυπο λογαριασμό πριν από οποιαδήποτε σύμβαση.")
with privacy_col:
    st.warning("**Δεδομένα:** Η δωρεάν βαθμίδα Gemini μπορεί να χρησιμοποιεί δεδομένα για βελτίωση υπηρεσιών. Χρησιμοποιείτε μόνο πλασματικά ή εγκεκριμένα δείγματα.")

st.markdown('<div class="section-label">01 · Ανέβασμα εγγράφου</div>', unsafe_allow_html=True)
left, right = st.columns([1.55, 1], gap="large")

with left:
    uploaded = st.file_uploader(
        "Επιλέξτε λογαριασμό ρεύματος",
        type=["pdf", "jpg", "jpeg", "png"],
        help="Υποστηρίζονται PDF, JPG και PNG έως 20 MB.",
        label_visibility="collapsed",
    )
    if uploaded:
        st.caption(f"📄 **{uploaded.name}**  ·  {uploaded.size / 1024:.1f} KB")
    else:
        st.caption("Σύρετε εδώ ένα PDF ή μια εικόνα ή επιλέξτε αρχείο από τον υπολογιστή σας.")

with right:
    st.markdown("""
    <div class="metric-card">
      <div class="metric-label">Υποστηριζόμενα αρχεία</div>
      <div class="metric-value">PDF · JPG · PNG</div>
      <div class="small-note">Μέγιστο μέγεθος: 20 MB</div>
    </div>
    """, unsafe_allow_html=True)

if uploaded and uploaded.size > 20 * 1024 * 1024:
    st.error("Το αρχείο ξεπερνά το όριο των 20 MB.")
    st.stop()

if uploaded:
    file_bytes = uploaded.getvalue()
    file_signature = hashlib.sha256(file_bytes).hexdigest()
    if st.session_state.get("current_file_signature") != file_signature:
        st.session_state["current_file_signature"] = file_signature
        st.session_state.pop("extraction", None)
        st.session_state.pop("confirmed_data", None)
        st.session_state.pop("history_saved_for_signature", None)
        st.session_state["source_name"] = uploaded.name

    if st.button("✨  Ανάλυση λογαριασμού", type="primary", use_container_width=True):
        if not os.getenv("GEMINI_API_KEY"):
            st.error("Δεν βρέθηκε GEMINI_API_KEY. Συμπληρώστε το στο αρχείο .env και επανεκκινήστε την εφαρμογή.")
        else:
            try:
                with st.spinner("Το Gemini διαβάζει τον λογαριασμό και εντοπίζει τα στοιχεία παροχής..."):
                    result = extract_bill(file_bytes, uploaded.name, MODEL)
                st.session_state["extraction"] = result
                st.session_state.pop("confirmed_data", None)
                st.success("Η ανάλυση ολοκληρώθηκε. Ελέγξτε προσεκτικά τα πεδία παρακάτω.")
            except Exception as exc:
                st.error(f"Αποτυχία εξαγωγής: {exc}")

result = st.session_state.get("extraction")

if result:
    data = result["data"]
    usage = result["usage"]
    input_tokens = int(usage.get("input_tokens", 0))
    output_tokens = int(usage.get("output_tokens", 0))
    paid_cost_usd = (input_tokens * INPUT_RATE + output_tokens * OUTPUT_RATE) / 1_000_000
    paid_cost_eur = usd_cost_to_eur(paid_cost_usd, USD_TO_EUR)

    st.divider()
    st.markdown('<div class="section-label">02 · Έλεγχος και διόρθωση</div>', unsafe_allow_html=True)
    recognized_provider = html.escape(str(data.get("provider") or "Δεν αναγνωρίστηκε"))
    st.markdown(f'<span class="step-pill">Πάροχος που αναγνώρισε το AI: {recognized_provider}</span>', unsafe_allow_html=True)
    st.caption("Επιβεβαιώστε ότι η διεύθυνση αφορά την παροχή/τον μετρητή και όχι διαφορετική διεύθυνση αλληλογραφίας.")

    suffix = st.session_state.get("current_file_signature", "default")[:10]
    with st.form(f"review_form_{suffix}", border=True):
        c1, c2 = st.columns(2, gap="large")
        with c1:
            full_name = st.text_input(
                "Ονοματεπώνυμο δικαιούχου",
                value=data.get("full_name") or "",
                key=f"name_{suffix}",
            )
            address = st.text_input(
                "Διεύθυνση παροχής · οδός και αριθμός",
                value=data.get("street_address") or "",
                key=f"address_{suffix}",
            )
            postal_code = st.text_input(
                "Ταχυδρομικός κώδικας",
                value=data.get("postal_code") or "",
                key=f"postal_{suffix}",
            )
        with c2:
            city = st.text_input(
                "Πόλη / Περιοχή παροχής",
                value=data.get("city_or_area") or "",
                key=f"city_{suffix}",
            )
            supply_number = st.text_input(
                "Αριθμός παροχής",
                value=data.get("supply_number") or "",
                key=f"supply_{suffix}",
            )
            provider = st.text_input(
                "Πάροχος",
                value=data.get("provider") or "",
                key=f"provider_{suffix}",
                help="Μπορείτε να διορθώσετε τον πάροχο που αναγνώρισε το AI.",
            )
            st.markdown('<div class="small-note">Ο αριθμός παροχής διατηρείται ως κείμενο, ώστε να μη χαθούν παύλες, κενά ή αρχικά μηδενικά.</div>', unsafe_allow_html=True)
        confirmed = st.checkbox(
            "Έλεγξα τα στοιχεία με το πρωτότυπο έγγραφο.",
            key=f"confirm_{suffix}",
        )
        submitted = st.form_submit_button(
            "✓  Επιβεβαίωση στοιχείων",
            type="primary",
            use_container_width=True,
        )

    if submitted:
        # A previous successful confirmation must not survive a new invalid submission.
        st.session_state.pop("confirmed_data", None)
        if not confirmed:
            st.warning("Απαιτείται επιβεβαίωση ελέγχου πριν από την υποβολή.")
        elif not all([full_name.strip(), address.strip(), postal_code.strip(), city.strip(), supply_number.strip()]):
            st.warning("Συμπληρώστε όλα τα πεδία πριν από την υποβολή.")
        else:
            validation_issues = validate_form_fields(full_name, address, postal_code, city, supply_number)
            if validation_issues:
                st.warning("Πριν από την επιβεβαίωση, ελέγξτε τα παρακάτω:")
                for issue in validation_issues:
                    st.write(f"• {issue}")
            else:
                st.session_state["confirmed_data"] = {
                    "full_name": full_name.strip(),
                    "street_address": address.strip(),
                    "postal_code": postal_code.strip(),
                    "city_or_area": city.strip(),
                    "supply_number": supply_number.strip(),
                    "provider": provider.strip() or None,
                }

    confirmed_data = st.session_state.get("confirmed_data")
    if confirmed_data:
        st.success("Τα στοιχεία επιβεβαιώθηκαν. Η demo υποβολή ολοκληρώθηκε — δεν δημιουργείται πραγματική σύμβαση.")
        current_signature = st.session_state.get("current_file_signature", "")
        if current_signature and st.session_state.get("history_saved_for_signature") != current_signature:
            history_entry = {
                "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
                "filename": st.session_state.get("source_name", uploaded.name),
                "provider": confirmed_data.get("provider") or "Άγνωστος",
                "status": "confirmed_demo",
                "response_time_seconds": result["response_time_seconds"],
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "free_tier_actual_cost_usd": result.get("cost_usd", 0.0),
                "paid_tier_equivalent_cost_usd": round(paid_cost_usd, 10),
                "file_sha256": current_signature,
            }
            append_history_entry(history_entry)
            st.session_state["history_saved_for_signature"] = current_signature
        st.download_button(
            "⬇  Λήψη επιβεβαιωμένων στοιχείων JSON",
            data=json.dumps(confirmed_data, ensure_ascii=False, indent=2),
            file_name="confirmed_bill.json",
            mime="application/json",
            use_container_width=True,
        )
        with st.expander("Προβολή επιβεβαιωμένου JSON"):
            st.json(confirmed_data)

    notes = data.get("field_notes") or []
    if notes:
        with st.expander("Σημειώσεις AI / πεδία που χρειάζονται προσοχή"):
            for note in notes:
                st.write(f"• {note}")

    st.divider()
    st.markdown('<div class="section-label">03 · Μετρήσεις API</div>', unsafe_allow_html=True)
    m1, m2, m3, m4 = st.columns(4)
    metrics = [
        (m1, "Χρόνος απόκρισης", f'{result["response_time_seconds"]:.4f} s'),
        (m2, "Input tokens", f"{input_tokens:,}"),
        (m3, "Output tokens", f"{output_tokens:,}"),
        (m4, "Free Tier κόστος", "$0.00*"),
    ]
    for col, label, value in metrics:
        with col:
            st.markdown(
                f'<div class="metric-card"><div class="metric-label">{label}</div><div class="metric-value">{value}</div></div>',
                unsafe_allow_html=True,
            )

    with st.expander("Αναλυτικά τεχνικά στοιχεία και υπολογισμός κόστους"):
        st.write({
            "model": result["model"],
            "response_time_seconds": result["response_time_seconds"],
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "free_tier_actual_cost_usd": result["cost_usd"],
            "free_tier_actual_cost_eur": 0.0,
            "paid_tier_equivalent_cost_usd": round(paid_cost_usd, 10),
            "paid_tier_equivalent_cost_eur": paid_cost_eur,
            "input_rate_usd_per_million": INPUT_RATE,
            "output_rate_usd_per_million": OUTPUT_RATE,
            "usd_to_eur_assumption": USD_TO_EUR,
        })
        st.code(
            f"(({input_tokens} × {INPUT_RATE}) + ({output_tokens} × {OUTPUT_RATE})) / 1,000,000"
            f" = ${paid_cost_usd:.10f}\n"
            f"${paid_cost_usd:.10f} × {USD_TO_EUR} = €{paid_cost_eur:.10f}",
            language="text",
        )
        st.caption("*Μηδενική πραγματική χρέωση μόνο εφόσον το αίτημα παραμένει επιλέξιμο και εντός των ορίων Free Tier. Το paid-tier equivalent είναι συγκριτικός υπολογισμός με τις τιμές που έχουν οριστεί στο .env.")

    with st.expander("Αρχικό αποτέλεσμα AI (JSON)"):
        st.json(data)

else:
    st.divider()
    st.markdown('<div class="section-label">Πώς λειτουργεί</div>', unsafe_allow_html=True)
    a, b, c = st.columns(3)
    with a:
        st.markdown("**1 · Ανέβασμα**")
        st.caption("Επιλέξτε λογαριασμό σε PDF ή εικόνα.")
    with b:
        st.markdown("**2 · AI εξαγωγή**")
        st.caption("Το Gemini εντοπίζει τα στοιχεία της παροχής.")
    with c:
        st.markdown("**3 · Ανθρώπινη επιβεβαίωση**")
        st.caption("Ελέγξτε, διορθώστε και κατεβάστε το JSON.")


st.divider()
st.markdown('<div class="section-label">04 · Ιστορικό αναλύσεων</div>', unsafe_allow_html=True)
history_entries = read_history()
if history_entries:
    st.caption("Αποθηκεύονται μόνο τεχνικά μεταδεδομένα και όχι ονοματεπώνυμα, διευθύνσεις ή αριθμοί παροχής.")
    display_entries = list(reversed(history_entries))
    st.dataframe(
        [
            {
                "Ημερομηνία": item.get("timestamp", ""),
                "Αρχείο": item.get("filename", ""),
                "Πάροχος": item.get("provider", ""),
                "Κατάσταση": "Επιβεβαιώθηκε" if item.get("status") == "confirmed_demo" else item.get("status", ""),
                "Χρόνος (s)": item.get("response_time_seconds", 0),
                "Input": item.get("input_tokens", 0),
                "Output": item.get("output_tokens", 0),
            }
            for item in display_entries
        ],
        use_container_width=True,
        hide_index=True,
    )
    st.download_button(
        "⬇  Εξαγωγή ιστορικού CSV",
        data=history_csv(display_entries),
        file_name="analysis_history.csv",
        mime="text/csv",
    )
else:
    st.caption("Δεν υπάρχουν ακόμη επιβεβαιωμένες αναλύσεις σε αυτόν τον υπολογιστή.")

st.markdown('<div class="footer-note">Electricity Bill Extractor · Prototype for interview assessment · Δεν δημιουργεί πραγματική σύμβαση.</div>', unsafe_allow_html=True)