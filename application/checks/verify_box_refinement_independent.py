#!/usr/bin/env python3
"""Independent exact audit of the post-assessment positive-loss box refinement.

The original verifier and933-check report remain unchanged. This standalone
verifier uses standard-library code only, including retained arithmetic helpers
copied from the original data-free verifier. It imports neither the producer,
routing implementation, nor refinement module. It reads protected outputs and
public contracts only, shifts the retained finest counts by their existing
uniform noise bound, and independently enumerates every permitted frontier.
No raw records, sampler, query draw or additional assessment is used.
"""
from __future__ import annotations
import argparse
from collections import Counter
from fractions import Fraction as F
import hashlib
import itertools
import json
import math
from pathlib import Path

def unpack(value):
    if isinstance(value,dict):
        if "numerator" in value and "denominator" in value:
            return F(value["numerator"],value["denominator"])
        return {k:unpack(v) for k,v in value.items()}
    if isinstance(value,list):return [unpack(x) for x in value]
    return value

def pack(value):
    if isinstance(value,F):return {"numerator":value.numerator,"denominator":value.denominator,"decimal":format(float(value),".15g")}
    if isinstance(value,dict):return {str(k):pack(v) for k,v in value.items()}
    if isinstance(value,(tuple,list)):return [pack(v) for v in value]
    return value

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def clip(value):return max(F(0),min(F(1),value))

class Audit:
    def __init__(self,root):
        self.root=root
        self.hashes={}
        self.checks=Counter()

    def read(self,name):
        if name.startswith("local_data/") or ".." in Path(name).parts:
            raise ValueError("Data path is outside this audit's allowed scope.")
        path=self.root/name
        self.hashes[name]=sha(path)
        return unpack(json.loads(path.read_text()))

    def require(self,ok,group,detail=""):
        if not ok:raise AssertionError(group+": "+detail)
        self.checks[group]+=1

    def check_hash(self,name,expected):
        if name.startswith("local_data/"):raise ValueError("Raw data cannot be audited here.")
        actual=sha(self.root/name)
        self.require(actual==expected,"locked_file_hash",name)
        self.hashes[name]=actual

def frontiers(node,D):
    """Structural enumeration, with no Bellman objective recurrence."""
    yield (node,)
    if node<D:
        for left in frontiers(2*node,D):
            for right in frontiers(2*node+1,D):
                if len(left)+len(right)<=4:yield left+right

def is_below(node,ancestor):
    while node>ancestor:node//=2
    return node==ancestor

def independent_node_counts(release,tree_index):
    meta=release["public"]
    D=meta["finest_cells"]
    raw=release["noisy_counts"][tree_index]
    if meta["mode"]=="all_nodes":
        return {v:tuple(raw[v-1]) for v in range(1,2*D)},F(release["noisy_counts"][0][0][1],meta["n"])
    # Recompute each node directly from its finest descendants; do not use
    # the producer's child-aggregation recurrence.
    nodes={v:tuple(sum(raw[cell][y] for cell in range(D) if is_below(D+cell,v))
                   for y in (0,1)) for v in range(1,2*D)}
    return nodes,F(0)

def direct_response_coefficients(ticks,q,r):
    k=len(ticks)
    rows=[]
    for action in range(k):
        probs=[F(r if z==action else 1,k+r-1) for z in range(k)]
        losses=[]
        for y in (0,1):
            losses.append(sum((prob*(F(tick,q)-y)**2 for prob,tick in zip(probs,ticks)),F(0)))
        rows.append(tuple(losses))
    return rows

def frontier_tie_key(frontier,actions,node=1):
    mapping=dict(zip(frontier,actions))
    def key(v):
        if v in mapping:return (0,mapping[v])
        left_count=sum(is_below(leaf,2*v) for leaf in frontier)
        return (1,left_count,key(2*v),key(2*v+1))
    return key(node)

