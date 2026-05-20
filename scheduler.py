import time
import logging
import threading

from redis_utils import (
    get_pods_by_status, list_nodes, update_pod, update_node, get_node,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger("scheduler")

SCHEDULE_INTERVAL = 2  # seconds


def pick_node(nodes):
    """Pick the node with the fewest pods (least-loaded scheduling)."""
    active_nodes = [n for n in nodes if n["status"] == "active"]
    if not active_nodes:
        return None
    return min(active_nodes, key=lambda n: n["pod_count"])


def schedule_loop():
    log.info("Scheduler started")

    while True:
        try:
            pending_pods = get_pods_by_status("pending")
            if not pending_pods:
                time.sleep(SCHEDULE_INTERVAL)
                continue

            nodes = list_nodes()
            if not nodes:
                log.warning("No nodes available, waiting...")
                time.sleep(SCHEDULE_INTERVAL)
                continue

            for pod in pending_pods:
                node = pick_node(nodes)
                if not node:
                    log.warning(f"No active nodes for pod {pod['pod_id']}")
                    break

                # Assign pod to node
                update_pod(pod["pod_id"], {
                    "node": node["node_id"],
                    "status": "scheduling",
                })
                update_node(node["node_id"], {
                    "pod_count": node["pod_count"] + 1,
                })
                # Update local copy so next iteration sees the new count
                node["pod_count"] += 1

                log.info(f"Scheduled {pod['pod_id']} -> {node['node_id']}")

        except Exception as e:
            log.error(f"Scheduler error: {e}")

        time.sleep(SCHEDULE_INTERVAL)


def start_scheduler():
    """Run scheduler in a background thread."""
    t = threading.Thread(target=schedule_loop, daemon=True)
    t.start()
    return t