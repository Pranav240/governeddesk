"""Week 8 kill switch: when the GCP budget is used up, detach billing from the project.

A Cloud Run function (Python) on the Pub/Sub topic that the ₹100 budget publishes to. Budgets only
send alerts; this turns an alert into a hard stop. Detaching billing stops every paid service in
the project (Cloud Run, Artifact Registry, builds). Re-link billing in the console to undo.

Runs as gd-killswitch, which only has Project Billing Manager on this project.
Standard library only (plus functions-framework), so there is little to keep patched.
Dry run: a message with "dryRun": true in its JSON only checks the permission and logs.
"""

import base64
import json
import os
import urllib.request

import functions_framework

PROJECT = os.environ.get("TARGET_PROJECT", "governeddesk")
BILLING = f"https://cloudbilling.googleapis.com/v1/projects/{PROJECT}/billingInfo"
CRM = f"https://cloudresourcemanager.googleapis.com/v1/projects/{PROJECT}:testIamPermissions"
TOKEN = "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token"
NEEDED = "resourcemanager.projects.deleteBillingAssignment"


def _token() -> str:
    req = urllib.request.Request(TOKEN, headers={"Metadata-Flavor": "Google"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)["access_token"]


def _call(method: str, url: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {_token()}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def can_detach() -> bool:
    got = _call("POST", CRM, {"permissions": [NEEDED]}).get("permissions", [])
    return NEEDED in got


def parse(data: dict) -> dict:
    msg = json.loads(base64.b64decode(data["message"]["data"]).decode())
    if not isinstance(msg, dict):
        raise ValueError("not a JSON object")
    return msg


def over_budget(msg: dict) -> bool:
    return float(msg.get("costAmount", 0)) >= float(msg.get("budgetAmount", float("inf")))


@functions_framework.cloud_event
def stop_billing(event) -> None:
    try:
        msg = parse(event.data)
    except (KeyError, ValueError) as e:
        # Acknowledge and drop: raising would make Pub/Sub retry the same bad message for days.
        print(f"Ignored a message that is not budget JSON: {type(e).__name__}")
        return
    cost, budget = msg.get("costAmount"), msg.get("budgetAmount")
    if msg.get("dryRun"):
        print(f"DRY RUN: cost {cost} / budget {budget}; can detach billing: {can_detach()}")
        return
    if not over_budget(msg):
        print(f"Under budget: cost {cost} / budget {budget} {msg.get('currencyCode', '')}. No action.")
        return
    info = _call("GET", BILLING)
    if not info.get("billingEnabled"):
        print("Billing already disabled. No action.")
        return
    _call("PUT", BILLING, {"billingAccountName": ""})
    print(f"KILL SWITCH: cost {cost} >= budget {budget}. Billing detached from {PROJECT}.")
