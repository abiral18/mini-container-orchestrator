# MiniKube — Mini Container Orchestrator

A simplified container orchestrator built from scratch to understand how Kubernetes works under the hood. Implements desired-state reconciliation, pod scheduling, worker health monitoring, and real Docker container management with a control plane in Python and a node agent using C++.

## Architecture

```
User (curl/browser)
        │
        ▼
Control Plane (Python/FastAPI)
    ├── API Server       — REST endpoints for deployments, nodes, pods
    ├── Scheduler        — assigns pending pods to least-loaded node
    ├── Reconciler       — drives actual state toward desired state
    └── State Store      — Redis (deployments, pods, nodes)
        │
        ▼  (HTTP)
Node Agent (Python + C++)
    ├── agent.py         — registers with control plane, sends heartbeats, polls for pods
    └── container_manager.cpp — launches/stops/health-checks Docker containers
```

## How It Works

1. You create a deployment: `POST /deployments` with a name, image, and replica count
2. The control plane creates pods in "pending" state
3. The **scheduler** (runs every 2s) finds pending pods and assigns them to the least-loaded node
4. The **node agent** detects assigned pods, calls the C++ container manager to launch real Docker containers
5. The **reconciler** (runs every 5s) continuously compares desired vs actual state — if a node dies, pods are rescheduled; if replicas are scaled, new pods are created or excess pods are terminated

## Features

- **Desired-State Reconciliation** — declare what you want (3 replicas of nginx), the system makes it happen and keeps it that way
- **Least-Loaded Scheduling** — pods are assigned to the node with the fewest running pods
- **Node Health Monitoring** — agents send heartbeats every 5s; nodes missing heartbeat for 15s are marked dead and their pods rescheduled
- **Real Container Management** — the C++ container manager launches, stops, and health-checks actual Docker containers
- **Scaling** — scale up or down with a single API call; the reconciler handles the rest
- **Self-Healing** — kill a container or a node, the system detects and recovers automatically

## Quick Start

### Prerequisites
- Python 3.10+
- Redis
- Docker
- g++ (for compiling the C++ container manager)

### Setup

```bash
# Install Python dependencies
pip install fastapi uvicorn redis

# Compile the C++ container manager
cd node-agent
g++ -o container_manager container_manager.cpp -std=c++17

# Start Redis
sudo service redis-server start
```

### Run the Control Plane

```bash
uvicorn server:app --port 8080
```

### Run a Node Agent

```bash
cd node-agent
sudo python3 agent.py
```

### Create a Deployment

```bash
# Deploy 3 replicas of nginx
curl -X POST http://localhost:8080/deployments \
  -H "Content-Type: application/json" \
  -d '{"name": "nginx", "image": "nginx:alpine", "replicas": 3}'

# Check deployment status
curl http://localhost:8080/deployments/nginx

# View cluster overview
curl http://localhost:8080/cluster

# Scale to 5 replicas
curl -X PUT http://localhost:8080/deployments/nginx \
  -H "Content-Type: application/json" \
  -d '{"replicas": 5}'

# Verify containers are running
sudo docker ps

# Delete deployment
curl -X DELETE http://localhost:8080/deployments/nginx
```

## API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | /health | Health check |
| POST | /deployments | Create a deployment |
| GET | /deployments | List all deployments with pods |
| GET | /deployments/{name} | Get deployment details |
| PUT | /deployments/{name} | Scale replicas up or down |
| DELETE | /deployments/{name} | Delete deployment and all pods |
| POST | /nodes/register | Register a node agent |
| POST | /nodes/{id}/heartbeat | Node heartbeat |
| GET | /nodes | List all nodes |
| GET | /nodes/{id}/pods | Get pods assigned to a node |
| POST | /pods/{id}/status | Agent reports pod status |
| GET | /cluster | Cluster overview |

## Design Decisions

**Desired-State Reconciliation** — The reconciler is a control loop that constantly compares what you declared (3 replicas) against what actually exists. This is the core pattern behind Kubernetes, Terraform, and most infrastructure tools. It means the system self-corrects — you don't manage individual containers, you declare intent.

**Least-Loaded Scheduling** — Pods are assigned to the node with the fewest pods. Simple but effective — avoids hotspots without the complexity of resource-based scheduling.

**C++ for Container Management** — The node agent uses a C++ binary for Docker interaction (launch, stop, health check). This demonstrates working across the stack and choosing languages based on fit — agents should be lightweight and fast.

**Redis as State Store** — All cluster state lives in Redis hashes and sets. This keeps the control plane stateless and restartable, similar to how etcd backs Kubernetes.

## Project Structure

```
control-plane/
├── server.py              # FastAPI control plane with all endpoints
├── scheduler.py           # Pod scheduling loop
├── reconciler.py          # Desired-state reconciliation loop
├── models.py              # Status enums
├── redis_utils.py         # Redis data access layer
├── node-agent/
│   ├── agent.py           # Python agent (heartbeat, polling, launch)
│   └── container_manager.cpp  # C++ Docker interface
├── requirements.txt
├── .gitignore
└── README.md
```

## Tech Stack

- Python, FastAPI, Redis — Control plane
- C++ — Container management
- Docker — Container runtime