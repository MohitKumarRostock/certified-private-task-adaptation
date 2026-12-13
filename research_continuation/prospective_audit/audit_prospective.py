#!/usr/bin/env python3
"""Independent retained-output audit of the prospective finite-pool gate.

Reads public index files and protected releases, never raw source records.
Does not import the prospective producer or its frozen dependency modules.
"""
from __future__ import annotations

import argparse
import ast
from fractions import Fraction as F
import hashlib
import itertools
import json
from pathlib import Path
import sys

sys.dont_write_bytecode=True
from paired_headroom_independent import (anchor_rows,candidate_difference,clipped,
    descendants,exhaustive_extrema,loss_rows,pack,prunings,synthetic_checks,
    unpack,verify_design_constants)

assertions=0


def check(condition,what):
    global assertions
    assertions+=1
    if not condition:
        raise AssertionError(what)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return unpack(json.loads(Path(path).read_text()))


def model_valid(model,cap,tree_index):
    check(model["tree_index"]==tree_index,"model tree")
    check(model["q"]==10 and model["r"]==4,"decoder/query contract")
    check(model["public_depth"]==3,"model depth")
    check(model["max_leaves"]==cap and model["used_leaves"]<=cap,"model cap")
    check(model["used_leaves"]==len(model["witness"]),"retained leaf count")
    ticks=tuple(model["codebook_ticks"])
    check(1<=len(ticks)<=4 and ticks==tuple(sorted(ticks)),"catalog membership")
    check(all(type(t) is int and 0<=t<=10 for t in ticks),"catalog ticks")
    for cell in range(8):
        actions=[action for node,action in model["witness"] if cell in descendants(node,8)]
        check(len(actions)==1 and 0<=actions[0]<len(ticks),"complete pruning/actions")


def fitted_interval(counts,model,width,n):
    den,rows=anchor_rows(model,8)
    center=F(sum(rows[l][y]*counts[l][y] for l in range(8) for y in (0,1)),den*n)
    allowance=F(width)*sum(a+b for a,b in rows)/(den*n)
    return {"center":center,"allowance":allowance,"lower":clipped(center-allowance),"upper":clipped(center+allowance)}


def exhaustive_class(counts,width,n):
    """Independent exact minimum on each shifted box corner."""
    width=F(width)
    check(width.denominator==1,"declared integral count width")
    partitions=prunings(1,8,4)
    best={kind:{cap:None for cap in (1,2,4)} for kind in ("lower","upper")}
    shifted={sign:{node:[sum(counts[l][y]+sign*int(width) for l in descendants(node,8)) for y in (0,1)] for node in range(1,16)} for sign in (-1,1)}
    evaluations=0
    books=itertools.chain.from_iterable(itertools.combinations_with_replacement(range(11),k) for k in range(1,5))
    for ticks in books:
        den,coeff=loss_rows(ticks,10,4)
        for kind,sign in (("lower",-1),("upper",1)):
            costs={node:min(sum(row[y]*pair[y] for y in (0,1)) for row in coeff) for node,pair in shifted[sign].items()}
            for partition in partitions:
                value=F(sum(costs[node] for node in partition),den*n)
                for cap in (1,2,4):
                    if len(partition)<=cap and (best[kind][cap] is None or value<best[kind][cap]):
                        best[kind][cap]=value
                evaluations+=1
    return {cap:{kind:clipped(best[kind][cap]) for kind in ("lower","upper")} for cap in (1,2,4)},evaluations


def check_release(release,n):
    check(set(release)=={"schema","public","noisy_counts"},"only declared protected release fields")
    check(release["schema"]=="joint-binary-tree-release-v1","release schema")
    meta=release["public"]
    for key,value in {"n":n,"depth":3,"tree_count":2,"finest_cells":8,"nodes_per_tree":15,
                      "mode":"finest","coordinate_count":32,"integer_l1_sensitivity":4,
                      "beta":F(4,5),"alpha_rational_upper":F(1),"likelihood_factor_exact":F(625,256)}.items():
        check(meta[key]==value,"release metadata "+key)
    check(len(release["noisy_counts"])==2,"released tree blocks")
    for block in release["noisy_counts"]:
        check(len(block)==8,"released cell count")
        for pair in block:
            check(len(pair)==2 and all(type(v) is int for v in pair),"released signed integer pair")


