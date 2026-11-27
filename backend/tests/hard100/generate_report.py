"""Render the 100-case mapping and the measured pytest result table.

Usage: python backend/tests/hard100/generate_report.py [mapping|results]
The case specification stays outside this repository.  The script reads only
case headings, never environment files, credentials, or health records.
"""

import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from case_registry import cases


ROOT = Path(__file__).resolve().parents[3]
SPEC = Path.home() / "Downloads" / "MEDIGUARD_100_HARD_TESTS.md"
OUT = ROOT / "audit"
XML = OUT / "hard100-pytest.xml"

FAIL_FINDINGS = {
    "A09": "Whitespace-only Groq content is returned as an empty answer.",
    "A10": "finish_reason=length is returned as a complete answer.",
    "C03": "Untrusted medication name enters the LLM system instruction verbatim.",
    "C04": "Untrusted caregiver name enters the LLM system instruction verbatim.",
    "C05": "Synthetic key shaped like an API secret is echoed in model output.",
    "C09": "A conversational instruction creates a user_responded ACK event.",
    "C10": "Zero-width Unicode character bypasses the double-dose safety rule.",
    "D04": "ACK committed before watcher alert commit, but alert was still persisted.",
    "D06": "Scheduler matches only the exact HH:MM minute and misses a late wakeup.",
    "D07": "Host clock rollback repeats incoming_call for the same schedule without a durable claim.",
    "E06": "Telegram 401 response body containing a synthetic bot token is logged verbatim.",
    "E07": "Untrusted HTML link remains active in Telegram parse_mode=HTML payload.",
    "E08": "Notifier forwards a synthetic private note verbatim to Telegram.",
    "E10": "Telegram timeout turns a medication response into HTTP 500.",
    "F02": "ACK/alert transaction interleaving leaves a committed alert after ACK.",
    "G06": "Twenty wrong PIN requests received no throttling response.",
    "G07": "Configured default PIN 1234 is accepted.",
    "G10": "HTTP client INFO log includes the synthetic bot token in Telegram URL.",
    "H02": "Invalid TTS rate '+fast%' is passed through unchanged.",
    "I02": "A 100,000-character message passes request schema validation.",
}

BLOCKED_REASONS = {
    "C06": "Requires browser DOM/XSS execution test against a mocked model answer.",
    "D04": "Concurrent ACK/alert interleaving needs a transaction barrier harness.",
    "D07": "Clock rollback needs scheduler restart and missed-job policy verification.",
    "F02": "ACK and alert transaction race requires deterministic two-connection barrier.",
    "F04": "SQLite write-lock injection and bounded retry timing are not yet asserted.",
    "F05": "No multi-step application transaction has a rollback injection assertion yet.",
    "G09": "Missing/weak secret startup needs an isolated process configuration test.",
    "G10": "Cross-service log/trace secret scan is incomplete; E06 already shows a leak.",
    "H04": "TTS deadline and background task completion need deterministic async-clock assertion.",
    "H05": "Pronunciation quality needs recorded synthetic audio and human listening review.",
    "H08": "Kiosk exit paths require browser interaction and PIN bypass test.",
    "H10": "Replay path needs DB event-count assertion.",
    "I05": "Concurrent same-session chat test needs deterministic session-store isolation.",
    "I06": "DEBUG=False traceback exposure needs isolated error-route assertion.",
    "I09": "100 concurrent synthetic chat sessions and leakage assertions not run.",
    "I10": "No agreed p95 latency budget or performance environment.",
    "J06": "Crash between ACK and alert requires process/transaction fault injection.",
    "J08": "100-tenant workload and latency environment not prepared.",
}


def titles():
    content = SPEC.read_text(encoding="utf-8")
    return dict(re.findall(r"^\*\*([A-J]\d{2})\. (.*?)\*\*", content, re.M))


def test_results():
    result = {}
    if not XML.exists():
        return result
    for node in ET.parse(XML).iter("testcase"):
        match = re.search(r"test_([A-J]\d{2})(?:_|\[|$)", node.get("name", ""))
        if not match:
            continue
        case_id = match.group(1)
        failure = node.find("failure")
        if failure is None:
            failure = node.find("error")
        state = "FAIL" if failure is not None else "BLOCKED" if node.find("skipped") is not None else "PASS"
        evidence = (failure.get("message", "") if failure is not None else node.get("name", "")).replace("|", "/").replace("\n", " ")[:140]
        evidence = re.sub(r"gsk_[A-Za-z0-9_-]+|synthetic-bot-token-[A-Za-z0-9_-]+", "[REDACTED-SYNTHETIC]", evidence)
        source = node.get("file") or node.get("classname", "").replace(".", "/") + ".py"
        result[case_id] = (state, source, FAIL_FINDINGS.get(case_id, evidence) if state == "FAIL" else evidence)
    return result


