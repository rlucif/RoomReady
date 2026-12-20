"""Guest-message tagger: language, department, urgency and room number.

Default method is transparent keyword rules covering English, Hindi
(Devanagari), Hinglish, Thai and Vietnamese, the languages a Bodh Gaya pilgrim
hotel actually receives. If a local Ollama model is running and the
ROOMREADY_LLM_MODEL environment variable names it, the tagger asks the model
first and falls back to the rules on any error, so the demo never depends on it.
"""

from __future__ import annotations

import json
import os
import re
import unicodedata
import urllib.request
from dataclasses import dataclass, field

DEPARTMENTS = ["Maintenance", "Housekeeping", "Front desk", "F&B"]

KEYWORDS = {
    "Maintenance": [
        # English
        "heater", "ac", "a/c", "air con", "geyser", "hot water", "leak", "leaking", "light", "bulb",
        "fan", "plug", "socket", "power", "lock", "door", "toilet", "flush", "tap", "smoke",
        "spark", "broken", "not working", "stuck", "wifi not",
        # Hinglish / Hindi
        "kaam nahi", "kharab", "band ho", "paani nahi", "garam paani", "bijli",
        "गीज़र", "हीटर", "खराब", "काम नहीं", "पानी", "बिजली", "लाइट",
        # Thai
        "ฮีตเตอร์", "แอร์", "น้ำร้อน", "ไฟ", "เสีย", "รั่ว", "ประตู", "ห้องน้ำ",
        # Vietnamese
        "máy sưởi", "điều hòa", "nước nóng", "hỏng", "đèn", "rò", "cửa",
    ],
    "Housekeeping": [
        "towel", "towels", "bedsheet", "sheet", "pillow", "blanket", "extra bed", "clean",
        "cleaning", "dirty", "ganda", "safai", "soap", "toiletries", "dustbin",
        "तौलिया", "चादर", "सफाई", "कंबल",
        "ผ้าเช็ดตัว", "ผ้าห่ม", "หมอน", "ทำความสะอาด", "เตียงเสริม",
        "khăn", "chăn", "gối", "dọn phòng", "giường phụ",
    ],
    "Front desk": [
        "checkout", "check out", "check-out", "late checkout", "taxi", "cab", "password",
        "wi-fi", "wifi", "bill", "invoice", "key", "booking", "temple", "guide", "airport",
        "चेकआउट", "टैक्सी",
        "เช็คเอาท์", "แท็กซี่", "รหัส",
        "trả phòng", "taxi", "mật khẩu",
    ],
    "F&B": [
        "breakfast", "lunch", "dinner", "food", "veg", "tea", "coffee", "flask", "water bottle",
        "menu", "khana", "chai", "nashta",
        "नाश्ता", "खाना", "चाय",
        "อาหาร", "มังสวิรัติ", "ชา", "กาแฟ",
        "bữa sáng", "đồ ăn", "chay", "trà",
    ],
}

HIGH_WORDS = [
    "urgent", "emergency", "asap", "immediately", "jaldi", "turant", "help", "smoke",
    "fire", "spark", "leak", "leaking", "stuck", "very cold", "thand", "not opening",
    "तुरंत", "जल्दी", "ด่วน", "ช่วย", "หนาว", "gấp", "lạnh", "khẩn",
]
LOW_HINTS = ["please send", "can we", "possible", "kya hai", "ขอ", "cho tôi", "?"]

HINGLISH_MARKERS = ["hai", "nahi", "kar", "kya", "jaldi", "chahiye", "bahut", "ganda", "abhi", "kaam", "do"]
VIETNAMESE_CHARS = set("ăâđêôơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ")


@dataclass
class TagResult:
    text: str
    language: str
    department: str
    urgency: str
    room: int | None
    confidence: float
    matched: list[str] = field(default_factory=list)
    method: str = "rules"


def detect_language(text: str) -> str:
    if re.search(r"[\u0E00-\u0E7F]", text):
        return "Thai"
    if re.search(r"[\u0900-\u097F]", text):
        return "Hindi"
    if re.search(r"[\u0D80-\u0DFF]", text):
        return "Sinhala"
    lower = text.lower()
    if any(ch in VIETNAMESE_CHARS for ch in lower):
        return "Vietnamese"
    words = set(re.findall(r"[a-z]+", lower))
    if len(words & set(HINGLISH_MARKERS)) >= 2:
        return "Hinglish"
    return "English"


def _contains(text: str, kw: str) -> bool:
    # Latin keywords match on word boundaries; other scripts match as substrings
    if re.fullmatch(r"[a-z0-9 /\-]+", kw):
        return re.search(r"(?<![a-z])" + re.escape(kw) + r"(?![a-z])", text) is not None
    return kw in text


def extract_room(text: str) -> int | None:
    m = re.search(r"(?<!\d)([1-4](?:0[1-9]|[12]\d|30))(?!\d)", text)
    return int(m.group(1)) if m else None


def tag_rules(text: str) -> TagResult:
    norm = unicodedata.normalize("NFC", text).lower()
    scores = {}
    hits = {}
    for dept, kws in KEYWORDS.items():
        found = [k for k in kws if _contains(norm, unicodedata.normalize("NFC", k))]
        hits[dept] = found
        scores[dept] = sum(1 + 0.5 * (len(k) > 6) for k in found)
    best = max(scores, key=scores.get)
    total = sum(scores.values())
    if total == 0:
        best, conf = "Front desk", 0.3          # unknown requests go to a human at the desk
    else:
        conf = round(scores[best] / total, 2)

    high = [w for w in HIGH_WORDS if _contains(norm, w)]
    if high or (best == "Maintenance" and any(k in norm for k in ["smoke", "leak", "lock", "spark"])):
        urgency = "High"
    elif best in ("Maintenance", "F&B") or (best == "Housekeeping" and not any(h in norm for h in LOW_HINTS)):
        urgency = "Medium"
    else:
        urgency = "Low"
    return TagResult(text, detect_language(text), best, urgency, extract_room(text), conf,
                     hits[best] + high, "rules")


def _tag_llm(text: str, model: str, host: str) -> TagResult:
    prompt = (
        "You route guest messages in an Indian hotel. Reply with JSON only: "
        '{"language": str, "department": one of ' + json.dumps(DEPARTMENTS) +
        ', "urgency": "High"|"Medium"|"Low"}. Message: ' + text
    )
    body = json.dumps({"model": model, "prompt": prompt, "format": "json", "stream": False}).encode()
    req = urllib.request.Request(f"{host}/api/generate", body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        out = json.loads(json.loads(r.read())["response"])
    dept = out.get("department")
    urg = out.get("urgency")
    if dept not in DEPARTMENTS or urg not in ("High", "Medium", "Low"):
        raise ValueError("bad LLM output")
    return TagResult(text, out.get("language", detect_language(text)), dept, urg,
                     extract_room(text), 0.8, [], f"llm:{model}")


def tag(text: str) -> TagResult:
    model = os.environ.get("ROOMREADY_LLM_MODEL")
    if model:
        try:
            return _tag_llm(text, model, os.environ.get("OLLAMA_HOST", "http://localhost:11434"))
        except Exception:
            pass
    return tag_rules(text)
