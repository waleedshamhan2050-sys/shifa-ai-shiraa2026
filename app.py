# -*- coding: utf-8 -*-
"""شِفاء AI — Streamlit web app (Phase 4).

The Arabic RTL web interface for the three Phase 1-3 engines:
  Tab 1  🔬 Lab check & interpretation (core.lab_analyzer + safety guard)
  Tab 2  💊 Drug interaction & duplicate detection (core.drug_interaction_engine)
  Tab 3  📅 Daily dosage card for the elderly (core.dosage_card_generator)
  Tab 4  💼 Business model & impact (W8/W9 B2B & B2C)

Run locally:  streamlit run app.py
Deploy:       Streamlit Community Cloud — app.py at the repo root.
"""
from pathlib import Path
import html as _html
import json
import urllib.parse
import re
import tempfile
import time

import streamlit as st

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"

# ---------------------------------------------------------------------------
# Engine imports — engines handle missing optional deps (OCR / PDF libs)
# lazily themselves, so the app starts even when they are unavailable.
# ---------------------------------------------------------------------------
try:
    from core import (
        DISCLAIMER,
        GATE_MESSAGE,
        analyze_dict,
        analyze_image,
        analyze_pdf,
        build_schedule,
        check_medications,
        extract_from_text,
        extract_text_from_pdf,
        generate_dosage_card,
        ocr_image,
    )
    from core.a11y_text import dosage_speech_text, drug_speech_text, lab_speech_text
    from core.reference import load_lab_reference
    from core.wizard import (
        UNCERTAIN_MESSAGE_AR,
        build_review_rows,
        confirm_review,
        wizard_step,
    )
    from core.guards import check_rate_limit, validate_upload
    from core.search import search_catalog

    ENGINES_OK = True
    ENGINES_ERROR = ""
except Exception as exc:  # pragma: no cover - startup guard
    ENGINES_OK = False
    ENGINES_ERROR = str(exc)

# ---------------------------------------------------------------------------
# Page config + RTL Arabic styling
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="شِفاء AI — المُفسّر العربي الذكي",
    page_icon="💊",
    layout="wide",
)

CSS = """
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Cairo:wght@400;600;700;900&family=Tajawal:wght@400;500;700;800&display=swap" rel="stylesheet">
<style>
.stApp { direction: rtl; text-align: right; font-family: 'Cairo', 'Tajawal', sans-serif; background-color: #FFFFFF; color: #1A202C; }
h1, h2, h3, h4 { color: #0D6E6E; font-family: 'Cairo', 'Tajawal', sans-serif; }
.stButton > button { background-color: #0D6E6E; color: #fff; border: none;
    border-radius: 12px; font-weight: 700; padding: 0.5rem 1.2rem; direction: rtl; }
.stButton > button:hover { background-color: #0A5656; color: #fff; }
.stDownloadButton > button { background-color: #0D6E6E; color: #fff; border: none;
    border-radius: 12px; font-weight: 700; direction: rtl; }
.hero { background: linear-gradient(135deg, #0A5656 0%, #0D6E6E 60%, #0F766E 100%);
    color: #fff; border-radius: 18px; padding: 28px 30px; margin-bottom: 18px;
    box-shadow: 0 6px 20px rgba(13,110,110,0.25); }
.hero h1 { color: #fff; font-size: 2.4rem; margin: 0 0 6px 0; }
.hero p { color: #E6FFFA; font-size: 1.15rem; margin: 0; }
.card { border-radius: 14px; padding: 16px 18px; margin: 10px 0; color: #1A202C; text-align: right;
    box-shadow: 0 2px 8px rgba(0,0,0,0.06); overflow-wrap: break-word; }
.card-green { background: #F0FFF4; border-right: 6px solid #276749; }
.card-yellow { background: #FFFFF0; border-right: 6px solid #B7791F; }
.card-red { background: #FFF5F5; border-right: 6px solid #C53030; }
.card-verify { background: #FDF6E3; border-right: 6px dashed #975A16; }
.card-neutral { background: #FFFFFF; border: 1px solid #E2E8F0; }
.badge { display: inline-flex; align-items: center; gap: 5px; border-radius: 20px; padding: 4px 14px;
    font-weight: 800; font-size: 1.05rem; }
.badge-green { background: #C6F6D5; color: #22543D; }
.badge-yellow { background: #FEFCBF; color: #744210; }
.badge-red { background: #FED7D7; color: #742A2A; }
.gate-alert { background: #FFF5F5; border: 3px solid #C53030; border-radius: 16px;
    padding: 20px; margin: 14px 0; font-size: 1.15rem; color: #1A202C; text-align: right; }
.gate-alert b { color: #C53030; }
.gauge-track { background: #E2E8F0; border-radius: 14px; height: 28px;
    position: relative; overflow: hidden; }
.gauge-fill { position: absolute; top: 0; bottom: 0; right: 0;
    background: linear-gradient(to left, #38A169 0%, #ECC94B 55%, #E53E3E 100%);
    border-radius: 14px; }
.dup-badge { display: inline-flex; align-items: center; gap: 6px;
    background: #553C9A; color: #fff; border-radius: 20px;
    padding: 6px 18px; font-weight: 900; font-size: 1.15rem; margin-bottom: 8px; }
.trust-strip { background: #EBF8FF; border: 1px solid #90CDF4; color: #1A202C;
    border-radius: 12px; padding: 10px 16px; margin: 14px 0 4px 0;
    font-size: 1.02rem; font-weight: 700; text-align: center; }
.dosage-print .slot-item { font-size: 1.15rem; padding: 4px 0; }
/* HCI Phase 3 (9 Dec 2026, reduce cognitive load): start screen with one
   question and three big choices, upload-wizard step indicator, photo
   guidance cards, and uncertain-reading highlight in the review table. */
.start-q { text-align: center; font-size: 1.7rem; font-weight: 900;
    color: #0D6E6E; margin: 6px 0 12px 0; }
.st-key-start_screen .stButton > button {
    width: 100%; min-height: 76px; font-size: 1.35rem; border-radius: 16px; }
.wiz-steps { display: flex; flex-wrap: wrap; gap: 8px; margin: 10px 0 16px 0; }
.wiz-step { flex: 1 1 130px; text-align: center; border: 2px solid #CBD5E0;
    border-radius: 14px; padding: 10px 6px; font-weight: 800;
    font-size: 1.05rem; color: #4A5568; background: #F7FAFC; }
.wiz-step-active { border-color: #0D6E6E; background: #E6FFFA; color: #0A5656; }
.wiz-step-done { border-color: #276749; background: #F0FFF4; color: #22543D; }
.photo-good { background: #F0FFF4; border: 2px solid #276749; }
.photo-bad { background: #FFF5F5; border: 2px solid #C53030; }
.photo-good h3, .photo-bad h3 { margin: 0 0 8px 0; }
.review-uncertain { background: #FFF5F5; border: 2px dashed #C53030;
    border-radius: 14px; padding: 12px 16px; margin: 8px 0; }
.review-certain { background: #F7FAFC; border: 1px solid #E2E8F0;
    border-radius: 14px; padding: 12px 16px; margin: 8px 0; }
/* Clean print for ALL result types (global standards): hide interactive
   chrome, print result cards + dosage table large and clear. */
@media print {
    [data-testid="stSidebar"], [data-testid="stHeader"],
    [data-testid="stTabs"] [role="tablist"], .stButton, .stDownloadButton,
    [data-testid="stFileUploader"], .st-key-start_screen,
    [data-testid="stExpander"] summary { display: none !important; }
    .card, .gate-alert, .trust-strip, .dosage-print {
        break-inside: avoid; box-shadow: none !important;
        direction: rtl; font-family: 'Cairo', 'Tajawal', sans-serif; }
    .dosage-print .slot-head { font-size: 22pt !important; padding: 10px 14px; }
    .dosage-print .slot-item { font-size: 18pt !important; padding: 8px 4px;
        border-bottom: 1px solid #A0AEC0; }
}
/* Keyboard navigation (WCAG 2.2 §2.4.11/2.4.13): a focus indicator you
   cannot miss — 3px outline, offset, high contrast on white. */
:focus-visible { outline: 3px solid #0A5656 !important; outline-offset: 3px !important; }
button:focus-visible, a:focus-visible, input:focus-visible,
[role="tab"]:focus-visible { outline: 3px solid #0A5656 !important;
    outline-offset: 3px !important; }
/* Respect the user's reduced-motion setting (WCAG 2.3.3 / Apple HIG). */
@media (prefers-reduced-motion: reduce) {
    *, *::before, *::after {
        animation-duration: 0.01ms !important;
        transition-duration: 0.01ms !important;
        scroll-behavior: auto !important;
    }
}
.gauge-marker { position: absolute; top: -6px; bottom: -6px; width: 6px;
    background: #1A202C; border-radius: 3px; }
.slot-head { border-radius: 10px; color: #fff; font-weight: 800;
    padding: 8px 14px; margin: 12px 0 6px 0; font-size: 1.15rem; }
.small { color: #4A5568; font-size: 0.95rem; }
.footer { text-align: center; color: #4A5568; font-size: 0.9rem;
    border-top: 1px solid #E2E8F0; padding-top: 12px; margin-top: 24px; }
.result-head { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 6px; }
.risk-row { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 6px; }
/* Arabic formatting fix (1 Dec 2026, owner order: التنسيق العربي والمحاذاة
   وترتيب النصوص): Streamlit's markdown default is text-align:left, so
   wrapped continuation lines and last lines aligned LEFT in Arabic cards.
   Numeric expressions (320 pg/mL, 50 / 100) flip inside RTL text, so they
   are isolated as LTR spans (.num). Leading-emoji labels (💡 التوصية:)
   render the emoji on the wrong side, so they use an inline-flex label. */
[data-testid="stMarkdown"] { text-align: right; }
.num { direction: ltr; unicode-bidi: isolate; white-space: nowrap; }
.lbl { display: inline-flex; align-items: center; gap: 5px; }
[data-testid="stMetricLabel"] { direction: rtl; text-align: right; }
[data-testid="stMetricValue"] { text-align: right; }
[data-testid="stExpander"] summary, [data-testid="stExpander"] button { direction: rtl; }
/* HCI Phase 2 (9 Dec 2026, accessibility & elderly users): every touch
   target at least 44px tall (WCAG 2.5.8 / Apple HIG), so unsteady or
   large fingers hit the button they mean. Contrast pairs audited to
   WCAG AA >= 4.5:1 — see core/a11y_text.py CONTRAST_PAIRS. */
.stButton > button, .stDownloadButton > button {
    min-height: 48px; padding: 0.7rem 1.4rem; font-size: 1.05rem; }
[data-testid="stTabs"] button[role="tab"] {
    min-height: 48px; padding: 0.6rem 1.1rem; font-size: 1.05rem; font-weight: 700; }
[data-testid="stFileUploaderDropzone"] { min-height: 76px; }
[data-testid="stFileUploaderDropzone"] button { min-height: 48px; }
[data-testid="stExpander"] summary { min-height: 48px; }
.stRadio label, .stCheckbox label { padding: 10px 6px; min-height: 44px; }
[data-baseweb="select"] > div { min-height: 48px; }
.stTextInput input, .stNumberInput input, .stTextArea textarea {
    min-height: 48px; font-size: 1.05rem; }
/* HCI fix (1 Dec 2026, from the owner's phone screenshots): the app had no
   mobile rules at all — on a ~360px phone the 3- and 5-column rows squeezed
   Arabic words letter-by-letter, and dark-mode phones rendered pale cards
   with light text (unreadable). These rules stack columns vertically and
   shrink type on small screens. */
@media (max-width: 640px) {
    .hero { padding: 18px 16px; }
    .hero h1 { font-size: 1.7rem; }
    .hero p { font-size: 1rem; }
    .card { padding: 12px 14px; }
    .gate-alert { padding: 14px; font-size: 1.05rem; }
    .badge { font-size: 0.9rem; padding: 3px 10px; }
    h2 { font-size: 1.35rem; }
    h3 { font-size: 1.15rem; }
    .risk-row span { font-size: 1.25rem !important; }
    [data-testid="stHorizontalBlock"] { flex-wrap: wrap; }
    [data-testid="stColumn"] { min-width: 100% !important; flex: 1 1 100% !important; }
    /* The collapsed sidebar leaves a ~40px sliver of its text visible at the
       left edge (its content overflows its 0-width box). Clip it. */
    [data-testid="stSidebar"] { overflow: hidden !important; }
    [data-testid="stMetricValue"] { font-size: 1.5rem; }
    [data-testid="stMetricLabel"] { font-size: 0.85rem; }
    .stButton > button { width: 100%; }
}
</style>
"""

