const assert=require('node:assert/strict')
const origin=process.argv[2]||'http://127.0.0.1:8787'
async function run(){
  const runId=crypto.randomUUID()
  async function request(action,round,invalid=false){
    const params={runId,action,round,crowd:Math.min(400,100*round),delay:0,offline:round===4,inject:round===2}
    const response=await fetch(origin+'/api/round',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(params),signal:AbortSignal.timeout(6000)})
    const data=await response.json()
    if(invalid){assert.equal(response.status,400);return}
    assert.equal(response.status,200,data.error)
    return data
  }
  const init=await request('init',0)
  assert.equal(init.rows.length,3)
  await request('aggregate',1,true)
  for(let n=1;n<=5;n++){
    const distributed=(await request('distribute',n)).rows
    assert.equal(distributed.length,n===4?2:3)
    assert(distributed.every(r=>r.version===n-1))
    const start=performance.now()
    const updates=(await request('train',n)).rows
    const ms=Math.round(performance.now()-start)
    const ids=[2,4].includes(n)?[0,1]:[0,1,2]
    assert.deepEqual(updates.map(x=>x.city),ids)
    if(n===2)assert(ms>=880)
    const model=(await request('aggregate',n)).model
    assert.equal(model.length,897)
    const weighted=updates.reduce((s,u)=>s+u.coefficient*u.count,0)/updates.reduce((s,u)=>s+u.count,0)
    assert.equal(model[896],Math.fround(weighted))
    await request('aggregate',n,true)
    const results=(await request('evaluate',n)).rows
    assert.deepEqual(results.map(x=>x.city),ids)
    assert(results.every(r=>r.capacity===Math.min(100,Math.max(20,10*Math.ceil(1.15*r.forecast/10)))))
    console.log('v'+n,ids.length+' sites',ms+' ms', 'coefficient',model[896])
  }
  console.log('PASS')
}
run().catch(e=>{console.error(e);process.exitCode=1})
