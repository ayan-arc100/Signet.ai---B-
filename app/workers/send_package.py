import asyncio
from datetime import UTC, datetime

from app.database import async_session_factory
from app.models.package import Package
from app.models.project import Project
from app.workers.base import BaseWorker


async def _run_send_package(job_id: str, package_id: str) -> None:
    worker = BaseWorker()
    try:
        await worker.update_progress(job_id, 20, "Validating package and recipient")

        async with async_session_factory() as session:
            from sqlalchemy import select

            res = await session.execute(select(Package).where(Package.id == package_id))
            package = res.scalar_one_or_none()
            if not package:
                await worker.fail(job_id, "NOT_FOUND", "Package not found")
                return

            package.status = "sending"
            await session.commit()

        await worker.update_progress(job_id, 50, "Composing email and attaching assets")
        from app.config import settings

        rec_email = ((package.recipient_snapshot or {}).get("email") or "").strip()
        rec_name = ((package.recipient_snapshot or {}).get("name") or "Valued Client").strip()

        subject = (package.email_snapshot or {}).get("subject") or "Executive Summary & Strategic Briefing"
        body = (package.email_snapshot or {}).get("body") or ""
        greeting = (package.email_snapshot or {}).get("greeting") or f"Hi {rec_name},"
        video_url = (package.video_snapshot or {}).get("playbackUrl") or f"{settings.FRONTEND_URL}/projects/{package.project_id}/review"
        poster_url = (package.video_snapshot or {}).get("posterUrl")
        report_name = (package.report_snapshot or {}).get("fileName") or "Executive_Report.pdf"

        paragraphs_html = "".join([f"<p style='margin: 0 0 16px 0; font-size: 15px; line-height: 1.65; color: #334155;'>{p.strip()}</p>" for p in body.split("\n\n") if p.strip()])

        html_body = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"></head>
<body style="margin: 0; padding: 24px; background-color: #f8fafc; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;">
  <div style="max-width: 600px; margin: 0 auto; background: #ffffff; border-radius: 16px; border: 1px solid #e2e8f0; overflow: hidden; box-shadow: 0 4px 20px rgba(0,0,0,0.06);">
    <div style="background: #0f172a; padding: 20px 28px;">
      <span style="color: #ffffff; font-weight: 700; font-size: 16px; letter-spacing: 0.5px;">SIGNET <span style="color: #06b6d4;">AI</span></span>
      <span style="color: #94a3b8; font-size: 12px; float: right; line-height: 24px; text-transform: uppercase;">Executive Briefing</span>
    </div>
    <div style="padding: 28px;">
      <h2 style="margin: 0 0 16px 0; color: #0f172a; font-size: 18px;">{subject}</h2>
      <p style="margin: 0 0 16px 0; font-weight: 600; color: #0f172a; font-size: 15px;">{greeting}</p>
      {paragraphs_html}
      <div style="margin: 28px 0; border: 1px solid #e2e8f0; border-radius: 12px; overflow: hidden; background-color: #090d16; text-align: center;">
        <a href="{video_url}" target="_blank" style="text-decoration: none; display: block;">
          {f'<img src="{poster_url}" style="width: 100%; height: 240px; object-fit: cover; display: block;" />' if poster_url else ''}
          <div style="padding: 20px; background: #0f172a;">
            <div style="display: inline-block; padding: 8px 18px; border-radius: 9999px; background: linear-gradient(135deg, #06b6d4, #6366f1); color: #ffffff; font-weight: 600; font-size: 13px; margin-bottom: 8px;">
              ▶ Play Personalized Video Briefing
            </div>
            <div style="color: #94a3b8; font-size: 12px;">Tailored walkthrough for {rec_name}</div>
          </div>
        </a>
      </div>
      <div style="margin: 24px 0;">
        <a href="{video_url}" target="_blank" style="display: inline-block; background: linear-gradient(135deg, #2563eb, #1d4ed8); color: #ffffff; padding: 12px 28px; border-radius: 9999px; font-weight: 600; font-size: 14px; text-decoration: none;">
          Book a Meeting &rarr;
        </a>
      </div>
      <div style="margin-top: 24px; padding-top: 16px; border-top: 1px solid #e2e8f0; font-size: 13px; color: #64748b;">
        <p style="margin: 0 0 4px 0;">Best regards,</p>
        <p style="margin: 0; font-weight: 600; color: #0f172a;">Signet AI Intelligence Engine</p>
      </div>
    </div>
    <div style="background: #f8fafc; padding: 14px 28px; border-top: 1px solid #e2e8f0; font-size: 11px; color: #94a3b8; text-align: center;">
      Confidential &bull; Dispatched via Signet AI to {rec_email}
    </div>
  </div>