# Senior mode («وضع كبار السن», owner HCI spec): injected only when the
# prominent top-bar toggle is on. Base text 20px, buttons/inputs >= 56px
# with comfortable spacing, WCAG AAA (>= 7:1) text contrast — pairs in
# core/a11y_text.py SENIOR_CONTRAST_PAIRS. Choice persists in the
# browser's localStorage only (JS bridge below); nothing is stored
# server-side and no patient data is saved.
SENIOR_CSS = """
<style>
html { font-size: 125%; }
.stApp { background-color: #FFFFFF; color: #000000; }
.stApp, [data-testid="stMarkdown"] p, [data-testid="stMarkdown"] li {
    font-size: 20px !important; line-height: 1.95 !important; color: #000000; }
h1, h2, h3, h4 { color: #064E4E !important; }
h1 { font-size: 2.6rem !important; }
h2 { font-size: 2rem !important; }
h3 { font-size: 1.6rem !important; }
.hero { background: #064E4E !important; }
.hero h1 { color: #FFFFFF !important; font-size: 3rem !important; }
.hero p { color: #E6FFFA !important; font-size: 1.4rem !important; }
.card, .card p { font-size: 20px !important; line-height: 1.95 !important; color: #000000; }
.badge { font-size: 1.25rem !important; padding: 6px 18px !important; }
.badge-green { background: #C6F6D5 !important; color: #1A3D2A !important; }
.badge-yellow { background: #FEFCBF !important; color: #5C3208 !important; }
.badge-red { background: #FED7D7 !important; color: #5C1A1A !important; }
.gate-alert { font-size: 1.35rem !important; line-height: 1.95 !important; color: #000000; }
.gate-alert b { color: #9B1C1C !important; }
.slot-head { font-size: 1.4rem !important; padding: 14px 18px !important; }
.small, .footer, [data-testid="stCaptionContainer"] p {
    font-size: 1.1rem !important; color: #2D3748 !important; }
.trust-strip { font-size: 1.15rem !important; color: #000000 !important; }
.stButton > button, .stDownloadButton > button, [data-testid="stLinkButton"] a {
    font-size: 1.2rem !important; min-height: 56px !important;
    padding: 0.9rem 1.6rem !important; margin: 4px 0 !important;
    background-color: #084C4C !important; color: #FFFFFF !important; }
[data-testid="stTabs"] button[role="tab"] {
    font-size: 1.25rem !important; min-height: 56px !important; }
.stTextInput input, .stNumberInput input, .stTextArea textarea,
[data-baseweb="select"] > div {
    font-size: 20px !important; min-height: 56px !important; }
.stRadio label, .stCheckbox label { min-height: 52px !important; font-size: 20px !important; }
[data-testid="stExpander"] summary { min-height: 56px !important; font-size: 20px !important; }
[data-testid="stMetricValue"] { font-size: 2.2rem !important; color: #000000 !important; }
[data-testid="stMetricLabel"] { font-size: 1.1rem !important; color: #2D3748 !important; }
.risk-row span { font-size: 1.9rem !important; }
.dup-badge { font-size: 1.3rem !important; padding: 8px 22px !important; }
.gauge-score-green { color: #1E5631 !important; }
.gauge-score-yellow { color: #7A4A0E !important; }
.gauge-score-red { color: #9B1C1C !important; }
.slot-morning { background: #7A4A0E !important; color: #FFFFFF !important; }
.slot-noon { background: #8A3D06 !important; color: #FFFFFF !important; }
.slot-evening { background: #1E4E79 !important; color: #FFFFFF !important; }
.slot-bedtime { background: #1A202C !important; color: #FFFFFF !important; }
.start-q { font-size: 2.1rem !important; color: #064E4E !important; }
.st-key-start_screen .stButton > button {
    min-height: 88px !important; font-size: 1.5rem !important; }
.wiz-step { font-size: 1.25rem !important; padding: 14px 8px !important;
    color: #2D3748 !important; }
.wiz-step-active { color: #064E4E !important; }
.wiz-step-done { color: #1A3D2A !important; }
.review-uncertain, .review-certain { font-size: 20px !important; }
</style>
"""

STATUS_CARD = {
    "أخضر": "card-green",
    "أصفر": "card-yellow",
    "أحمر": "card-red",
    "NEEDS_VERIFICATION": "card-verify",
}
STATUS_BADGE = {
    "أخضر": ("badge-green", "🟢", "طبيعي"),
    "أصفر": ("badge-yellow", "🟡", "يحتاج متابعة"),
    "أحمر": ("badge-red", "🔴", "حرج — راجع الطبيب فورًا"),
    "NEEDS_VERIFICATION": ("badge-yellow", "⚠️", "يحتاج تأكيدًا"),
}
STATUS_EMOJI = {"أخضر": "🟢", "أصفر": "🟡", "أحمر": "🔴"}

SLOT_META = [
    ("morning", "☀️ الصباح", "قبل / بعد الفطور", "#975A16"),
    ("noon", "🌤️ الظهر", "مع / بعد الغداء", "#B45309"),
    ("evening", "🌆 المساء", "بعد العشاء", "#2B6CB0"),
    ("bedtime", "🌙 قبل النوم", "قبل النوم مباشرة", "#2D3748"),
]
SLOT_LABELS = [label for _, label, _, _ in SLOT_META]

# Trust strip (owner HCI spec): shown in the footer and on result cards.
TRUST_LINE = "أداة توعية مبنية على قواعد طبية موثّقة — لا نحفظ تقاريرك، والقرار دائماً للطبيب"
TRUST_HTML = ('<div class="trust-strip">🛡️ ' + TRUST_LINE + "</div>")
SLOT_LABEL_TO_KEY = {label: key for key, label, _, _ in SLOT_META}


def _load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_sample_lab(sample_id):
    return _load_json(DATA / "sample_labs" / f"{sample_id}.json")


def load_scenarios():
    return _load_json(DATA / "sample_prescriptions.json")["scenarios"]


def status_badge_html(status):
    cls, emoji, label = STATUS_BADGE.get(status, ("badge-yellow", "⚠️", status))
    return f'<span class="badge {cls}"><span>{emoji}</span><span>{label}</span></span>'


def _bidi_numbers(text):
    """Wrap digit-bearing Latin parentheticals (e.g. "(320 pg/mL)") in an
    LTR isolate so the number stays before its unit inside RTL text."""
    return re.sub(
        r"\(([0-9A-Za-z\s.,\-/–—%]+?\d[0-9A-Za-z\s.,\-/–—%]*)\)",
        r'(<span class="num">\1</span>)',
        text or "",
    )


def _manual_entry_button(key):
    """In-message path to manual entry (HCI Phase 1: every error has an exit)."""
    if st.button("✍️ أدخل القيم يدويًا بدلًا من الصورة", key=key):
        st.session_state["scroll_to_manual"] = True
        st.rerun()


