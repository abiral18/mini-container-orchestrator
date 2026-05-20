import json
import os
import time
import redis

r = redis.Redis(
    host=os.getenv("REDIS_HOST", "localhost"),
    port=6379,
    decode_responses=True,
)


# --- Deployments ---

def save_deployment(name, image, replicas):
    data = {
        "name": name,
        "image": image,
        "replicas": replicas,
        "status": "created",
        "created_at": time.time(),
    }
    r.hset(f"deployment:{name}", mapping=data)
    r.sadd("deployments", name)
    return data


def get_deployment(name):
    data = r.hgetall(f"deployment:{name}")
    if not data:
        return None
    data["replicas"] = int(data["replicas"])
    return data


def update_deployment(name, updates):
    if not r.exists(f"deployment:{name}"):
        return None
    r.hset(f"deployment:{name}", mapping=updates)
    return get_deployment(name)


def delete_deployment(name):
    r.delete(f"deployment:{name}")
    r.srem("deployments", name)


def list_deployments():
    names = r.smembers("deployments")
    results = []
    for name in names:
        d = get_deployment(name)
        if d:
            results.append(d)
    return results


# --- Pods ---

def create_pod(pod_id, deployment, node="", status="pending", container_id=""):
    data = {
        "pod_id": pod_id,
        "deployment": deployment,
        "node": node,
        "status": status,
        "container_id": container_id,
        "created_at": time.time(),
    }
    r.hset(f"pod:{pod_id}", mapping=data)
    r.sadd("pods", pod_id)
    r.sadd(f"deployment:{deployment}:pods", pod_id)
    return data


def get_pod(pod_id):
    data = r.hgetall(f"pod:{pod_id}")
    if not data:
        return None
    return data


def update_pod(pod_id, updates):
    r.hset(f"pod:{pod_id}", mapping=updates)
    return get_pod(pod_id)


def delete_pod(pod_id):
    pod = get_pod(pod_id)
    if pod:
        r.delete(f"pod:{pod_id}")
        r.srem("pods", pod_id)
        r.srem(f"deployment:{pod['deployment']}:pods", pod_id)
    return pod


def list_pods(deployment=None):
    if deployment:
        pod_ids = r.smembers(f"deployment:{deployment}:pods")
    else:
        pod_ids = r.smembers("pods")
    results = []
    for pid in pod_ids:
        p = get_pod(pid)
        if p:
            results.append(p)
    return results


def get_pods_by_status(status):
    all_pods = list_pods()
    return [p for p in all_pods if p["status"] == status]


# --- Nodes ---

def save_node(node_id, address):
    data = {
        "node_id": node_id,
        "address": address,
        "status": "active",
        "last_heartbeat": time.time(),
        "pod_count": 0,
    }
    r.hset(f"node:{node_id}", mapping=data)
    r.sadd("nodes", node_id)
    return data


def get_node(node_id):
    data = r.hgetall(f"node:{node_id}")
    if not data:
        return None
    data["pod_count"] = int(data.get("pod_count", 0))
    data["last_heartbeat"] = float(data.get("last_heartbeat", 0))
    return data


def update_node(node_id, updates):
    r.hset(f"node:{node_id}", mapping=updates)
    return get_node(node_id)


def delete_node(node_id):
    r.delete(f"node:{node_id}")
    r.srem("nodes", node_id)


def list_nodes():
    node_ids = r.smembers("nodes")
    results = []
    for nid in node_ids:
        n = get_node(nid)
        if n:
            results.append(n)
    return results