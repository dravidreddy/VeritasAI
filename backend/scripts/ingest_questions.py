"""
Question Bank Ingestion Script
================================
Reads all QuestionBank/*.md files (which now contain pure JSON-Lines data),
validates each line against the QuestionBank Pydantic model, and performs a
clean upsert into MongoDB under SYSTEM_COMPANY_ID.

Strategy (No Duplicates):
  1. Delete all existing SYSTEM_COMPANY_ID questions from the collection.
  2. Parse and validate all JSON lines from every .md file.
  3. Bulk insert all validated documents.

Usage (from the `backend/` directory):
  python -m scripts.ingest_questions
"""

import asyncio
import json
import sys
import os
from pathlib import Path
from datetime import datetime, timezone

# ── Make sure `app` is importable when run as `python -m scripts.ingest_questions` ──
sys.path.insert(0, str(Path(__file__).parent.parent))

from motor.motor_asyncio import AsyncIOMotorClient
from beanie import init_beanie
from pydantic import ValidationError

from app.config import get_settings
from app.models.company import Company
from app.models.admin import AdminUser
from app.models.question_bank import QuestionBank, SYSTEM_COMPANY_ID
from app.models.interview import Interview
from app.models.interview_invitation import InterviewInvitation
from app.models.candidate import Candidate
from app.models.interview_attempt import InterviewAttempt

# ── Path to the QuestionBank folder (relative to the workspace root) ──────────
QUESTION_BANK_DIR = Path(__file__).parent.parent.parent / "QuestionBank"

# ── Only include files where lines are valid JSONL (skip archived original .mds) ──
TARGET_FILES = [
    "HRQB1.md",
    "HRQB2.md",
    "TechnicalQB1.md",
    "TechnicalQB2.md",
    "QB1.md",
    "QB2.md",
]


async def init_db_connection():
    """Initialize Motor client and Beanie ODM."""
    settings = get_settings()
    client = AsyncIOMotorClient(settings.mongodb_uri)
    database = client[settings.mongodb_database]
    await init_beanie(
        database=database,
        document_models=[
            Company,
            AdminUser,
            QuestionBank,
            Interview,
            InterviewInvitation,
            Candidate,
            InterviewAttempt,
        ],
    )
    print(f"[OK] Connected to MongoDB: {settings.mongodb_database}")
    return client


async def wipe_system_questions():
    """Hard-delete all SYSTEM_COMPANY_ID questions to prevent duplicates on re-run."""
    result = await QuestionBank.find(
        {"company_id": SYSTEM_COMPANY_ID}
    ).delete()
    deleted_count = result.deleted_count if result else 0
    print(f"[WIPE] Wiped {deleted_count} existing system questions from the database.")


def parse_jsonl_file(file_path: Path):
    """
    Parse a file line by line. Each non-empty line must be a valid JSON object.
    Returns (valid_records, failed_lines).
    """
    valid_records = []
    failed_lines = []

    with open(file_path, "r", encoding="utf-8") as f:
        for line_num, raw_line in enumerate(f, start=1):
            line = raw_line.strip()

            # Skip blank lines
            if not line:
                continue

            # Skip any remaining markdown lines (headings, etc.)
            if not line.startswith("{"):
                continue

            try:
                data = json.loads(line)

                # Build the QuestionBank document
                question = QuestionBank(
                    company_id=SYSTEM_COMPANY_ID,
                    type=data["type"],
                    category=data["category"],
                    role=data["role"],
                    experience_level=data["experience_level"],
                    difficulty=data.get("difficulty", "medium"),
                    tags=data.get("tags", []),
                    question_text=data["question_text"],
                    options=data.get("options"),          # None for non-MCQ
                    ideal_answer=data.get("ideal_answer"),
                    evaluation_hints=data.get("evaluation_hints"),
                    max_score=data.get("max_score", 10),
                    suggested_duration_seconds=data.get("suggested_duration_seconds", 120),
                    is_skippable=data.get("is_skippable", True),
                    is_active=True,
                    version=1,
                    created_at=datetime.now(timezone.utc),
                    updated_at=datetime.now(timezone.utc),
                )
                valid_records.append(question)

            except (json.JSONDecodeError, ValidationError, KeyError) as e:
                failed_lines.append({
                    "file": file_path.name,
                    "line_number": line_num,
                    "content": line[:120],  # truncate for readability
                    "error": str(e),
                })

    return valid_records, failed_lines


async def bulk_insert(questions: list[QuestionBank]):
    """Insert all validated QuestionBank documents at once."""
    if not questions:
        print("⚠️  No questions to insert.")
        return 0

    await QuestionBank.insert_many(questions)
    return len(questions)


async def main():
    print("\n" + "=" * 60)
    print("  PineStack — Question Bank Ingestion Script")
    print("=" * 60 + "\n")

    client = await init_db_connection()

    # ── Step 1: Wipe existing system questions ────────────────────────────────
    await wipe_system_questions()

    # ── Step 2: Parse all files ───────────────────────────────────────────────
    all_questions: list[QuestionBank] = []
    all_failures = []
    total_files_scanned = 0

    for filename in TARGET_FILES:
        file_path = QUESTION_BANK_DIR / filename

        if not file_path.exists():
            print(f"⚠️  File not found, skipping: {filename}")
            continue

        total_files_scanned += 1
        valid, failed = parse_jsonl_file(file_path)
        all_questions.extend(valid)
        all_failures.extend(failed)

        status = "[OK] " if not failed else "[WARN]"
        print(f"  {status} {filename}: {len(valid)} parsed, {len(failed)} failed")

    # ── Step 3: Bulk insert ───────────────────────────────────────────────────
    print(f"\n[INSERT] Inserting {len(all_questions)} questions into MongoDB...")
    inserted = await bulk_insert(all_questions)

    # ── Step 4: Final report ──────────────────────────────────────────────────
    print("\n" + "=" * 60)
    print("  INGESTION REPORT")
    print("=" * 60)
    print(f"  Files scanned        : {total_files_scanned}")
    print(f"  Questions inserted   : {inserted}")
    print(f"  Questions failed     : {len(all_failures)}")

    if all_failures:
        print("\n  [FAILED LINES - action required]:")
        for f in all_failures:
            print(f"     [{f['file']} : line {f['line_number']}] {f['error']}")
            print(f"     -> {f['content']}")
            print()
    else:
        print("\n  [SUCCESS] All questions ingested successfully with zero errors!")

    print("=" * 60 + "\n")

    client.close()


if __name__ == "__main__":
    asyncio.run(main())
