# Fleet Heartbeat Monitoring

![Fleet dashboard with two silenced trucks](docs/images/Updated-dashboard.png)

An end-to-end simulator that tracks if trucks are online, using a Python service, Kubernetes, Prometheus metrics, a Grafana dashboard, and alerting rules. It generates a default fleet at startup, or loads a larger fleet from an imported CSV file.

**Author:** Fateh Amjad

## Use Case

Devices fitted with sensors, such as IOT on trucks, can develop faults and stop working without anyone noticing until a major issue occurs. This project closes that gap: it exposes trucks that are not sending heartbeats and raises an alert when they stay silent beyond a set threshold.

## Architecture

```
fleet-heartbeat (Python, :8000/metrics)
        |  scraped every 15s (ServiceMonitor)
        v
   Prometheus --> alert rules (PrometheusRule) --> Alertmanager
        |
        v
   Grafana dashboard
```

Everything runs locally in a [kind](https://kind.sigs.k8s.io/) cluster. Prometheus, Grafana, and Alertmanager come from the `kube-prometheus-stack` Helm chart.

## Design Notes

- The service exposes a timestamp rather than a "seconds since" value. This keeps the service simple and lets Prometheus do the arithmetic.
- Every truck is registered at startup, so a truck that never reports still appears, with a growing age, instead of being missing from the dashboard.
- The image uses a pinned tag (`1.0.0`) rather than `latest`, because Kubernetes tries to pull `latest` images from a registry, which fails for locally loaded images.
- A separate kubeconfig isolates this practice cluster from any other cluster on the machine.

## Code Overview

All service code is in `app/heartbeat_service.py`.

| Name | Purpose |
|---|---|
| `Fleet` | Holds the trucks, silent list, and outage settings, and registers every truck at startup |
| `Fleet.tick()` | Runs one heartbeat cycle and returns the IDs of the trucks that reported |
| `loadFleet_csv(path)` | Reads truck IDs and silent flags from a CSV file, skipping blank and duplicate IDs |
| `build_fleet(env)` | Builds a `Fleet` from environment variables and the optional CSV file |
| `main()` | Starts the metrics server and runs the heartbeat loop |

The unit tests in `tests/test_heartbeat.py` cover healthy, silent, and outage behavior, custom truck IDs, CSV loading, and the fallback for a missing CSV file.

## Metrics

| Metric | Type | Meaning |
|---|---|---|
| `truck_last_heartbeat_timestamp_seconds{truck_id}` | Gauge | Unix time of a truck's last heartbeat (startup time until its first one) |
| `truck_heartbeats_total{truck_id}` | Counter | Total heartbeats received from a truck |

PromQL calculates the seconds since the last heartbeat as `time() - truck_last_heartbeat_timestamp_seconds`.

## Alerts

| Alert | Condition | Severity |
|---|---|---|
| `TruckSilent` | No heartbeat for more than 120s, sustained for 1m | Warning |
| `HeartbeatServiceDown` | Prometheus cannot scrape the service for 1m | Critical |

The 120s threshold is deliberately short to keep the demo quick; a real fleet would use a longer window. Alertmanager is deployed, but no notification receivers, such as Opsgenie, are configured.

## Dashboard

| Panel | Query |
|---|---|
| Trucks reporting | `count(min by (truck_id) (time() - truck_last_heartbeat_timestamp_seconds) <= 120) or vector(0)` |
| Trucks silent | `count(min by (truck_id) (time() - truck_last_heartbeat_timestamp_seconds) > 120) or vector(0)` |
| Seconds since last heartbeat | `label_replace(min by (truck_id) (time() - truck_last_heartbeat_timestamp_seconds), "truck", "Truck $1", "truck_id", "truck-0*(.*)")` |
| Heartbeat rate | `sum(rate(truck_heartbeats_total[5m]))` |

Using `min by (truck_id)` counts each truck once, even if an old pod and a new pod briefly report it during a restart.

## Demo: Silencing Two Trucks

| Before: all 10 trucks reporting | After: Trucks 3 and 7 silenced |
|---|---|
| ![All trucks reporting](docs/images/Dashboard-health.png) | ![Two trucks silent](docs/images/Updated-dashboard.png) |

**Prometheus query returning one series per truck:**

![Prometheus query results](docs/images/Prometheus-query.png)

**Prometheus alert view:**

![Prometheus alert view](docs/images/Prometheus-alert1.png)

**`TruckSilent` alert firing:**

![TruckSilent alert firing](docs/images/Updated-prometheus.png)

## Prerequisites

This project was tested on macOS. All tools are free for local, personal use.

- [Docker Desktop](https://www.docker.com/products/docker-desktop/), running with at least 6 GB of memory (**Settings > Resources**)
- `kind`, `kubectl`, `helm`, `git`, `direnv`, and Python 3.10 or newer

Install the command-line tools with Homebrew:

```bash
brew install kind kubectl helm git direnv
```

Then verify the installation:

```bash
docker ps
kind --version
kubectl version --client
helm version
git --version
direnv version
python3 --version
```

## Running the Simulation

### 1. Get the Code

```bash
git clone https://github.com/fateh-amjad/fleet-monitoring.git
cd fleet-monitoring
```

### 2. Limit the Cluster Setting to This Project

`kubectl` and `helm` can select their cluster through the `KUBECONFIG` environment variable. Setting it globally would affect every terminal on your Mac, including your day-to-day work. `direnv` sets it only while your terminal is inside this project folder and removes it when you leave. Complete these steps once.

**Step 1: Add the direnv hook to your shell (zsh).** This is safe to repeat, because it adds the line only if it is missing.

```bash
grep -q 'direnv hook zsh' ~/.zshrc || echo 'eval "$(direnv hook zsh)"' >> ~/.zshrc
grep -n "direnv" ~/.zshrc
source ~/.zshrc
```

You should see one hook line, such as `14:eval "$(direnv hook zsh)"`. If the hook appears twice, run `open -e ~/.zshrc`, delete one copy, and save.

**Step 2: Create the project file.** Run this inside the project folder:

```bash
echo 'export KUBECONFIG="$HOME/.kube/kind-fleet-lab.config"' > .envrc
cat .envrc
```

You should see `export KUBECONFIG="$HOME/.kube/kind-fleet-lab.config"`. You may also see `direnv: error ... .envrc is blocked`. This is a safety feature: direnv does not run a file until you approve it.

**Step 3: Approve the file.**

```bash
direnv allow
echo $KUBECONFIG
```

You should see `direnv: loading ...`, `direnv: export +KUBECONFIG`, and then `/Users/<your-name>/.kube/kind-fleet-lab.config`. direnv asks for approval again if the file changes.

**Step 4: Confirm that the setting stays inside the project.** Close every terminal (in VS Code, click the trash icon on each one), open a new one with **Terminal > New Terminal**, and run:

```bash
echo $KUBECONFIG
cd ~
echo $KUBECONFIG
cd -
echo $KUBECONFIG
```

You should see the `kind-fleet-lab.config` path first, then `direnv: unloading` and an empty line after `cd ~`, and the path again after `cd -`.

> Run all remaining commands from the project folder so that `KUBECONFIG` is set. If you skip direnv, run `export KUBECONFIG="$HOME/.kube/kind-fleet-lab.config"` in every new terminal instead.

### 3. Run the Tests

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
pytest
```

A successful run shows `7 passed`.

### 4. Build the Image

```bash
docker build -t fleet-heartbeat:1.0.0 -f app/Dockerfile .
```

### 5. Create the Local Cluster

```bash
mkdir -p ~/.kube
kind create cluster --name fleet-lab
kubectl config current-context
kubectl get nodes
```

The current context must be `kind-fleet-lab`, and the node must show `Ready`. Then load the image into the cluster, because kind cannot see your local Docker images until you do:

```bash
kind load docker-image fleet-heartbeat:1.0.0 --name fleet-lab
```

### 6. Install Prometheus and Grafana

```bash
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update
helm install monitoring prometheus-community/kube-prometheus-stack --namespace monitoring --create-namespace -f monitoring/kube-prometheus-values.yaml
```

Watch the pods, which can take 2 to 5 minutes to start. Once every pod is `Running` and ready, press `Ctrl+C`.

```bash
kubectl get pods -n monitoring -w
```

### 7. Deploy the Service, Fleet Data, and Alerts

```bash
kubectl apply -f k8s/namespace.yaml
kubectl create configmap fleet-config -n fleet-demo --from-file=fleet.csv=data/fleet.csv --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f k8s/deployment.yaml -f k8s/service.yaml
kubectl apply -f k8s/servicemonitor.yaml -f k8s/prometheusrule.yaml
kubectl get pods -n fleet-demo
kubectl logs -n fleet-demo deployment/fleet-heartbeat
```

The pod should reach `Running` (`1/1`), and the log should show `Metrics on :8000/metrics | trucks=10 silent=none`.

### 8. Open Grafana and Import the Dashboard

Retrieve the generated admin password. It is stored in the cluster, so do not save it in a file.

```bash
kubectl get secret monitoring-grafana -n monitoring -o jsonpath="{.data.admin-password}" | base64 --decode; echo
```

In a new terminal, start port forwarding and keep it running:

```bash
kubectl port-forward -n monitoring svc/monitoring-grafana 3000:80
```

Open http://localhost:3000 and log in as `admin` with that password. Go to **Dashboards > New > Import > Upload dashboard JSON file**, choose `monitoring/dashboards/fleet-monitoring.json`, select the **Prometheus** data source, and click **Import**. You can also build the dashboard manually from the queries in the [Dashboard](#dashboard) section.

### 9. Check Prometheus (Optional)

In another new terminal, run:

```bash
kubectl port-forward -n monitoring svc/monitoring-kube-prometheus-prometheus 9090:9090
```

Open http://localhost:9090 and run `time() - truck_last_heartbeat_timestamp_seconds` in the query tab. You should see one result per truck. The **Alerts** tab lists the `TruckSilent` and `HeartbeatServiceDown` alerts.

## Triggering and Clearing the Alert

Silence two trucks:

```bash
kubectl set env deployment/fleet-heartbeat -n fleet-demo Silent_Trucks=truck-03,truck-07
```

The pod restarts. After about 2 minutes, the silenced trucks cross the 120s threshold on the dashboard, and about a minute later `TruckSilent` moves from **Pending** to **Firing**.

Restore them:

```bash
kubectl set env deployment/fleet-heartbeat -n fleet-demo Silent_Trucks=
```

The IDs in `Silent_Trucks` must match the fleet's truck IDs exactly. Trucks marked as silent in the CSV file remain silent when this variable is cleared.

## Using Your Own Fleet

Edit `data/fleet.csv`. It requires a `truck_id` column and accepts an optional `silent` column. A value of `true`, `yes`, or `1` means the truck never reports.

```csv
truck_id,silent
Truck 1,false
Truck 2,false
Truck 3,true
```

Truck names can be any unique text. Update the cluster and restart the service to load the file:

```bash
kubectl create configmap fleet-config -n fleet-demo --from-file=fleet.csv=data/fleet.csv --dry-run=client -o yaml | kubectl apply -f -
kubectl rollout restart deployment/fleet-heartbeat -n fleet-demo
```

If you use your own names, change the **Seconds since last heartbeat** panel query to `min by (truck_id) (time() - truck_last_heartbeat_timestamp_seconds)` and set the legend to `{{truck_id}}`. This keeps the truck labels clean in Grafana.

To try a CSV file without Kubernetes, start the service with the virtual environment active:

```bash
Fleet_File=data/fleet.csv python3 app/heartbeat_service.py
```

Then, in a second terminal, run:

```bash
curl -s localhost:8000/metrics | grep truck_
```

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `Fleet_File` | Empty | Path to a fleet CSV file. If the file is not found, `Truck_Count` is used |
| `Truck_Count` | `10` | Number of generated trucks (`truck-01`, ...) |
| `Silent_Trucks` | Empty | Comma-separated IDs of trucks that never report |
| `Tick_Seconds` | `5` | Seconds between heartbeat cycles |
| `Outage_Chance` | `0` | Chance per cycle that a healthy truck starts an outage (0 to 1) |
| `Outage_Ticks` | `0` | Additional cycles a truck stays silent after the first missed one |
| `Metrics_Port` | `8000` | Port for `/metrics` |

## Project Structure

```
fleet-monitoring/
├── app/                      Python service (heartbeat_service.py) and Dockerfile
├── data/                     Sample fleet CSV (fleet.csv)
├── docs/images/              Screenshots
├── k8s/                      Namespace, Deployment, Service, ServiceMonitor, PrometheusRule
├── monitoring/               Helm values and dashboard export
├── tests/                    Unit tests (test_heartbeat.py)
├── .dockerignore
├── .gitignore
├── .pre-commit-config.yaml
├── pytest.ini
├── requirements-dev.txt
└── README.md
```

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `ImagePullBackOff` on the pod | Image not loaded into kind | Run the `kind load docker-image` command from step 5, then delete the pod |
| `error: current-context is not set` | `KUBECONFIG` not set, or cluster not created | Return to the project folder (step 2) and check that step 5 is complete |
| Monitoring pods `Pending` or restarting | Not enough Docker memory | Raise Docker Desktop memory to 6 GB or more |
| Target missing in Prometheus | Stack not ready, or labels do not match | Wait a few minutes, then check `release: monitoring` in `k8s/servicemonitor.yaml` |
| "Address already in use" on port forward | An old port forward is still running | Close that terminal, or use another local port, such as `3001:80` |
| Dashboard panel shows "No data" | Wrong time range or data source | Select the last 15 minutes and the Prometheus data source |

## Limitations and Roadmap

- The project runs locally only, with no cloud account or cost.
- Alert notifications are not configured.
- Planned: CI/CD with GitHub Actions, a synthetic order-journey probe, and an SLO dashboard.

## Cleanup

From the project folder, delete the cluster:

```bash
kind delete cluster --name fleet-lab
```