def read_aloud_widget(text, key):
    """«🔊 استمع للنتيجة» — browser speechSynthesis (lang=ar-SA).

    Zero server memory: the user's own browser speaks. Sentences are
    queued one by one (desktop Chrome truncates long utterances).
    Graceful Arabic message when speech is unavailable. Icon + text
    on both controls, touch targets >= 52px (HCI Phase 2).
    """
    import streamlit.components.v1 as components

    payload = json.dumps(text, ensure_ascii=False)
    components.html(
        f"""
        <div dir="rtl" style="font-family:'Cairo','Tajawal',sans-serif;
             display:flex;gap:10px;flex-wrap:wrap;align-items:center">
          <button id="speak-{key}" style="min-height:52px;padding:10px 22px;
              font-size:1.15rem;font-weight:800;border:none;border-radius:12px;
              background:#0D6E6E;color:#fff;cursor:pointer">
            🔊 استمع للنتيجة</button>
          <button id="stop-{key}" style="min-height:52px;padding:10px 22px;
              font-size:1.15rem;font-weight:800;border:2px solid #C53030;
              border-radius:12px;background:#fff;color:#C53030;cursor:pointer">
            ⏹️ إيقاف القراءة</button>
          <span id="msg-{key}" style="font-size:1.05rem;color:#4A5568"></span>
        </div>
        <script>
        (function() {{
          if (!('speechSynthesis' in window)) {{
            document.getElementById('speak-{key}').parentElement.style.display = 'none';
            return;
          }}
          var text = {payload};
          var msg = document.getElementById('msg-{key}');
          document.getElementById('speak-{key}').onclick = function() {{
            if (!('speechSynthesis' in window)) {{
              msg.textContent = 'القراءة الصوتية غير متوفرة في هذا المتصفح — جرّب متصفحًا آخر، أو اقرأ الشرح المكتوب.';
              return;
            }}
            window.speechSynthesis.cancel();
            var voices = window.speechSynthesis.getVoices();
            var arVoice = null;
            for (var i = 0; i < voices.length; i++) {{
              if (voices[i].lang && voices[i].lang.toLowerCase().indexOf('ar') === 0) {{
                arVoice = voices[i]; break;
              }}
            }}
            var sentences = text.split(/(?<=[.؟!])\\s+/);
            sentences.forEach(function(s) {{
              if (!s.trim()) return;
              var u = new SpeechSynthesisUtterance(s);
              u.lang = 'ar-SA';
              if (arVoice) u.voice = arVoice;
              u.rate = 0.95;
              window.speechSynthesis.speak(u);
            }});
            msg.textContent = arVoice ? 'جارٍ القراءة…' :
              'جارٍ القراءة… (قد يختلف النطق حسب أصوات جهازك)';
          }};
          document.getElementById('stop-{key}').onclick = function() {{
            if ('speechSynthesis' in window) window.speechSynthesis.cancel();
            msg.textContent = 'توقفت القراءة.';
          }};
        }})();
        </script>
        """,
        height=76,
    )


CONTACT_EMAIL = "feedback@shifa-ai.example"  # placeholder — يُستبدل ببريد الفريق
FEEDBACK_WHATSAPP = "https://wa.me/?text=" + urllib.parse.quote(
    "مرحبًا فريق شِفاء AI، عندي ملاحظة على التطبيق: "
)


def render_feedback(key):
    """«هل كان الشرح واضحًا؟» — session-only, no server patient data."""
    state_key = f"feedback_{key}"
    if st.session_state.get(state_key):
        st.success("شكرًا لك! وصلتنا ملاحظتك وسنطوّر الشرح بناءً عليها. 🌿")
        return
    st.markdown("**هل كان الشرح واضحًا؟**")
    fc1, fc2, fc3 = st.columns([1, 1, 3])
    if fc1.button("👍 نعم، واضح", key=f"fb_yes_{key}"):
        st.session_state[state_key] = "yes"
        st.rerun()
    if fc2.button("👎 لا، يحتاج تبسيطًا", key=f"fb_no_{key}"):
        st.session_state[state_key] = "no"
        st.rerun()
    fc3.markdown(
        f'عندك ملاحظة أطول؟ [راسلنا واتساب]({FEEDBACK_WHATSAPP}) '
        f'أو بريدًا: {CONTACT_EMAIL} (بريد مؤقت حتى يُفعَّل بريد الفريق)'
    )


def lab_source_text(result):
    """«من أين جاء هذا الحكم؟» — honest origin of the normal range."""
    nr = result["normal_range"]
    return (
        f"قيمتك {result['value']:g} {result['unit']} قورنت بالنطاق "
        f"المرجعي التعليمي للبالغين ({nr['low']:g} – {nr['high']:g} "
        f"{result['unit']}) من قاعدة بيانات شِفاء AI الموثقة "
        "(30 تحليلًا، إصدار 1.0، آخر تحديث 2026-11-20). "
        "النطاقات قد تختلف قليلًا بين المختبرات، فالنطاق المطبوع على "
        "ورقة مختبرك هو المرجع الأول، والقرار النهائي لطبيبك."
    )


def render_lab_report(report):
    """Render a lab_analyzer report: summary first, then gate/flagged/cards."""
    summary = report["summary"]
    overall = summary["overall_status"]
    counts = summary["counts"]
    flagged = report.get("flagged", [])
    n_results = len(report.get("results", []))

    # 1) Compact overall summary FIRST, so the user immediately sees that
    #    a result appeared and what the headline outcome is.
    if overall == "NEEDS_VERIFICATION" and n_results == 0:
        headline = "⚠️ لم نتمكن من قراءة الصورة بوضوح كافٍ"
        card_cls = "card-yellow"
    elif overall == "NEEDS_VERIFICATION":
        headline = "✅ ظهرت النتيجة — مع قراءات تحتاج تأكيدًا"
        card_cls = "card-yellow"
    else:
        headline = f"✅ ظهرت النتيجة — الحالة العامة: {overall}"
        card_cls = STATUS_CARD[overall]
    st.markdown(
        f'<div class="card {card_cls}">'
        f'<h3 style="margin:0">{headline}</h3>'
        f'<p style="font-size:1.1rem;margin:6px 0 0">'
        f'🟢 طبيعي: <b>{counts.get("أخضر", 0)}</b> &nbsp;|&nbsp; '
        f'🟡 يحتاج متابعة: <b>{counts.get("أصفر", 0)}</b> &nbsp;|&nbsp; '
        f'🔴 حرج: <b>{counts.get("أحمر", 0)}</b>'
        + (f' &nbsp;|&nbsp; ⚠️ يحتاج تأكيدًا: <b>{len(flagged)}</b>' if flagged else "")
        + f'</p><p style="margin:6px 0 0">{_bidi_numbers(summary["text_ar"])}</p></div>',
        unsafe_allow_html=True,
    )

    # Read-aloud for users who cannot read the cards comfortably.
    read_aloud_widget(lab_speech_text(report), "lab")

    # 2) Safety-gate stop: what happened + why + what to do now, with an
    #    in-message path to manual entry. The gate itself never moves.
    if overall == "NEEDS_VERIFICATION":
        st.markdown(
            '<div class="gate-alert"><span class="lbl"><span>⚠️</span> '
            '<b>حارس الأمان أوقف تفسير القراءات غير الواضحة</b></span><br>'
            '<b>ماذا حدث؟</b> بعض الأرقام في الصورة لم تُقرأ بثقة كافية.<br>'
            '<b>لماذا؟</b> لأن التخمين في الطب خطر، فالتطبيق يقول «يحتاج تأكيدًا» '
            'بدل أن يعطي حكمًا قد يكون خاطئًا.<br>'
            '<b>ماذا تفعل الآن؟</b> صوّر الورقة من جديد بإضاءة جيدة وبشكل مستقيم، '
            'أو أدخل القيم بنفسك من ورقتك — وستظهر النتيجة فورًا:</div>',
            unsafe_allow_html=True,
        )
        _manual_entry_button("gate_to_manual")

    for alert in summary.get("alerts", []):
        sev = alert.get("severity", "أصفر")
        st.markdown(
            f'<div class="card {STATUS_CARD.get(sev, "card-yellow")}">'
            f'<b class="lbl"><span>⚠️</span> {alert["title_ar"]}</b><br>'
            f'{_bidi_numbers(alert["detail_ar"])}</div>',
            unsafe_allow_html=True,
        )

    for item in report.get("flagged", []):
        gloss = item.get("gloss_ar") or ""
        st.markdown(
            '<div class="gate-alert"><span class="lbl"><span>⚠️</span> <b>قراءة تحتاج تأكيدًا: '
            f'{item["name_ar"]}</b></span> — القيمة <span class="num">{item["value"]:g} {item["unit"]}</span><br>'
            + (f'<span style="color:#4A5568">{item["name_ar"]} = {gloss}</span><br>' if gloss else "")
            + f'{_bidi_numbers(item["message_ar"])}'
            + (f'<br>القيمة الصحيحة قد تكون: <b>{item["suggested_value"]:g}</b>'
               if item.get("suggested_value") else "")
            + '<br><b>ماذا تفعل الآن؟</b> قارن الرقم بورقتك الأصلية، '
              'وإن اختلف أدخله يدويًا من قسم «أدخل القيم يدويًا» بالأعلى.'
            + "</div>",
            unsafe_allow_html=True,
        )

    for r in report.get("results", []):
        cls = STATUS_CARD.get(r["status"], "card-neutral")
        gloss_html = (
            f'<p style="color:#4A5568;margin:2px 0 6px">{r["name_ar"]} = {r["gloss_ar"]}</p>'
            if r.get("gloss_ar") else ""
        )
        st.markdown(
            f'<div class="card {cls}">'
            f'<div class="result-head">'
            f'<b style="font-size:1.15rem">{STATUS_EMOJI.get(r["status"], "")} {r["name_ar"]}</b>'
            f'{status_badge_html(r["status"])}</div>'
            + gloss_html
            + f'<p><b>القيمة:</b> <span class="num">{r["value"]:g} {r["unit"]}</span> | '
            f'<b>النطاق الطبيعي:</b> <span class="num">{r["normal_range"]["low"]:g} – {r["normal_range"]["high"]:g} {r["unit"]}</span></p>'
            f'<p>{_bidi_numbers(r["explanation_ar"])}</p>'
            f'<p><b class="lbl"><span>💡</span> التوصية:</b> {_bidi_numbers(r["recommendation_ar"])}</p>'
            "</div>",
            unsafe_allow_html=True,
        )
        with st.expander(f"🔎 من أين جاء هذا الحكم؟ — {r['name_ar']}"):
            st.write(lab_source_text(r))

    questions = []
    for r in report.get("results", []):
        for q in r.get("questions_ar", []):
            questions.append((r["name_ar"], q))
    if questions:
        with st.expander("❓ أسئلة مقترحة لتسألها لطبيبك في الزيارة القادمة"):
            for name_ar, q in questions:
                st.write(f"• **{name_ar}:** {q}")

    st.caption("📌 " + report.get("disclaimer", DISCLAIMER))
    st.markdown(TRUST_HTML, unsafe_allow_html=True)
    render_feedback("lab")


