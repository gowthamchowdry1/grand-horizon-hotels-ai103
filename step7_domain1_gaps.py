import json
import os
import time
from dotenv import load_dotenv
from azure.identity import DefaultAzureCredential
from azure.ai.projects import AIProjectClient
from azure.ai.projects.models import PromptAgentDefinition

load_dotenv()

credential = DefaultAzureCredential()
project_client = AIProjectClient(
    endpoint=os.getenv("FOUNDRY_PROJECT_ENDPOINT"),
    credential=credential,
)
openai_client = project_client.get_openai_client()
model_name = os.getenv("MODEL_DEPLOYMENT_NAME")

# ---------------------------------------------------------------------------
# 1. Long-Term Cross-Session Memory (e.g., Cosmos DB / Foundry Memory Store)
# ---------------------------------------------------------------------------
LONG_TERM_GUEST_MEMORY = {
    "guest_ananya_rao": {
        "tier": "Horizon Gold",
        "preferences": ["Quiet high-floor room", "South Indian vegetarian breakfast"],
        "past_stays": ["BLR-01 (2026-08)", "MAA-02 (2026-10)"],
    }
}

# ---------------------------------------------------------------------------
# 2. Agentic Multi-Step Retrieval (Decomposing a complex query across sources)
# ---------------------------------------------------------------------------
POLICY_KB = {
    "breakfast": "Horizon Gold members receive complimentary breakfast at BLR-01 and MAA-02.",
    "checkout": "Code LATE-CO-24 grants late check-out until 15:00 subject to availability.",
    "airport": "Airport sedan transfers at BLR-01 cost INR 1,800 unless booked under Suite packages.",
}


def agentic_multi_hop_retrieve(complex_query: str) -> str:
    """Decomposes a multi-part question into sub-queries and gathers evidence."""
    plan_resp = openai_client.responses.create(
        model=model_name,
        instructions=(
            "Break the user query into relevant topic keys from: breakfast, checkout, airport. "
            "Return ONLY a JSON list of matching keys."
        ),
        input=complex_query,
    )
    keys = json.loads(plan_resp.output_text)
    gathered = {k: POLICY_KB[k] for k in keys if k in POLICY_KB}
    return json.dumps(gathered)


# ---------------------------------------------------------------------------
# 3. OpenAPI 3.0 Spec Definition (Exam pattern for REST API integration)
# ---------------------------------------------------------------------------
loyalty_openapi_spec = {
    "openapi": "3.0.0",
    "info": {"title": "Grand Horizon Loyalty API", "version": "1.0.0"},
    "servers": [{"url": "https://api.grandhorizon.example.com/v1"}],
    "paths": {
        "/members/{memberId}/points": {
            "get": {
                "operationId": "getMemberPoints",
                "summary": "Retrieve loyalty points balance for a member",
                "parameters": [
                    {
                        "name": "memberId",
                        "in": "path",
                        "required": True,
                        "schema": {"type": "string"},
                    }
                ],
                "responses": {"200": {"description": "Points balance returned"}},
            }
        }
    },
}

# ---------------------------------------------------------------------------
# 4. OpenTelemetry-Style Observability Span + Agent Execution
# ---------------------------------------------------------------------------
trace_span = {
    "trace_id": f"tr-{int(time.time())}",
    "service": "grand-horizon-concierge",
    "deployment_config_reference": {
        "sku": "GlobalStandard (Pay-As-You-Go)",
        "rate_limit_tpm": 30000,
        "content_filter_policy": "Microsoft.DefaultV2",
    },
}

start = time.perf_counter()
guest_profile = json.dumps(LONG_TERM_GUEST_MEMORY["guest_ananya_rao"])
user_question = (
    "I'm Ananya Rao. Next week I'm booking a Deluxe room at BLR-01—will my breakfast be free, "
    "can I use LATE-CO-24, and is airport transfer included?"
)

sub_evidence = agentic_multi_hop_retrieve(user_question)

final_resp = openai_client.responses.create(
    model=model_name,
    instructions=(
        "You are the Grand Horizon concierge. Personalize using the guest's long-term profile "
        "and answer strictly from the retrieved policy evidence."
    ),
    input=(
        f"Long-Term Guest Profile:\n{guest_profile}\n\n"
        f"Retrieved Policy Evidence:\n{sub_evidence}\n\n"
        f"Guest Question:\n{user_question}"
    ),
)

trace_span["duration_ms"] = round((time.perf_counter() - start) * 1000, 2)
trace_span["tokens"] = {
    "input": getattr(final_resp.usage, "input_tokens", None),
    "output": getattr(final_resp.usage, "output_tokens", None),
}

print("7a. OpenAPI Spec Loaded (operationId):", loyalty_openapi_spec["paths"]["/members/{memberId}/points"]["get"]["operationId"])
print("7b. Personalized + Agentic Grounded Response:\n", final_resp.output_text, "\n")
print("7c. Telemetry & Deployment Config Trace:\n", json.dumps(trace_span, indent=2))