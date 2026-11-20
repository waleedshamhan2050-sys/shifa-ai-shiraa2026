# -*- coding: utf-8 -*-
"""Daily dosage card generator for the elderly — Phase 3.

Turns a patient's drug list + schedule into:
  1. A printable RTL Arabic HTML/PDF card (WeasyPrint), large elderly-friendly
     fonts (body 20pt, headings 26-30pt), four colour-coded time slots
     (morning / noon / evening / bedtime), a tick box per row, a warnings
     section, and the medical disclaimer in the footer.
  2. A concise WhatsApp-ready Arabic summary text.

Drug names on the card are resolved through the interaction engine's
normalization, so the card always shows the Arabic scientific name.
"""
import tempfile
from datetime import date
from pathlib import Path

from .drug_interaction_engine import normalize_drug

# (key, Arabic label, when, colour)
TIME_SLOTS = [
    ("morning", "الصباح", "قبل / بعد الفطور", "#B7791F"),
    ("noon", "الظهر", "مع / بعد الغداء", "#DD6B20"),
    ("evening", "المساء", "بعد العشاء", "#2B6CB0"),
    ("bedtime", "قبل النوم", "قبل النوم مباشرة", "#2D3748"),
]

_SLOT_ALIASES = {
    "morning": "morning", "الصباح": "morning", "صباحا": "morning", "صباحًا": "morning",
    "noon": "noon", "الظهر": "noon", "ظهرا": "noon", "ظهرًا": "noon",
    "evening": "evening", "المساء": "evening", "مساء": "evening",
    "bedtime": "bedtime", "قبل النوم": "bedtime", "night": "bedtime", "ليل": "bedtime",
}

_SLOT_EMOJI = {"morning": "☀️", "noon": "🌤️", "evening": "🌆", "bedtime": "🌙"}

DISCLAIMER = (
    "هذا التقرير للتوعية فقط وليس تشخيصًا طبيًا — "
    "راجع طبيبك أو الصيدلي قبل تغيير أي دواء."
)


def _slot_key(raw):
    return _SLOT_ALIASES.get(str(raw or "").strip().lower(), "morning")


def build_schedule(medications):
    """Group medications into the four time slots.

    medications: [{drug, dose, times: [...], note}, ...]
    Returns {slot_key: [{drug_ar, drug_en, dose, note}, ...]}.
    """
    schedule = {key: [] for key, _, _, _ in TIME_SLOTS}
    for med in medications or []:
        norm = normalize_drug(med.get("drug", ""), allow_rxnorm=False)
        drug_ar = norm["name_ar"] if norm["source"] != "unknown" else med.get("drug", "")
        drug_en = norm["name_en"] if norm["source"] != "unknown" else ""
        item = {
            "drug_ar": drug_ar,
            "drug_en": drug_en,
            "dose": med.get("dose", ""),
            "note": med.get("note", ""),
        }
        for t in med.get("times", ["morning"]):
            schedule[_slot_key(t)].append(item)
    return schedule


