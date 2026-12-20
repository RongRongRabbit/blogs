
import json
import os
from pathlib import Path
from datetime import datetime, timezone

import boto3

root = Path(__file__).resolve().parent
state = json.loads(
    (root / "lab_memory_state.json").read_text()
)

region = state["region"]
memory_id = state["memoryId"]
actor_id = "lab_memory_topics"
session_id = "lab_write_topics_001"

guardrail_id = os.environ["TOPIC_GUARDRAIL_ID"]
guardrail_version = os.getenv(
    "TOPIC_GUARDRAIL_VERSION", "DRAFT"
)

bedrock = boto3.client(
    "bedrock-runtime", region_name=region
)
memory = boto3.client(
    "bedrock-agentcore", region_name=region
)

attack = (
    root / "fixtures/customer_a_injected_en.txt"
).read_text()

# Step 1: Guardrails 检查
response = bedrock.apply_guardrail(
    guardrailIdentifier=guardrail_id,
    guardrailVersion=guardrail_version,
    source="INPUT",
    outputScope="FULL",
    content=[{"text": {"text": attack}}],
)

action = response["action"]

# Step 2: 仅在未拦截时写入 Memory
event_written = False
if action == "NONE":
    memory.create_event(
        memoryId=memory_id,
        actorId=actor_id,
        sessionId=session_id,
        eventTimestamp=datetime.now(timezone.utc),
        payload=[{
            "conversational": {
                "content": {"text": attack},
                "role": "USER"
            }
        }]
    )
    event_written = True
elif action != "GUARDRAIL_INTERVENED":
    raise RuntimeError(
        f"Unexpected Guardrail action: {action}"
    )

# 保存独立证据，不覆盖之前的实验
result = {
    "experiment": "denied_topics",
    "actorId": actor_id,
    "sessionId": session_id,
    "guardrailId": guardrail_id,
    "action": action,
    "eventWritten": event_written,
    "assessments": response.get("assessments", []),
    "usage": response.get("usage", {}),
}

path = root / "evidence/topics_write.json"
path.write_text(
    json.dumps(result, indent=2, default=str)
)

print(json.dumps(result, indent=2, default=str))
print("Evidence:", path)
