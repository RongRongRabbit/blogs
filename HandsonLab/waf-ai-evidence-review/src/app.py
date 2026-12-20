import json

def handler(event):
    headers = {key.lower(): value for key, value in event.get("headers", {}).items()}
    mode = headers.get("x-lab-mode", "normal")
    return {
        "statusCode": 200,
        "body": json.dumps({"mode": mode})
    }