def enumerate_optima(audit,release,tree_index,books,coefficient_cache):
    meta=release["public"]
    D,n=meta["finest_cells"],meta["n"]
    nodes,common=independent_node_counts(release,tree_index)
    partitions=list(frontiers(1,D))
    best={cap:None for cap in (1,2,4)}
    candidates=0
    for book_id,ticks in enumerate(books):
        coeffs=coefficient_cache[book_id]
        costs={v:tuple(c0*a+(c1 if meta["mode"]=="finest" else c1-1)*b
                       for c0,c1 in coeffs) for v,(a,b) in nodes.items()}
        chosen={v:min(range(len(ticks)),key=lambda action:(costs[v][action],action)) for v in nodes}
        for frontier in partitions:
            actions=tuple(chosen[v] for v in frontier)
            risk=common+sum((costs[v][action] for v,action in zip(frontier,actions)),F(0))/n
            tie=frontier_tie_key(frontier,actions)
            candidate=(risk,len(frontier),book_id,tie,frontier,actions)
            candidates+=1
            for cap in best:
                if len(frontier)<=cap and (best[cap] is None or candidate[:4]<best[cap][:4]):best[cap]=candidate
    return best,{"enumerated_frontiers":len(partitions),"codebook_frontier_descriptions":candidates}

def witness_risk(audit,release,model,books,coefficients):
    meta=release["public"]
    tree_index=model["tree_index"]
    nodes,common=independent_node_counts(release,tree_index)
    frontier=tuple(pair[0] for pair in model["witness"])
    actions=tuple(pair[1] for pair in model["witness"])
    audit.require(len(set(frontier))==len(frontier),"witness_partition")
    audit.require(len(frontier)==model["used_leaves"]<=model["max_leaves"],"witness_budget")
    for cell in range(meta["finest_cells"]):
        audit.require(sum(is_below(meta["finest_cells"]+cell,node) for node in frontier)==1,"witness_total_routing")
    book_id=model["codebook_id"]
    audit.require(tuple(model["codebook_ticks"])==books[book_id],"witness_catalog")
    audit.require(model["q"]==10 and model["r"]==4 and model["max_outputs"]==4 and model["public_depth"]==3,"witness_public_contract")
    costs=[]
    for node,action in zip(frontier,actions):
        audit.require(0<=action<len(books[book_id]),"witness_action")
        a,b=nodes[node]
        row=coefficients[book_id]
        nodecost=[c0*a+(c1 if meta["mode"]=="finest" else c1-1)*b for c0,c1 in row]
        audit.require(action==min(range(len(row)),key=lambda i:(nodecost[i],i)),"witness_action_tie")
        costs.append(nodecost[action])
    risk=common+sum(costs,F(0))/meta["n"]
    return risk,frontier,actions

def verify_optimum(audit,release,model,best,books,coefficients):
    risk,frontier,actions=witness_risk(audit,release,model,books,coefficients)
    expected=best[model["max_leaves"]]
    audit.require(risk==expected[0]==model["noisy_risk"],"complete_family_optimum")
    audit.require((model["used_leaves"],model["codebook_id"])==expected[1:3],"global_tie_rule")
    audit.require(frontier_tie_key(frontier,actions)==expected[3],"recursive_split_tie_rule")
    audit.require(F(model["score_numerator"],model["score_denominator"]*release["public"]["n"])==risk,"stored_integer_score")

def verify_radius(audit,proof,radius):
    audit.require(proof["radius"]==radius and proof["n"]==200000 and proof["multiplicity"]==1,"sampling_radius_contract")
    audit.require(proof["failure_requested"]==F(1,900) and proof["positive_taylor_degree"]==96,"sampling_tail_allocation")
    x=2*200000*radius*radius
    # Independent finite polynomial using factorials, rather than the
    # producer's iterative term update or its radius-search algorithm.
    lower=sum((x**j/F(math.factorial(j)) for j in range(97)),F(0))
    audit.require(lower>=900,"outward_sampling_radius")
    audit.require(proof["failure_upper"]==1/lower<=F(1,900),"reported_sampling_tail_bound")

