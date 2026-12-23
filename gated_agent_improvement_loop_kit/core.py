
"""Core: synthetic agent, mining, rule-table proposer, golden gate, ledger, merge."""
from __future__ import annotations
import copy, json, pathlib

CONFIG_V1 = {"handle_negation": False, "max_tokens": 8, "rare_threshold": 0.6, "memorized": {}}
PATTERNS = ["negation", "long_input", "rare_category"]

def _cases(prefix, start):
    cases=[]
    n=start
    def add(kind, words, label, signal=None):
        nonlocal n
        cases.append({"id": f"{prefix}-{n:03d}", "kind": kind, "words": list(words), "label": label, "signal": signal})
        n+=1
    for i in range(15):
        if i%2==0: add("plain", ["this","is","good"], "positive")
        else: add("plain", ["this","is","bad"], "negative")
    for i in range(15):
        if i%2==0: add("negation", ["this","is","not","good"], "negative")
        else: add("negation", ["this","is","not","bad"], "positive")
    for i in range(15):
        add("long", ["filler"]*10+["good"], "positive")
    for i in range(15):
        if i<8: add("rare", ["rare","cue"], "positive", signal=0.4)
        else: add("rare", ["rare","cue"], "negative", signal=0.1)
    return cases

def generate_mining_cases(): return _cases("mine", 1)
def generate_golden_cases(): return _cases("gold", 1001)

def predict(case, config):
    mem = config.get("memorized") or {}
    if case["id"] in mem: return mem[case["id"]]
    if case["kind"]=="rare":
        return "positive" if (case["signal"] or 0) >= config["rare_threshold"] else "negative"
    words = case["words"][: config["max_tokens"]] if config.get("max_tokens") else list(case["words"])
    cue=None
    if "good" in words: cue="positive"
    elif "bad" in words: cue="negative"
    if cue is None: return "negative"
    if "not" in words and config["handle_negation"]:
        return "negative" if cue=="positive" else "positive"
    return cue

def run_cases(cases, config):
    return [{"id":c["id"],"kind":c["kind"],"label":c["label"],"prediction":predict(c,config),"passed":predict(c,config)==c["label"]} for c in cases]

def accuracy(results):
    return round(sum(1 for r in results if r["passed"])/len(results),4) if results else 0.0

def slice_accuracy(results, kind):
    s=[r for r in results if r["kind"]==kind]
    return round(sum(1 for r in s if r["passed"])/len(s),4) if s else 0.0

def mine_patterns(traces):
    """Cluster failed traces by observable feature, capped at exactly 3 pattern types."""
    counts={}
    for t in traces:
        if t["passed"]: continue
        # observable feature mapping from kind
        pat={"negation":"negation","long":"long_input","rare":"rare_category"}.get(t["kind"])
        if pat: counts[pat]=counts.get(pat,0)+1
    patterns=[{"pattern":p,"failed_count":counts[p]} for p in PATTERNS if p in counts]
    return patterns[:3]

RULE_TABLE={
    "negation": {"handle_negation": True},
    "long_input": {"max_tokens": 32},
    "rare_category": {"rare_threshold": 0.3},
}
TARGET_SLICE={"negation":"negation","long_input":"long","rare_category":"rare"}

def propose(patterns, base=None):
    base = base or CONFIG_V1
    out=[]
    for i,p in enumerate(patterns,1):
        pat=p["pattern"] if isinstance(p,dict) else p
        cfg=copy.deepcopy(base); cfg.update(RULE_TABLE[pat]); cfg.pop("memorized",None); cfg["memorized"]={}
        out.append({"proposal_id": f"prop-{pat}", "pattern": pat, "target_slice": TARGET_SLICE[pat], "config": cfg, "source": "rule_table"})
    return out

def bad_proposals(mining_cases):
    cfg1=copy.deepcopy(CONFIG_V1); cfg1.update({"handle_negation": True, "rare_threshold": 0.05})
    bad1={"proposal_id":"bad-1-regressing","pattern":"negation","target_slice":"negation","config":cfg1,"source":"planted_bad"}
    mem={c["id"]:c["label"] for c in mining_cases}
    cfg2=copy.deepcopy(CONFIG_V1); cfg2["memorized"]=mem
    bad2={"proposal_id":"bad-2-overfit","pattern":"negation","target_slice":"negation","config":cfg2,"source":"planted_bad"}
    return [bad1,bad2]

