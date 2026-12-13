#!/usr/bin/env python3
"""Independent paired-class extrema by exhaustive pruning enumeration.

No producer import, dynamic program, private sampler, or raw-record reader.
Only declared public anchors, released counts and public constants are inputs.
"""
from __future__ import annotations

from fractions import Fraction as F
import itertools
import json
import math


def unpack(x):
    if isinstance(x, dict):
        if {"numerator", "denominator"} <= set(x) <= {"numerator", "denominator", "decimal"}:
            return F(x["numerator"], x["denominator"])
        return {k: unpack(v) for k,v in x.items()}
    if isinstance(x, list):
        return [unpack(v) for v in x]
    return x


def pack(x):
    if isinstance(x, F):
        return {"numerator":x.numerator,"denominator":x.denominator,"decimal":format(float(x),".15g")}
    if isinstance(x,dict):
        return {str(k):pack(v) for k,v in x.items()}
    if isinstance(x,(list,tuple)):
        return [pack(v) for v in x]
    return x


def descendants(node,D):
    level = node.bit_length()-1
    width = D >> level
    start = (node-(1<<level))*width
    return range(start,start+width)


def prunings(node,D,cap):
    output = [(node,)]
    if node < D:
        output += [a+b for a in prunings(2*node,D,cap) for b in prunings(2*node+1,D,cap) if len(a)+len(b)<=cap]
    return output


def loss_rows(ticks,q,r):
    # Direct probability-weighted squared losses, without moment shortcuts.
    denominator = (len(ticks)+r-1)*q*q
    rows = [tuple(sum((r if j==selected else 1)*(y*q-tick)**2 for j,tick in enumerate(ticks)) for y in (0,1)) for selected in range(len(ticks))]
    return denominator,rows


def anchor_rows(model,D):
    den,rows = loss_rows(model["codebook_ticks"],model["q"],model["r"])
    output=[]
    for cell in range(D):
        actions=[a for node,a in model["witness"] if cell in descendants(node,D)]
        if len(actions)!=1:
            raise ValueError("Anchor is not a complete disjoint pruning")
        output.append(rows[actions[0]])
    return den,output


def clipped(x):
    return min(F(1),max(F(0),x))


def exhaustive_extrema(counts,anchor,width,n,*,caps=(1,2,4),q=10,kmax=4,r=4):
    """Max over every codebook/pruning and independent leaf assignments.

    width is in count units. The upper endpoint maximizes center plus width
    times the absolute difference coefficients; lower maximizes minus.
    """
    D=len(counts)
    if D<1 or D&(D-1) or any(len(row)!=2 for row in counts):
        raise ValueError("Require a complete binary finest histogram")
    caps=tuple(sorted(set(caps)))
    if max(caps)>D or min(caps)<1 or n<1:
        raise ValueError("Invalid declared cap or sample size")
    width=F(width)
    ad,arows=anchor_rows(anchor,D)
    partitions=prunings(1,D,max(caps))
    best={sign:{cap:None for cap in caps} for sign in (-1,1)}
    comparisons=0
    book_count=0
    for ticks in itertools.chain.from_iterable(itertools.combinations_with_replacement(range(q+1),k) for k in range(1,kmax+1)):
        book_id=book_count
        book_count+=1
        cd,crows=loss_rows(ticks,q,r)
        den=ad*cd*width.denominator*n
        local={sign:{} for sign in (-1,1)}
        leaf_costs={sign:[] for sign in (-1,1)}
        for candidate in crows:
            plus,minus=[],[]
            for cell in range(D):
                signed=radius=0
                for y in (0,1):
                    difference=arows[cell][y]*cd-candidate[y]*ad
                    signed+=difference*counts[cell][y]*width.denominator
                    radius+=abs(difference)*width.numerator
                plus.append(signed+radius)
                minus.append(signed-radius)
            leaf_costs[1].append(plus)
            leaf_costs[-1].append(minus)
        for sign in (-1,1):
            for node in range(1,2*D):
                values=[sum(row[cell] for cell in descendants(node,D)) for row in leaf_costs[sign]]
                action=min(range(len(values)),key=lambda a:(-values[a],a))
                local[sign][node]=(values[action],action)
            for partition in partitions:
                numerator=sum(local[sign][node][0] for node in partition)
                value=F(numerator,den)
                witness=tuple((node,local[sign][node][1]) for node in partition)
                tie=(len(partition),book_id,partition,tuple(a for _,a in witness))
                for cap in caps:
                    if len(partition)>cap:
                        continue
                    current=best[sign][cap]
                    if current is None or value>current["value"] or (value==current["value"] and tie<current["tie"]):
                        best[sign][cap]={"value":value,"tie":tie,"codebook_ticks":ticks,"witness":witness,"q":q,"r":r}
                comparisons+=1
    return {"bounds":{cap:{"lower_raw":best[-1][cap]["value"],"upper_raw":best[1][cap]["value"],
                          "lower":clipped(best[-1][cap]["value"]),"upper":clipped(best[1][cap]["value"]),
                          "lower_witness":{k:v for k,v in best[-1][cap].items() if k!="tie"},
                          "upper_witness":{k:v for k,v in best[1][cap].items() if k!="tie"}}
                       for cap in caps},
            "arithmetic":"Exact integers for each candidate and exact rational final comparisons",
            "method":"Exhaustive public pruning enumeration with direct leaf-action maximization; no dynamic-program import",
            "codebooks":book_count,"prunings":len(partitions),"signed_codebook_pruning_evaluations":comparisons}