def audit_partition(gate,protocol):
    import numpy as np
    manifest=read(gate/"public/partition_manifest.json")
    for name,expected in manifest["files"].items():
        check(sha(gate/"public"/name)==expected,"partition file binding")
    a=np.load(gate/"public/assessment_indices.npy",allow_pickle=False)
    b=np.load(gate/"public/reserved_training_indices.npy",allow_pickle=False)
    check(a.shape==(100000,) and b.shape==(61012,),"role sizes")
    check(a.dtype==np.dtype("int64") and b.dtype==np.dtype("int64"),"public index dtype")
    check(len(np.unique(a))==100000 and len(np.unique(b))==61012,"without replacement")
    check(len(np.intersect1d(a,b))==0,"disjoint roles")
    original=np.random.Generator(np.random.PCG64(2401)).permutation(581012)[420000:]
    check(np.array_equal(np.sort(np.concatenate((a,b))),np.sort(original)),"partition exhausts original unused role")
    digest=hashlib.sha256(np.asarray(original,dtype="<i8").tobytes()).hexdigest()
    check(digest==manifest["pool_original_role_sha256"],"original unused role binding")
    check(manifest["fresh_record_values_accessed"] is False,"partition before values")
    check(manifest["DP_noise_seeds_published"] is False,"no private seed publication")
    return {"assessment_indices":len(a),"reserved_indices":len(b),"distinct_and_disjoint":True,
            "union_equals_original_unused_role":True,"raw_record_values_read_by_audit":False}


def inspect_control_flow(gate):
    path=gate/"prospective_gate.py"
    source=path.read_text()
    tree=ast.parse(source)
    funcs={node.name:node for node in tree.body if isinstance(node,ast.FunctionDef)}
    timestamp_functions=[]
    for name,node in funcs.items():
        if any(isinstance(x,ast.Call) and isinstance(x.func,ast.Name) and x.func.id=="utc" for x in ast.walk(node)):
            timestamp_functions.append(name)
    check(set(timestamp_functions)<={"freeze","partition"},"no post-access timestamps in scientific release")
    # These exact local forms were read before the one-shot experiment. The
    # whole source hash is protocol-bound; assertions prevent silent drift.
    partition=ast.get_source_segment(source,funcs["partition"])
    routed=ast.get_source_segment(source,funcs["routed_role"])
    complete=ast.get_source_segment(source,funcs["complete"])
    assess=ast.get_source_segment(source,funcs["assess_once"])
    check("j = i + secrets.randbelow(M - i)" in partition,"uniform Fisher-Yates position")
    check("pool[i], pool[j] = pool[j], pool[i]" in partition,"Fisher-Yates swap")
    check("for i in range(n):" in partition,"partial uniform permutation")
    check('decision["decision"] != "run"' in routed,"guard on reserved-role indexing")
    check('source[indices[start:start + 4096]]' in routed,"only authorized role indexing")
    check('mmap_mode="r"' in routed,"read-only row-addressable input")
    check('if decision["decision"] == "stop":' in complete,"explicit stop branch")
    check('training_records = 0' in complete,"stop record counter")
    check('routed_role(cache, "reserved_training")' in complete,"conditional reserved access in run branch")
    check('assessment_started.json' in assess and 'never redraw' in assess,"one-shot assessment guard")
    check('training_started.json' in complete and 'never redraw' in complete,"one-shot training guard")
    check('with path.open("x")' in source,"write-once scientific artifacts")
    return {"reviewed_producer_sha256":sha(path),"post_access_wall_clock_fields":False,
            "sampling_algorithm":"Partial Fisher-Yates with independent ideal uniform integers, independent of record values.",
            "privacy_review":"Disjoint role budgets compose by maximum under the observed postprocessing branch; stop preserves the ex ante global contract.",
            "resource_review":"Reserved-role indexing/processing in this continuation; no claim of avoiding original source acquisition."}