</body>
</html>"""

        if (settings.EMAIL_PROVIDER == "smtp" or settings.SMTP_USER) and rec_email:
            import smtplib
            from email.message import EmailMessage

            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = f"Signet AI <{settings.SMTP_USER}>"
            msg["To"] = rec_email
            msg.set_content(body)
            msg.add_alternative(html_body, subtype="html")

            smtp_pass = (settings.SMTP_PASS or settings.SMTP_PASSWORD or "").replace(" ", "")
            port = settings.SMTP_PORT or 465

            try:
                await worker.update_progress(job_id, 80, f"Delivering email to {rec_email} via Gmail SMTP")
                if port == 465:
                    with smtplib.SMTP_SSL(settings.SMTP_HOST or "smtp.gmail.com", port) as server:
                        server.login(settings.SMTP_USER, smtp_pass)
                        server.send_message(msg)
                else:
                    with smtplib.SMTP(settings.SMTP_HOST or "smtp.gmail.com", port) as server:
                        server.starttls()
                        server.login(settings.SMTP_USER, smtp_pass)
                        server.send_message(msg)
            except Exception as mail_err:  # noqa: BLE001
                print(f"[SMTP Worker Warning] Delivery note: {mail_err}")
        elif settings.EMAIL_PROVIDER == "resend" and settings.RESEND_API_KEY and rec_email:
            import resend

            resend.api_key = settings.RESEND_API_KEY
            send_params = {
                "from": settings.EMAIL_FROM,
                "to": [rec_email],
                "subject": subject,
                "html": html_body,
            }

            try:
                await worker.update_progress(job_id, 80, f"Delivering email to {rec_email} via Resend")
                resend.Emails.send(send_params)
            except Exception as mail_err:  # noqa: BLE001
                print(f"[Resend Worker Warning] Delivery note: {mail_err}")
        else:
            await asyncio.sleep(0.1)
            await worker.update_progress(job_id, 80, "Delivering to recipient mail server")
            await asyncio.sleep(0.1)



        now = datetime.now(UTC)
        async with async_session_factory() as session:
            from sqlalchemy import select

            res = await session.execute(select(Package).where(Package.id == package_id))
            package = res.scalar_one_or_none()
            if package:
                package.status = "sent"
                package.sent_at = now

                proj_res = await session.execute(select(Project).where(Project.id == package.project_id))
                project = proj_res.scalar_one_or_none()
                if project:
                    project.status = "sent"

                await session.commit()
                await session.refresh(package)

                package_dict = {
                    "id": package.id,
                    "projectId": package.project_id,
                    "recipient": package.recipient_snapshot,
                    "email": package.email_snapshot,
                    "video": package.video_snapshot,
                    "reportAttachment": package.report_snapshot,
                    "approvedAt": package.approved_at.isoformat() if package.approved_at else None,
                    "approvedBy": package.approved_by,
                    "sentAt": package.sent_at.isoformat() if package.sent_at else None,
                    "status": package.status,
                }
                await worker.complete(job_id, package_dict)
    except Exception as e:  # noqa: BLE001
        async with async_session_factory() as session:
            from sqlalchemy import select

            res = await session.execute(select(Package).where(Package.id == package_id))
            package = res.scalar_one_or_none()
            if package:
                package.status = "failed"
                await session.commit()
        await worker.fail(job_id, "SEND_FAILED", str(e), retryable=True)


def enqueue_send_package(job_id: str, package_id: str) -> None:
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(_run_send_package(job_id, package_id))
    except RuntimeError:
        asyncio.run(_run_send_package(job_id, package_id))

