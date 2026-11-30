import json
import subprocess
from datetime import datetime

# Ask kubectl for all API pods, as JSON (the same data as `kubectl get pods`, in full detail).
output = subprocess.run(
    ["kubectl", "get", "pods", "-l", "app=flagship-api", "-o", "json"],
    capture_output=True, text=True, check=True,
).stdout

for pod in json.loads(output)["items"]:
    name = pod["metadata"]["name"]
    created = datetime.fromisoformat(pod["metadata"]["creationTimestamp"])
    # Find the "Ready" condition, if the pod has become ready.
    ready = next((c for c in pod["status"].get("conditions", [])
                  if c["type"] == "Ready" and c["status"] == "True"), None)
    if ready:
        seconds = (datetime.fromisoformat(ready["lastTransitionTime"]) - created).total_seconds()
        print(f"{name}  ready {seconds:.0f}s after creation")
    else:
        print(f"{name}  not ready yet")