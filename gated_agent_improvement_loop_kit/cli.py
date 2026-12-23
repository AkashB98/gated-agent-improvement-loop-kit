
import argparse, json, sys
from .core import run_all, check_report
def main(argv=None):
    p=argparse.ArgumentParser(prog="gated-agent-improvement-loop-kit"); sub=p.add_subparsers(dest="cmd")
    sub.add_parser("run"); sub.add_parser("demo"); sub.add_parser("check")
    a=p.parse_args(argv)
    if a.cmd=="check":
        ok,probs=check_report()
        print("check: OK" if ok else "check: FAIL "+"; ".join(probs)); return 0 if ok else 1
    r=run_all()
    if a.cmd=="demo":
        print("Gated agent improvement loop kit - demo (synthetic traces only)")
        print(f"  mining={r['mining_cases']} golden={r['golden_cases']} disjoint={r['mining_disjoint_from_golden']}")
        print(f"  patterns={[x['pattern'] for x in r['patterns']]}")
        print(f"  golden accuracy v1={r['golden_accuracy_v1']} v2={r['golden_accuracy_v2']} delta={r['golden_accuracy_delta']}")
        for g in r["gate_results"]: print(f"  gate {g['proposal_id']}: passed={g['passed']} target {g['target_before']}->{g['target_after']} regressions={g['num_regressions']}")
        for g in r["bad_gate_results"]: print(f"  gate {g['proposal_id']}: passed={g['passed']} regressions={g['num_regressions']} delta={g['target_delta']} (blocked)")
        print(f"  applied after human accept: {r['applied_proposals']}")
        return 0
    print(json.dumps(r,indent=2,sort_keys=True)); return 0
if __name__=="__main__": sys.exit(main())