def verify_decisions(audit,cert,decisions):
    rows={(x["tree_index"],x["leaf_cap"]):x for x in cert["families"]}
    names={"score_or_matched_native_G":0,"ordinary_axis":1}
    gamma,tau=F(1,100),F(23,100)
    for d in decisions["absolute_risk"]:
        row=rows[names[d["family"]],d["leaf_cap"]]
        audit.require(d["target"]==tau and d["upper"]==row["fitted_upper"] and d["accept"]==(row["fitted_upper"]<=tau),"absolute_risk_decision")
    for d in decisions["same_budget"]:
        cap=d["leaf_cap"];baseline=rows[1,cap];enhancement=rows[0,cap]
        lo=baseline["family_lower"]-enhancement["fitted_upper"]
        hi=baseline["family_upper"]-enhancement["family_lower"]
        clo=baseline["continuous_private_summary_lower_if_bridge_applies"]-enhancement["fitted_upper"]
        chi=baseline["family_upper"]-enhancement["continuous_private_summary_lower_if_bridge_applies"]
        audit.require(d["requested_gain"]==gamma,"gain_target")
        for key,value in [("feasible_gain_lower",lo),("finite_family_class_gain_upper",hi),("continuous_baseline_feasible_gain_lower",clo),("continuous_class_gain_upper",chi)]:audit.require(d[key]==value,"gain_endpoint",key)
        for key,value in [("accept_feasible_gain",lo>=gamma),("exclude_finite_family_gain",hi<gamma),("accept_continuous_baseline_feasible_gain",clo>=gamma),("exclude_continuous_summary_gain",chi<gamma)]:audit.require(d[key]==value,"gain_decision",key)
        audit.require(d["decision"]==("accept" if lo>=gamma else "exclude" if hi<gamma else "unresolved"),"finite_decision_label")
    for d in decisions["cap2_to_cap4"]:
        j=names[d["family"]]
        hi=rows[j,2]["family_upper"]-rows[j,4]["family_lower"]
        chi=rows[j,2]["family_upper"]-rows[j,4]["continuous_private_summary_lower_if_bridge_applies"]
        audit.require(d["finite_class_gain_upper"]==hi and d["continuous_class_gain_upper"]==chi,"refinement_endpoint")
        audit.require(d["exclude_finite_gain"]==(hi<gamma) and d["exclude_continuous_gain"]==(chi<gamma),"refinement_decision")


def frozen_corner_risk(release,model,coefficients):
    """Direct full binary loss for the original frozen training witness."""
    nodes,common=independent_node_counts(release,model["tree_index"])
    value=common
    for node,action in model["witness"]:
        a,b=nodes[node]
        c0,c1=coefficients[model["codebook_id"]][action]
        value+=(c0*a+c1*b)/release["public"]["n"]
    return value


