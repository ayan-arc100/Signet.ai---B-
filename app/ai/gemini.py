import json
import logging
import uuid
from typing import Any

from google import genai
from google.genai import errors, types

from app.ai.base import AnalysisResult, EmailResult, ScriptResult, TextAIProvider
from app.ai.stub import StubTextProvider
from app.schemas.analysis import AnalysisSchema
from app.schemas.recipient import RecipientSchema

logger = logging.getLogger(__name__)


class GeminiProvider(TextAIProvider):
    """Google Gemini AI adapter for report analysis, video script drafting, and email generation."""

    def __init__(self, api_key: str, model_name: str = "gemini-3.5-flash-lite") -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY must be provided to use GeminiProvider")
        self.client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})
        self.model_name = model_name
        self._fallback = StubTextProvider()

    async def _generate(
        self, prompt: str, config: types.GenerateContentConfig | None = None
    ) -> str:
        import asyncio

        models = [
            "gemini-3.5-flash-lite",
            "gemini-3.1-flash-lite",
            "gemini-3.8-flash",
            self.model_name,
            "gemini-flash-lite-latest",
        ]
        last_err: Exception | None = None
        for m in models:
            try:
                coro = self.client.aio.models.generate_content(
                    model=m,
                    contents=prompt,
                    config=config,
                )
                resp = await asyncio.wait_for(coro, timeout=8.0)
                if resp.text:
                    return resp.text.strip()
            except Exception as e:  # noqa: BLE001
                last_err = e
                logger.warning("Gemini model %s failed (%s); trying fallback model...", m, e)
        if last_err:
            raise last_err
            raise last_err
        return ""

    async def analyze_report(
        self,
        report_text: str,
        recipient: RecipientSchema,
    ) -> AnalysisResult:
        prompt = f"""
You are an expert executive briefing analyst for Signet.ai.
Analyze the following document for the designated client executive:

Target Executive:
- Name: {recipient.name}
- Role: {recipient.role}
- Company: {recipient.company}
- Industry: {recipient.industry or "General"}
- Business Priorities: {', '.join(recipient.business_priorities) if recipient.business_priorities else "Operational efficiency, ROI"}

Document Text:
{report_text[:12000]}

Generate a structured executive briefing tailored to this executive's role and business priorities.
You MUST reply with ONLY a valid JSON object matching this schema:
{{
  "executiveSummary": "Concise 2-3 sentence overview of the key findings and value proposition for the executive.",
  "keyInsights": [
    {{
      "title": "Short punchy insight title",
      "detail": "Actionable explanation with supporting details from the report."
    }}
  ],
  "talkingPoints": [
    {{
      "order": 1,
      "text": "Specific talking point or narrative recommendation.",
      "included": true
    }}
  ]
}}
Provide exactly 3 keyInsights and 4-5 talkingPoints.
"""

        try:
            raw_json = await self._generate(
                prompt=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.2,
                ),
            )
            raw_json = raw_json or "{}"
            data = json.loads(raw_json)

            insights = [
                {
                    "id": str(uuid.uuid4()),
                    "title": item.get("title", "Key Finding"),
                    "detail": item.get("detail", ""),
                }
                for item in data.get("keyInsights", [])
            ]

            talking_points = [
                {
                    "id": str(uuid.uuid4()),
                    "order": item.get("order", idx + 1),
                    "text": item.get("text", ""),
                    "included": item.get("included", True),
                }
                for idx, item in enumerate(data.get("talkingPoints", []))
            ]

            return AnalysisResult(
                executive_summary=data.get(
                    "executiveSummary", "Executive summary based on the report."
                ),
                key_insights=insights,
                talking_points=talking_points,
            )
        except (errors.APIError, json.JSONDecodeError, KeyError, ValueError) as e:
            logger.warning(
                "Gemini report analysis failed (%s); falling back to stub text provider.",
                e,
            )
            return await self._fallback.analyze_report(report_text, recipient)

    async def generate_script(
        self,
        analysis: AnalysisSchema,
        style_config: dict[str, Any],
    ) -> ScriptResult:
        tone = style_config.get("tone", "conversational and professional")
        target_duration = style_config.get("targetDurationSec", 60)
        talking_points_text = "\n".join(
            f"- {tp.text}" for tp in analysis.talking_points if tp.included
        )

        prompt = f"""
You are writing a script for an AI avatar video briefing.
Tone: {tone}
Target Length: Approximately {target_duration} seconds (roughly 130-160 words).

Executive Summary:
{analysis.executive_summary}

Approved Talking Points to cover:
{talking_points_text}

Rules:
- Speak directly to the viewer as a trusted advisor.
- Do not include stage directions, speaker labels, or camera cues (e.g. [pause], [cut to scene]).
- Write purely spoken prose suitable for voice synthesis.
"""

        try:
            script_text = await self._generate(
                prompt=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.3,
                ),
            )
            script_text = (script_text or "").strip()
            word_count = len(script_text.split())
            # ~150 words per minute => 2.5 words/sec
            estimated_sec = max(20, int(word_count / 2.5))

            return ScriptResult(
                script_text=script_text,
                estimated_duration_sec=estimated_sec,
            )
        except (errors.APIError, json.JSONDecodeError, KeyError, ValueError) as e:
            logger.warning(
                "Gemini script generation failed (%s); falling back to stub text provider.",
                e,
            )
            return await self._fallback.generate_script(analysis, style_config)

    async def generate_email(
        self,
        project_context: dict[str, Any],
    ) -> EmailResult:
        recipient = project_context.get("recipient", {})
        name = recipient.get("name", "there")
        company = recipient.get("company", "your organization")
        role = recipient.get("role", "Executive")
        industry = recipient.get("industry", "Technology")
        priorities = recipient.get("business_priorities") or recipient.get("businessPriorities") or []
        priorities_str = ", ".join(priorities) if isinstance(priorities, list) else str(priorities or "")
        notes = project_context.get("notes") or recipient.get("notes") or ""
        exec_summary = project_context.get("executive_summary", "")
        script = project_context.get("script", "")
        target = project_context.get("target", "all")
        first_name = name.split()[0] if name else "there"

        prompt = f"""
You are an elite B2B executive communication strategist for Signet.
Draft a concise, high-converting cold email tailored for an executive recipient that introduces their personalized AI lip-synced video briefing.

Recipient Details:
- Full Name: {name}
- Role / Title: {role}
- Company: {company}
- Industry: {industry}
- Key Business Priorities: {priorities_str or 'AI automation and operational growth'}
- Specific Notes / Additional Context: {notes or 'Highlight tailored insights and strategic opportunities'}

Briefing Context:
- Summary: {exec_summary or f'Custom briefing for {company}'}
- Video Script Overview: {script[:400] if script else 'Strategic operational recommendations'}

Writing Rules:
1. "subject": Write a compelling, natural executive subject line (e.g. "Leveraging Tailored Insights for {company}" or "Strategic Briefing: Accelerating {company}'s Growth").
2. "greeting": "Hi {first_name},"
3. "body": Write a crisp, highly personalized 1-2 paragraph email that speaks directly to their role (e.g. {role}) and priorities ({priorities_str or 'AI automation and growth'}), explains that you created a personalized video briefing specifically for {company}, and invites them to watch the walkthrough below. Do NOT use placeholder brackets like [Name] or [Company].

You MUST reply with ONLY a valid JSON object matching this schema:
{{
  "subject": "Clear, compelling email subject line",
  "greeting": "Hi {first_name},",
  "body": "Body paragraph(s) tailored specifically for {first_name} at {company}."
}}
"""

        try:
            raw_json = await self._generate(
                prompt=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.35,
                ),
            )
            raw_json = (raw_json or "").strip()
            data = json.loads(raw_json)

            sub = data.get("subject") or f"Leveraging Tailored Insights for {company}"
            greet = data.get("greeting") or f"Hi {first_name},"
            bdy = data.get("body") or (
                f"I've put together a personalized video briefing specifically for {company}'s {role.lower() if role else 'leadership'}, "
                f"focusing on how you can strategically leverage {priorities_str or 'AI automation'} to accelerate growth. "
                "The walkthrough breaks down foundational mechanics and high-impact applications relevant to your team."
            )

            return EmailResult(
                subject=sub,
                greeting=greet,
                body=bdy,
            )
        except (errors.APIError, json.JSONDecodeError, KeyError, ValueError) as e:
            logger.warning(
                "Gemini email generation failed (%s); falling back to stub text provider.",
                e,
            )
            return await self._fallback.generate_email(project_context)

    async def scan_report_and_generate_script(
        self, report_text: str, file_name: str = "", presenter_name: str = ""
    ) -> dict[str, Any]:
        presenter = presenter_name.strip() if presenter_name else "Priyabrata Goze"
        prompt = f"""
You are an expert executive communication analyst and AI video scriptwriter for Signet.ai.
A user has uploaded an official client report/document.
Document filename: {file_name}
Presenter (Account User) Name: {presenter}

Document text:
\"\"\"
{report_text[:15000]}
\"\"\"

Carefully read and analyze the document text above.
Generate:
1. "subject": A concise, natural title or subject line specifically reflecting the actual topic of this document (e.g., "Introduction to Artificial Intelligence", "Annual Compliance Review", "Market Expansion Feasibility"). NEVER use placeholder or unrelated text like "Quarterly Investment Portfolio Update" unless the uploaded document is actually about investment portfolios.
2. "insights": Exactly 2 to 4 punchy, clear bullet points summarizing what was read in the document ("What we read" highlights).
3. "script": A spoken video briefing script (approximately 110-150 words) suitable for an AI avatar video presenter to say directly to the viewer.
   - The script MUST begin with an explicit self-introduction stating the presenter's name: "Hello, I am {presenter}," (or "Hi, I am {presenter},"). Never omit {presenter}'s name.
   - CRITICAL RULE: DO NOT use "[Client Name]", "[Client]", or any bracketed placeholder names anywhere in the script. Speak directly and naturally to the listener without any "[Client Name]" placeholders.
   - Then immediately walk through the full video briefing generated directly from scanning the report text, covering the key insights, concepts, and takeaways.
   - Conclude with a warm, professional closing and invitation for questions or follow-up discussion.
   - Speak in natural, confident conversational prose suitable for high-quality text-to-speech.
   - DO NOT include stage directions, bracketed actor notes like [pause] or [cut], or markdown bold asterisks (**) inside the spoken script body.

You MUST respond with ONLY a valid JSON object matching this schema:
{{
  "subject": "Topic Title Here",
  "insights": [
    "First concrete insight from document",
    "Second concrete insight from document",
    "Third concrete insight from document"
  ],
  "script": "Hello, I am {presenter}, ..."
}}
"""
        try:
            raw_json = await self._generate(
                prompt=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.2,
                ),
            )
            raw_json = (raw_json or "").strip()
            data = json.loads(raw_json)
            subject = str(data.get("subject", "")).strip()
            if not subject:
                base_name = file_name.rsplit(".", 1)[0] if file_name else "Report"
                subject = f"{base_name.replace('_', ' ').replace('-', ' ').title()} Overview"

            raw_insights = data.get("insights", [])
            if isinstance(raw_insights, list) and raw_insights:
                insights = [str(item).strip() for item in raw_insights if str(item).strip()]
            else:
                insights = [f"Synthesized core findings from {file_name or 'document'}."]

            script = str(data.get("script", "")).strip()
            if not script:
                script = (
                    f"Hello, I am {presenter}. I am pleased to share this executive briefing summarizing your latest document, {file_name or 'the attached report'}. "
                    "We have reviewed the core findings and prepared this walkthrough for your team. "
                    "Please let me know if you have any questions or would like to discuss next steps."
                )

            import re

            # Strip any [Client Name] or similar placeholder tokens completely
            script = re.sub(
                r"\[\s*(?:Client|Client\s*Name|Recipient|Customer|Name|User)\s*\](?:,\s*)?",
                "",
                script,
                flags=re.IGNORECASE,
            ).strip()

            # Enforce presenter introduction if missing from model output
            if presenter and presenter.lower() not in script.lower():
                if script.lower().startswith("hello") or script.lower().startswith("hi"):
                    comma_idx = script.find(",")
                    remainder = (
                        script[comma_idx + 1 :].lstrip() if comma_idx != -1 else script
                    )
                    if remainder.startswith("I am "):
                        remainder = remainder[5:].lstrip()
                    elif remainder.startswith("I'm "):
                        remainder = remainder[4:].lstrip()
                    script = f"Hello, I am {presenter}, and {remainder}"
                else:
                    script = f"Hello, I am {presenter}. {script}"
            else:
                # Ensure clean start
                if script.startswith("Hi ,") or script.startswith("Hello ,"):
                    script = "Hello, " + script[5:].lstrip()

            return {
                "subject": subject,
                "insights": insights,
                "script": script,
            }
        except Exception as e:
            logger.warning(
                "Gemini scan_report_and_generate_script failed (%s); falling back to stub.", e
            )
            return await self._fallback.scan_report_and_generate_script(
                report_text, file_name, presenter_name=presenter
            )



