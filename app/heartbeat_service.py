"""
        --- Fleet heartbeat simulator ---

This simulator is built for fleet of trucks which are reporting heartbeats with Prometheus metrics inherited.
The data is scripted for simulation purposes.

Fleet can be created using 2 methods:
1. Truck_Count: This is created by default with truck_id(n) on its own if no data is provided.
2. Fleet_File: A .csv file with truck_id column and optional silent (True/False) column can be used to create data for simulation. 

Author: Fateh Amjad

"""

import csv
import os
import random
import time

from prometheus_client import Counter, Gauge, start_http_server

LastHeartbeat = Gauge(
    "truck_last_heartbeat_timestamp_seconds",
    "Unix time of the last heartbeat received from a truck",
    ["truck_id"],
)
Heartbeat = Counter(
    "truck_heartbeats_total",
    "Total heartbeats received from a truck",
    ["truck_id"],
)

# Creating a fleet of trucks. 
class Fleet:

    def __init__(self, truck_count=0, silent=None, outage_chance=0.0,
                 outage_ticks=0, rng=None, start_time=None, truck_ids=None):
        if truck_ids:
            self.truck_ids = list(truck_ids)
        else:
            self.truck_ids = [f"truck-{i:02d}" for i in range(1, truck_count + 1)]
        self.silent = set(silent or [])
        self.outage_chance = outage_chance
        self.outage_ticks = outage_ticks
        self.rng = rng or random.Random()
        self._outage_left = {truck_id: 0 for truck_id in self.truck_ids}
        start = time.time() if start_time is None else start_time
        for truck_id in self.truck_ids:                  # Reports a truck at startup regardless if their timestamp was triggered or not.             
            LastHeartbeat.labels(truck_id).set(start)

    def tick(self, now=None):
        now = time.time() if now is None else now
        reporting = []                                          # Returns the list of trucks that have reported a timestammp.
        for truck_id in self.truck_ids:
            if truck_id in self.silent:
                continue
            if self._outage_left[truck_id] > 0:
                self._outage_left[truck_id] -= 1
                continue
            if self.rng.random() < self.outage_chance:
                self._outage_left[truck_id] = self.outage_ticks
                continue
            LastHeartbeat.labels(truck_id).set(now)
            Heartbeat.labels(truck_id).inc()
            reporting.append(truck_id)
        return reporting

# To read the fleet .csv file
def loadFleet_csv(path):
    truck_ids = []
    silent = []
    with open(path, newline="") as csv_file:
        for row in csv.DictReader(csv_file):
            truck_id = (row.get("truck_id") or "").strip()
            if not truck_id or truck_id in truck_ids:
                continue
            truck_ids.append(truck_id)
            if (row.get("silent") or "").strip().lower() in ("true", "yes", "1"):
                silent.append(truck_id)
    return truck_ids, silent

# Building fleet using environment variables
def build_fleet(env=None):
    env = os.environ if env is None else env
    truck_count = int(env.get("Truck_Count", "10"))
    outage_chance = float(env.get("Outage_Chance", "0"))
    outage_ticks = int(env.get("Outage_Ticks", "0"))
    silent = [s.strip() for s in env.get("Silent_Trucks", "").split(",")
              if s.strip()]

    truck_ids = None
    fleet_file = env.get("Fleet_File", "")
    if fleet_file:
        if os.path.exists(fleet_file):
            truck_ids, csv_silent = loadFleet_csv(fleet_file)
            silent = sorted(set(silent) | set(csv_silent))
        else:
            print(f"Fleet_File {fleet_file} not found; "
                  f"using Truck_Count={truck_count}", flush=True)

    return Fleet(truck_count, silent, outage_chance, outage_ticks,
                 truck_ids=truck_ids)

def main():
    port = int(os.getenv("Metrics_Port", "8000"))
    tick_seconds = float(os.getenv("Tick_Seconds", "5"))

    fleet = build_fleet()
    start_http_server(port)
    silent = sorted(fleet.silent) or "none"
    print(f"Metrics on :{port}/metrics | trucks={len(fleet.truck_ids)} "
          f"silent={silent}", flush=True)

    while True:
        fleet.tick()
        time.sleep(tick_seconds)


if __name__ == "__main__":
    main()

