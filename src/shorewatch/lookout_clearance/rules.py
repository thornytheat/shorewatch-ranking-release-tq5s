def screen(tide_interval,request,context):
    checks=[(context['coast_match'],'超出巡护片区'),(context['overlap_minutes']>=max(1,request['min_minutes']),'潮窗与值班交集不足'),
            (tide_interval['height']<=request['wave'],'浪高超限'),(tide_interval['visibility']>=request['min_vis'],'能见度不足'),(tide_interval['access'],'岸上通道暂停')]
    return [message for allowed,message in checks if not allowed]


def collection_requirements(tide_interval, shift_constraints, context):
    return {'wave_difference_cm':shift_constraints['wave']-tide_interval['height'],
            'missing_visibility_m':max(0,shift_constraints['min_vis']-tide_interval['visibility']),
            'shore_access_open':tide_interval['access'],'minutes_missing':max(0,shift_constraints['min_minutes']-context['overlap_minutes'])}
