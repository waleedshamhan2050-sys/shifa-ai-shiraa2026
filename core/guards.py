# -*- coding: utf-8 -*-
"""Upload hardening (global-standards follow-up, 9 Dec 2026) — pure.

Friendly Arabic validation before any processing, and a basic
per-session rate limit so the free server cannot be flooded by one
session. No patient data is stored; timestamps live in session state.
"""
from pathlib import Path

ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg"}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB — plenty for a lab photo
RATE_LIMIT = 10          # uploads per window, per session
RATE_WINDOW_SECONDS = 600


def validate_upload(filename, size_bytes):
    """Return a friendly Arabic error string, or None when acceptable."""
    suffix = Path(str(filename or "")).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        return (
            "نوع الملف غير مدعوم. ماذا تفعل الآن؟ ارفع صورة التحليل "
            "(JPG أو PNG) أو ملف PDF فقط."
        )
    if not size_bytes:
        return (
            "الملف فارغ. ماذا تفعل الآن؟ اختر صورة التحليل من جديد، "
            "أو أدخل القيم يدويًا من القسم التالي."
        )
    if size_bytes > MAX_UPLOAD_BYTES:
        return (
            "حجم الملف كبير جدًا (الحد 10 ميغابايت). ماذا تفعل الآن؟ "
            "صوّر الورقة من جديد بجودة عادية لا عالية جدًا، أو أدخل "
            "القيم يدويًا من القسم التالي."
        )
    return None


def check_rate_limit(timestamps, now, limit=RATE_LIMIT,
                     window=RATE_WINDOW_SECONDS):
    """(allowed, retry_after_seconds, pruned_timestamps).

    timestamps: previous upload times (epoch seconds) in this session.
    """
    recent = [t for t in (timestamps or []) if now - t < window]
    if len(recent) >= limit:
        retry_after = int(window - (now - min(recent))) + 1
        return False, retry_after, recent
    return True, 0, recent