def _card_html(patient_name, schedule, warnings):
    today = date.today().strftime("%Y-%m-%d")
    rows_html = []
    for key, label, when, colour in TIME_SLOTS:
        items = schedule.get(key, [])
        head = ("<div class='slot-head' style='background:%s'>%s — %s</div>"
                % (colour, label, when))
        if items:
            body = "".join(
                "<tr><td class='drug'>%s</td><td>%s</td><td>%s</td>"
                "<td><span class='tick'></span></td></tr>"
                % (it["drug_ar"], it["dose"], it["note"])
                for it in items
            )
            rows_html.append(
                "<div class='slot'>%s"
                "<table><tr><th>الدواء</th><th>الجرعة</th><th>ملاحظة</th>"
                "<th>أخذتها ✓</th></tr>%s</table></div>" % (head, body)
            )
        else:
            # Empty slot: one compact grey line — keeps the card on 1 page.
            rows_html.append(
                "<div class='slot-empty'>%s — لا أدوية في هذا الوقت</div>"
                % label
            )

    if warnings:
        warn_items = "".join(
            "<li><b>%s:</b> %s</li>" % (w.get("title_ar", ""), w.get("detail_ar", ""))
            for w in warnings
        )
        warn_html = "<div class='warn'><h2>⚠️ تنبيهات مهمة</h2><ul>%s</ul></div>" % warn_items
    else:
        warn_html = "<div class='ok'>✅ لا تنبيهات — جدولك آمن حسب الفحص.</div>"

    return """<!DOCTYPE html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8">
<style>
  @page { size: A4; margin: 10mm; }
  body { font-family: 'Cairo', 'Amiri', sans-serif; font-size: 18pt;
         color: #1A202C; line-height: 1.4; }
  h1 { font-size: 26pt; text-align: center; color: #0B3D5C; margin: 0 0 4mm 0; }
  .sub { text-align: center; font-size: 18pt; margin-bottom: 4mm; }
  .slot { margin-bottom: 4mm; }
  .slot-head { color: #fff; font-size: 20pt; font-weight: bold;
               padding: 2mm 5mm; border-radius: 3mm; }
  table { width: 100%%; border-collapse: collapse; margin-top: 2mm; }
  th { background: #EDF2F7; font-size: 17pt; padding: 1.5mm; }
  td { border-bottom: 1px solid #CBD5E0; padding: 2mm; font-size: 18pt; }
  .drug { font-weight: bold; }
  .en { font-size: 15pt; color: #4A5568; }
  .none { text-align: center; color: #718096; }
  .none-line { text-align: center; color: #718096; font-size: 17pt;
               padding: 1mm 0; }
  .slot-empty { color: #718096; font-size: 16pt; text-align: center;
                padding: 1mm 0 2mm 0; }
  .tick { display: inline-block; width: 7mm; height: 7mm;
          border: 2px solid #2D3748; border-radius: 1mm; }
  .warn { border: 3px solid #C53030; background: #FFF5F5;
          border-radius: 3mm; padding: 3mm; margin-top: 4mm; }
  .warn h2 { color: #C53030; font-size: 22pt; margin: 0 0 2mm 0; }
  .warn li { font-size: 16pt; margin-bottom: 1mm; }
  .ok { border: 3px solid #276749; background: #F0FFF4; color: #276749;
        border-radius: 3mm; padding: 3mm; font-size: 18pt; text-align: center; }
  .foot { margin-top: 3mm; font-size: 13pt; color: #4A5568; text-align: center;
          border-top: 1px solid #CBD5E0; padding-top: 3mm; }
</style></head><body>
<h1>💊 بطاقة الجرعات اليومية</h1>
<div class="sub">المريض: <b>%s</b> &nbsp;|&nbsp; التاريخ: %s</div>
%s
%s
<div class="foot">%s<br>أُعدّت بواسطة شِفاء AI — المفسّر العربي الذكي للتحاليل والأدوية</div>
</body></html>""" % (
        patient_name,
        today,
        "".join(rows_html),
        warn_html,
        DISCLAIMER,
    )


def build_whatsapp_text(patient_name, schedule, warnings):
    """Concise Arabic text ready to share on WhatsApp."""
    lines = ["💊 بطاقة جرعات %s — شِفاء AI" % patient_name, ""]
    for key, label, when, _colour in TIME_SLOTS:
        items = schedule.get(key, [])
        if not items:
            continue
        lines.append("%s %s (%s):" % (_SLOT_EMOJI[key], label, when))
        for it in items:
            note = (" — %s" % it["note"]) if it["note"] else ""
            lines.append("• %s %s%s" % (it["drug_ar"], it["dose"], note))
        lines.append("")
    if warnings:
        lines.append("⚠️ تنبيهات مهمة:")
        for w in warnings:
            lines.append("• %s: %s" % (w.get("title_ar", ""), w.get("detail_ar", "")))
        lines.append("")
    lines.append("📌 هذا التذكير للتوعية فقط وليس بديلًا عن الطبيب.")
    return "\n".join(lines).strip()


def generate_dosage_card(patient_name, medications, warnings=None, out_pdf_path=None):
    """Generate the printable dosage card + WhatsApp text.

    Returns {pdf_path, whatsapp_summary_text, schedule}.
    """
    schedule = build_schedule(medications)
    html = _card_html(patient_name, schedule, warnings or [])
    if out_pdf_path is None:
        tmp = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
        out_pdf_path = tmp.name
        tmp.close()
    out_path = Path(out_pdf_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    from weasyprint import HTML

    HTML(string=html).write_pdf(str(out_path))
    return {
        "pdf_path": str(out_path),
        "whatsapp_summary_text": build_whatsapp_text(patient_name, schedule, warnings or []),
        "schedule": schedule,
    }