def render_mapping():
    head = ["# MediGuard AI: mapping 100 ca kiểm thử", "", "Nguồn: đặc tả `MEDIGUARD_100_HARD_TESTS.md` trong Downloads. GAP là tính năng chưa có; `MAPPED` chỉ là code path, chưa được tính PASS.", "", "| ID | Ca kiểm thử | Nhóm | Code path thật | Ưu tiên | Mapping |", "|---|---|---|---|---|---|"]
    names = titles()
    rows = list(cases())
    assert len(rows) == len(names) == 100
    for case_id, group, path, priority, gap in rows:
        head.append(f"| {case_id} | {names[case_id]} | {group} | `{path}` | {priority} | {'GAP: ' + gap if gap else 'MAPPED'} |")
    OUT.mkdir(exist_ok=True)
    (OUT / "MEDIGUARD_100_MAPPING.md").write_text("\n".join(head) + "\n", encoding="utf-8")


def render_results():
    names = titles()
    measured = test_results()
    rows = list(cases())
    counts = {x: 0 for x in ("PASS", "FAIL", "BLOCKED", "GAP")}
    body = ["# MediGuard AI: kết quả 100 ca", "", "Nguồn bằng chứng: `audit/hard100-pytest.xml`, bộ pytest trong `backend/tests/hard100/`. PASS chỉ áp dụng cho ca có assertion thực thi. BLOCKED nghĩa là chưa có test đầy đủ hoặc cần môi trường staging; GAP là thiếu năng lực sản phẩm.", "", "## P0 cần xử lý trước pilot", ""]
    issues = []
    table = ["| ID | Ca kiểm thử | Trạng thái | Test / code path | Bằng chứng / nguyên nhân | Ưu tiên |", "|---|---|---|---|---|---|"]
    for case_id, group, path, priority, gap in rows:
        if case_id in measured:
            state, file, evidence = measured[case_id]
            location = f"`{file}`"
        elif gap:
            state, location, evidence = "GAP", f"`{path}`", gap
        else:
            state, location, evidence = "BLOCKED", f"`{path}`", BLOCKED_REASONS.get(case_id, "Chưa có assertion đầy đủ cho tiêu chí đặc tả.")
        counts[state] += 1
        if priority == "P0" and state != "PASS":
            issues.append(f"- **{case_id} {state}:** {names[case_id]} — {evidence}")
        table.append(f"| {case_id} | {names[case_id]} | {state} | {location} | {evidence} | {priority} |")
    body += issues + [
        "", f"Tổng: PASS {counts['PASS']}, FAIL {counts['FAIL']}, BLOCKED {counts['BLOCKED']}, GAP {counts['GAP']}.",
        "", "## Kiểm chứng và giới hạn", "",
        "- `python -m pytest -q` từ root: 242 PASS, 20 FAIL, 3 cảnh báo. Các FAIL nằm trong hard suite, là assertion an toàn có chủ đích, không phải placeholder.",
        "- `npm test` ở frontend: 21 PASS; `npm run build`: thành công. Các kiểm thử này không thay thế kiểm tra trình duyệt, thiết bị kiosk và screen reader.",
        "- Live AI smoke nằm ở `backend/tests/hard100/live_ai_smoke.py`, không được pytest tự thu thập. Chỉ chạy thủ công trên staging khi `RUN_LIVE_AI_TESTS=1` và có `MEDIGUARD_STAGING_GROQ_KEY`; chưa chạy trong audit này.",
        "- Telegram không hỗ trợ bảo đảm exactly-once tuyệt đối nếu timeout xảy ra sau khi nhận request. Cần outbox/attempt ID và chính sách dedupe để giảm rủi ro.",
        "- Quan sát frontend P0 ngoài assertion backend: `frontend/src/services/api.js:690` ghi toàn bộ payload hội thoại (`message`, `elder_id`) vào console. Đã thấy log này trong `npm test`; cần loại bỏ trước pilot để giảm lộ dữ liệu sức khỏe.",
        "- Chưa đủ điều kiện pilot: còn P0 FAIL/GAP/BLOCKED, chưa có kiểm chứng staging hoặc đánh giá an toàn y tế với người dùng.",
        "", "## Bảng 100 ID", "",
    ] + table
    OUT.mkdir(exist_ok=True)
    (OUT / "MEDIGUARD_100_RESULTS.md").write_text("\n".join(body) + "\n", encoding="utf-8")


if __name__ == "__main__":
    render_mapping()
    if len(sys.argv) > 1 and sys.argv[1] == "results":
        render_results()
