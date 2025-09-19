# main.py

import os
import re
import json
import google.generativeai as genai
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
import sys # REVISED: To allow for graceful exit

# --- REVISED: Prompt moved to a constant for readability ---
MASTER_PROMPT = """
You are an expert AI legal assistant specializing in Indian law for freelancers.
Your task is to analyze the provided contract, identify potential risks based on a specific playbook, and then generate a complete, corrected, and fair version of the contract.

**TASK 1: RISK ANALYSIS**
Analyze the following contract against the "Freelancer Protection Playbook". Identify clauses that represent a risk.

--- Freelancer Protection Playbook ---
1.  **Scope of Work (High Risk):** Vague descriptions of deliverables or unlimited revisions.
2.  **Intellectual Property (High Risk):** Clauses like "work for hire" that grant the client ownership of pre-existing IP.
3.  **Liability (High Risk):** Unlimited liability for the freelancer.
4.  **Termination (High Risk):** Client can terminate for convenience without a kill fee.
5.  **Payment Terms (Medium Risk):** Payment cycles longer than "Net 30".
6.  **Late Payment (Medium Risk):** No specified penalty or interest for late payments.
7.  **Exclusivity (Medium Risk):** Prevents the freelancer from working with other clients.
---

**TASK 2: SOLUTION AND CORRECTION**
1.  **Solution Summary:** Write a brief, clear summary explaining how the contract can be improved to be fairer for the freelancer.
2.  **Corrected Contract:** Generate the full text of a rewritten, fair, and legally sound contract.

**INPUT CONTRACT:**
---
{contract_text}
---

**OUTPUT FORMAT**
You MUST return ONLY a single, valid JSON object. Do not include any text, explanations, or markdown formatting before or after the JSON object.

{{
  "analysis_summary": "string",
  "risks": [
    {{
      "risk_level": "string (High or Medium)",
      "clause_text": "string (The problematic text from the original contract)",
      "risk_explanation": "string (Why this is a risk)",
      "suggested_fix": "string (How to rephrase or what to add)"
    }}
  ],
  "solution_summary": "string",
  "corrected_contract": "string (The full, rewritten, and corrected contract text)"
}}
"""

# Load environment variables from .env file
load_dotenv()

# --- REVISED: Centralized configuration and startup checks ---
class AppConfig:
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY")
    # For production, you should restrict this to your frontend's domain
    # e.g., ALLOWED_ORIGINS = ["https://your-frontend-domain.com"]
    ALLOWED_ORIGINS = ["*"]

config = AppConfig()

if not config.GEMINI_API_KEY:
    print("FATAL ERROR: GEMINI_API_KEY environment variable not found.")
    sys.exit(1) # Exit if the key is not configured

try:
    genai.configure(api_key=config.GEMINI_API_KEY)
    model = genai.GenerativeModel('gemini-1.5-flash') # Using 1.5 Flash for better performance and JSON mode support
except Exception as e:
    print(f"Error configuring Gemini API: {e}")
    sys.exit(1)

# --- FastAPI App Initialization ---
app = FastAPI(
    title="Legal AI Assistant API",
    description="Analyzes legal contracts for freelancers.",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

# --- Pydantic Models for type safety and validation ---
class ContractText(BaseModel):
    text: str = Field(..., min_length=50, description="The full text of the contract to be analyzed.")

# --- API Endpoints ---
@app.get("/", summary="Check Server Status")
def read_root():
    """Confirms that the server is running."""
    return {"message": "Legal AI Assistant Server is running."}

@app.post("/analyze-text/", summary="Analyze Contract Text")
async def analyze_text(contract: ContractText):
    """
    Analyzes the provided contract text to identify risks and suggest corrections.
    """
    full_prompt = MASTER_PROMPT.format(contract_text=contract.text)

    try:
        # REVISED: Using more modern generation config for consistent JSON output
        generation_config = genai.types.GenerationConfig(
            response_mime_type="application/json"
        )
        response = model.generate_content(full_prompt, generation_config=generation_config)
        
        # The model is now configured to return only JSON, simplifying parsing.
        analysis_json = json.loads(response.text)
        return analysis_json

    except json.JSONDecodeError as e:
        print(f"Error parsing AI response JSON: {e}\nRaw response:\n{response.text}")
        raise HTTPException(
            status_code=502, # Bad Gateway: The AI backend returned a malformed response
            detail="The AI model returned data in an invalid format. Please try again."
        )
    except Exception as e:
        print(f"An unexpected error occurred during AI processing: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"An unexpected error occurred: {e}"
        )