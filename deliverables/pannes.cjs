const {fork}=require('node:child_process')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const state=fs.mkdtempSync(require('node:path').join(require('node:os').tmpdir(),'atlas-check-'))
const children=new Set()
async function launch(args,env={}){
  const child=fork(__dirname+'/atlas-server.cjs',args,{env:{...process.env,ATLAS_STATE:state,BIND:'127.0.0.1',PORT:'0',...env},silent:true})
  children.add(child)
  child.stdout.resume()
  child.stderr.pipe(process.stderr)
  const url=await new Promise((ok,fail)=>{
    child.once('message',ok)
    child.once('exit',()=>{children.delete(child);fail(Error('Service arrêté'))})
  })
  return {child,url}
}
const stop=c=>new Promise(resolve=>{c.child.once('exit',resolve);c.child.kill()})
async function test(){
  const sites=await Promise.all([0,1,2].map(i=>launch(['site',String(i)])))
  let main=await launch([],{SITES:sites.map(s=>s.url).join(',')})
  const {createClient,initial}=require('./atlas-server.cjs')
  const witnesses=sites.map((_,city)=>{
    let r
    const worker=createClient(m=>r=m)
    worker({data:{type:'init',city,w:initial()}})
    return round=>{
      worker({data:{type:'distribute',city,w:initial(),round}})
      if(round!==2*city+1)worker({data:{type:'train',city,round}})
      worker({data:{type:'evaluate',city,w:initial(),crowd:0,round}})
      return r.localMAE
    }
  })
  const runId=crypto.randomUUID()
  async function send(action,round,expectError=false){
    const r=await fetch(main.url+'/api/round',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({runId,round,action,crowd:0,delay:0}),signal:AbortSignal.timeout(5000)})
    const data=await r.json()
    if(expectError){assert.match(data.error,/Quorum/);return}
    assert(r.ok,data.error)
    return data
  }
  await stop(sites[2])
  assert.equal((await send('init',0)).rows.length,2)
  console.log('Démarrage dégradé à deux sites')
  sites[2]=await launch(['site','2'],{PORT:new URL(sites[2].url).port})
  for(let i=0;i<3;i++){
    const n=2*i+1
    const pid=sites[i].child.pid
    await send('distribute',n)
    await stop(sites[i])
    const r=await send('train',n)
    assert.deepEqual(r.failures,[{city:i,reason:'unreachable'}])
    assert.equal((await send('aggregate',n)).rows.length,2)
    assert.equal((await send('evaluate',n)).rows.length,2)
    sites[i]=await launch(['site',String(i)],{PORT:new URL(sites[i].url).port})
    const back=(await send('distribute',n+1)).rows
    assert.equal(back[i].version,n)
    for(const phase of ['train','aggregate'])assert.equal((await send(phase,n+1)).rows.length,3)
    const measures=(await send('evaluate',n+1)).rows
    assert.equal(measures.length,3)
    witnesses.forEach((predict,j)=>{
      predict(n)
      assert.equal(measures[j].localMAE,predict(n+1))
    })
    console.log(['Tanger','Rabat','Casablanca'][i],pid,'arrêté, 2 participants, reprise',back[i].pid,'v'+n)
  }
  const ref=(await send('distribute',7)).rows
  assert(ref.every(r=>r.version===6))
  const updates=(await send('train',7)).rows
  const stored=require('node:v8').deserialize(fs.readFileSync(require('node:path').join(state,'cloud',runId+'.bin')))
  const before=main.child.pid
  await stop(main)
  main=await launch([],{SITES:sites.map(s=>s.url).join(','),PORT:new URL(main.url).port})
  const restored=(await send('aggregate',7)).model
  assert.equal(restored[896],Math.fround(updates.reduce((a,r)=>a+r.coefficient*r.count,0)/updates.reduce((a,r)=>a+r.count,0)))
  assert.equal(restored.length,897)
  const total=stored.updates.reduce((a,x)=>a+x.count,0)
  for(let i=0;i<897;i++){
    const avg=stored.updates.reduce((a,x)=>a+x.count*x.w[i],0)/total
    assert.equal(restored[i],Math.fround(avg))
  }
  console.log('897 paramètres restaurés et vérifiés')
  assert.equal((await send('evaluate',7)).rows.length,3)
  console.log('Reprise du coordinateur',before,'vers',main.child.pid,'entre entraînement et agrégation v7')
  await Promise.all(sites.slice(0,2).map(stop))
  await send('distribute',8,true)
  console.log('PASS · agrégation bloquée sous le quorum')
}
test().catch(e=>{console.error(e);process.exitCode=1}).finally(()=>{for(const c of children)c.kill()
  fs.rmSync(state,{recursive:true,force:true,maxRetries:3})})
