import time
import logging
import threading

from redis_utils import (
    list_deployments, list_pods, list_nodes,
    create_pod, delete_pod, update_pod, update_node, update_deployment,
    get_node,
)
import uuid

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger("reconciler")

RECONCILE_INTERVAL = 5
HEARTBEAT_TIMEOUT = 15  # seconds


def check_dead_nodes():
    """Detect nodes that missed heartbeat and reschedule their pods."""
    nodes = list_nodes()
    now = time.time()

    for node in nodes:
        if node["status"] == "dead":
            continue

        if (now - node["last_heartbeat"]) > HEARTBEAT_TIMEOUT:
            log.warning(f"Node {node['node_id']} missed heartbeat — marking dead")
            update_node(node["node_id"], {"status": "dead", "pod_count": 0})

            # Find all pods on this dead node and reschedule them
            all_pods = list_pods()
            for pod in all_pods:
                if pod["node"] == node["node_id"] and pod["status"] in ("running", "scheduling"):
                    update_pod(pod["pod_id"], {
                        "status": "pending",
                        "node": "",
                        "container_id": "",
                    })
                    log.info(f"Rescheduling pod {pod['pod_id']} from dead node {node['node_id']}")


def reconcile_deployments():
    """Ensure each deployment has the right number of running/pending pods."""
    deployments = list_deployments()

    for dep in deployments:
        name = dep["name"]
        desired = int(dep["replicas"])
        pods = list_pods(deployment=name)

        # Count only alive pods (not terminated/failed)
        alive_pods = [p for p in pods if p["status"] not in ("terminated", "failed")]
        actual = len(alive_pods)

        if actual < desired:
            diff = desired - actual
            log.info(f"Deployment '{name}': {actual}/{desired} pods, creating {diff} more")
            for _ in range(diff):
                pod_id = f"{name}-{uuid.uuid4().hex[:8]}"
                create_pod(pod_id, deployment=name)
            update_deployment(name, {"status": "scaling_up"})

        elif actual > desired:
            diff = actual - desired
            log.info(f"Deployment '{name}': {actual}/{desired} pods, removing {diff}")
            excess = alive_pods[desired:]
            for pod in excess:
                delete_pod(pod["pod_id"])
            update_deployment(name, {"status": "scaling_down"})

        elif actual == desired and dep["status"] != "running":
            # Check if all pods are running
            all_running = all(p["status"] == "running" for p in alive_pods)
            if all_running and actual > 0:
                update_deployment(name, {"status": "running"})


def reconcile_loop():
    log.info("Reconciler started")

    while True:
        try:
            check_dead_nodes()
            reconcile_deployments()
        except Exception as e:
            log.error(f"Reconciler error: {e}")

        time.sleep(RECONCILE_INTERVAL)


def start_reconciler():
    """Run reconciler in a background thread."""
    t = threading.Thread(target=reconcile_loop, daemon=True)
    t.start()
    return t