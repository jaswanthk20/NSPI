"""Run the full NSPI EDA sequence locally."""
from pathlib import Path
from datetime import datetime
import argparse
import subprocess
import sys

STAGES=["eda_02_historical","eda_03_etr","eda_04_storms","eda_05_operations","eda_06_planning","eda_07_feature_readiness"]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--skip-01",action="store_true",help="Reuse prior stage 01; run 02–07 only.")
    p.add_argument("--no-charts",action="store_true",help="Generate CSVs without PNG charts.")
    args=p.parse_args()
    src=Path(__file__).resolve().parent
    root=src.parent
    out=root/"reports"/"eda"/datetime.now().strftime("full_%Y%m%d_%H%M%S_%f")
    out.mkdir(parents=True,exist_ok=False)
    if not (root/"data"/"cleaned"/"nspi.duckdb").is_file():
        raise SystemExit("Catalog missing. Run python src/create_database.py first.")
    log=[]
    def invoke(stage,cmd):
        print(f"\n=== {stage} ===",flush=True)
        r=subprocess.run(cmd,cwd=root)
        log.append(f"{stage}: {'PASS' if r.returncode==0 else 'FAILED '+str(r.returncode)}")
        (out/"run_status.txt").write_text("\n".join(log)+"\n",encoding="utf-8")
        if r.returncode: raise SystemExit(f"{stage} failed. See console; completed reports remain in {out}.")
    flags=["--no-charts"] if args.no_charts else []
    if not args.skip_01:
        invoke("eda_01",[sys.executable,str(src/"eda_01.py"),*flags])
        print("Stage 01 retains its own timestamped output folder.",flush=True)
    for stage in STAGES:
        invoke(stage,[sys.executable,str(src/(stage+".py")),"--output",str(out/stage),*flags])
    print(f"\nCompleted. Stage 02–07 reports: {out}")

if __name__=="__main__":main()
