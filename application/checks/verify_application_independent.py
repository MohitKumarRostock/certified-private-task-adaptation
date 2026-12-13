#!/usr/bin/env python3
"""Independent data-free audit of retained Note 24 application outputs.

No producer or routing implementation is imported. The verifier reads only
public contracts/models, execution locks, already-protected releases and their
postprocessing. It never opens local_data, samples noise, executes queries,
reconstructs omitted timestamps, or changes a retained result. Every allowed
small-tree frontier is enumerated; response losses are summed directly over
the randomized outputs before node actions are minimized.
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


def verify_noise(audit,mode,release,certificate):
    expected_beta=F(8,9) if mode=="finest" else F(32,33)
    expected_p=32 if mode=="finest" else 60
    expected_delta=4 if mode=="finest" else 16
    expected_t=74 if mode=="finest" else 305
    meta=release["public"]
    audit.require(meta["beta"]==expected_beta and meta["coordinate_count"]==expected_p,"noise_contract")
    audit.require(meta["integer_l1_sensitivity"]==expected_delta and meta["alpha_rational_upper"]==F(1,2),"privacy_contract")
    audit.require(expected_delta*(1-expected_beta)/expected_beta==F(1,2),"rational_privacy_upper")
    audit.require(meta["likelihood_factor_exact"]==expected_beta**(-expected_delta),"likelihood_factor")
    audit.require(meta["n"]==200000 and meta["depth"]==3 and meta["tree_count"]==2 and meta["finest_cells"]==8 and meta["nodes_per_tree"]==15,"release_dimensions")
    bound=lambda t:expected_p*2*expected_beta**(t+1)/(1+expected_beta)
    audit.require(bound(expected_t)<=F(1,200)<bound(expected_t-1),"exact_noise_tail_minimality")
    tail=certificate["noise_bound"]
    audit.require(tail["max_abs_integer_noise"]==expected_t and tail["failure_requested"]==F(1,200),"reported_noise_threshold")
    audit.require(tail["failure_upper"]==bound(expected_t) and tail["coordinates"]==expected_p and tail["beta"]==expected_beta,"reported_tail_bound")
    return expected_t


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


def main(root):
    audit=Audit(root)
    protocol=audit.read("protocol.json")
    pre=audit.read("protocol_lock.json")
    protected=audit.read("protected_execution_lock.json")
    amendment=audit.read("runner_transcript_amendment.json")
    training_lock=audit.read("results/training_lock.json")
    public=audit.read("public/models.json")
    training=audit.read("results/training_models.json")
    result=audit.read("results/application_result.json")
    for name,h in pre["files"].items():audit.check_hash(name,h)
    for name,h in protected["files"].items():
        if name=="checks/run_application.py":
            audit.require(h==amendment["original_runner_sha256"],"amendment_original_runner")
            audit.check_hash(name,amendment["amended_runner_sha256"])
        else:audit.check_hash(name,h)
    contract_hash=sha(root/"protected_execution_lock.json")
    audit.require(result["protected_contract_sha256"]==contract_hash==training_lock["contract_sha256"]==amendment["protected_contract_sha256"],"protected_contract_binding")
    audit.require(result["protocol_sha256"]==sha(root/"protocol.json") and result["public_models_sha256"]==sha(root/"public/models.json"),"result_public_binding")
    audit.require(amendment["assessment_accessed_before_amendment"] is False and amendment["private_noise_redrawn"] is False and amendment["fitted_models_changed"] is False,"transcript_amendment_scope")
    audit.require(set(training_lock)=={"contract_sha256","files","frozen_before_assessment","public_protocol_date"},"training_lock_transcript_boundary")
    audit.require(training_lock["public_protocol_date"]==protocol["date"]==amendment["public_protocol_date"],"public_date_only")
    for name,h in training_lock["files"].items():
        audit.check_hash("results/"+name,h)
        audit.require(amendment["retained_training_artifacts"][name]==h,"training_retained_after_amendment")
    audit.require(protocol["families"]["tree_order"]==["score","ordinary_axis"] and protocol["families"]["leaf_caps"]==[1,2,4],"declared_families")
    audit.require(protocol["families"]["grid_q"]==10 and protocol["families"]["response_ratio"]==4 and protocol["families"]["depth"]==3,"declared_grid_tree")

    books=[g for k in range(1,5) for g in itertools.combinations_with_replacement(range(11),k)]
    coefficients=[direct_response_coefficients(g,10,4) for g in books]
    audit.require(len(books)==1364,"independent_catalog_count")
    enumeration_reports=[]
    optima={}
    releases={}
    for mode in ("finest","all_nodes"):
        for role in ("training","assessment"):
            outer=audit.read(f"results/{role}_{mode}_release.json")
            audit.require(outer["contract_sha256"]==contract_hash and outer["role"]==role and outer["mode"]==mode,"protected_release_binding")
            release=outer["release"];releases[mode,role]=release
            for tree_index in (0,1):
                best,counts=enumerate_optima(audit,release,tree_index,books,coefficients)
                optima[mode,role,tree_index]=best
                enumeration_reports.append({"mode":mode,"role":role,"tree_index":tree_index,**counts})
                if role=="training":
                    block=training[mode]["trees"][tree_index]
                    for cap in (1,2,4):
                        verify_optimum(audit,release,block["models"][str(cap)],best,books,coefficients)
                    expected_counts={"codebooks":1364,"diagnostic_book_rows_stored":0,"node_action_evaluations":75075,"peak_scalar_backpointer_states":28,"split_pair_evaluations":24552}
                    audit.require(block["arithmetic_counts"]==expected_counts,"solver_resource_counts")

    for mode in ("finest","all_nodes"):
        block=result["certificates"][mode]
        finite=block["finite_benchmark"];conditional=block["conditional_iid"]
        assessment=releases[mode,"assessment"]
        t=verify_noise(audit,mode,assessment,finite)
        # The same public mechanism parameters apply to the training role.
        verify_noise(audit,mode,releases[mode,"training"],finite)
        audit.require(finite["scope"]=="finite_benchmark" and conditional["scope"]=="iid_conditional","certificate_scope")
        audit.require(finite["joint_failure_upper"]==F(1,200) and conditional["joint_failure_upper"]==F(1,40),"certificate_confidence_allocation")
        audit.require(len(finite["families"])==len(conditional["families"])==6,"certificate_family_count")
        rc=conditional["class_lower_sampling_radius"];rf=conditional["frozen_predictor_sampling_radius"]
        verify_radius(audit,conditional["class_radius_proof"],rc)
        verify_radius(audit,conditional["fitted_radius_proof"],rf)
        for row,crow in zip(finite["families"],conditional["families"]):
            j,cap=row["tree_index"],row["leaf_cap"]
            audit.require((crow["tree_index"],crow["leaf_cap"])==(j,cap),"conditional_row_identity")
            verify_optimum(audit,assessment,row["assessment_optimal_model"],optima[mode,"assessment",j],books,coefficients)
            minimum=optima[mode,"assessment",j][cap][0]
            fitted_model=training[mode]["trees"][j]["models"][str(cap)]
            # A training witness need not choose assessment-optimal actions.
            nodes,common=independent_node_counts(assessment,j)
            fitted=common
            for node,action in fitted_model["witness"]:
                c0,c1=coefficients[fitted_model["codebook_id"]][action]
                a,b=nodes[node]
                fitted+=(c0*a+(c1 if mode=="finest" else c1-1)*b)/200000
            eta=F((8 if mode=="finest" else 2*cap+1)*t,200000)
            audit.require(row["uniform_noise_allowance"]==eta==finite["noise_allowances_by_leaf_cap"][str(cap)],"uniform_noise_envelope")
            audit.require(row["noisy_family_minimum"]==minimum and row["noisy_fitted_risk"]==fitted,"retained_assessment_scores")
            audit.require(row["grid_bridge_validated"] is True and finite["grid_correction"]==F(1,400),"continuous_grid_bridge")
            for key,expected in [("family_lower",clip(minimum-eta)),("family_upper",clip(minimum+eta)),("fitted_lower",clip(fitted-eta)),("fitted_upper",clip(fitted+eta)),("continuous_private_summary_lower_if_bridge_applies",clip(minimum-eta-F(1,400)))]:audit.require(row[key]==expected,"finite_endpoint",key)
            for key,expected in [("family_lower",clip(minimum-eta-rc)),("family_upper",clip(fitted+eta+rf)),("fitted_lower",clip(fitted-eta-rf)),("fitted_upper",clip(fitted+eta+rf)),("continuous_private_summary_lower_if_bridge_applies",clip(minimum-eta-rc-F(1,400)))]:audit.require(crow[key]==expected,"conditional_endpoint",key)
        verify_decisions(audit,finite,block["finite_decisions"])
        verify_decisions(audit,conditional,block["conditional_decisions"])

    audit.require(result["confidence"]["finite_benchmark_joint_failure"]==2*F(1,200)==F(1,100),"joint_finite_confidence")
    audit.require(result["confidence"]["conditional_iid_joint_failure"]==2*(F(1,200)+18*F(1,900))==F(1,20),"joint_conditional_confidence")
    audit.require(result["confidence"]["population_sampling_established"] is False,"population_scope_limit")
    audit.require(result["sampling_or_releases_repeated_for_success"] is False,"declared_no_success_redraw")
    matched=result["matched_control"]
    audit.require(matched["additional_private_release"] is False and matched["exclusive_geometric_class_gain"]==0 and matched["native_G_and_ordinary_score_family_identical"] is True,"matched_control_record")
    audit.require(public["native_G_control"]["compiled_predicate"]=="score_ticks <= threshold","public_matched_predicate")
    for name,h in audit.hashes.items():audit.require(sha(root/name)==h,"retained_file_unchanged",name)
    return {"status":"passed","scope":"Independent exact arithmetic and retained-output provenance audit; no raw-data access, producer import, noise draw, query draw or result modification.",
            "checks_by_group":dict(sorted(audit.checks.items())),"assertions":sum(audit.checks.values()),
            "frontier_enumerations":enumeration_reports,"source_sha256":sha(Path(__file__)),
            "input_sha256":dict(sorted(audit.hashes.items())),
            "implementation_independence":"Uses direct output-summed response losses and complete frontier enumeration; no Bellman optimization, private_tree_application import, or public_application import.",
            "transcript_amendment":"Current amended runner and public-date-only training lock checked; the omitted training timestamp was not reconstructed or inspected.",
            "not_established":["Raw routing correctness on the protected records is not re-executed.","Source chronology is recorded locally, not externally timestamped.","Privacy follows from the mathematical law and complete interface contract, not an empirical privacy test.","No ecological iid sampling or population generalization is established.","No operating-system entropy or hardware side-channel guarantee is established."]}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    report=main(args.root.resolve())
    output=args.output or args.root/"results/application_independent_audit.json"
    output.write_text(json.dumps(pack(report),indent=2)+"\n")
    print(json.dumps({"status":report["status"],"assertions":report["assertions"],"output":str(output),"raw_data_read":False,"new_noise_drawn":False}))
