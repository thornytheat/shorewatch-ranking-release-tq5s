from math import exp


def utility(tide_interval,request,context):
    rate=(tide_interval['sightings']+2)/(tide_interval['reports']+7)
    phase=exp(-context['phase_gap']/100)
    visibility=min(1,tide_interval['visibility']/5000)
    return .40*phase+.36*rate+.24*visibility, {'smoothed_sighting_rate':rate,'usable_window_minutes':context['overlap_minutes']}


def postprocess(ranked, request):
    order=sorted(ranked,key=lambda tide_interval:(tide_interval.evidence['window_end'],tide_interval.evidence['window_start'],tide_interval.key))
    opt=[(0.0,())]
    for i,point in enumerate(order):
        facts=point.evidence
        compatible=max((j for j in range(i) if order[j].evidence['window_end']<=facts['window_start']),default=-1)
        count=point.utility*facts['overlap_minutes']
        prior,plan=opt[compatible+1]
        opt.append(max(opt[-1],(prior+count,(*plan,point.key))))
    benefit, schedule=opt[-1]
    return {'non_overlapping_shift_plan':list(schedule),'weighted_observation_minutes':round(benefit,2),
            'total_shift_minutes':request['end']-request['start']}
