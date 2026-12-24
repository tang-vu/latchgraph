// Local comparison engine. Input is data only, no chain or storage API.
function compareRound(input) {
  function check(ok,message){ if(!ok) throw Error(message) }
  const num=(n,max=Number.MAX_SAFE_INTEGER)=>Number.isSafeInteger(n)&&n>=0&&n<=max
  const {netuid,start,end,before,after,scores,network='unspecified'}=input
  check(num(netuid,65535)&&num(start)&&num(end)&&start<end,'Check subnet and ordered block numbers.')
  check(typeof network==='string'&&network.length<=80&&network.trim(),'Invalid network.')
  function table(list,height){
    const keyed=new Map(),keys=new Set()
    check(Array.isArray(list)&&list.length>0&&list.length<=4096,'Use 1–4,096 registrations per snapshot.')
    for (const item of list){
      check(Array.isArray(item)&&item.length===3,'Expected [uid, hotkey, registration block].')
      const [uid,key,birth]=item
      check(num(uid,65535)&&num(birth,height)&&typeof key==='string'&&key.trim()&&key.length<=256,'Invalid registration.')
      check(!keyed.has(uid)&&!keys.has(key),'Duplicate registration.')
      keyed.set(uid,[key,birth]);keys.add(key)
    }
    return keyed
  }
  const old=table(before,start),fresh=table(after,end),values=new Map()
  check(Array.isArray(scores)&&scores.length<=old.size,'Expected a score list bounded by the first snapshot.')
  for(const pair of scores){
    check(Array.isArray(pair)&&pair.length===2,'Expected [uid, score].')
    const [u,v]=pair
    check(old.has(u)&&!values.has(u),'Unknown or repeated scored UID.')
    check(Number.isFinite(v)&&v>=0,'Use finite, non-negative scores.')
    values.set(u,v)
  }
  const rows=[...new Set([...old.keys(),...fresh.keys()])].sort((a,b)=>a-b).map(uid=>{
    const before=old.get(uid)||null,after=fresh.get(uid)||null,score=values.get(uid)||0
    const reason=!before?'new':!after?'removed':before[0]!==after[0]?'reassigned':before[1]!==after[1]?'re-registered':'stable'
    return {uid,before,after,score,reason,at_risk:reason!=='stable'&&score>0}
  })
  // Python's round uses ties to even, unlike Math.round.
  function unit(n,top){
    if(!top)return 0
    const q=n/top*65535,f=Math.floor(q)
    return q-f===0.5?f+f%2:Math.round(q)
  }
  const top=Math.max(...values.values()),kept=Math.max(0,...rows.filter(r=>!r.at_risk).map(r=>r.score))
  check(top>0,'Provide a positive score.')
  let raw_units=0,retained_units=0,removed=0
  for(const r of rows){
    raw_units+=r.units=unit(r.score,top)
    retained_units+=r.retained=r.at_risk?0:unit(r.score,kept)
    if(r.at_risk)removed+=r.units
  }
  const stale=rows.filter(r=>r.at_risk).map(r=>r.uid)
  return {netuid,start,end,network,source:'Local input · comparison only · independently check chain freshness',
    status:stale.length?'HOLD':'CLEAR', stale,churn:rows.filter(r=>r.reason!=='stable').length,
    exposed:removed/raw_units,raw_units,retained_units,rows}
}
if(typeof module!=='undefined')module.exports=compareRound
