"""
BI Migration Intelligence Accelerator - AI Service
Integrates Azure OpenAI / Azure AI Foundry API with specialized prompt engineering for Tableau-to-DAX conversion,
semantic field recommendations, and offline rule-based deterministic fallback.
"""
import requests
import json
import re
import logging
from typing import Dict, Any, Optional
from backend.config import DEFAULT_AI_CONFIG
from backend.engines.rule_engine import TableauToDAXRuleEngine

logger = logging.getLogger(__name__)

class AIService:
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or DEFAULT_AI_CONFIG
        self.rule_engine = TableauToDAXRuleEngine()

    def translate_calculation(
        self,
        formula: str,
        caption: str,
        context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Translates a Tableau calculation to DAX using Azure OpenAI / OpenAI,
        falling back to deterministic rule engine if offline or on error.
        """
        provider = self.config.get("provider", "offline")
        offline_mode = self.config.get("offline_mode", False)

        if not offline_mode and provider in ["azure_openai", "openai"]:
            try:
                ai_result = self._call_llm_translation(formula, caption, context)
                if ai_result:
                    return ai_result
            except Exception as e:
                logger.warning(f"AI translation call failed, falling back to Rule Engine: {e}")
                print(f"[AIService] AI translation call failed: {e}. Falling back to Rule Engine.")

        # High-precision deterministic fallback using the uploaded workbook's target table
        tbl_name = context.get("table_name") if context else None
        rule_result = self.rule_engine.convert(formula, caption, table_name=tbl_name)
        return rule_result

    def _call_llm_translation(
        self,
        formula: str,
        caption: str,
        context: Optional[Dict[str, Any]] = None
    ) -> Optional[Dict[str, Any]]:
        """Makes actual REST call to Azure OpenAI or OpenAI API."""
        prompt = self._build_prompt(formula, caption, context)

        azure_endpoint = self.config.get("azure_endpoint")
        azure_key = self.config.get("azure_api_key")
        deployment = self.config.get("azure_deployment", "gpt-5-mini")
        api_version = self.config.get("azure_api_version", "2024-08-01-preview")

        openai_key = self.config.get("openai_api_key")

        # 1. Azure OpenAI / Azure AI Foundry Service
        if azure_endpoint and azure_key:
            endpoint_clean = azure_endpoint.rstrip("/")

            # Determine endpoint URL style
            # If endpoint already has /openai/v1 (e.g. Azure AI Foundry)
            if "/openai/v1" in endpoint_clean or endpoint_clean.endswith("/v1"):
                url = f"{endpoint_clean}/chat/completions"
                payload = {
                    "model": deployment,
                    "messages": [
                        {"role": "system", "content": "You are an expert enterprise BI engineer specializing in migrating Tableau calculations to Microsoft Power BI DAX. You must return valid JSON only with keys: dax, confidence_score (number 0-100), and notes."},
                        {"role": "user", "content": prompt}
                    ],
                    "max_completion_tokens": 2500
                }
            else:
                url = f"{endpoint_clean}/openai/deployments/{deployment}/chat/completions?api-version={api_version}"
                payload = {
                    "messages": [
                        {"role": "system", "content": "You are an expert enterprise BI engineer specializing in migrating Tableau calculations to Microsoft Power BI DAX. You must return valid JSON only with keys: dax, confidence_score (number 0-100), and notes."},
                        {"role": "user", "content": prompt}
                    ],
                    "max_completion_tokens": 2500
                }

            headers = {
                "Content-Type": "application/json",
                "api-key": azure_key
            }

            resp = requests.post(url, headers=headers, json=payload, timeout=35)

            # If 400 error about max_completion_tokens, retry with max_tokens
            if resp.status_code == 400 and "max_completion_tokens" in resp.text:
                payload["max_tokens"] = 1500
                del payload["max_completion_tokens"]
                resp = requests.post(url, headers=headers, json=payload, timeout=35)

            # If 404 on deployment path, try the alternate Foundry path
            if resp.status_code == 404 and "/deployments/" in url:
                alt_url = f"{endpoint_clean}/chat/completions"
                payload["model"] = deployment
                resp = requests.post(alt_url, headers=headers, json=payload, timeout=25)

            if resp.status_code == 200:
                data = resp.json()
                raw_content = data["choices"][0]["message"]["content"]
                parsed = self._extract_json(raw_content)

                return {
                    "dax": parsed.get("dax", f"[{caption}] = BLANK()"),
                    "status": "Converted",
                    "method": f"Azure OpenAI ({deployment})",
                    "confidence_score": float(parsed.get("confidence_score", 98.0)),
                    "notes": parsed.get("notes", "AI-assisted translation powered by Azure OpenAI.")
                }
            else:
                logger.warning(f"Azure OpenAI returned status {resp.status_code}: {resp.text}")
                print(f"[AIService] Azure OpenAI error {resp.status_code}: {resp.text}")

        # 2. OpenAI API
        elif openai_key:
            url = "https://api.openai.com/v1/chat/completions"
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {openai_key}"
            }
            payload = {
                "model": self.config.get("openai_model", "gpt-4o"),
                "messages": [
                    {"role": "system", "content": "You are an expert enterprise BI engineer specializing in migrating Tableau calculations to Microsoft Power BI DAX. Return clean JSON only with keys: dax, confidence_score (0-100), and notes."},
                    {"role": "user", "content": prompt}
                ],
                "temperature": 0.1,
                "response_format": {"type": "json_object"}
            }
            resp = requests.post(url, headers=headers, json=payload, timeout=25)
            if resp.status_code == 200:
                data = resp.json()
                raw_content = data["choices"][0]["message"]["content"]
                parsed = self._extract_json(raw_content)
                return {
                    "dax": parsed.get("dax", f"[{caption}] = BLANK()"),
                    "status": "Converted",
                    "method": f"OpenAI ({payload['model']})",
                    "confidence_score": float(parsed.get("confidence_score", 95.0)),
                    "notes": parsed.get("notes", "AI-assisted translation.")
                }

        return None

    def _extract_json(self, text: str) -> Dict[str, Any]:
        """Extracts JSON object from text, handling markdown blocks if present."""
        clean = text.strip()
        # Remove ```json ... ``` wrapper if present
        if clean.startswith("```"):
            clean = re.sub(r"^```(?:json)?\s*", "", clean)
            clean = re.sub(r"\s*```$", "", clean)
        clean = clean.strip()

        try:
            return json.loads(clean)
        except Exception:
            # Fallback regex search for { ... }
            match = re.search(r"\{.*\}", clean, re.DOTALL)
            if match:
                try:
                    return json.loads(match.group(0))
                except Exception:
                    pass
            return {"dax": text, "confidence_score": 90.0, "notes": "AI output raw string"}

    def _build_prompt(self, formula: str, caption: str, context: Optional[Dict[str, Any]] = None) -> str:
        ctx_str = ""
        if context:
            ctx_str = f"\nData Model Context:\nTable: {context.get('table_name', 'Orders')}\nAvailable Columns: {', '.join(context.get('columns', []))}"

        return f"""Translate this Tableau calculation into production-ready Power BI DAX:

Measure Name: {caption}
Tableau Formula:
{formula}
{ctx_str}

Rules:
1. Wrap the measure definition as: [{caption}] = <DAX Expression>
2. For Level of Detail (LOD) FIXED, use CALCULATE(..., ALLEXCEPT(...)) or ALL(...)
3. For LOD INCLUDE, use CALCULATE(..., KEEPFILTERS(...))
4. For LOD EXCLUDE, use CALCULATE(..., ALL(...))
5. Ensure clean indentation and proper table quoting ('Table'[Column]).
6. Return valid JSON only with keys: "dax", "confidence_score", "notes"."""