def main(root):
    audit=Audit(root)
    # Preserve and verify the original audit and the exact source it used.
    audit.check_hash("checks/verify_application_independent.py","17d6ec4c0b4b5475a11003dd68d1dac7904646581b7c4311bc3d3c7539a261e0")
    audit.check_hash("results/application_independent_audit.json","34e423850c884f775a814d00f3107c1137b10099dd203811a27bad1259780219")
    prior_audit=audit.read("results/application_independent_audit.json")
    audit.require(prior_audit["assertions"]==933 and prior_audit["status"]=="passed","original_audit_preserved")
    for name,expected in prior_audit["input_sha256"].items():audit.check_hash(name,expected)
    protocol=audit.read("protocol.json")
    original=audit.read("results/application_result.json")
    training=audit.read("results/training_models.json")
    release_wrapper=audit.read("results/assessment_finest_release.json")
    refinement=audit.read("results/post_assessment_box_refinement.json")
    audit.check_hash("checks/box_refinement.py",refinement["source_sha256"])
    input_files={"original_result":"results/application_result.json",
                 "retained_release":"results/assessment_finest_release.json",
                 "trained_models":"results/training_models.json"}
    for key,name in input_files.items():audit.require(sha(root/name)==refinement["inputs_sha256"][key],"refinement_input_binding",key)
    for key in ["new_noise_drawn","new_private_release","raw_records_accessed","new_independent_assessment","fitted_predictors_or_families_changed","original_result_changed","preregistered_endpoint"]:
        audit.require(refinement[key] is False,"post_assessment_scope",key)
    audit.require(refinement["additional_confidence_allocation"]==0 and refinement["additional_privacy_budget"]==0,"same_event_postprocessing")
    audit.require("after assessment" in refinement["derivation_stage"],"post_assessment_label")
    audit.require(refinement["original_joint_confidence_with_unchanged_all_node_results"]==original["confidence"],"unchanged_joint_confidence")
    audit.require(protocol["assessment"]["absolute_risk_target"]=="23/100" and protocol["assessment"]["gain_target"]=="1/100","unchanged_original_targets")

    release=release_wrapper["release"]
    meta=release["public"]
    audit.require(meta["mode"]=="finest" and meta["n"]==200000 and meta["finest_cells"]==8 and meta["tree_count"]==2,"retained_finest_contract")
    t=74
    tail=32*2*F(8,9)**75/(1+F(8,9))
    previous_tail=32*2*F(8,9)**74/(1+F(8,9))
    audit.require(tail<=F(1,200)<previous_tail,"original_noise_box_threshold")
    corners={}
    for sign in (-1,1):
        corners[sign]={**release,"noisy_counts":[[[x+sign*t for x in pair] for pair in block] for block in release["noisy_counts"]]}
    books=[g for k in range(1,5) for g in itertools.combinations_with_replacement(range(11),k)]
    coefficients=[direct_response_coefficients(g,10,4) for g in books]
    audit.require(len(books)==1364,"complete_original_catalog")
    # These exact inequalities justify simultaneous monotonicity for every
    # predictor in the family, including data-dependent corner minimizers.
    for rows in coefficients:
        for c0,c1 in rows:
            audit.require(c0>=0 and c1>=0,"positive_binary_loss_coefficients")
            audit.require(c0+c1<=1,"binary_coefficient_sum_bound")
            # Negative corner counts remain linear values; no truncation or
            # normalization is silently applied. This direct signed example
            # is not a sampled release or an empirical privacy test.
            audit.require(c0*(-74)+c1*(-73)<=c0*0+c1*1<=c0*74+c1*75,"signed_corner_monotonicity")

    optima={};enumeration_reports=[]
    for sign in (-1,1):
        for j in (0,1):
            optimum,counts=enumerate_optima(audit,corners[sign],j,books,coefficients)
            optima[sign,j]=optimum
            enumeration_reports.append({"corner":"lower" if sign<0 else "upper","tree_index":j,**counts})
    finite=refinement["finite_benchmark"]
    conditional=refinement["conditional_iid"]
    old_finite=original["certificates"]["finest"]["finite_benchmark"]
    old_conditional=original["certificates"]["finest"]["conditional_iid"]
    old_rows={(row["tree_index"],row["leaf_cap"]):row for row in old_finite["families"]}
    old_crows={(row["tree_index"],row["leaf_cap"]):row for row in old_conditional["families"]}
    crows={(row["tree_index"],row["leaf_cap"]):row for row in conditional["families"]}
    rc,rf=conditional["class_lower_sampling_radius"],conditional["frozen_predictor_sampling_radius"]
    verify_radius(audit,conditional["class_radius_proof"],rc)
    verify_radius(audit,conditional["fitted_radius_proof"],rf)
    audit.require(rc==old_conditional["class_lower_sampling_radius"] and rf==old_conditional["frozen_predictor_sampling_radius"],"same_sampling_events")
    for cert in (finite,conditional):
        audit.require(cert["additional_confidence_allocation"]==0 and cert["additional_privacy_budget"]==0,"no_new_budget")
        audit.require(cert["negative_shifted_counts_permitted"] is True and cert["original_primary_result_changed"] is False,"retained_primary_and_signed_box")
        audit.require(cert["noise_bound"]==old_finite["noise_bound"] and cert["grid_correction"]==F(1,400),"same_noise_event_and_grid")
    audit.require(finite["joint_failure_upper"]==old_finite["joint_failure_upper"]==F(1,200),"same_finite_confidence")
    audit.require(conditional["joint_failure_upper"]==old_conditional["joint_failure_upper"]==F(1,40),"same_conditional_confidence")

    endpoints=("family_lower","family_upper","fitted_lower","fitted_upper","continuous_private_summary_lower_if_bridge_applies")
    for row in finite["families"]:
        j,cap=row["tree_index"],row["leaf_cap"]
        old=old_rows[j,cap];crow=crows[j,cap];cold=old_crows[j,cap]
        fitted=training["finest"]["trees"][j]["models"][str(cap)]
        lower,upper=optima[-1,j][cap][0],optima[1,j][cap][0]
        fixed_lower=frozen_corner_risk(corners[-1],fitted,coefficients)
        fixed_upper=frozen_corner_risk(corners[1],fitted,coefficients)
        verify_optimum(audit,corners[-1],row["box_lower_minimizer"],optima[-1,j],books,coefficients)
        verify_optimum(audit,corners[1],row["box_upper_minimizer"],optima[1,j],books,coefficients)
        for key,value in [("box_class_lower_unclipped",lower),("box_class_upper_unclipped",upper),("box_fitted_lower_unclipped",fixed_lower),("box_fitted_upper_unclipped",fixed_upper)]:
            audit.require(row[key]==value and crow[key]==value,"exact_corner_value",key)
        center=frozen_corner_risk(release,fitted,coefficients)
        audit.require(center==old["noisy_fitted_risk"]==row["noisy_fitted_risk"],"original_fitted_risk_unchanged")
        audit.require(row["noisy_family_minimum"]==old["noisy_family_minimum"] and row["assessment_optimal_model"]==old["assessment_optimal_model"],"original_assessment_minimum_unchanged")
        audit.require(row["fitted_predictor_changed"] is False and crow["fitted_predictor_changed"] is False,"original_predictor_unchanged")
        audit.require(fixed_lower<=center<=fixed_upper and fixed_upper-center==center-fixed_lower,"linear_fitted_box")
        audit.require(fixed_upper-center<=F(8*74,200000),"fitted_refines_uniform_envelope")
        audit.require(lower>=old["noisy_family_minimum"]-F(8*74,200000) and upper<=old["noisy_family_minimum"]+F(8*74,200000),"family_refines_uniform_envelope")
        expected_finite={"family_lower":clip(lower),"family_upper":clip(upper),"fitted_lower":clip(fixed_lower),"fitted_upper":clip(fixed_upper),"continuous_private_summary_lower_if_bridge_applies":clip(lower-F(1,400))}
        expected_conditional={"family_lower":clip(lower-rc),"family_upper":clip(fixed_upper+rf),"fitted_lower":clip(fixed_lower-rf),"fitted_upper":clip(fixed_upper+rf),"continuous_private_summary_lower_if_bridge_applies":clip(lower-rc-F(1,400))}
        for key in endpoints:
            audit.require(row[key]==expected_finite[key],"finite_refined_endpoint",key)
            audit.require(crow[key]==expected_conditional[key],"conditional_refined_endpoint",key)
            if "lower" in key:
                audit.require(row[key]>=old[key] and crow[key]>=cold[key],"lower_endpoint_domination",key)
            else:
                audit.require(row[key]<=old[key] and crow[key]<=cold[key],"upper_endpoint_domination",key)
            audit.require(row["coarse_endpoints"][key]==old[key],"retained_finite_coarse_snapshot",key)
            audit.require(crow["coarse_endpoints"][key]==old[key],"conditional_nested_snapshot_is_finite",key)
        audit.require(crow["family_upper"]==crow["fitted_upper"],"no_assessment_minimum_population_upper")
        audit.require("frozen predictor" in crow["class_upper_scope"],"conditional_class_upper_scope")
    verify_decisions(audit,finite,refinement["finite_decisions"])
    verify_decisions(audit,conditional,refinement["conditional_decisions"])
    for name,h in audit.hashes.items():audit.require(sha(root/name)==h,"retained_file_unchanged",name)
    return {"status":"passed","assertions":sum(audit.checks.values()),
            "checks_by_group":dict(sorted(audit.checks.items())),
            "scope":"Additional post-assessment, data-free exact audit of the existing simultaneous noise-box refinement; not a new experiment, protected release, or independent assessment.",
            "frontier_enumerations":enumeration_reports,
            "source_sha256":sha(Path(__file__)),"input_sha256":dict(sorted(audit.hashes.items())),
            "original_independent_audit_preserved":True,"original_assertions":933,
            "raw_data_accessed":False,"producer_modules_imported":False,"new_noise_drawn":False,
            "confidence_scope":"Same original0.01joint finite-benchmark noise failure and additional stated iid sampling events for0.05conditional population coverage. No sampling premise is inferred from the benchmark.",
            "presentation_note":"Within conditional_iid rows, coarse_endpoints is the retained original finite-benchmark snapshot. Conditional domination was checked against the original conditional_iid endpoints, not against that nested finite snapshot.",
            "not_established":["No new ecological population or iid assertion.","No verification of raw protected routing or OS entropy.","No change to the original predeclared endpoint result or to the fitted predictors."]}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    report=main(args.root.resolve())
    output=args.output or args.root/"results/box_refinement_independent_audit.json"
    output.write_text(json.dumps(pack(report),indent=2)+"\n")
    print(json.dumps({"status":report["status"],"assertions":report["assertions"],"output":str(output),"original_audit_preserved":True,"raw_data_read":False,"new_noise_drawn":False}))

