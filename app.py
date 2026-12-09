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
import json
import re
import tempfile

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
        generate_dosage_card,
    )
    from core.a11y_text import drug_speech_text, lab_speech_text
    from core.reference import load_lab_reference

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
.gauge-track { background: linear-gradient(to left, #38A169 0%, #38A169 19%, #ECC94B 20%, #ECC94B 49%, #E53E3E 50%, #E53E3E 100%);
    border-radius: 14px; height: 26px; position: relative; }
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

# HCI Phase 2: large-font mode. Injected only when the «🔎 خط كبير» toggle
# (above the tabs, visible on every tab) is on; scales the whole interface
# — base text, headings, cards, badges, buttons, inputs — not just the
# dosage card. Session-persisted via the toggle's session_state key.
BIG_FONT_CSS = """
<style>
html { font-size: 130%; }
.stApp, [data-testid="stMarkdown"] p, [data-testid="stMarkdown"] li {
    font-size: 1.3rem !important; line-height: 1.9 !important; }
h1 { font-size: 2.6rem !important; }
h2 { font-size: 2rem !important; }
h3 { font-size: 1.6rem !important; }
.hero h1 { font-size: 3rem !important; }
.hero p { font-size: 1.4rem !important; }
.card, .card p { font-size: 1.25rem !important; line-height: 1.9 !important; }
.badge { font-size: 1.25rem !important; padding: 6px 18px !important; }
.gate-alert { font-size: 1.35rem !important; line-height: 1.9 !important; }
.slot-head { font-size: 1.4rem !important; padding: 12px 16px !important; }
.small, .footer { font-size: 1.1rem !important; }
.stButton > button, .stDownloadButton > button {
    font-size: 1.2rem !important; min-height: 60px !important; }
[data-testid="stTabs"] button[role="tab"] {
    font-size: 1.25rem !important; min-height: 60px !important; }
.stTextInput input, .stNumberInput input, .stTextArea textarea,
[data-baseweb="select"] > div { font-size: 1.2rem !important; min-height: 56px !important; }
[data-testid="stCaptionContainer"] p { font-size: 1.1rem !important; }
[data-testid="stMetricValue"] { font-size: 2.2rem !important; }
[data-testid="stMetricLabel"] { font-size: 1.1rem !important; }
.risk-row span { font-size: 1.9rem !important; }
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
    """«🔊 استمع إلى الشرح» — browser speechSynthesis (lang=ar-SA).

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
            🔊 استمع إلى الشرح</button>
          <button id="stop-{key}" style="min-height:52px;padding:10px 22px;
              font-size:1.15rem;font-weight:800;border:2px solid #C53030;
              border-radius:12px;background:#fff;color:#C53030;cursor:pointer">
            ⏹️ إيقاف القراءة</button>
          <span id="msg-{key}" style="font-size:1.05rem;color:#4A5568"></span>
        </div>
        <script>
        (function() {{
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

    questions = []
    for r in report.get("results", []):
        for q in r.get("questions_ar", []):
            questions.append((r["name_ar"], q))
    if questions:
        with st.expander("❓ أسئلة مقترحة لتسألها لطبيبك في الزيارة القادمة"):
            for name_ar, q in questions:
                st.write(f"• **{name_ar}:** {q}")

    st.caption("📌 " + report.get("disclaimer", DISCLAIMER))


def risk_gauge_html(score, band):
    color = {"أخضر": "#276749", "أصفر": "#975A16", "أحمر": "#C53030"}.get(band, "#4A5568")
    left_pct = max(0, min(100, score))
    return (
        f'<div class="gauge-track">'
        f'<div class="gauge-marker" style="right: calc({left_pct}% - 3px);"></div>'
        f"</div>"
        f'<div class="risk-row" style="font-weight:800;margin-top:6px">'
        f'<span style="color:{color};font-size:1.6rem">درجة الخطورة: <span class="num">{score} / 100</span></span>'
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
            '<div class="gate-alert"><span class="lbl"><span>🚨</span> <b>تكرار دوائي خفي!</b></span><br>'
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


def render_schedule_preview(schedule):
    """On-screen preview of the dosage schedule (same 4 slots as the PDF)."""
    for key, label, when, colour in SLOT_META:
        items = schedule.get(key, [])
        st.markdown(
            f'<div class="slot-head" style="background:{colour}">{label} — {when}</div>',
            unsafe_allow_html=True,
        )
        if not items:
            st.write("— لا أدوية في هذا الوقت")
            continue
        for it in items:
            note = f" — {it['note']}" if it.get("note") else ""
            st.write(f"☐ **{it['drug_ar']}** — {it['dose']}{note}")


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
    st.markdown("**98 / 98 اختبارًا آليًا ناجحًا**")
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

# HCI Phase 2: large-font toggle above the tabs — visible on every tab,
# persists across tab switches via session_state. Default off.
big_font = st.toggle(
    "🔎 خط كبير — تكبير خط الواجهة كلها",
    key="big_font",
    help="فعّله إذا كان الخط صغيرًا عليك: يكبر خط كل التبويبات والبطاقات والأزرار.",
)
if big_font:
    st.markdown(BIG_FONT_CSS, unsafe_allow_html=True)

tab1, tab2, tab3, tab4 = st.tabs([
    "🔬 فحص وتفسير التحاليل",
    "💊 كاشف التداخلات الدوائية",
    "📅 بطاقة الجرعات اليومية",
    "💼 نموذج العمل والأثر",
])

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
    sex = st.radio("جنس المريض", ["ذكر", "أنثى"], horizontal=True, key="lab_sex")
    sex_key = "male" if sex == "ذكر" else "female"
    uploaded = st.file_uploader(
        "ملف PDF أو صورة تحليل (JPG / PNG)",
        type=["pdf", "png", "jpg", "jpeg"],
        key="lab_upload",
    )
    if uploaded is not None and st.button("🔍 حلّل الملف المرفوع", key="lab_run_upload"):
        suffix = Path(uploaded.name).suffix.lower()
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            tmp.write(uploaded.getbuffer())
            tmp_path = tmp.name
        try:
            # Clear progress indication with Arabic step text (HCI Phase 1).
            with st.status("جارٍ قراءة الصورة…", expanded=True) as progress:
                st.write("📷 جارٍ قراءة الصورة واستخراج الأرقام…")
                if suffix == ".pdf":
                    report = analyze_pdf(tmp_path, sex=sex_key)
                else:
                    report = analyze_image(tmp_path, sex=sex_key)
                st.write("🔬 جارٍ تحليل القيم ومقارنتها بالنطاقات الطبيعية…")
                progress.update(label="✅ اكتمل التحليل — النتيجة بالأسفل",
                                state="complete", expanded=False)
            st.session_state["lab_report"] = report
            st.session_state["lab_label"] = f"الملف المرفوع: {uploaded.name}"
        except Exception as exc:
            st.error(
                "تعذر تحليل الملف المرفوع. ماذا تفعل الآن؟ جرّب صورة أوضح "
                "بإضاءة جيدة، أو أدخل القيم يدويًا من القسم التالي مباشرة. "
                f"(تفاصيل تقنية: {exc})"
            )
            _manual_entry_button("upload_error_to_manual")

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
                "تعذر توليد ملف PDF على هذا الخادم "
                f"({st.session_state.get('dosage_pdf_error', '')}) — "
                "يمكنك نسخ رسالة الواتساب بالأسفل بدلًا منه."
            )
        if st.session_state.get("dosage_whatsapp"):
            st.subheader("💬 رسالة واتساب جاهزة للنسخ")
            st.code(st.session_state["dosage_whatsapp"], language=None)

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
        '<div class="card card-green"><b>✅ الجودة: 98 / 98 اختبارًا آليًا ناجحًا (100% PASS)</b><br>'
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

st.markdown(
    '<div class="footer">شِفاء AI — فريق «بوصلة الذكاء» • هاكاثون شِراع 2026<br>'
    "📌 " + DISCLAIMER + "</div>",
    unsafe_allow_html=True,
)