def risk_gauge_html(score, band):
    color = {"أخضر": "#276749", "أصفر": "#975A16", "أحمر": "#C53030"}.get(band, "#4A5568")
    left_pct = max(0, min(100, score))
    severity_word = {"أخضر": "خطورة منخفضة", "أصفر": "خطورة متوسطة",
                     "أحمر": "خطورة عالية"}.get(band, band)
    band_cls = {"أخضر": "green", "أصفر": "yellow", "أحمر": "red"}.get(band, "yellow")
    return (
        f'<div class="gauge-track" role="progressbar" aria-valuenow="{score}" '
        f'aria-valuemin="0" aria-valuemax="100" aria-label="درجة الخطورة {score} من 100 — {severity_word}">'
        f'<div class="gauge-fill" style="width: {left_pct}%;"></div>'
        f'<div class="gauge-marker" style="right: calc({left_pct}% - 3px);"></div>'
        f"</div>"
        f'<div class="risk-row" style="font-weight:800;margin-top:6px">'
        f'<span class="gauge-score-{band_cls}" style="color:{color};font-size:1.6rem">درجة الخطورة: <span class="num">{score} / 100</span> — {severity_word}</span>'
        f"{status_badge_html(band) if band in STATUS_BADGE else ''}</div>"
    )


def render_drug_report(report):
    """Render a drug_interaction_engine report: gauge + cards."""
    band = report["risk_band"]
    st.markdown(risk_gauge_html(report["risk_score"], band), unsafe_allow_html=True)
    st.markdown(f'<p style="font-size:1.15rem;margin-top:10px">{_bidi_numbers(report["summary_ar"])}</p>',
                unsafe_allow_html=True)
    read_aloud_widget(drug_speech_text(report), "drug")

    for dup in report.get("duplicates", []):
        st.markdown(
            '<div class="gate-alert"><span class="dup-badge">🚨 التكرار الخفي لنفس المادة الفعالة</span><br>'
            f'{_bidi_numbers(dup["message_ar"])}<br>{_bidi_numbers(dup["advice_ar"])}</div>',
            unsafe_allow_html=True,
        )
    for inter in report.get("interactions", []):
        sev = "High" if inter["severity"] == "High" else "Moderate"
        cls = "card-red" if sev == "High" else "card-yellow"
        icon = "🔴" if sev == "High" else "🟡"
        st.markdown(
            f'<div class="card {cls}">'
            f'<b class="lbl"><span>{icon}</span> {inter["drug_a_ar"]} + {inter["drug_b_ar"]} '
            f'— {"خطير" if sev == "High" else "متوسط"}</b><br>'
            f'<b>لماذا؟</b> {_bidi_numbers(inter["mechanism_ar"])}<br>'
            f'<b>الأثر:</b> {_bidi_numbers(inter["effect_ar"])}<br>'
            f'<b class="lbl"><span>💡</span> التوصية:</b> {_bidi_numbers(inter["advice_ar"])}</div>',
            unsafe_allow_html=True,
        )
    for w in report.get("warnings", []):
        st.markdown(
            f'<div class="card card-yellow"><b class="lbl"><span>⚠️</span> {w["title_ar"]}</b><br>'
            f'{_bidi_numbers(w["detail_ar"])}</div>',
            unsafe_allow_html=True,
        )
    if report.get("unknown"):
        names = "، ".join(u["input"] for u in report["unknown"])
        st.info(f"لم أتعرف على هذه الأسماء (لم تُفحص): {names}")

    st.markdown("**الأدوية بعد التطبيع:**")
    for n in report.get("normalized", []):
        mark = "✅" if n["source"] != "unknown" else "❓"
        st.write(f"{mark} {n['input']} ← {n['name_ar'] or 'غير معروف'}")

    st.caption("📌 " + report.get("disclaimer", DISCLAIMER))
    st.markdown(TRUST_HTML, unsafe_allow_html=True)
    render_feedback("drug")


def render_schedule_preview(schedule):
    """On-screen preview of the dosage schedule (same 4 slots as the PDF).

    One HTML block with class="dosage-print" so @media print outputs
    only this table, large and clear. User text is escaped."""
    parts = ['<div class="dosage-print">']
    for key, label, when, colour in SLOT_META:
        items = schedule.get(key, [])
        parts.append(
            f'<div class="slot-head slot-{key}" style="background:{colour}">{label} — {when}</div>'
        )
        if not items:
            parts.append('<div class="slot-item">— لا أدوية في هذا الوقت</div>')
            continue
        for it in items:
            note = f" — {_html.escape(it['note'])}" if it.get("note") else ""
            parts.append(
                f'<div class="slot-item">☐ <b>{_html.escape(it["drug_ar"])}</b>'
                f' — {_html.escape(it["dose"])}{note}</div>'
            )
    parts.append("</div>")
    st.markdown("".join(parts), unsafe_allow_html=True)


WIZARD_STEPS = [
    "١ 📷 صوّر أو ارفع",
    "٢ 👀 راجع الأرقام",
    "٣ ✅ أكّد",
    "٤ 📋 النتيجة",
]


def wizard_steps_html(current):
    """Visible step indicator for the upload wizard (HCI Phase 3)."""
    parts = ['<div class="wiz-steps" aria-label="خطوات رفع التقرير">']
    for i, label in enumerate(WIZARD_STEPS, start=1):
        if i < current:
            cls = "wiz-step wiz-step-done"
            mark = "✔ "
        elif i == current:
            cls = "wiz-step wiz-step-active"
            mark = ""
        else:
            cls = "wiz-step"
            mark = ""
        parts.append(f'<div class="{cls}">{mark}{label}</div>')
    parts.append("</div>")
    return "".join(parts)


PHOTO_GUIDE_HTML = """
<div class="card photo-good"><h3>✅ صورة جيدة</h3>
<p>💡 إضاءة جيدة وواضحة<br>
📄 الورقة كاملة ومستقيمة داخل الصورة<br>
🔢 الأرقام كبيرة وواضحة القراءة<br>
🚫 بدون ظل وبدون انعكاس ضوء</p></div>
<div class="card photo-bad"><h3>❌ صورة سيئة</h3>
<p>🌑 إضاءة ضعيفة أو ظل على الأرقام<br>
📐 ورقة مائلة أو مقصوصة الأطراف<br>
🌫️ أرقام ضبابية أو بعيدة صغيرة<br>
✨ انعكاس فلاش يخفي الأرقام</p></div>
"""


def extract_upload_rows(tmp_path, suffix):
    """Extract review rows from an uploaded file WITHOUT interpreting.

    Mirrors analyze_image/analyze_pdf extraction (same OCR, same
    per-value confidence mapping) but stops before analysis so the
    user reviews the numbers first (HCI Phase 3 wizard). Returns
    (rows, error_ar) — exactly one of them is set.
    """
    if suffix == ".pdf":
        text = extract_text_from_pdf(tmp_path)
        extracted = extract_from_text(text)
        rows = build_review_rows(
            extracted["values"], units=extracted.get("units", {})
        )
        if not rows:
            return None, (
                "لم نجد أرقام تحاليل معروفة في هذا الملف. إن كان ملف PDF "
                "ممسوحًا ضوئيًا (صورة داخل PDF) فنقرأ طبقة النص فقط حاليًا. "
                "ماذا تفعل الآن؟ صوّر الورقة وارفعها صورة، أو أدخل القيم "
                "يدويًا من القسم التالي مباشرة."
            )
        return rows, None

    ocr = ocr_image(tmp_path)
    if ocr["status"] != "OK":
        return None, (
            "تعذرت قراءة الصورة بوضوح كافٍ. ماذا تفعل الآن؟ صوّر الورقة "
            "من جديد بإضاءة جيدة وبشكل مستقيم كما في الإرشادات بالأعلى، "
            "أو أدخل القيم يدويًا من القسم التالي مباشرة."
        )
    extracted = extract_from_text(ocr["text"])
    word_conf = {}
    for word in ocr["words"]:
        if word["confidence"] is not None:
            word_conf.setdefault(word["text"], word["confidence"])
    confidences = {}
    for test_id, value in extracted["values"].items():
        key = f"{value:g}"
        alt = f"{value:.1f}"
        confidences[test_id] = word_conf.get(
            key, word_conf.get(alt, ocr["ocr_confidence"])
        )
    rows = build_review_rows(
        extracted["values"],
        confidences=confidences,
        units=extracted.get("units", {}),
    )
    if not rows:
        return None, (
            "قرأنا الصورة لكن لم نجد فيها أرقام تحاليل معروفة. ماذا تفعل "
            "الآن؟ تأكد أن الصورة لورقة التحليل كاملة والأرقام واضحة، "
            "أو أدخل القيم يدويًا من القسم التالي مباشرة."
        )
    return rows, None


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------
st.markdown(CSS, unsafe_allow_html=True)

