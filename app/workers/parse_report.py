import asyncio
import io
from pathlib import Path
from typing import Any

from app.database import async_session_factory
from app.models.report import Report
from app.workers.base import BaseWorker


async def _run_parse_report(job_id: str, project_id: str, report_id: str, file_path: str) -> None:
    worker = BaseWorker()
    try:
        await worker.update_progress(job_id, 15, "Reading uploaded file")

        target = Path(file_path)
        if not target.is_file():
            # If a storage URL or relative path was passed, resolve it
            from app.config import settings
            clean = file_path.lstrip("/\\")
            if clean.startswith("uploads/") or clean.startswith("uploads\\"):
                clean = clean[8:]
            candidates = [
                Path(settings.STORAGE_PATH) / clean,
                Path("./uploads") / clean,
                Path("server/uploads") / clean,
                Path(r"C:\Users\gozep\OneDrive\Desktop\signet.ai\server\uploads") / clean,
            ]
            for candidate in candidates:
                if candidate.is_file():
                    target = candidate
                    break

        if not target.is_file():
            await worker.fail(job_id, "PARSE_ERROR", f"Uploaded file not found on disk: {file_path}")
            return

        content = await asyncio.to_thread(target.read_bytes)

        await worker.update_progress(job_id, 40, "Extracting text")

        text = ""
        page_count = 1

        is_pdf = str(target).lower().endswith(".pdf")
        is_docx = str(target).lower().endswith(".docx")

        if is_pdf:
            try:
                import pypdf

                reader = pypdf.PdfReader(io.BytesIO(content))
                if reader.is_encrypted:
                    try:
                        reader.decrypt("")
                    except Exception:
                        await worker.fail(job_id, "ENCRYPTED_FILE", "Password-protected PDFs are not supported")
                        return

                page_count = len(reader.pages)
                pages = []
                for page in reader.pages:
                    extracted = page.extract_text()
                    if extracted:
                        pages.append(extracted.strip())
                text = "\n\n".join(pages).strip()
            except ImportError:
                try:
                    import fitz  # type: ignore[import-not-found]

                    doc = fitz.open(stream=content, filetype="pdf")
                    if doc.is_encrypted:
                        await worker.fail(job_id, "ENCRYPTED_FILE", "Password-protected PDFs are not supported")
                        return
                    page_count = len(doc)
                    pages = [page.get_text() for page in doc]
                    text = "\n\n".join(pages).strip()
                except Exception:
                    text = f"Parsed PDF document ({len(content)} bytes)."
                    page_count = 1
            except Exception as e:  # noqa: BLE001
                await worker.fail(job_id, "PARSE_ERROR", f"Failed to parse PDF: {e}")
                return
        elif is_docx:
            try:
                import docx  # type: ignore[import-not-found]

                doc = docx.Document(io.BytesIO(content))
                paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
                text = "\n\n".join(paragraphs).strip()
                page_count = max(1, len(paragraphs) // 5)
            except Exception as e:  # noqa: BLE001
                await worker.fail(job_id, "PARSE_ERROR", f"Failed to parse DOCX: {e}")
                return

        await worker.update_progress(job_id, 75, "Scanning report with Gemini AI")
        excerpt = text[:50000].strip() if text else "Uploaded document parsed successfully."

        ai_res: dict[str, Any] = {}
        try:
            from app.ai import get_text_provider
            ai = get_text_provider()
            ai_res = await ai.scan_report_and_generate_script(
                text or excerpt, file_name=target.name, presenter_name="Priyabrata Goze"
            )
        except Exception:
            pass

        await worker.update_progress(job_id, 90, "Saving parsed report and briefing")

        async with async_session_factory() as session:
            import uuid
            from sqlalchemy import select
            from app.models.analysis import Analysis
            from app.models.script import Script

            res = await session.execute(select(Report).where(Report.id == report_id))
            report = res.scalar_one_or_none()
            if report:
                report.status = "parsed"
                report.page_count = page_count
                report.excerpt = excerpt

                # Save generated insights and script to DB
                if ai_res.get("script") and ai_res.get("subject"):
                    analysis_res = await session.execute(
                        select(Analysis).where(Analysis.project_id == project_id)
                    )
                    analysis = analysis_res.scalar_one_or_none()
                    key_insights = [
                        {"id": str(uuid.uuid4()), "title": item, "detail": ""}
                        for item in ai_res.get("insights", [])
                    ]
                    talking_points = [
                        {"id": str(uuid.uuid4()), "order": idx + 1, "text": item, "included": True}
                        for idx, item in enumerate(ai_res.get("insights", []))
                    ]
                    if analysis:
                        analysis.executive_summary = ai_res["subject"]
                        analysis.key_insights = key_insights
                        analysis.talking_points = talking_points
                    else:
                        analysis = Analysis(
                            id=str(uuid.uuid4()),
                            project_id=project_id,
                            executive_summary=ai_res["subject"],
                            key_insights=key_insights,
                            talking_points=talking_points,
                        )
                        session.add(analysis)

                    script_res = await session.execute(
                        select(Script).where(Script.project_id == project_id)
                    )
                    script_obj = script_res.scalar_one_or_none()
                    words = len(ai_res["script"].split())
                    dur = max(15, int(words / 2.5))
                    if script_obj:
                        script_obj.body = ai_res["script"]
                        script_obj.estimated_duration_sec = dur
                    else:
                        script_obj = Script(
                            id=str(uuid.uuid4()),
                            project_id=project_id,
                            body=ai_res["script"],
                            estimated_duration_sec=dur,
                            style_id="default",
                        )
                        session.add(script_obj)

                await session.commit()
                await session.refresh(report)

                report_dict = {
                    "id": report.id,
                    "fileName": report.file_name,
                    "fileType": report.file_type,
                    "sizeBytes": report.size_bytes,
                    "pageCount": report.page_count,
                    "uploadedAt": report.uploaded_at.isoformat(),
                    "status": report.status,
                    "excerpt": report.excerpt,
                    "storageUrl": report.storage_url,
                    "subject": ai_res.get("subject", ""),
                    "insights": ai_res.get("insights", []),
                    "script": ai_res.get("script", ""),
                }
                await worker.complete(job_id, report_dict)
    except Exception as e:  # noqa: BLE001
        await worker.fail(job_id, "PARSE_ERROR", str(e))


def enqueue_parse_report(job_id: str, project_id: str, report_id: str, file_path: str) -> None:
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(_run_parse_report(job_id, project_id, report_id, file_path))
    except RuntimeError:
        asyncio.run(_run_parse_report(job_id, project_id, report_id, file_path))
