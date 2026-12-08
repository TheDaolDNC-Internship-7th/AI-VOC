"""일정 예약 도구 (업체 영업시간 기준 빈 시간 계산, 예약 생성·조회)."""
from __future__ import annotations

import re
from datetime import datetime, timedelta

from .. import config, db

WEEKDAYS = "월화수목금토일"


def _slots_for_day(company: dict, day: datetime) -> list[str]:
    closed = db.jload(company.get("closed_days"), [6])
    if day.weekday() in closed:
        return []
    step = config.get()["booking"]["slot_minutes"]
    oh, om = map(int, (company.get("open_time") or "09:00").split(":"))
    ch, cm = map(int, (company.get("close_time") or "18:00").split(":"))
    t = day.replace(hour=oh, minute=om, second=0, microsecond=0)
    end = day.replace(hour=ch, minute=cm, second=0, microsecond=0)
    out = []
    while t + timedelta(minutes=step) <= end:
        if t > datetime.now():
            out.append(t.strftime("%Y-%m-%d %H:%M"))
        t += timedelta(minutes=step)
    return out


def available_slots(company: dict, date: str | None = None, limit_per_day: int = 8) -> dict[str, list[str]]:
    """{날짜: [빈 시간…]}. date(YYYY-MM-DD) 를 주면 그 날만."""
    taken = {r["slot_at"] for r in db.all(
        "SELECT slot_at FROM bookings WHERE company_id = ? AND status = 'booked'", (company["id"],))}
    days = config.get()["booking"]["days_ahead"]
    today = datetime.now()
    result: dict[str, list[str]] = {}
    for i in range(days + 1):
        d = today + timedelta(days=i)
        key = d.strftime("%Y-%m-%d")
        if date and key != date:
            continue
        free = [s for s in _slots_for_day(company, d) if s not in taken]
        if free:
            result[key] = free[:limit_per_day]
    return result


def create(company: dict, customer: dict, slot_at: str, note: str = "", conversation_id: int | None = None) -> dict:
    slot_at = slot_at.strip()[:16]
    day = slot_at[:10]
    free = available_slots(company, day, limit_per_day=100).get(day, [])
    if slot_at not in free:
        return {"ok": False, "reason": f"{slot_at} 은(는) 예약할 수 없는 시간입니다.",
                "alternatives": free[:5]}
    bid = db.insert("bookings", {
        "company_id": company["id"], "customer_id": customer["id"], "conversation_id": conversation_id,
        "slot_at": slot_at, "note": note[:300], "status": "booked", "created_at": db.now()})
    return {"ok": True, "booking_id": bid, "slot_at": slot_at, "note": note}


def my_bookings(company: dict, customer: dict) -> list[dict]:
    return db.all("""SELECT id, slot_at, note, status FROM bookings WHERE company_id = ? AND customer_id = ?
                     ORDER BY slot_at DESC LIMIT 10""", (company["id"], customer["id"]))


def label(slot: str) -> str:
    d = datetime.strptime(slot, "%Y-%m-%d %H:%M")
    return f"{d.month}/{d.day}({WEEKDAYS[d.weekday()]}) {d.strftime('%H:%M')}"


# -------- 가짜 모드용 자연어 날짜·시간 파싱 (실제 모드는 LLM 이 slot_at 인자를 채운다)

def parse_datetime(text: str) -> tuple[str | None, str | None]:
    """'내일 오후 3시', '12월 10일 14:00', '모레 10시 반' → ('YYYY-MM-DD', 'HH:MM')"""
    now = datetime.now()
    date = None
    if "모레" in text:
        date = now + timedelta(days=2)
    elif "내일" in text:
        date = now + timedelta(days=1)
    elif "오늘" in text:
        date = now
    m = re.search(r"(\d{1,2})\s*월\s*(\d{1,2})\s*일", text) or re.search(r"\b(\d{1,2})/(\d{1,2})\b", text)
    if m:
        mo, da = int(m.group(1)), int(m.group(2))
        try:
            date = now.replace(month=mo, day=da)
            if date.date() < now.date():
                date = date.replace(year=now.year + 1)
        except ValueError:
            date = None
    time_s = None
    m = re.search(r"(\d{1,2}):(\d{2})", text)
    if m:
        time_s = f"{int(m.group(1)):02d}:{m.group(2)}"
    else:
        m = re.search(r"(오전|오후)?\s*(\d{1,2})\s*시\s*(반|30분)?", text)
        if m:
            h = int(m.group(2))
            if m.group(1) == "오후" and h < 12:
                h += 12
            elif not m.group(1) and 1 <= h <= 7:
                h += 12   # '3시' 는 영업시간 기준으로 오후로 본다
            time_s = f"{h:02d}:{'30' if m.group(3) else '00'}"
    return (date.strftime("%Y-%m-%d") if date else None), time_s
