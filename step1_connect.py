import os
from dotenv import load_dotenv
from azure.identity import AzureCliCredential, InteractiveBrowserCredential
from azure.ai.projects import AIProjectClient

load_dotenv()

try:
    credential = AzureCliCredential()
    credential.get_token("https://cognitiveservices.azure.com/.default")
except Exception:
    credential = InteractiveBrowserCredential()

project_client = AIProjectClient(
    endpoint=os.getenv("FOUNDRY_PROJECT_ENDPOINT"),
    credential=credential,
)
openai_client = project_client.get_openai_client()

resp = openai_client.responses.create(
    model=os.getenv("MODEL_DEPLOYMENT_NAME"),
    instructions="You are a concise hospitality AI assistant.",
    input="Confirm connection for Grand Horizon Hotels AI-103 lab in one sentence.",
)
print("Step 1 Connected:", resp.output_text)