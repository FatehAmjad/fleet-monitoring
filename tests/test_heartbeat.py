import random

from heartbeat_service import Fleet, build_fleet, loadFleet_csv

def testAllTrucks_health():
    fleet = Fleet(truck_count=5)
    assert len(fleet.tick()) == 5

def testSilentTrucks_reporting():
    fleet = Fleet(truck_count=5, silent=["truck-03"])
    reporting = fleet.tick()
    assert "truck-03" not in reporting
    assert len(reporting) == 4

def testOutageNo_reporting():
    fleet = Fleet(truck_count=3, outage_chance=1.0, outage_ticks=2,
                  rng=random.Random(1))
    assert fleet.tick() == []

def testLoadingCsv_data(tmp_path):
    csv_file = tmp_path / "fleet.csv"
    csv_file.write_text("truck_id,silent\nTruck 1,false\nTruck 2,true\n")
    truck_ids, silent = loadFleet_csv(str(csv_file))
    assert truck_ids == ["Truck 1", "Truck 2"]
    assert silent == ["Truck 2"]

def testFleetCustom_trucks():
    fleet = Fleet(truck_ids=["alpha", "beta"])
    assert fleet.tick() == ["alpha", "beta"]

def testBuildCsv_fleet(tmp_path):
    csv_file = tmp_path / "fleet.csv"
    csv_file.write_text("truck_id,silent\nc-1,false\nc-2,true\nc-3,false\n")
    fleet = build_fleet({"Fleet_File": str(csv_file)})
    assert fleet.truck_ids == ["c-1", "c-2", "c-3"]
    assert fleet.tick() == ["c-1", "c-3"]

def testBuildCsv_Failed(tmp_path):
    env = {"Fleet_File": str(tmp_path / "missing.csv"), "Truck_Count": "4"}
    fleet = build_fleet(env)
    assert len(fleet.truck_ids) == 4