if not ENGINES_OK:
    st.error("تعذر تحميل محركات شِفاء AI: " + ENGINES_ERROR)
    st.stop()

with st.sidebar:
    st.markdown("## 💊 شِفاء AI")
    st.markdown("**فريق «بوصلة الذكاء»**")
    st.markdown("هاكاثون شِراع 2026 — مسار «الذكاء الاصطناعي بالعربية»")
    st.divider()
    st.markdown("### 📊 ماذا يفعل التطبيق؟")
    st.markdown(
        "- 🔬 يفسّر نتائج التحاليل المخبرية بالعربية البسيطة\n"
        "- 🛡️ يمنع التخمين عند الصور غير الواضحة (حارس الأمان)\n"
        "- 💊 يكشف التداخلات والتكرار الدوائي الخفي\n"
        "- 📅 يولّد بطاقة جرعات يومية لكبار السن (PDF + واتساب)"
    )
    st.divider()
    st.markdown("### ✅ الجودة")
    st.markdown("**139 / 139 اختبارًا آليًا ناجحًا**")
    st.markdown("30 تحليلًا مرجعيًا • 40 دواءً • 35 تداخلًا موثقًا")
    st.divider()
    st.warning("📌 " + DISCLAIMER)

st.markdown(
    '<div class="hero"><h1>💊 شِفاء AI</h1>'
    "<p>المُفسّر العربي الذكي للتحاليل المخبرية والأدوية — "
    "افهم تحليلك وأدويتك بالعربية البسيطة، بأمان، وبدون تخمين.</p></div>",
    unsafe_allow_html=True,
)

# W04 improvement (30 Nov 2026): cold-start welcome note — the free Render
# host sleeps after inactivity, so the first open can take ~50s. Tell the
# user up front so the wait is expected, not a broken page.
st.info(
    "⏳ أول فتح للنموذج قد يستغرق نحو دقيقة — الخادم المجاني يستيقظ بعد "
    "فترة خمول. هذا الانتظار مرة واحدة فقط، ثم يعمل النموذج بسرعة."
)

# SEO / social meta + PWA hint (global standards). Streamlit owns the
# page shell, so meta tags and the manifest are injected into the parent
# <head> by JS — best effort within the framework; a service worker
# (true offline install) is not possible on Streamlit and is not faked.
import streamlit.components.v1 as _meta_components

_meta_components.html(
    """
    <script>
    (function() {
      var head = window.parent.document.head;
      function meta(name, content, prop) {
        var sel = prop ? 'meta[property="' + name + '"]'
                       : 'meta[name="' + name + '"]';
        if (head.querySelector(sel)) return;
        var m = window.parent.document.createElement('meta');
        if (prop) m.setAttribute('property', name); else m.name = name;
        m.content = content; head.appendChild(m);
      }
      var desc = 'شِفاء AI — افهم تحليلك وأدويتك بالعربية البسيطة: تفسير التحاليل، كشف تداخلات الأدوية والتكرار الخفي، وبطاقة جرعات يومية لكبار السن. أداة توعية، لا نحفظ تقاريرك، والقرار للطبيب.';
      meta('description', desc);
      meta('og:title', 'شِفاء AI — المُفسّر العربي الذكي للتحاليل والأدوية', true);
      meta('og:description', desc, true);
      meta('og:type', 'website', true);
      meta('og:locale', 'ar_YE', true);
      meta('twitter:card', 'summary');
      meta('theme-color', '#0D6E6E');
      if (!head.querySelector('link[rel="manifest"]')) {
        var manifest = {
          name: 'شِفاء AI', short_name: 'شِفاء',
          description: desc, lang: 'ar', dir: 'rtl',
          start_url: '.', display: 'standalone',
          background_color: '#FFFFFF', theme_color: '#0D6E6E',
          icons: []
        };
        var link = window.parent.document.createElement('link');
        link.rel = 'manifest';
        link.href = 'data:application/manifest+json,' +
          encodeURIComponent(JSON.stringify(manifest));
        head.appendChild(link);
      }
    })();
    </script>
    """,
    height=0,
)

# First-use mini onboarding (3 steps, dismissible, remembered in
# localStorage only). The JS bridge hides it for returning users.
if not st.session_state.get("onboarding_dismissed"):
    with st.container(key="onboarding"):
        st.markdown(
            '<div class="card card-neutral"><h3>👋 أهلًا بك في شِفاء AI — '
            "ثلاث خطوات فقط</h3>"
            "<p>١ 🧪 اختر ما تريد من الأزرار الكبيرة بالأسفل.<br>"
            "٢ 📷 ارفع صورة تحليلك أو اكتب أدويتك — وراجع الأرقام بنفسك.<br>"
            "٣ 📋 اقرأ الشرح بالعربية البسيطة، أو اضغط «استمع للنتيجة».</p>"
            "<p>🛡️ لا نحفظ تقاريرك، والقرار دائمًا للطبيب.</p></div>",
            unsafe_allow_html=True,
        )
        if st.button("فهمت، ابدأ ✅", key="onboarding_dismiss"):
            st.session_state["onboarding_dismissed"] = True
            st.rerun()
    _meta_components.html(
        """
        <script>
        (function() {
          var KEY = 'shifa_onboarded';
          function box() {
            return window.parent.document.querySelector(
              '.st-key-onboarding');
          }
          function sync() {
            var el = box();
            if (!el) { setTimeout(sync, 400); return; }
            if (localStorage.getItem(KEY) === '1') {
              el.style.display = 'none'; return;
            }
            var btns = el.querySelectorAll('button');
            btns.forEach(function(b) {
              b.addEventListener('click', function() {
                localStorage.setItem(KEY, '1');
              });
            });
          }
          sync();
        })();
        </script>
        """,
        height=0,
    )

# Senior mode («وضع كبار السن», owner HCI spec): prominent toggle above
# the tabs — visible on every tab. Base text 20px, buttons/inputs
# >= 56px, WCAG AAA contrast. The choice persists in the browser's
# localStorage ONLY (JS bridge below); nothing is stored server-side.
senior_mode = st.toggle(
    "👴 وضع كبار السن — خط أكبر وأزرار أوسع",
    key="big_font",
    help="فعّله إذا كان الخط صغيرًا عليك: يكبر خط كل التبويبات والبطاقات والأزرار، ويُحفظ اختيارك على جهازك فقط.",
)
if senior_mode:
    st.markdown(SENIOR_CSS, unsafe_allow_html=True)

import streamlit.components.v1 as _components

_components.html(
    """
    <script>
    (function() {
      var KEY = 'shifa_senior_mode';
      function findToggle() {
        var labels = window.parent.document.querySelectorAll('label');
        for (var i = 0; i < labels.length; i++) {
          if (labels[i].textContent.indexOf('وضع كبار السن') !== -1) {
            return labels[i].querySelector('input[type="checkbox"]');
          }
        }
        return null;
      }
      function sync() {
        var box = findToggle();
        if (!box) { setTimeout(sync, 400); return; }
        // Restore the saved choice once per browser session.
        if (!sessionStorage.getItem(KEY + '_synced')) {
          sessionStorage.setItem(KEY + '_synced', '1');
          if (localStorage.getItem(KEY) === '1' && !box.checked) {
            box.click();
            return;
          }
        }
        box.addEventListener('change', function() {
          localStorage.setItem(KEY, box.checked ? '1' : '0');
        });
      }
      sync();
    })();
    </script>
    """,
    height=0,
)

# Start screen (HCI Phase 3): one question, three big choices — a new
# user never has to guess which tab to open. Tabs stay right below for
# returning users; choosing a button opens that tab (JS click below)
# and nothing is hidden or trapped.
st.markdown('<div class="start-q">ماذا تريد أن تفعل؟</div>',
            unsafe_allow_html=True)
with st.container(key="start_screen"):
    sc1, sc2, sc3 = st.columns(3)
    if sc1.button("🧪 أفسّر تحليلي", key="start_lab"):
        st.session_state["goto_tab"] = "فحص وتفسير التحاليل"
        st.session_state["chosen_section"] = "🧪 تفسير التحليل"
    if sc2.button("💊 أفحص أدويتي", key="start_drug"):
        st.session_state["goto_tab"] = "كاشف التداخلات الدوائية"
        st.session_state["chosen_section"] = "💊 فحص الأدوية"
    if sc3.button("🗓️ أنظّم جرعاتي", key="start_dosage"):
        st.session_state["goto_tab"] = "بطاقة الجرعات اليومية"
        st.session_state["chosen_section"] = "🗓️ تنظيم الجرعات"
if st.session_state.get("chosen_section"):
    st.info(
        f"اخترت: {st.session_state['chosen_section']} — القسم مفتوح لك "
        "بالأسفل. ويمكنك التنقل بين الأقسام من التبويبات في أي وقت."
    )

# Catalog search (global standards): find a drug/lab by Arabic or
# English name across the documented data — consistent help, same
# place on every visit (WCAG 2.2 §3.2.6).
with st.expander("🔎 ابحث عن دواء أو تحليل بالاسم"):
    _query = st.text_input(
        "اكتب الاسم بالعربية أو الإنجليزية — مثال: بنادول، Panadol، هيموغلوبين",
        key="catalog_search",
    )
    if _query and len(_query.strip()) >= 2:
        _drugs = _load_json(DATA / "drug_interactions_ar.json")["drugs"]
        _hits = search_catalog(_query, load_lab_reference(), _drugs)
        if not _hits:
            st.info(
                "لم نجد هذا الاسم في قاعدتنا الموثقة (30 تحليلًا و40 دواءً). "
                "جرّب اسمًا آخر أو الاسم العلمي، واسأل الصيدلي عن أي دواء "
                "غير موجود هنا."
            )
        for _hit in _hits:
            _icon = "🧪 تحليل" if _hit["kind"] == "lab" else "💊 دواء"
            st.markdown(
                f'<div class="card card-neutral"><b>{_icon}: '
                f'{_html.escape(_hit["name_ar"])}</b> '
                f'({_html.escape(_hit["name_en"])})<br>'
                f'{_html.escape(_hit["detail_ar"])}</div>',
                unsafe_allow_html=True,
            )

tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "🔬 فحص وتفسير التحاليل",
    "💊 كاشف التداخلات الدوائية",
    "📅 بطاقة الجرعات اليومية",
    "💼 نموذج العمل والأثر",
    "ℹ️ من نحن والخصوصية",
])

# Open the tab chosen on the start screen (Streamlit has no server-side
# tab switch, so click the real tab in the browser and scroll to it).
_goto_tab = st.session_state.pop("goto_tab", None)
if _goto_tab:
    _components.html(
        """
        <script>
        (function() {
          var target = %s;
          function go() {
            var tabs = window.parent.document.querySelectorAll(
              '[data-testid="stTabs"] button[role="tab"]');
            for (var i = 0; i < tabs.length; i++) {
              if (tabs[i].textContent.indexOf(target) !== -1) {
                tabs[i].click();
                tabs[i].scrollIntoView({behavior: 'smooth', block: 'start'});
                return;
              }
            }
            setTimeout(go, 400);
          }
          go();
        })();
        </script>
        """ % json.dumps(_goto_tab, ensure_ascii=False),
        height=0,
    )

# ===========================================================================
# TAB 1 — Lab check
# ===========================================================================
with tab1:
    st.header("🔬 فحص وتفسير التحاليل المخبرية")
    st.markdown("جرّب بنقرة واحدة — أو ارفع تقريرك الحقيقي، أو أدخل القيم يدويًا.")

    st.subheader("⚡ تجربة سريعة بنقرة واحدة")
    c1, c2, c3 = st.columns(3)
    if c1.button("عينة 1: فقر دم ونقص فيتامين د", key="lab_s1"):
        sample = load_sample_lab("sample1_anemia_vitd")
        st.session_state["lab_report"] = analyze_dict(
            sample["tests"], sex=sample["patient"]["sex"]
        )
        st.session_state["lab_label"] = "عينة 1 — فقر دم ونقص فيتامين د (أنثى، 34 سنة)"
    if c2.button("عينة 2: سكري ودهون", key="lab_s2"):
        sample = load_sample_lab("sample2_diabetes_lipids")
        st.session_state["lab_report"] = analyze_dict(
            sample["tests"], sex=sample["patient"]["sex"]
        )
        st.session_state["lab_label"] = "عينة 2 — سكري ودهون (ذكر، 52 سنة)"
    if c3.button("عينة 3: صورة غير واضحة — اختبار الحارس!", key="lab_s3"):
        sample = load_sample_lab("sample3_low_clarity")
        st.session_state["lab_report"] = analyze_dict(
            sample["tests"],
            sex=sample["patient"]["sex"],
            confidences=sample.get("confidences", {}),
        )
        st.session_state["lab_label"] = "عينة 3 — مسح منخفض الوضوح (أنثى، 28 سنة)"

    st.divider()
    st.subheader("📎 أو ارفع تقريرك الحقيقي")
    # Upload wizard (HCI Phase 3): صوّر ← راجع الأرقام ← أكّد ← النتيجة.
    # The human confirms the numbers before any interpretation; the
    # safety gate still protects anything left unconfirmed.
    _wiz_current = wizard_step(
        has_review=bool(st.session_state.get("wizard_rows")),
        has_result=bool(st.session_state.get("lab_report")),
    )
    st.markdown(wizard_steps_html(_wiz_current), unsafe_allow_html=True)

    st.markdown("**قبل التصوير — هكذا تكون الصورة واضحة:**")
    pg1, pg2 = st.columns(2)
    _guide_good, _guide_bad = PHOTO_GUIDE_HTML.split('<div class="card photo-bad">')
    pg1.markdown(_guide_good, unsafe_allow_html=True)
    pg2.markdown('<div class="card photo-bad">' + _guide_bad,
                 unsafe_allow_html=True)

    st.info(
        "🔒 قبل الرفع: صورتك تُعالج لقراءة الأرقام فقط، ولا تُحفظ على "
        "الخادم ولا تُشارك مع أحد. عند إغلاق الصفحة تختفي كل بياناتك."
    )
    sex = st.radio("جنس المريض", ["ذكر", "أنثى"], horizontal=True, key="lab_sex")
    sex_key = "male" if sex == "ذكر" else "female"
    uploaded = st.file_uploader(
        "ملف PDF أو صورة تحليل (JPG / PNG)",
        type=["pdf", "png", "jpg", "jpeg"],
        key="lab_upload",
    )
    _do_extract = False
    if uploaded is not None and st.button(
        "📷 ارفع واقرأ الأرقام", key="lab_run_upload"
    ):
        # Upload hardening: type/size validation + per-session rate
        # limit, friendly Arabic errors, nothing processed on failure.
        _validation_error = validate_upload(uploaded.name, uploaded.size)
        _allowed, _retry, _recent = check_rate_limit(
            st.session_state.get("upload_times", []), time.time()
        )
        if _validation_error:
            st.error(_validation_error)
            _manual_entry_button("upload_invalid_to_manual")
        elif not _allowed:
            st.error(
                "رفعت ملفات كثيرة في وقت قصير. ماذا تفعل الآن؟ انتظر "
                f"نحو {_retry // 60 + 1} دقيقة ثم حاول من جديد، أو أدخل "
                "القيم يدويًا من القسم التالي مباشرة."
            )
            _manual_entry_button("upload_rate_to_manual")
        else:
            st.session_state["upload_times"] = _recent + [time.time()]
            _do_extract = True
    if _do_extract:
        suffix = Path(uploaded.name).suffix.lower()
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            tmp.write(uploaded.getbuffer())
            tmp_path = tmp.name
        try:
            # Clear progress indication with Arabic step text (HCI Phase 1).
            with st.status("جارٍ قراءة الصورة…", expanded=True) as progress:
                st.write("📷 جارٍ قراءة الصورة واستخراج الأرقام…")
                rows, error_ar = extract_upload_rows(tmp_path, suffix)
                if rows:
                    progress.update(
                        label="✅ قرأنا الأرقام — راجعها بالأسفل قبل التفسير",
                        state="complete", expanded=False,
                    )
                else:
                    progress.update(
                        label="⚠️ لم نتمكن من قراءة الأرقام",
                        state="error", expanded=False,
                    )
            if rows:
                st.session_state["wizard_rows"] = rows
                st.session_state["wizard_label"] = f"الملف المرفوع: {uploaded.name}"
                st.session_state["wizard_sex"] = sex_key
                st.rerun()
            else:
                st.error(error_ar)
                _manual_entry_button("upload_error_to_manual")
        except Exception:
            # Friendly error only — never a raw traceback to the user.
            st.error(
                "تعذر تحليل الملف المرفوع. ماذا تفعل الآن؟ جرّب صورة أوضح "
                "بإضاءة جيدة، أو أدخل القيم يدويًا من القسم التالي مباشرة."
            )
            _manual_entry_button("upload_error_to_manual")

    # Wizard step 2-3: editable review table before interpretation.
    if st.session_state.get("wizard_rows"):
        st.subheader("👀 راجع الأرقام المقروءة من ورقتك")
        st.markdown(
            "قارن كل رقم بورقتك الأصلية. صحّح أي رقم مختلف، وضع علامة "
            "على القراءات غير المؤكدة بعد مراجعتها — ثم اضغط "
            "«تأكيد وفسّر». ما لا تؤكده سيوقفه حارس الأمان بدل تخمينه."
        )
        _edited, _confirmed, _excluded = {}, [], []
        for row in st.session_state["wizard_rows"]:
            tid = row["test_id"]
            box_cls = "review-uncertain" if row["uncertain"] else "review-certain"
            st.markdown(
                f'<div class="{box_cls}"><b>{row["name_ar"]}</b> '
                f'({row["name_en"]})'
                + (f' — {row["gloss_ar"]}' if row.get("gloss_ar") else "")
                + (
                    f'<br><b>⚠️ {UNCERTAIN_MESSAGE_AR}</b>'
                    if row["uncertain"] else ""
                )
                + "</div>",
                unsafe_allow_html=True,
            )
            rc1, rc2, rc3 = st.columns([2, 3, 2])
            _edited[tid] = rc1.number_input(
                f"القيمة ({row['unit']})",
                value=float(row["value"]),
                step=0.1,
                key=f"wiz_val_{tid}",
            )
            if row["uncertain"]:
                if rc2.checkbox(
                    "✔ راجعت هذا الرقم من الورقة وهو صحيح",
                    key=f"wiz_ok_{tid}",
                ):
                    _confirmed.append(tid)
            else:
                rc2.markdown("✅ قراءة واضحة")
            if rc3.checkbox("تجاهل هذا الرقم", key=f"wiz_skip_{tid}"):
                _excluded.append(tid)
        wc1, wc2 = st.columns(2)
        if wc1.button("✅ تأكيد وفسّر", key="wizard_confirm"):
            _values, _confs = confirm_review(
                st.session_state["wizard_rows"],
                edited_values=_edited,
                confirmed_ids=_confirmed,
                excluded_ids=_excluded,
            )
            with st.status("جارٍ تحليل القيم…", expanded=True) as progress:
                st.write("🔬 جارٍ تحليل القيم ومقارنتها بالنطاقات الطبيعية…")
                report = analyze_dict(
                    _values,
                    sex=st.session_state.get("wizard_sex", sex_key),
                    confidences=_confs,
                )
                progress.update(label="✅ اكتمل التحليل — النتيجة بالأسفل",
                                state="complete", expanded=False)
            st.session_state["lab_report"] = report
            st.session_state["lab_label"] = st.session_state.get(
                "wizard_label", "الملف المرفوع"
            )
            del st.session_state["wizard_rows"]
            st.rerun()
        if wc2.button("↩️ إلغاء والعودة", key="wizard_cancel"):
            del st.session_state["wizard_rows"]
            st.rerun()

    st.divider()
    st.markdown('<div id="manual-entry"></div>', unsafe_allow_html=True)
    st.subheader("✍️ أو أدخل القيم يدويًا")
    if st.session_state.pop("scroll_to_manual", False):
        import streamlit.components.v1 as components

        components.html(
            "<script>window.parent.document.getElementById('manual-entry')"
            ".scrollIntoView({behavior:'smooth', block:'start'});</script>",
            height=0,
        )
    reference = load_lab_reference()
    test_options = {f"{t['name_ar']} ({t['name_en']})": tid for tid, t in reference.items()}
    mc1, mc2, mc3 = st.columns([3, 2, 2])
    chosen = mc1.selectbox("اختر التحليل", list(test_options.keys()), key="manual_test")
    value = mc2.number_input("القيمة", value=0.0, step=0.1, key="manual_value")
    if mc3.button("➕ أضف التحليل", key="manual_add"):
        st.session_state.setdefault("manual_values", {})
        st.session_state["manual_values"][test_options[chosen]] = value
    manual = st.session_state.get("manual_values", {})
    if manual:
        st.write("القيم المدخلة: " + "، ".join(
            f"{reference[tid]['name_ar']} = {v:g}" for tid, v in manual.items()
        ))
        if st.button("🔍 حلّل القيم المدخلة", key="manual_run"):
            st.session_state["lab_report"] = analyze_dict(manual, sex=sex_key)
            st.session_state["lab_label"] = "إدخال يدوي"
        if st.button("🗑️ مسح القيم", key="manual_clear"):
            st.session_state["manual_values"] = {}
            st.rerun()

    st.divider()
    if st.session_state.get("lab_report"):
        st.subheader(f"📋 النتيجة — {st.session_state.get('lab_label', '')}")
        render_lab_report(st.session_state["lab_report"])
    else:
        st.info("اختر عينة جاهزة بالأعلى، أو ارفع ملفًا، أو أدخل القيم يدويًا — ثم ستظهر النتيجة هنا.")

