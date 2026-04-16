import json
import logging
from typing import Dict, Any, List
from groq import Groq
from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

class GroqService:
    def __init__(self):
        self.api_key = settings.groq_api_key
        if self.api_key:
            self.client = Groq(api_key=self.api_key)
        else:
            self.client = None
            logger.warning("GROQ_API_KEY not found in settings. AI Grading will be mocked.")
        
    def evaluate_answers(self, module_type: str, candidate_level: str, responses: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Evaluates interview responses using Groq.
        """
        if not self.client:
            return {"overall_score": 0.0, "feedback": "Groq API key not configured.", "answer_grades": {}}
            
        system_prompt = f"""You are an expert ATS AI interviewer evaluating a candidate for a {candidate_level} {module_type} role.
You will be provided with a set of questions and the candidate's transcribed answers.
Your task is to yield a JSON object matching this schema:
{{
    "overall_score": 8.5,
    "feedback": "1-2 sentences overall reasoning",
    "answer_grades": {{
        "question_id_1": {{
            "ai_score": 9.0,
            "ai_feedback": "1 sentence explanation"
        }}
    }}
}}
Return ONLY raw JSON. No markdown formatting.
"""

        user_content = json.dumps(responses, indent=2)

        try:
            completion = self.client.chat.completions.create(
                model="llama3-70b-8192",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content}
                ],
                temperature=0.1,
                response_format={"type": "json_object"}
            )
            
            result = json.loads(completion.choices[0].message.content)
            return result
            
        except Exception as e:
            logger.error(f"Groq evaluation failed: {e}")
            return {"overall_score": 0.0, "feedback": f"Evaluation error: {e}", "answer_grades": {}}

_groq_service = None

def get_groq_service() -> GroqService:
    global _groq_service
    if _groq_service is None:
        _groq_service = GroqService()
    return _groq_service
