"""
BI Migration Intelligence Accelerator - System Settings Router (Module 13)
Azure OpenAI, Power BI Tenant configuration, conversion thresholds, and test connections.
"""
from fastapi import APIRouter
from pydantic import BaseModel
from typing import Optional
import json
import requests
from backend.database import get_db_connection
from backend.config import DEFAULT_AI_CONFIG

router = APIRouter(prefix="/api/settings", tags=["Settings"])

class SettingsPayload(BaseModel):
    provider: str = "offline" # "azure_openai", "openai", "offline"
    azure_endpoint: Optional[str] = ""
    azure_api_key: Optional[str] = ""
    azure_deployment: Optional[str] = "gpt-4o"
    openai_api_key: Optional[str] = ""
    openai_model: Optional[str] = "gpt-4o"
    offline_mode: bool = True
    pbi_tenant_id: Optional[str] = ""
    pbi_client_id: Optional[str] = ""
    pbi_workspace_id: Optional[str] = ""

@router.get("")
def get_settings():
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT value FROM system_settings WHERE key = 'app_settings'")
    row = cursor.fetchone()
    conn.close()

    if row:
        cfg = json.loads(row[0])
    else:
        cfg = {**DEFAULT_AI_CONFIG, "pbi_tenant_id": "", "pbi_client_id": "", "pbi_workspace_id": ""}

    # Mask sensitive API keys for security in UI
    masked = {**cfg}
    if masked.get("azure_api_key"):
        masked["azure_api_key_masked"] = masked["azure_api_key"][:4] + "..." + masked["azure_api_key"][-4:]
    if masked.get("openai_api_key"):
        masked["openai_api_key_masked"] = masked["openai_api_key"][:4] + "..." + masked["openai_api_key"][-4:]

    return masked

@router.post("")
def save_settings(payload: SettingsPayload):
    conn = get_db_connection()
    cursor = conn.cursor()

    data_json = json.dumps(payload.dict())
    cursor.execute("""
        INSERT INTO system_settings (key, value)
        VALUES ('app_settings', ?)
        ON CONFLICT(key) DO UPDATE SET value = ?
    """, (data_json, data_json))

    conn.commit()
    conn.close()

    return {"status": "saved"}

@router.post("/test-connection")
def test_ai_connection(payload: SettingsPayload):
    if payload.provider == "azure_openai":
        if not payload.azure_endpoint or not payload.azure_api_key:
            return {"success": False, "message": "Endpoint URL and API Key are required."}
        try:
            endpoint_clean = payload.azure_endpoint.rstrip("/")
            headers = {"Content-Type": "application/json", "api-key": payload.azure_api_key}

            if "/openai/v1" in endpoint_clean or endpoint_clean.endswith("/v1"):
                url = f"{endpoint_clean}/chat/completions"
                body = {
                    "model": payload.azure_deployment or "gpt-5-mini",
                    "messages": [{"role": "user", "content": "ping"}],
                    "max_completion_tokens": 5
                }
            else:
                url = f"{endpoint_clean}/openai/deployments/{payload.azure_deployment}/chat/completions?api-version=2024-08-01-preview"
                body = {
                    "messages": [{"role": "user", "content": "ping"}],
                    "max_completion_tokens": 5
                }

            resp = requests.post(url, headers=headers, json=body, timeout=12)
            if resp.status_code == 200:
                return {"success": True, "message": f"Successfully connected to Azure OpenAI ({payload.azure_deployment or 'gpt-5-mini'})!"}
            return {"success": False, "message": f"Azure OpenAI error HTTP {resp.status_code}: {resp.text[:120]}"}
        except Exception as e:
            return {"success": False, "message": f"Connection failed: {str(e)}"}

    elif payload.provider == "openai":
        if not payload.openai_api_key:
            return {"success": False, "message": "OpenAI API Key is required."}
        try:
            url = "https://api.openai.com/v1/models"
            resp = requests.get(url, headers={"Authorization": f"Bearer {payload.openai_api_key}"}, timeout=10)
            if resp.status_code == 200:
                return {"success": True, "message": "Successfully connected to OpenAI service!"}
            return {"success": False, "message": f"OpenAI error: HTTP {resp.status_code}"}
        except Exception as e:
            return {"success": False, "message": f"Connection failed: {str(e)}"}

    return {"success": True, "message": "Offline High-Accuracy Deterministic Engine is active and ready."}
