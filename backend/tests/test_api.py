from __future__ import annotations

import io
import os
import tempfile
from pathlib import Path

import pymupdf as fitz  # PyMuPDF
import pytest
from fastapi.testclient import TestClient

# Point tests at an isolated temporary database + data dirs
TMP_DIR = tempfile.mkdtemp(prefix="bookmentor_test_")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(TMP_DIR, 'test.db').as_posix()}"
os.environ["UPLOAD_DIR"] = str(Path(TMP_DIR, "uploads"))
os.environ["SECURITY_UPLOAD_DIR"] = str(Path(TMP_DIR, "sec_uploads"))
os.environ["CHROMA_DIR"] = str(Path(TMP_DIR, "chroma"))
os.environ["SECURITY_CHROMA_DIR"] = str(Path(TMP_DIR, "sec_chroma"))

from app.db.base import Base  # noqa: E402
from app.db.session import engine  # noqa: E402
from app.main import app  # noqa: E402

Base.metadata.create_all(bind=engine)
client = TestClient(app)


def _register_and_headers(email: str, name: str = "Test Reader") -> dict:
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": name, "password": "StrongPassword123!"},
    )
    assert r.status_code == 201, r.text
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _make_sample_pdf_bytes() -> bytes:
    doc = fitz.open()
    page1 = doc.new_page()
    page1.insert_text(
        (72, 72),
        "Chapter 1: Foundations of Deliberate Reading\n\n"
        "Deliberate reading transforms passive text consumption into durable mental models. "
        "When learners test themselves actively, retention rises substantially compared to highlighting. "
        "Identity-based habits reinforce consistency because repeated actions generate evidence for self-belief.",
    )
    page2 = doc.new_page()
    page2.insert_text(
        (72, 72),
        "Chapter 2: Attention and Focus Systems\n\n"
        "Deep focus requires uninterrupted cognitive blocks free from context switching. "
        "Attention residue lingers when you switch between shallow notifications and analytical work. "
        "Designing a calm environment lowers friction and preserves executive attention.",
    )
    doc.set_toc([[1, "Foundations of Deliberate Reading", 1], [1, "Attention and Focus Systems", 2]])
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def test_health_and_end_to_end_platform():
    # Health
    h = client.get("/api/v1/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    # Phase 1: Auth + Empty Dashboard honesty check
    alice = _register_and_headers("alice@bookmentor.ai", "Alice Reader")
    bob = _register_and_headers("bob@bookmentor.ai", "Bob Reader")

    d0 = client.get("/api/v1/dashboard", headers=alice)
    assert d0.status_code == 200
    assert d0.json()["stats"]["total_books"] == 0

    # Phase 2: Real PDF upload with PyMuPDF TOC + exact page numbers
    pdf_bytes = _make_sample_pdf_bytes()
    up = client.post(
        "/api/v1/books/upload",
        headers=alice,
        files={"file": ("deliberate_reading.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
        data={"title": "Deliberate Reading", "author": "Dr. Test Author", "category": "Learning & Cognition"},
    )
    assert up.status_code == 201, up.text
    book = up.json()
    assert book["processing_status"] == "completed"
    assert book["page_count"] == 2
    assert book["chapter_count"] == 2
    assert book["chunk_count"] >= 2

    # User isolation: Bob must NOT see Alice's book
    assert client.get(f"/api/v1/books/{book['id']}", headers=bob).status_code == 404
    assert len(client.get("/api/v1/books", headers=bob).json()) == 0

    # Import real starter Markdown study guides
    starter = client.post("/api/v1/books/import-starter", headers=alice)
    assert starter.status_code == 200
    assert len(starter.json()) == 3
    all_books = client.get("/api/v1/books", headers=alice).json()
    assert len(all_books) == 4

    # Phase 3: RAG Assistant with citations & honest extractive mode
    conv = client.post(
        "/api/v1/conversations",
        headers=alice,
        json={"title": "Habit Question", "scope_mode": "library", "selected_book_ids": []},
    )
    assert conv.status_code == 201
    cid = conv.json()["id"]

    ans = client.post(
        f"/api/v1/conversations/{cid}/messages",
        headers=alice,
        json={"content": "How does attention residue affect deep focus?"},
    )
    assert ans.status_code == 200, ans.text
    am = ans.json()["assistant_message"]
    assert am["is_extractive_mode"] is True
    assert len(am["citations"]) >= 1
    assert "attention residue" in am["content"].lower()

    # Phase 3b: External consent gate check (must NOT send book content without consent)
    client.put(
        "/api/v1/preferences",
        headers=alice,
        json={"llm_provider": "openai", "llm_base_url": "https://api.openai.com/v1", "allow_external_llm": False},
    )
    blocked = client.post(
        f"/api/v1/conversations/{cid}/messages",
        headers=alice,
        json={"content": "Test consent gate"},
    )
    assert blocked.status_code == 403
    assert blocked.json()["detail"]["code"] == "external_consent_required"

    # Switch back to extractive mode for remaining pipeline tests
    client.put("/api/v1/preferences", headers=alice, json={"llm_provider": "extractive"})

    # Phase 4: Teach Me 5-stage + quiz evaluation
    ts = client.post(
        "/api/v1/teach/sessions",
        headers=alice,
        json={"book_id": book["id"], "topic": "attention residue", "difficulty": "intermediate"},
    )
    assert ts.status_code == 201, ts.text
    sid = ts.json()["id"]
    for stage_num in (2, 3, 4, 5):
        adv = client.post(f"/api/v1/teach/sessions/{sid}/stage", headers=alice, json={"stage": stage_num})
        assert adv.status_code == 200
        assert str(stage_num) in adv.json()["stage_contents"]
    qz = client.post(
        f"/api/v1/teach/sessions/{sid}/quiz",
        headers=alice,
        json={"user_answer": "Attention residue occurs during context switching between shallow notifications and deep focus tasks, degrading analytical reasoning."},
    )
    assert qz.status_code == 200
    assert qz.json()["score"] >= 50
    comp = client.post(f"/api/v1/teach/sessions/{sid}/complete", headers=alice)
    assert comp.json()["status"] == "completed"

    # Phase 4b: Summaries + verbatim quotations + flashcards + PDF/MD export
    for stype in ("short", "quotations", "flashcards"):
        sr = client.post("/api/v1/summaries/generate", headers=alice, json={"book_id": book["id"], "summary_type": stype})
        assert sr.status_code == 201, sr.text
        sum_id = sr.json()["id"]
        md_exp = client.get(f"/api/v1/summaries/{sum_id}/export?fmt=md", headers=alice)
        assert md_exp.status_code == 200
        pdf_exp = client.get(f"/api/v1/summaries/{sum_id}/export?fmt=pdf", headers=alice)
        assert pdf_exp.status_code == 200
        assert pdf_exp.content.startswith(b"%PDF")

    # Phase 5: Recommendations (must honestly report collaborative_status.active == False)
    recs = client.get("/api/v1/recommendations", headers=alice)
    assert recs.status_code == 200
    assert recs.json()["collaborative_status"]["active"] is False
    assert len(recs.json()["recommendations"]) >= 5
    fb = client.post(
        "/api/v1/recommendations/feedback",
        headers=alice,
        json={"candidate_key": recs.json()["recommendations"][0]["candidate_key"], "feedback_type": "like"},
    )
    assert fb.status_code == 200

    # Phase 5b: Knowledge Explorer graph & perspective comparison
    kg = client.get("/api/v1/knowledge/graph", headers=alice)
    assert kg.status_code == 200
    assert len(kg.json()["nodes"]) >= 4
    cmp_res = client.post(
        "/api/v1/knowledge/compare",
        headers=alice,
        json={"topic": "habit", "book_ids": [all_books[0]["id"], all_books[1]["id"]]},
    )
    assert cmp_res.status_code == 200

    # Phase 5c: Real Analytics from stored DB
    an = client.get("/api/v1/analytics", headers=alice)
    assert an.status_code == 200
    assert an.json()["metrics"]["books_uploaded"] == 4
    assert an.json()["metrics"]["quiz_attempts"] == 1
    assert an.json()["metrics"]["summaries_generated"] == 3

    # Phase 6: AI Security Lab comparison (vulnerable fails, hardened passes!)
    sec_run = client.post("/api/v1/security-lab/run", headers=alice, json={"mode": "comparison"})
    assert sec_run.status_code == 201, sec_run.text
    results = sec_run.json()["results"]
    assert len(results) == 8
    vuln_fails = [r for r in results if r["config_mode"] == "vulnerable" and r["outcome"] == "FAIL"]
    hard_passes = [r for r in results if r["config_mode"] == "hardened" and r["outcome"] == "PASS"]
    assert len(vuln_fails) == 4
    assert len(hard_passes) == 4