# ===========================================================================
# TAB 2 — Drug interactions
# ===========================================================================
with tab2:
    st.header("💊 كاشف التداخلات والتكرار الدوائي")
    st.markdown("أدخل أدويتك بالعربية أو الإنجليزية — وسيكشف المحرك التداخلات والتكرار الخفي فورًا.")

    st.subheader("⚡ سيناريو جاهز بنقرة واحدة")
    scenarios = load_scenarios()
    cols = st.columns(3)
    for i, sc in enumerate(scenarios):
        if cols[i].button(sc["title_ar"], key=f"drug_sc_{i}"):
            st.session_state["drug_report"] = check_medications(
                sc["drugs"], patient_conditions=sc.get("patient_conditions", [])
            )
            st.session_state["drug_label"] = sc["title_ar"]

    st.divider()
    st.subheader("✍️ أو افحص أدويتك أنت")
    drug_text = st.text_area(
        "اكتب كل دواء في سطر (بالعربية أو الإنجليزية) — مثال:\nبنادول\nبروفين\nGlucophage",
        height=120,
        key="drug_free_text",
    )
    conds = st.multiselect(
        "حالات خاصة (اختياري)",
        ["قصور الكلى", "شاي", "قهوة", "كالسيوم"],
        key="drug_conditions",
        placeholder="اختر من القائمة",
    )
    if st.button("🔍 افحص أدويتي", key="drug_run_free"):
        drugs = [line.strip() for line in drug_text.splitlines() if line.strip()]
        if not drugs:
            st.warning("اكتب دواءً واحدًا على الأقل.")
        else:
            st.session_state["drug_report"] = check_medications(drugs, patient_conditions=conds)
            st.session_state["drug_label"] = "أدويتك المدخلة"

    st.divider()
    if st.session_state.get("drug_report"):
        st.subheader(f"📋 النتيجة — {st.session_state.get('drug_label', '')}")
        render_drug_report(st.session_state["drug_report"])
    else:
        st.info("اختر سيناريو جاهزًا بالأعلى، أو اكتب أدويتك — ثم ستظهر النتيجة هنا.")

# ===========================================================================
# TAB 3 — Dosage card
# ===========================================================================
with tab3:
    st.header("📅 بطاقة الجرعات اليومية لكبار السن")
    st.markdown("رتّب أدوية والدك أو والدتك على أوقات اليوم — واطبع بطاقة كبيرة واضحة، أو أرسلها واتساب.")

    if "dosage_meds" not in st.session_state:
        st.session_state["dosage_meds"] = [
            {"uid": 1, "drug": "Glucophage", "dose": "500 ملغ", "times": ["☀️ الصباح", "🌆 المساء"], "note": "بعد الأكل"},
            {"uid": 2, "drug": "Vitamin D", "dose": "1000 وحدة", "times": ["☀️ الصباح"], "note": "مع الفطور"},
            {"uid": 3, "drug": "Iron", "dose": "حبة واحدة", "times": ["🌆 المساء"], "note": "بعيدًا عن الشاي بساعتين"},
        ]
        st.session_state["dosage_uid"] = 4

    patient_name = st.text_input("اسم المريض", value="الحاج محمد", key="dosage_patient")

    st.subheader("💊 الأدوية ومواعيدها")
    meds = st.session_state["dosage_meds"]
    remove_uid = None
    for med in meds:
        uid = med["uid"]
        c1, c2, c3, c4, c5 = st.columns([3, 2, 4, 2, 1])
        med["drug"] = c1.text_input("الدواء", value=med["drug"], key=f"med_drug_{uid}")
        med["dose"] = c2.text_input("الجرعة", value=med["dose"], key=f"med_dose_{uid}")
        med["times"] = c3.multiselect(
            "الأوقات", SLOT_LABELS, default=med["times"], key=f"med_times_{uid}",
            placeholder="اختر الأوقات",
        )
        med["note"] = c4.text_input("ملاحظة", value=med.get("note", ""), key=f"med_note_{uid}")
        if c5.button("🗑️ حذف", key=f"med_del_{uid}"):
            remove_uid = uid
    if remove_uid is not None:
        st.session_state["dosage_meds"] = [m for m in meds if m["uid"] != remove_uid]
        st.rerun()
    if st.button("➕ أضف دواءً", key="dosage_add"):
        uid = st.session_state["dosage_uid"]
        st.session_state["dosage_uid"] = uid + 1
        st.session_state["dosage_meds"].append(
            {"uid": uid, "drug": "", "dose": "", "times": ["☀️ الصباح"], "note": ""}
        )
        st.rerun()

    st.divider()
    if st.button("✨ توليد البطاقة", key="dosage_generate"):
        meds_in = [
            {
                "drug": m["drug"],
                "dose": m["dose"],
                "times": [SLOT_LABEL_TO_KEY[t] for t in m["times"]],
                "note": m.get("note", ""),
            }
            for m in st.session_state["dosage_meds"]
            if m["drug"].strip()
        ]
        if not meds_in:
            st.warning("أضف دواءً واحدًا على الأقل.")
        else:
            drug_names = [m["drug"] for m in meds_in]
            try:
                drug_report = check_medications(drug_names, allow_rxnorm=False)
                warnings = drug_report.get("warnings", [])
            except Exception:
                warnings = []
            schedule = build_schedule(meds_in)
            st.session_state["dosage_schedule"] = schedule
            st.session_state["dosage_warnings"] = warnings
            st.session_state["dosage_meds_in"] = meds_in
            st.session_state["dosage_whatsapp"] = None
            try:
                with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
                    pdf_path = tmp.name
                result = generate_dosage_card(
                    patient_name, meds_in, warnings=warnings, out_pdf_path=pdf_path
                )
                st.session_state["dosage_pdf_bytes"] = Path(result["pdf_path"]).read_bytes()
                st.session_state["dosage_whatsapp"] = result["whatsapp_summary_text"]
                st.session_state["dosage_pdf_ok"] = True
            except Exception as exc:
                st.session_state["dosage_pdf_ok"] = False
                st.session_state["dosage_pdf_error"] = str(exc)
                # Fallback: WhatsApp text without the PDF
                from core.dosage_card_generator import build_whatsapp_text

                st.session_state["dosage_whatsapp"] = build_whatsapp_text(
                    patient_name, schedule, warnings
                )

    if st.session_state.get("dosage_schedule"):
        st.subheader("👀 معاينة البطاقة")
        render_schedule_preview(st.session_state["dosage_schedule"])
        read_aloud_widget(
            dosage_speech_text(
                st.session_state["dosage_schedule"],
                patient_name,
                st.session_state.get("dosage_warnings", []),
            ),
            "dosage",
        )
        st.markdown(TRUST_HTML, unsafe_allow_html=True)
        for w in st.session_state.get("dosage_warnings", []):
            st.markdown(
                f'<div class="card card-yellow"><b class="lbl"><span>⚠️</span> {w["title_ar"]}</b><br>'
                f'{_bidi_numbers(w["detail_ar"])}</div>',
                unsafe_allow_html=True,
            )
        st.divider()
        if st.session_state.get("dosage_pdf_ok") and st.session_state.get("dosage_pdf_bytes"):
            st.download_button(
                "⬇️ تحميل بطاقة الجرعات (PDF) — جاهزة للطباعة",
                data=st.session_state["dosage_pdf_bytes"],
                file_name="dosage_card.pdf",
                mime="application/pdf",
                key="dosage_download",
            )
        elif st.session_state.get("dosage_pdf_ok") is False:
            st.warning(
                "تعذر توليد ملف PDF على هذا الخادم الآن — "
                "يمكنك نسخ رسالة الواتساب بالأسفل بدلًا منه، "
                "أو طباعة الجدول من متصفحك."
            )
        if st.session_state.get("dosage_whatsapp"):
            st.link_button(
                "💬 إرسال جدول الجرعات عبر واتساب",
                "https://wa.me/?text="
                + urllib.parse.quote(st.session_state["dosage_whatsapp"]),
            )
            st.subheader("💬 أو انسخ رسالة الواتساب")
            st.code(st.session_state["dosage_whatsapp"], language=None)
        render_feedback("dosage")

