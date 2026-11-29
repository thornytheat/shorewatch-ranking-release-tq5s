function clock(minute) {return `${String(Math.floor(minute/60)).padStart(2,'0')}:${String(minute%60).padStart(2,'0')}`;}
function visualization(rows) {
  if (!rows.length) return '<p class="empty">没有海况和班次同时满足的窗口。</p>';
  const first=Math.floor(Math.min(...rows.map(row=>row.evidence.window_start))/30)*30;
  const last=Math.ceil(Math.max(...rows.map(row=>row.evidence.window_end))/30)*30;
  const ticks=Array.from({length:Math.ceil((last-first)/30)+1},(_,index)=>clock(first+index*30));
  return `<div class="axis"><span>岸上观测点</span><div>${ticks.map(tick=>`<small>${tick}</small>`).join('')}</div></div>${rows.map(row=>{const e=row.evidence;return `<button type="button" class="band" data-id="${text(row.id)}"><strong>${text(row.title)}</strong><span class="track"><i style="left:${100*(e.window_start-first)/(last-first)}%;width:${100*(e.window_end-e.window_start)/(last-first)}%">${e.overlap_minutes}m</i></span></button>`;}).join('')}`;
}
function evidenceFor(row) {
  const e=row.evidence;
  return evidenceCard(row,[['值班可用窗',e.window_end>e.window_start?`${clock(e.window_start)}–${clock(e.window_end)}`:'无交集'],['浪高',`${e.wave_cm} 厘米`],['能见度',`${e.visibility_m} 米`],['距目标潮相',`${e.phase_gap} 分钟`],['历史目击率',e.smoothed_sighting_rate==null?'—':`${Math.round(e.smoothed_sighting_rate*100)}%`]]);
}
