import time
import uuid
from typing import Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from scheduler import start_scheduler
from reconciler import start_reconciler

from redis_utils import (
    r,
    save_deployment, get_deployment, update_deployment,
    delete_deployment, list_deployments,
    create_pod, get_pod, delete_pod, list_pods,
    save_node, get_node, update_node, list_nodes,
)

app = FastAPI(title="MiniKube Control Plane")

@app.on_event("startup")
def startup():
    start_scheduler()
    start_reconciler()
# --- Request models ---

class DeploymentCreate(BaseModel):
    name: str
    image: str
    replicas: int = Field(default=1, ge=1, le=20)


class DeploymentScale(BaseModel):
    replicas: int = Field(ge=0, le=20)


class NodeRegister(BaseModel):
    node_id: str
    address: str  # e.g. "http://localhost:9001"


# --- Deployment endpoints ---

@app.post("/deployments", status_code=201)
def create_deployment_endpoint(req: DeploymentCreate):
    existing = get_deployment(req.name)
    if existing:
        raise HTTPException(status_code=409, detail=f"Deployment '{req.name}' already exists")

    dep = save_deployment(req.name, req.image, req.replicas)

    # Create pods in pending state
    for i in range(req.replicas):
        pod_id = f"{req.name}-{uuid.uuid4().hex[:8]}"
        create_pod(pod_id, deployment=req.name)

    return dep


@app.get("/deployments")
def list_deployments_endpoint():
    deps = list_deployments()
    for d in deps:
        d["pods"] = list_pods(deployment=d["name"])
    return {"deployments": deps}


@app.get("/deployments/{name}")
def get_deployment_endpoint(name: str):
    dep = get_deployment(name)
    if not dep:
        raise HTTPException(status_code=404, detail=f"Deployment '{name}' not found")
    dep["pods"] = list_pods(deployment=name)
    return dep


@app.put("/deployments/{name}")
def scale_deployment(name: str, req: DeploymentScale):
    dep = get_deployment(name)
    if not dep:
        raise HTTPException(status_code=404, detail=f"Deployment '{name}' not found")

    current_pods = list_pods(deployment=name)
    current_count = len(current_pods)
    desired = req.replicas

    update_deployment(name, {"replicas": desired})

    if desired > current_count:
        # Scale up — create new pending pods
        for i in range(desired - current_count):
            pod_id = f"{name}-{uuid.uuid4().hex[:8]}"
            create_pod(pod_id, deployment=name)
        update_deployment(name, {"status": "scaling_up"})

    elif desired < current_count:
        # Scale down — mark excess pods for termination
        excess = current_pods[desired:]
        for pod in excess:
            delete_pod(pod["pod_id"])
        update_deployment(name, {"status": "scaling_down"})

    return get_deployment(name)


@app.delete("/deployments/{name}")
def delete_deployment_endpoint(name: str):
    dep = get_deployment(name)
    if not dep:
        raise HTTPException(status_code=404, detail=f"Deployment '{name}' not found")

    # Delete all pods
    pods = list_pods(deployment=name)
    for pod in pods:
        delete_pod(pod["pod_id"])

    delete_deployment(name)
    return {"deleted": name, "pods_removed": len(pods)}


# --- Node endpoints ---

@app.post("/nodes/register", status_code=201)
def register_node(req: NodeRegister):
    node = save_node(req.node_id, req.address)
    return node


@app.post("/nodes/{node_id}/heartbeat")
def node_heartbeat(node_id: str):
    node = get_node(node_id)
    if not node:
        raise HTTPException(status_code=404, detail=f"Node '{node_id}' not found")
    update_node(node_id, {"last_heartbeat": time.time(), "status": "active"})
    return {"node_id": node_id, "status": "ok"}


@app.get("/nodes")
def list_nodes_endpoint():
    return {"nodes": list_nodes()}


# --- Cluster overview ---

@app.get("/cluster")
def cluster_overview():
    nodes = list_nodes()
    deps = list_deployments()
    pods = list_pods()

    status_counts = {}
    for p in pods:
        s = p["status"]
        status_counts[s] = status_counts.get(s, 0) + 1

    return {
        "total_nodes": len(nodes),
        "total_deployments": len(deps),
        "total_pods": len(pods),
        "pod_status": status_counts,
    }


@app.get("/health")
def health():
    r.ping()
    return {"status": "ok"}

@app.get("/nodes/{node_id}/pods")
def get_node_pods(node_id: str):
    """Return pods assigned to a specific node."""
    all_pods = list_pods()
    node_pods = [p for p in all_pods if p.get("node") == node_id]
    return {"pods": node_pods}


@app.post("/pods/{pod_id}/status")
def update_pod_status(pod_id: str, body: dict):
    """Node agent reports pod status."""
    pod = get_pod(pod_id)
    if not pod:
        raise HTTPException(status_code=404, detail="Pod not found")
    updates = {"status": body["status"]}
    if "container_id" in body:
        updates["container_id"] = body["container_id"]
    update_pod(pod_id, updates)
    return {"pod_id": pod_id, "updated": updates}