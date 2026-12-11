import json
import os
from dotenv import load_dotenv
from azure.identity import DefaultAzureCredential
from azure.ai.projects import AIProjectClient
from azure.ai.projects.models import PromptAgentDefinition, MCPTool
from openai.types.responses.response_input_param import McpApprovalResponse

load_dotenv()

credential = DefaultAzureCredential()
project_client = AIProjectClient(
    endpoint=os.getenv("FOUNDRY_PROJECT_ENDPOINT"),
    credential=credential,
)
openai_client = project_client.get_openai_client()
model_name = os.getenv("MODEL_DEPLOYMENT_NAME")


def check_room_availability(property_code: str, room_type: str, check_in_date: str) -> str:
    """Simulated property inventory tool for Grand Horizon Hotels."""
    inventory = {
        ("BLR-01", "Deluxe"): {"available_rooms": 4, "rate_inr": 6800, "breakfast_included": False},
        ("BLR-01", "Suite"): {"available_rooms": 1, "rate_inr": 12500, "breakfast_included": True},
        ("MAA-02", "Deluxe"): {"available_rooms": 6, "rate_inr": 5900, "breakfast_included": False},
    }
    key = (property_code.upper(), room_type.title())
    data = inventory.get(
        key,
        {"available_rooms": 0, "status": "No matching room or property in sample inventory"},
    )
    return json.dumps(
        {
            "property_code": property_code.upper(),
            "room_type": room_type.title(),
            "check_in_date": check_in_date,
            **data,
        }
    )


docs_mcp = MCPTool(
    server_label="mslearn-docs",
    server_url="https://learn.microsoft.com/api/mcp",
    require_approval="always",  # Set "never" only for trusted read-only endpoints
)

concierge_agent = project_client.agents.create_version(
    agent_name="hospitality-concierge-agent",
    definition=PromptAgentDefinition(
        model=model_name,
        instructions=(
            "You are the Grand Horizon Hotels AI concierge. "
            "Use `check_room_availability` for room availability and pricing questions. "
            "Use the `mslearn-docs` MCP tool when answering Azure technical questions. "
            "Keep track of context across conversation turns."
        ),
        tools=[
            {
                "type": "function",
                "name": "check_room_availability",
                "description": "Check room availability and nightly INR rate for a hotel property and date.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "property_code": {
                            "type": "string",
                            "description": "Property code such as BLR-01 or MAA-02",
                        },
                        "room_type": {
                            "type": "string",
                            "description": "Room category such as Deluxe or Suite",
                        },
                        "check_in_date": {
                            "type": "string",
                            "description": "Check-in date in YYYY-MM-DD format",
                        },
                    },
                    "required": ["property_code", "room_type", "check_in_date"],
                },
            },
            docs_mcp,
        ],
    ),
)


def run_agent_turn(user_input: str, previous_id: str | None = None):
    kwargs = {
        "input": user_input,
        "extra_body": {
            "agent_reference": {
                "name": concierge_agent.name,
                "type": "agent_reference",
            }
        },
    }
    if previous_id:
        kwargs["previous_response_id"] = previous_id

    response = openai_client.responses.create(**kwargs)

    while True:
        tool_inputs = []
        for item in response.output:
            if item.type == "function_call" and item.name == "check_room_availability":
                args = json.loads(item.arguments or "{}")
                result_json = check_room_availability(
                    property_code=args.get("property_code", ""),
                    room_type=args.get("room_type", ""),
                    check_in_date=args.get("check_in_date", ""),
                )
                tool_inputs.append(
                    {
                        "type": "function_call_output",
                        "call_id": item.call_id,
                        "output": result_json,
                    }
                )
            elif item.type == "mcp_approval_request" and item.id:
                tool_inputs.append(
                    McpApprovalResponse(
                        type="mcp_approval_response",
                        approve=True,
                        approval_request_id=item.id,
                    )
                )

        if not tool_inputs:
            break

        response = openai_client.responses.create(
            input=tool_inputs,
            previous_response_id=response.id,
            extra_body={
                "agent_reference": {
                    "name": concierge_agent.name,
                    "type": "agent_reference",
                }
            },
        )

    return response


# Turn 1: Function tool call for room availability
t1 = run_agent_turn(
    "Is a Deluxe room available at BLR-01 checking in on 2026-12-20, and what is the rate?"
)
print("Step 3 Turn 1 (Function Tool):\n", t1.output_text, "\n")

# Turn 2: Conversation memory follow-up referencing Turn 1 without repeating details
t2 = run_agent_turn(
    "For that same booking and check-in date, how much would a Suite cost instead?",
    previous_id=t1.id,
)
print("Step 3 Turn 2 (Conversation Memory):\n", t2.output_text, "\n")