def candidate_difference(counts,anchor,candidate,width,n,D):
    ad,aa=anchor_rows(anchor,D)
    cd,cc=anchor_rows(candidate,D)
    coeff=[[F(aa[l][y],ad)-F(cc[l][y],cd) for y in (0,1)] for l in range(D)]
    center=sum(coeff[l][y]*counts[l][y] for l in range(D) for y in (0,1))/n
    radius=F(width,n)*sum(abs(x) for row in coeff for x in row)
    return center-radius,center+radius,coeff


def synthetic_checks():
    checks=0
    corner_evaluations=0
    fixtures=[([[7,2],[3,4]],1),([[-2,5],[1,-1]],F(3,2)),([[0,0],[0,0]],0)]
    anchor={"codebook_ticks":[0,2],"q":2,"r":2,"witness":[[2,0],[3,1]]}
    for counts,width in fixtures:
        expected={cap:{-1:None,1:None} for cap in (1,2)}
        for k in (1,2):
            for ticks in itertools.combinations_with_replacement(range(3),k):
                for partition in prunings(1,2,2):
                    for assignment in itertools.product(range(k),repeat=len(partition)):
                        candidate={"codebook_ticks":ticks,"q":2,"r":2,"witness":list(zip(partition,assignment))}
                        lo,hi,coeff=candidate_difference(counts,anchor,candidate,width,17,2)
                        corners=[]
                        for signs in itertools.product((-1,1),repeat=4):
                            shifted=[[F(counts[l][y])+width*signs[2*l+y] for y in (0,1)] for l in range(2)]
                            corners.append(sum(coeff[l][y]*shifted[l][y] for l in range(2) for y in (0,1))/17)
                        assert min(corners)==lo and max(corners)==hi
                        checks+=2
                        corner_evaluations+=len(corners)
                        for cap in (1,2):
                            if len(partition)<=cap:
                                for sign,value in ((-1,lo),(1,hi)):
                                    if expected[cap][sign] is None or value>expected[cap][sign]:
                                        expected[cap][sign]=value
        actual=exhaustive_extrema(counts,anchor,width,17,caps=(1,2),q=2,kmax=2,r=2)
        for cap in (1,2):
            assert actual["bounds"][cap]["lower_raw"]==expected[cap][-1]
            assert actual["bounds"][cap]["upper_raw"]==expected[cap][1]
            checks+=2
    return {"status":"passed","assertions":checks,"explicit_candidate_corner_evaluations":corner_evaluations,
            "fixtures":"Positive, signed and zero count vectors; zero, integer and fractional widths; anchor varies within a candidate leaf; repeated decoder values."}


def verify_design_constants():
    M,n,p=161012,100000,32
    correction=F(M-n+1,M)
    s=F(187,50000)
    x=2*n*s*s/correction
    partial=sum(x**k/math.factorial(k) for k in range(16))
    target=F(2*p,F(1,25))
    assert correction==F(61013,161012)
    assert partial>=target
    beta=F(4,5)
    t=36
    tail=2*p*beta**(t+1)/(1+beta)
    previous=2*p*beta**t/(1+beta)
    assert tail<=F(1,100)<previous
    width=t+n*s
    assert width==410
    # e^1 is at least this positive Taylor sum, larger than e^alpha.
    e_lower=sum(F(1,math.factorial(k)) for k in range(5))
    assert beta**(-4)<e_lower
    return {"status":"passed","M":M,"n":n,"p":p,"serfling_correction":correction,
            "sampling_coordinate_radius":s,"sampling_failure":F(1,25),"serfling_exponent":x,
            "exp_positive_taylor_degree":15,"exp_lower_bound":partial,"exp_required_lower_bound":target,
            "beta":beta,"replacement_sensitivity":4,"noise_threshold":t,"noise_tail_upper":tail,
            "previous_threshold_tail_upper":previous,"noise_failure":F(1,100),
            "combined_count_width":width,"full_pool_failure":F(1,20),
            "privacy_likelihood_factor":beta**(-4),"e_lower_bound":e_lower,
            "privacy_alpha_less_than_one":True,"continuous_grid_bridge":F(1,400),"gain_request":F(1,100)}


if __name__=="__main__":
    print(json.dumps(pack({"small_fixture_checks":synthetic_checks(),"design_constants":verify_design_constants()}),sort_keys=True,indent=2))