def audit(gate):
    global assertions
    assertions=0
    protocol=read(gate/"protocol.json")
    lock=read(gate/"protocol_lock.json")
    for name,expected in lock["files"].items():
        check(sha(gate/name)==expected,"protocol locked file "+name)
    check(lock["fresh_role_values_inspected"] is False and lock["fresh_partition_drawn"] is False,"lock before new role/partition")
    check((protocol["pool_n"],protocol["assessment_n"],protocol["reserved_training_n"])==(161012,100000,61012),"declared finite-pool sizes")
    partition=audit_partition(gate,protocol)
    code_review=inspect_control_flow(gate)
    constants=verify_design_constants()
    own_fixtures=synthetic_checks()
    release=read(gate/"results/assessment_release.json")
    check_release(release,100000)
    results=read(gate/"results/assessment_results.json")
    check(results["assessment_release_sha256"]==sha(gate/"results/assessment_release.json"),"result/release binding")
    c=results["constants"]
    expected_constants={"M":161012,"n":100000,"coordinates":32,"serfling_rho":constants["serfling_correction"],
        "sampling_radius":constants["sampling_coordinate_radius"],"sampling_failure_requested":F(1,25),
        "positive_taylor_degree":15,"taylor_argument":constants["serfling_exponent"],
        "taylor_lower_bound":constants["exp_lower_bound"],"sample_count_width":F(36),
        "finite_pool_count_width":F(410),"finite_pool_frequency_width":F(41,10000),
        "finite_pool_joint_failure_upper":F(1,20),"grid_bridge":F(1,400),"requested_gain":F(1,100)}
    for key,value in expected_constants.items():
        check(c[key]==value,"calibration constant "+key)
    check(c["sampling_failure_certified_upper"]==F(64)/constants["exp_lower_bound"],"certified sampling failure")
    check(c["noise"]["max_abs_integer_noise"]==36,"noise threshold")
    check(c["noise"]["failure_upper"]==constants["noise_tail_upper"],"geometric union tail")
    anchors=read(gate/"inputs/public_only_models.json")["trees"]
    rows={(r["target"],r["tree_index"],r["leaf_cap"]):r for r in results["rows"]}
    expected_keys={(target,j,cap) for target in ("assessment_sample","full_finite_pool") for j in (0,1) for cap in (1,2,4)}
    check(set(rows)==expected_keys and len(results["rows"])==12,"all predeclared endpoint rows")
    paired_cache={}
    row_summaries=[]
    paired_evaluations=class_evaluations=0
    for target,width,failure in (("assessment_sample",36,F(1,100)),("full_finite_pool",410,F(1,20))):
        for j in (0,1):
            counts=release["noisy_counts"][j]
            class_bounds,work=exhaustive_class(counts,width,100000)
            class_evaluations+=work
            for cap in (1,2,4):
                row=rows[target,j,cap]
                anchor=anchors[j]["models"][str(cap)]
                model_valid(anchor,cap,j)
                den,coeff=anchor_rows(anchor,8)
                cache_key=(j,width,den,tuple(coeff))
                if cache_key not in paired_cache:
                    paired_cache[cache_key]=exhaustive_extrema(counts,anchor,width,100000)
                    paired_evaluations+=paired_cache[cache_key]["signed_codebook_pruning_evaluations"]
                expected=paired_cache[cache_key]["bounds"][cap]
                actual=row["finite_class_headroom"]
                check(row["count_width"]==width and row["joint_failure_upper"]==failure,"event scope per row")
                fitted=fitted_interval(counts,anchor,width,100000)
                check(row["public_fit_risk"]==fitted,"public fitted-risk endpoints")
                check(row["finite_class_risk"]==class_bounds[cap],"independent class minima")
                for kind,offset in (("lower",0),("upper",1)):
                    check(actual[kind]==expected[kind],"paired clipped "+kind)
                    attained=actual[kind+"_attaining_candidate"]
                    check(attained["unclipped"]==expected[kind+"_raw"],"paired raw "+kind)
                    check(attained["clipped"]==expected[kind],"paired witness clipped "+kind)
                    model_valid(attained["witness"],cap,j)
                    lo,hi,_=candidate_difference(counts,anchor,attained["witness"],width,100000,8)
                    check((lo,hi)[offset]==attained["unclipped"],"attaining candidate direct contrast")
                check(row["continuous_class_risk_lower"]==clipped(class_bounds[cap]["lower"]-F(1,400)),"continuous class lower")
                check(row["continuous_headroom_upper"]==clipped(expected["upper"]+F(1,400)),"continuous paired headroom")
                check(row["unpaired_finite_headroom_upper"]==clipped(fitted["upper"]-class_bounds[cap]["lower"]),"separate-interval finite headroom")
                check(row["unpaired_continuous_headroom_upper"]==clipped(fitted["upper"]-class_bounds[cap]["lower"]+F(1,400)),"separate-interval continuous headroom")
                row_summaries.append({"target":target,"tree_index":j,"leaf_cap":cap,
                    "paired_finite_headroom_upper":expected["upper"],"continuous_headroom_upper":row["continuous_headroom_upper"],
                    "public_fit_risk":fitted,"separate_continuous_headroom_upper":row["unpaired_continuous_headroom_upper"]})
    decision=read(gate/"results/gate_decision.json")
    primary=rows["full_finite_pool",0,4]
    expected_decision="stop" if primary["continuous_headroom_upper"]<F(1,100) else "run"
    check(decision["decision"]==expected_decision,"strict continuous full-pool gate")
    check(decision["primary_target"]=="full_finite_pool" and decision["primary_tree"]=="score" and decision["primary_leaf_cap"]==4,"primary target locked")
    check(decision["strict_inequality_required"] is True,"strict gate inequality")
    check(decision["continuous_headroom_upper"]==primary["continuous_headroom_upper"],"gate upper binding")
    check(decision["requested_gain"]==F(1,100),"gain request")
    check(decision["assessment_results_sha256"]==sha(gate/"results/assessment_results.json"),"gate result binding")
    check(decision["reserved_training_records_indexed_before_decision"]==0,"no pre-decision training index")
    check(decision["complete_procedure_alpha_upper"]==1 and decision["complete_procedure_alpha_exact"]=="4*log(5/4)","global privacy contract retained")
    completion=read(gate/"results/completion.json")
    check(completion["decision"]==expected_decision,"completed branch")
    check(completion["gate_decision_sha256"]==sha(gate/"results/gate_decision.json"),"completion gate binding")
    check(completion["old_study_training_records_retroactively_saved"]==0,"no retrospective saving claim")
    if expected_decision=="stop":
        check(completion["reserved_training_records_indexed"]==0,"zero reserved indexing on stop")
        check(completion["reserved_training_records_not_indexed"]==61012,"entire reserved role unaccessed")
        check(completion["training_release_executed"] is False,"no training release on stop")
        check(completion["total_records_indexed"]==100000,"actual continuation record count")
        for filename in ("training_started.json","results/training_release.json","results/training_models.json"):
            check(not (gate/filename).exists(),"absence of stopped-stage artifact")
        check(completion["selected_predictor"]==anchors[0]["models"]["4"],"selected frozen public predictor")
    else:
        check(completion["reserved_training_records_indexed"]==61012,"run role count")
        check(completion["training_release_executed"] is True,"one training release recorded")
        training=read(gate/"results/training_release.json")
        check_release(training,61012)
        fits=read(gate/"results/training_models.json")["trees"]
        for j in (0,1):
            optimum,_=exhaustive_class(training["noisy_counts"][j],0,61012)
            for cap in (1,2,4):
                model=fits[j]["models"][str(cap)]
                model_valid(model,cap,j)
                check(clipped(fitted_interval(training["noisy_counts"][j],model,0,61012)["center"])==optimum[cap]["lower"],"training empirical optimum")
        check(completion["selected_predictor"]==fits[0]["models"]["4"],"run branch selected primary")
    selected=completion["selected_predictor"]
    for target,width in (("assessment_sample",36),("full_finite_pool",410)):
        validation=completion["selected_predictor_validation"][target]
        expected=fitted_interval(release["noisy_counts"][0],selected,width,100000)
        check(validation["risk"]==expected,"post-branch risk")
        lo,hi,_=candidate_difference(release["noisy_counts"][0],anchors[0]["models"]["4"],selected,width,100000,8)
        paired={"center":(lo+hi)/2,"allowance":(hi-lo)/2,"lower":max(F(-1),lo),"upper":min(F(1),hi)}
        check(validation["gain_over_public_fit"]==paired,"post-branch program gain")
    for artifact in (decision,completion,read(gate/"assessment_started.json")):
        check("time_utc" not in artifact,"no post-protected wall clock release")
    return {"schema":"independent-prospective-gate-audit-v1","status":"passed",
        "assertions":assertions,"small_fixture_assertions":own_fixtures["assertions"],
        "small_fixture_corner_evaluations":own_fixtures["explicit_candidate_corner_evaluations"],
        "paired_signed_codebook_pruning_evaluations":paired_evaluations,
        "class_signed_codebook_pruning_evaluations":class_evaluations,
        "rows_verified":12,"attaining_candidates_verified":24,
        "decision":expected_decision,"primary_continuous_headroom_upper":primary["continuous_headroom_upper"],
        "partition":partition,"code_review":code_review,"verified_rows":row_summaries,
        "producer_imported":False,"raw_prospective_records_read":False,"new_randomness_or_private_release":False,
        "sampling_scope":"Finite-pool coverage includes uniform index-partition randomness; privacy holds conditional on each fixed public partition.",
        "implementation_limits":"Ideal independent uniform integers assumed; no claim about OS entropy or hardware side channels.",
        "source_sha256":sha(Path(__file__)),"enumerator_sha256":sha(Path(__file__).with_name("paired_headroom_independent.py")),
        "input_sha256":{name:sha(gate/name) for name in ("protocol.json","protocol_lock.json","prospective_gate.py","public/partition_manifest.json","results/assessment_release.json","results/assessment_results.json","results/gate_decision.json","results/completion.json")}}


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--gate-dir",type=Path,default=Path(__file__).resolve().parents[1]/"prospective_gate")
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    result=audit(args.gate_dir.resolve())
    text=json.dumps(pack(result),sort_keys=True,indent=2)+"\n"
    if args.output:
        if args.output.exists():
            raise RuntimeError("Refusing to replace an existing independent audit")
        args.output.write_text(text)
    print(text)
