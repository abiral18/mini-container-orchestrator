import json
import logging
import os
import subprocess
import sys
import time
import threading
import uuid

import requests

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger("agent")

CONTROL_PLANE = "http://localhost:8080"
NODE_ID = os.getenv("NODE_ID", f"node-{uuid.uuid4().hex[:6]}")
AGENT_PORT = int(os.getenv("AGENT_PORT", 9001))
HEARTBEAT_INTERVAL = 5
HEALTH_CHECK_INTERVAL = 3

# Path to C++ container manager binary
CM_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "container_manager")

# Track which pods we're managing
managed_pods = {}  # pod_id -> container_id


def run_cm(args):
    """Call the C++ container manager and parse JSON output."""
    cmd = ["sudo", CM_PATH] + args
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        output = result.stdout.strip()
        if output.startswith("{"):
            return json.loads(output)
        return {"raw": output, "returncode": result.returncode}
    except Exception as e:
        return {"status": "error", "message": str(e)}


def register():
    """Register this node with the control plane."""
    try:
        resp = requests.post(f"{CONTROL_PLANE}/nodes/register", json={
            "node_id": NODE_ID,
            "address": f"http://localhost:{AGENT_PORT}",
        })
        log.info(f"Registered as {NODE_ID}: {resp.status_code}")
    except Exception as e:
        log.error(f"Failed to register: {e}")


def heartbeat_loop():
    """Send heartbeats to the control plane."""
    while True:
        try:
            requests.post(f"{CONTROL_PLANE}/nodes/{NODE_ID}/heartbeat")
        except Exception as e:
            log.warning(f"Heartbeat failed: {e}")
        time.sleep(HEARTBEAT_INTERVAL)


def health_check_loop():
    """Check health of all managed containers and report to control plane."""
    while True:
        for pod_id, container_id in list(managed_pods.items()):
            result = run_cm(["health", pod_id])
            if result.get("status") == "unhealthy":
                log.warning(f"Pod {pod_id} unhealthy: {result}")
                try:
                    requests.post(
                        f"{CONTROL_PLANE}/pods/{pod_id}/status",
                        json={"status": "failed"}
                    )
                except:
                    pass
        time.sleep(HEALTH_CHECK_INTERVAL)


def poll_and_launch():
    """Poll control plane for pods assigned to this node and launch them."""
    while True:
        try:
            resp = requests.get(f"{CONTROL_PLANE}/nodes/{NODE_ID}/pods")
            if resp.status_code == 200:
                pods = resp.json().get("pods", [])
                for pod in pods:
                    pod_id = pod["pod_id"]
                    if pod["status"] == "scheduling" and pod_id not in managed_pods:
                        # Get the image from the deployment
                        dep_resp = requests.get(
                            f"{CONTROL_PLANE}/deployments/{pod['deployment']}"
                        )
                        if dep_resp.status_code != 200:
                            continue
                        image = dep_resp.json()["image"]

                        log.info(f"Launching pod {pod_id} with image {image}")
                        result = run_cm(["launch", image, pod_id])

                        if result.get("status") == "running":
                            managed_pods[pod_id] = result.get("container_id", "")
                            requests.post(
                                f"{CONTROL_PLANE}/pods/{pod_id}/status",
                                json={
                                    "status": "running",
                                    "container_id": result.get("container_id", ""),
                                }
                            )
                            log.info(f"Pod {pod_id} launched successfully")
                        else:
                            log.error(f"Failed to launch {pod_id}: {result}")

        except Exception as e:
            log.error(f"Poll error: {e}")

        time.sleep(2)


def run():
    log.info(f"Node agent {NODE_ID} starting...")
    register()

    threading.Thread(target=heartbeat_loop, daemon=True).start()
    threading.Thread(target=health_check_loop, daemon=True).start()

    log.info("Agent running — polling for pods...")
    poll_and_launch()


if __name__ == "__main__":
    run()
