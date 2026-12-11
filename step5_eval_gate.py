import json
import os
import time
from dotenv import load_dotenv
from azure.identity import DefaultAzureCredential
from azure.ai.projects import AIProjectClient

load_dotenv()

credential = DefaultAzureCredential()
project_client = AIProjectClient(
    endpoint=os.getenv("FOUNDRY_PROJECT_ENDPOINT"),
    credential=credential,
)
openai_client = project_client.get_openai_client()
model_name = os.getenv("MODEL_DEPLOYMENT_NAME")


# ---------------------------------------------------------------------------
# 1. Reflection Loop + Latency/Token Telemetry
# ---------------------------------------------------------------------------
def answer_with_reflection(question: str, context: str) -> dict:
    start = time.perf_counter()

    draft_resp = openai_client.responses.create(
        model=model_name,
        instructions="Answer the guest question using ONLY the provided hotel policy context.",
        input=f"Context:\n{context}\n\nQuestion: {question}",
    )

    critique_resp = openai_client.responses.create(
        model=model_name,
        instructions=(
            "Audit the draft answer against the context. Strip any claim, number, "
            "or policy not explicitly stated in the context, and return ONLY the verified answer."
        ),
        input=(
            f"Context:\n{context}\n\n"
            f"Draft Answer:\n{draft_resp.output_text}\n\n"
            "Verified Grounded Answer:"
        ),
    )

    latency_ms = round((time.perf_counter() - start) * 1000, 2)
    usage = getattr(critique_resp, "usage", None)

    return {
        "draft": draft_resp.output_text,
        "verified": critique_resp.output_text,
        "telemetry": {
            "latency_ms": latency_ms,
            "input_tokens": getattr(usage, "input_tokens", None),
            "output_tokens": getattr(usage, "output_tokens", None),
        },
    }


policy_context = (
    "Standard check-in is 14:00 and check-out is 11:00. "
    "Code LATE-CO-24 allows late check-out until 15:00 subject to availability."
)
reflection_out = answer_with_reflection(
    question="What is the late check-out time under LATE-CO-24 and what is the exact penalty fee?",
    context=policy_context,
)
print("5a. Reflection + Telemetry Output:")
print(json.dumps(reflection_out, indent=2), "\n")


# ---------------------------------------------------------------------------
# 2. Dataset Validation + Automated Groundedness Judge + CI/CD Release Gate
# ---------------------------------------------------------------------------
def evaluate_and_gate(samples: list[dict], min_groundedness: float = 0.80) -> list[dict]:
    required_keys = {"question", "context", "answer"}
    results = []

    for idx, row in enumerate(samples):
        if not required_keys.issubset(row.keys()) or not all(
            isinstance(row[k], str) and row[k].strip() for k in required_keys
        ):
            raise ValueError(f"Eval dataset validation failed at index {idx}")

        judge_resp = openai_client.responses.create(
            model=model_name,
            instructions=(
                "Score the answer's groundedness in the context from 0.0 to 1.0 "
                "(1.0 = completely supported with zero fabrication, 0.0 = hallucinated). "
                "Return ONLY JSON: {\"groundedness\": <float>, \"reason\": \"<short reason>\"}"
            ),
            input=(
                f"Context: {row['context']}\n"
                f"Question: {row['question']}\n"
                f"Answer: {row['answer']}"
            ),
        )
        parsed = json.loads(judge_resp.output_text)
        score = float(parsed["groundedness"])
        results.append(
            {
                "sample": idx,
                "groundedness": score,
                "passed": score >= min_groundedness,
                "reason": parsed["reason"],
            }
        )

    return results


eval_samples = [
    {
        "question": "When is late check-out under LATE-CO-24?",
        "context": policy_context,
        "answer": reflection_out["verified"],
    },
    {
        "question": "When is late check-out under LATE-CO-24?",
        "context": policy_context,
        "answer": "Late check-out is 15:00 and incurs a mandatory INR 2,500 fee.",
    },
]

gate_report = evaluate_and_gate(eval_samples, min_groundedness=0.80)
print("5b. Evaluation & CI/CD Quality Gate Report:")
print(json.dumps(gate_report, indent=2), "\n")

if not all(item["passed"] for item in gate_report):
    print("5c. CI/CD Gate Result: BLOCKED release (Sample 1 failed groundedness threshold as expected).")
else:
    print("5c. CI/CD Gate Result: APPROVED for production promotion.")