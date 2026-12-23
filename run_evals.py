#!/usr/bin/env python3
"""Write byte-stable eval_report.json (sorted keys, no timestamps)."""
import json, pathlib, sys
sys.path.insert(0,str(pathlib.Path(__file__).parent))
from gated_agent_improvement_loop_kit.core import run_all
def main():
    r=run_all(); out=pathlib.Path(__file__).parent/"eval_report.json"
    out.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    print(f"Wrote {out}"); print(f"golden v1={r['golden_accuracy_v1']} v2={r['golden_accuracy_v2']} delta={r['golden_accuracy_delta']} bad_blocked={r['bad_proposals_blocked']}")
    return 0
if __name__=="__main__": raise SystemExit(main())