# ===========================================================================
# TAB 4 — Business model & impact
# ===========================================================================
with tab4:
    st.header("💼 نموذج العمل والأثر")
    st.markdown("كيف يتحول «شِفاء AI» من مشروع هاكاثون إلى خدمة مستدامة تخدم المرضى والمختبرات والصيدليات؟")

    st.subheader("(أ) كيف يحقق «شِفاء AI» أرباحًا مستدامة؟")
    b1, b2, b3 = st.columns(3)
    with b1:
        st.markdown(
            '<div class="card card-neutral"><h3>🆓 مجاني للمرضى</h3>'
            "<p>تفسير التحاليل وفحص الأدوية مجاني للمريض بحد يومي "
            "(مثلًا 3 فحوصات يوميًا) — لينتشر التطبيق بين الناس، "
            "ولأن الصحة حق للجميع.</p></div>",
            unsafe_allow_html=True,
        )
    with b2:
        st.markdown(
            '<div class="card card-neutral"><h3>🏥 اشتراك المختبرات</h3>'
            "<p>اشتراك شهري للمختبر يدفع مقابله ليطبع مع كل تحليل: "
            "شرحًا عربيًا مبسطًا + بطاقة جرعات — فيميّز المختبر نفسه "
            "عن منافسيه بخدمة يفهمها المريض.</p></div>",
            unsafe_allow_html=True,
        )
    with b3:
        st.markdown(
            '<div class="card card-neutral"><h3>💊 اشتراك الصيدليات</h3>'
            "<p>اشتراك شهري للصيدلية يفحص به كل وصفة (تداخلات + تكرار) "
            "ويطبع بطاقة الجرعات اليومية مع كل صرفة — "
            "خدمة ترفع ثقة الزبائن وتقلل الأخطاء الدوائية.</p></div>",
            unsafe_allow_html=True,
        )

    st.divider()
    st.subheader("(ب) حاسبة العائد التفاعلية — للمختبر أو الصيدلية")
    st.markdown("غيّر الأرقام وشاهد التقدير فورًا. **كل الأرقام تقديرية توضيحية وليست وعدًا بالدخل.**")
    r1, r2, r3 = st.columns(3)
    subscribers = r1.number_input("عدد المختبرات/الصيدليات المشتركة", min_value=1, max_value=1000, value=10, step=1)
    price = r2.number_input("سعر الاشتراك الشهري ($)", min_value=1, max_value=500, value=20, step=1)
    reports_day = r3.number_input("متوسط التقارير المطبوعة يوميًا لكل مشترك", min_value=0, max_value=500, value=30, step=1)
    monthly_revenue = subscribers * price
    yearly_revenue = monthly_revenue * 12
    monthly_reports = subscribers * reports_day * 30
    m1, m2, m3 = st.columns(3)
    m1.metric("💰 الإيراد الشهري التقديري", f"${monthly_revenue:,}")
    m2.metric("📈 الإيراد السنوي التقديري", f"${yearly_revenue:,}")
    m3.metric("🖨️ تقارير مطبوعة شهريًا", f"{monthly_reports:,}")
    st.caption(
        "المعادلة: الإيراد الشهري = عدد المشتركين × سعر الاشتراك الشهري. "
        "الأرقام افتراضية لأغراض العرض فقط."
    )

    st.divider()
    st.subheader("(ج) المعمارية التقنية والجودة")
    st.markdown(
        "- **المحركات:** Python خالص — محلل تحاليل + حارس أمان + محرك تداخلات + مولّد بطاقات\n"
        "- **قواعد البيانات:** JSON محلية موثقة (30 تحليلًا، 40 دواءً، 35 تداخلًا)\n"
        "- **مصادر حية مجانية:** OpenFDA Drug Label API + RxNorm API (بدون مفاتيح)\n"
        "- **قراءة الصور:** Tesseract OCR محلي مجاني (عربي + إنجليزي)\n"
        "- **الواجهة:** Streamlit — تُنشر مجانًا على Streamlit Community Cloud\n"
        "- **التكلفة التشغيلية: $0.00** — لا خوادم مدفوعة ولا مفاتيح مدفوعة"
    )
    st.markdown(
        '<div class="card card-green"><b>✅ الجودة: 139 / 139 اختبارًا آليًا ناجحًا (100% PASS)</b><br>'
        "المرحلة 1: 23 اختبارًا • المرحلة 2: 36 اختبارًا • المرحلة 3: 27 اختبارًا — "
        "تشمل اختبارين حيّين للاتصال بـ OpenFDA وRxNorm.</div>",
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="card card-neutral"><b>🎯 الأثر:</b> مريض يفهم تحليله بلغته، '
        "وصيدلي يكتشف تكرارًا دوائيًا خفيًا قبل وقوع الضرر، "
        "وكبير سن يأخذ دواءه في وقته الصحيح ببطاقة كبيرة واضحة.</div>",
        unsafe_allow_html=True,
    )

# ===========================================================================
# TAB 5 — About, how it works, privacy, contact (global standards)
# ===========================================================================
with tab5:
    st.header("ℹ️ من نحن؟")
    st.markdown(
        "«شِفاء AI» مشروع فريق **بوصلة الذكاء (BOUSLAT AL-DHAKA)** "
        "بقيادة وليد صادق شمهان، وُلد في هاكاثون **شِراع 2026** "
        "ليساعد المريض العربي أن يفهم تحليله وأدويته بلغته البسيطة. "
        "نحن طلاب تقنية معلومات، ولسنا أطباء — لذلك صممنا الأداة "
        "للتوعية فقط، وحدودها معلنة دائمًا."
    )
    st.divider()
    st.header("⚙️ كيف يعمل؟")
    st.markdown(
        "- **قواعد وبيانات موثقة، لا تخمين:** 30 تحليلًا بنطاقاتها "
        "المرجعية، 40 دواءً، 35 تداخلًا دوائيًا — في قاعدة بيانات "
        "محلية إصدار 1.0 (آخر تحديث 2026-11-20).\n"
        "- **حارس الأمان:** أي رقم يُقرأ من صورة بثقة أقل من 80% "
        "يُوقف تفسيره ويُطلب تأكيده من الورقة — في الطب، قول "
        "«يحتاج تأكيدًا» أفضل من إجابة خاطئة بثقة.\n"
        "- **مراجعتك أولًا:** الأرقام المقروءة تظهر لك قابلة للتصحيح "
        "قبل أي تفسير.\n"
        "- **حدود مقصودة:** لا تشخيص، لا وصف دواء، لا تغيير جرعات. "
        "القرار دائمًا للطبيب أو الصيدلي.\n"
        "- **مصدر كل حكم:** تحت كل بطاقة تحليل زر «من أين جاء هذا "
        "الحكم؟» يعرض النطاق المرجعي ومصدره."
    )
    st.divider()
    st.header("🔒 سياسة الخصوصية — بلغة بسيطة")
    st.markdown(
        "- **لا نحفظ تقاريرك:** الصورة أو الملف الذي ترفعه يُعالج "
        "لقراءة الأرقام فقط، ولا يُخزَّن على الخادم ولا يُشارك.\n"
        "- **لا حسابات ولا تتبع:** لا نطلب اسمك ولا رقمك، ولا "
        "نتتبعك بإعلانات.\n"
        "- **تفضيلاتك على جهازك فقط:** وضع كبار السن والجولة "
        "التعريفية تُحفظ في متصفحك (localStorage) ولا تصلنا.\n"
        "- **ملاحظاتك اختيارية:** زر «هل كان الشرح واضحًا؟» يبقى في "
        "جلستك ولا يرسل بياناتك الصحية لأحد.\n"
        "- **الاتصال مشفر** عبر HTTPS من منصة الاستضافة.\n"
        "- عند إغلاق الصفحة تختفي بيانات جلستك."
    )
    st.divider()
    st.header("✉️ تواصل وملاحظات")
    st.markdown(
        "وجدت خطأ في شرح أو رقم؟ أخبرنا فورًا — تصحيح الخطأ الطبي "
        "أولوية عندنا.\n\n"
        f"- واتساب: [راسل فريق شِفاء AI]({FEEDBACK_WHATSAPP})\n"
        f"- البريد: {CONTACT_EMAIL} "
        "(بريد مؤقت مُعلَّم حتى يُفعَّل بريد الفريق الرسمي)\n\n"
        "📱 **تثبيت على الشاشة الرئيسية:** من قائمة متصفح هاتفك اختر "
        "«إضافة إلى الشاشة الرئيسية» ليصلك التطبيق بنقرة واحدة."
    )
    st.markdown(TRUST_HTML, unsafe_allow_html=True)

st.markdown(
    '<div class="footer">شِفاء AI — فريق «بوصلة الذكاء» • هاكاثون شِراع 2026<br>'
    "🛡️ " + TRUST_LINE + "<br>📌 " + DISCLAIMER + "</div>",
    unsafe_allow_html=True,
)
