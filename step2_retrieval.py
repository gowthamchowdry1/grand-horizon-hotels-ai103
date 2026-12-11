import os
import re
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

hotel_docs = [
    {
        "id": "pol-01",
        "property_code": "BLR-01",
        "category": "policy",
        "year": 2026,
        "semantic_rank": 1,
        "text": "Standard check-in is 14:00 and check-out is 11:00. Code LATE-CO-24 allows late check-out until 15:00 subject to availability.",
    },
    {
        "id": "pol-02",
        "property_code": "MAA-02",
        "category": "policy",
        "year": 2026,
        "semantic_rank": 2,
        "text": "Chennai coastal properties require valid government photo ID at check-in for all adult guests.",
    },
    {
        "id": "loy-01",
        "property_code": "BLR-01",
        "category": "loyalty",
        "year": 2026,
        "semantic_rank": 3,
        "text": "Horizon Gold members earn 15% bonus points and complimentary breakfast at participating properties.",
    },
    {
        "id": "pol-03",
        "property_code": "BLR-01",
        "category": "policy",
        "year": 2024,
        "semantic_rank": 4,
        "text": "Legacy 2024 policy allowed unverified walk-in upgrades without front-desk sign-off.",
    },
]

# 1. Metadata filter before search (BLR-01, policy, 2026)
filters = {"property_code": "BLR-01", "category": "policy", "year": 2026}
scoped_docs = [
    d for d in hotel_docs
    if d["property_code"] == filters["property_code"]
    and d["category"] == filters["category"]
    and d["year"] == filters["year"]
]

# 2. Hybrid scoring (keyword match + semantic rank via RRF)
query = "What does code LATE-CO-24 cover for check-out time?"
terms = {t.lower() for t in re.findall(r"[A-Za-z0-9_-]+", query)}
kw_ranked = sorted(
    scoped_docs,
    key=lambda d: sum(1 for t in terms if t in d["text"].lower()),
    reverse=True,
)
kw_rank = {d["id"]: i + 1 for i, d in enumerate(kw_ranked)}

top_docs = sorted(
    scoped_docs,
    key=lambda d: (1.0 / (60 + kw_rank[d["id"]])) + (1.0 / (60 + d["semantic_rank"])),
    reverse=True,
)

context_block = "\n".join(f"- [{d['id']}]: {d['text']}" for d in top_docs)

# 3. Grounded answer
rag_resp = openai_client.responses.create(
    model=model_name,
    instructions="Answer strictly using the provided hotel context and cite the doc ID.",
    input=f"Context:\n{context_block}\n\nQuestion: {query}",
)
print("Step 2 Grounded Answer:\n", rag_resp.output_text)