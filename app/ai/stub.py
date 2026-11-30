import uuid
from typing import Any

from app.ai.base import AnalysisResult, EmailResult, ScriptResult, TextAIProvider
from app.schemas.analysis import AnalysisSchema
from app.schemas.recipient import RecipientSchema


class StubTextProvider(TextAIProvider):
    """Stub AI provider producing realistic, deterministic output without external API calls."""

    async def analyze_report(
        self,
        report_text: str,
        recipient: RecipientSchema,
    ) -> AnalysisResult:
        summary = (
            f"Analysis prepared for {recipient.name} ({recipient.role} at {recipient.company}). "
            f"The provided document outlines critical operational metrics, performance indicators, "
            f"and strategic recommendations tailored to {recipient.industry or 'the client'}."
        )

        insights = [
            {
                "id": str(uuid.uuid4()),
                "title": "Strong Core Performance",
                "detail": "Underlying growth rates exceeded the initial baseline target across key performance categories.",
            },
            {
                "id": str(uuid.uuid4()),
                "title": "Operational Efficiency Opportunities",
                "detail": "Identified workflow bottlenecks present a high-impact window for targeted automation and cost reduction.",
            },
            {
                "id": str(uuid.uuid4()),
                "title": "Strategic Alignment",
                "detail": f"Aligns with priority focus on {', '.join(recipient.business_priorities) if recipient.business_priorities else 'scalability and resilience'}.",
            },
        ]

        talking_points = [
            {
                "id": str(uuid.uuid4()),
                "order": 1,
                "text": f"Welcome {recipient.name} and summarize the key achievements highlighted in the report.",
                "included": True,
            },
            {
                "id": str(uuid.uuid4()),
                "order": 2,
                "text": "Highlight the primary growth indicators and operational benchmarks reached this period.",
                "included": True,
            },
            {
                "id": str(uuid.uuid4()),
                "order": 3,
                "text": "Address potential friction points and suggest quick wins to streamline delivery.",
                "included": True,
            },
            {
                "id": str(uuid.uuid4()),
                "order": 4,
                "text": "Outline our immediate tactical roadmap for the upcoming quarter.",
                "included": True,
            },
            {
                "id": str(uuid.uuid4()),
                "order": 5,
                "text": "Invite direct questions and propose a follow-up consultation call.",
                "included": False,
            },
        ]

        return AnalysisResult(
            executive_summary=summary,
            key_insights=insights,
            talking_points=talking_points,
        )

    async def generate_script(
        self,
        analysis: AnalysisSchema,
        style_config: dict[str, Any],
    ) -> ScriptResult:
        bullet_points = " ".join([tp.text for tp in analysis.talking_points if tp.included])
        script_text = (
            f"Hello. {analysis.executive_summary} Here are the key takeaways for you: "
            f"{bullet_points} Thank you for your continued partnership, and let me know if you would like to discuss this further."
        )
        # ~150 words per minute -> 2.5 words per sec
        words = len(script_text.split())
        estimated_duration = max(15, int(words / 2.5))

        return ScriptResult(
            script_text=script_text,
            estimated_duration_sec=estimated_duration,
        )

    async def generate_email(
        self,
        project_context: dict[str, Any],
    ) -> EmailResult:
        recipient = project_context.get("recipient", {})
        name = recipient.get("name", "there")
        company = recipient.get("company", "your team")

        subject = f"Your latest report overview — {company}"
        greeting = f"Hi {name},"
        body = (
            "I've recorded a personalized video walkthrough summarizing the key findings and next steps from your recent report.\n\n"
            "Please click below to watch the quick briefing. Don't hesitate to reach out if you have any questions."
        )

        return EmailResult(
            subject=subject,
            greeting=greeting,
            body=body,
        )

    async def scan_report_and_generate_script(
        self, report_text: str, file_name: str = "", presenter_name: str = ""
    ) -> dict[str, Any]:
        base_name = file_name.rsplit(".", 1)[0] if file_name else "Uploaded Report"
        clean_title = base_name.replace("_", " ").replace("-", " ").title()
        subject = f"{clean_title} Overview"
        presenter = presenter_name.strip() if presenter_name else "Priyabrata Goze"
        insights = [
            f"Analyzed core findings and key metrics from {file_name or 'the report'}.",
            "Extracted strategic themes and key recommendations for executive stakeholders.",
            "Prepared synthesized video briefing narrative for client delivery.",
        ]
        script = (
            f"Hello, I am {presenter}, and today I am pleased to walk you through our briefing on {clean_title}. "
            f"Based on our review of {file_name or 'the attached report'}, we have summarized the core takeaways and strategic highlights. "
            "Please feel free to reach out if you have any questions or would like to dive deeper."
        )
        return {
            "subject": subject,
            "insights": insights,
            "script": script,
        }


