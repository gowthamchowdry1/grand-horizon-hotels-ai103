import os
from dotenv import load_dotenv
from azure.identity import DefaultAzureCredential
from azure.mgmt.resource.resources import ResourceManagementClient

load_dotenv()

subscription_id = os.getenv("AZURE_SUBSCRIPTION_ID")
rg_name = os.getenv("LAB_RESOURCE_GROUP", "rg-ai103-hospitality-lab")

if not subscription_id:
    print("Set AZURE_SUBSCRIPTION_ID in .env or run the Azure CLI delete command below.")
else:
    credential = DefaultAzureCredential()
    rg_client = ResourceManagementClient(credential, subscription_id)
    exists = rg_client.resource_groups.check_existence(rg_name)
    print(f"Resource group '{rg_name}' exists: {exists}")
    print(
        "To delete it and stop ongoing lab resource billing, run:\n"
        f"  az group delete --name {rg_name} --yes --no-wait"
    )