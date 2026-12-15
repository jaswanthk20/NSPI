"""Run only source extraction, cleaning and structural validation."""
from pathlib import Path
import subprocess
import sys

SCRIPTS = [
    "clean_active_events.py",
    "clean_etr_strategy.py",
    "clean_feeder_snapshots.py",
    "clean_incident_etr.py",
    "clean_infoview_export.py",
    "clean_outages.py",
    "clean_restoration_projections.py",
    "clean_scenario_planning.py",
    "clean_storm_events.py",
    "clean_storm_scenarios.py",
    "validate_cleaned.py"
]

def main():
    for name in SCRIPTS:
        print(f"\n--- {name} ---", flush=True)
        subprocess.run([sys.executable, str(Path(__file__).with_name(name))], check=True)

if __name__ == "__main__":
    main()