def gate_proposal(proposal, golden, base=None):
    base = base or CONFIG_V1
    before=run_cases(golden, base); after=run_cases(golden, proposal["config"])
    bmap={r["id"]:r for r in before}
    regressions=[r["id"] for r in after if not r["passed"] and bmap[r["id"]]["passed"]]
    fixes=[r["id"] for r in after if r["passed"] and not bmap[r["id"]]["passed"]]
    tgt=proposal["target_slice"]
    tb=slice_accuracy(before,tgt); ta=slice_accuracy(after,tgt)
    delta=round(ta-tb,4)
    passed = (delta>0) and (len(regressions)==0)
    reasons=[]
    if delta<=0: reasons.append("no_target_slice_improvement")
    if regressions: reasons.append("regressions_present")
    if passed: reasons.append("improved_target_slice_zero_regressions")
    return {"proposal_id":proposal["proposal_id"],"target_slice":tgt,"target_before":tb,"target_after":ta,"target_delta":delta,
            "regressions":sorted(regressions),"num_regressions":len(regressions),"fixes":sorted(fixes),"num_fixes":len(fixes),
            "passed":passed,"reasons":reasons}

# Ledger: append-only JSONL, no hash chain
def append_decision(path, proposal_id, decision, reason, validator="human-validator"):
    rec={"proposal_id":proposal_id,"decision":decision,"reason":reason,"validator":validator}
    with open(path,"a",encoding="utf-8") as f: f.write(json.dumps(rec,sort_keys=True)+"\n")
    return rec

def read_ledger(path):
    p=pathlib.Path(path)
    if not p.exists(): return []
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]

def has_accept(path, proposal_id):
    return any(r.get("proposal_id")==proposal_id and r.get("decision")=="accept" and r.get("reason") for r in read_ledger(path))

def merge_proposals(proposals, gate_results, ledger_path, base=None):
    base=copy.deepcopy(base or CONFIG_V1)
    gmap={g["proposal_id"]:g for g in gate_results}
    merged=copy.deepcopy(base)
    applied=[]
    for prop in proposals:
        pid=prop["proposal_id"]
        if not gmap.get(pid,{}).get("passed"): raise ValueError(f"gate_not_passed:{pid}")
        if not has_accept(ledger_path, pid): raise ValueError(f"missing_human_accept:{pid}")
        for k,v in prop["config"].items():
            if k!="memorized" and v != base.get(k): merged[k]=v
        merged["memorized"]={}
        applied.append(pid)
    return merged, applied

def run_all():
    mining=generate_mining_cases(); golden=generate_golden_cases()
    traces=run_cases(mining, CONFIG_V1)
    patterns=mine_patterns(traces)
    proposals=propose(patterns)
    gates=[gate_proposal(p,golden) for p in proposals]
    bads=bad_proposals(mining)
    bad_gates=[gate_proposal(p,golden) for p in bads]
    # simulated human accept for good proposals in a temp ledger (in-memory list via temp file in /tmp)
    import tempfile, os
    with tempfile.TemporaryDirectory() as td:
        lp=pathlib.Path(td)/"ledger.jsonl"
        for p in proposals: append_decision(lp,p["proposal_id"],"accept","Gate passed with zero regressions; fix matches mined pattern.")
        v2,applied=merge_proposals(proposals,gates,lp)
    v1_res=run_cases(golden,CONFIG_V1); v2_res=run_cases(golden,v2)
    slices={}
    for kind in ["plain","negation","long","rare"]:
        slices[kind]={"v1":slice_accuracy(v1_res,kind),"v2":slice_accuracy(v2_res,kind),"delta":round(slice_accuracy(v2_res,kind)-slice_accuracy(v1_res,kind),4)}
    return {
        "config_v1": CONFIG_V1, "config_v2": v2,
        "golden_cases": len(golden), "mining_cases": len(mining),
        "mining_disjoint_from_golden": len({c["id"] for c in mining}&{c["id"] for c in golden})==0,
        "patterns": patterns, "proposals": proposals, "gate_results": gates,
        "bad_gate_results": bad_gates, "bad_proposals_blocked": all(not g["passed"] for g in bad_gates),
        "applied_proposals": applied,
        "golden_accuracy_v1": accuracy(v1_res), "golden_accuracy_v2": accuracy(v2_res),
        "golden_accuracy_delta": round(accuracy(v2_res)-accuracy(v1_res),4),
        "slices": slices,
        "mining_accuracy_v1": accuracy(traces),
    }

def check_report(report=None):
    r=report or run_all(); problems=[]
    if not r["mining_disjoint_from_golden"]: problems.append("sets overlap")
    if len(r["patterns"])!=3: problems.append("patterns != 3")
    if not all(g["passed"] for g in r["gate_results"]): problems.append("good proposal failed gate")
    if not r["bad_proposals_blocked"]: problems.append("bad proposal not blocked")
    if not r["golden_accuracy_v2"]>r["golden_accuracy_v1"]: problems.append("v2 not better")
    return (len(problems)==0, problems)
