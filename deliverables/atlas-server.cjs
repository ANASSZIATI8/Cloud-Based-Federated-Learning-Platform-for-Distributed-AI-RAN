const http=require('node:http'), fs=require('node:fs'), cp=require('node:child_process')
const {setTimeout:sleep}=require('node:timers/promises')
const html=fs.readFileSync(__dirname+'/Atlas-AI-RAN.html','utf8')
// Use the same local implementation for both modes. No code comes from HTTP messages.
function section(a,b){
  const start=html.indexOf(a), end=html.indexOf(b,start)
  if(start<0||end<0)throw Error('Version HTML incompatible')
  return html.slice(start,end)
}
const createClient=new Function('postMessage','let onmessage;'+section('function allocate(','const $=id')+';clientWorker();return onmessage')
const initial=new Function(section('function initialModel(','let naiveBaseline')+';return initialModel()')
const aggregate=new Function('rows','round',section('function fedAvg(','function timeModel(')+';return fedAvg(rows)')
const site=process.argv[2]==='site', city=Number(process.argv[3])
const host=process.env.BIND||'127.0.0.1', sessions=new Map()
let urls=[]
const path=require('node:path'), v8=require('node:v8')
const dir=path.join(process.env.ATLAS_STATE||path.join(require('node:os').tmpdir(),'atlas-lab-v3'),site?'site-'+city:'cloud')
function file(id){return path.join(dir,id+'.bin')}
function save(id,s){
  const {worker,busy,...state}=s
  const dest=file(id)
  fs.writeFileSync(dest+'.tmp',v8.serialize(state),{mode:0o600,flush:true})
  fs.renameSync(dest+'.tmp',dest)
}
function hydrate(id){
  check(typeof id==='string'&&/^[a-f0-9-]{36}$/.test(id))
  if(sessions.has(id)||!fs.existsSync(file(id)))return
  const s=v8.deserialize(fs.readFileSync(file(id)))
  if(Date.now()-s.time>1800000)return
  if(site){
    const cached=s.reply
    s.worker=createClient(r=>s.reply=r)
    s.worker({data:{type:'init',city,w:initial()}})
    for(const data of s.events)s.worker({data})
    s.reply=cached
  }
  console.log('Reprise',site?'site '+city:'coordinateur',s.round,s.next)
  sessions.set(id,s)
}
function cleanup(){
  for(const f of fs.readdirSync(dir)){
    const dest=path.join(dir,f)
    if(/^[a-f0-9-]{36}\.bin(\.tmp)?$/.test(f)&&Date.now()-fs.statSync(dest).mtimeMs>1800000)fs.rmSync(dest,{force:true})
  }
}
function check(ok,message='Requête invalide'){if(!ok)throw Error(message)}
function session(d){
  check(typeof d.runId==='string'&&/^[a-f0-9-]{36}$/.test(d.runId))
  for(const [k,v] of sessions)if(Date.now()-v.time>1800000)sessions.delete(k)
  if(d.action==='init'){
    check(!sessions.has(d.runId)&&sessions.size<100,'Relancer le service ou attendre la fin des sessions')
    const s={events:[],round:0,next:'init'}
    if(site)s.worker=createClient(r=>s.reply=r)
    else s.model=initial()
    sessions.set(d.runId,s)
  }
  const s=sessions.get(d.runId)
  check(s,'Session expirée')
  s.time=Date.now()
  return s
}
async function local(d){
  hydrate(d.runId)
  const cached=sessions.get(d.runId)
  if(cached?.key===d.round+'/'+d.action){
    return {...cached.reply,pid:process.pid,w:cached.reply.w&&Array.from(cached.reply.w)}
  }
  check(['init','distribute','train','evaluate'].includes(d.action))
  if(d.action==='distribute'&&!sessions.has(d.runId)){
    const fresh=session({...d,action:'init'})
    fresh.worker({data:{type:'init',city,w:initial()}})
  }
  const s=session(d)
  if(d.action==='distribute'){
    for(const e of d.past){
      if(e.round>(s.last||0)){
        s.events.push({type:'offline',city,round:e.round,crowd:e.crowd})
        s.worker({data:s.events.at(-1)})
        s.last=e.round
      }
    }
  }
  if(city===2&&d.action==='train'&&d.inject){
    console.log('Casablanca : réponse suspendue au tour',d.round)
    await sleep(1600)
    throw Error('Réponse abandonnée')
  }
  if(city===2&&['train','evaluate'].includes(d.action))await sleep(d.delay)
  const data={type:d.action,city,round:d.round,crowd:d.crowd,w:d.w&&Float32Array.from(d.w)}
  if(d.action!=='init')s.events.push(data)
  s.worker({data})
  s.round=d.round
  s.key=d.round+'/'+d.action
  if(d.action==='evaluate')s.last=d.round
  save(d.runId,s)
  const r=s.reply
  return {...r,pid:process.pid,w:r.w&&Array.from(r.w)}
}
async function coordinate(d){
  const {action,round,runId}=d
  hydrate(runId)
  const s=session(d)
  check(!s.busy&&s.next===action&&round===s.round+(action==='distribute'?1:0)&&round<=10,'Tour ou version incompatible')
  s.busy=true
  try{
    if(action==='distribute'){
      check(Number.isInteger(d.delay)&&d.delay>=0&&d.delay<=300&&Number.isInteger(d.crowd)&&d.crowd>=0&&d.crowd<=400)
      s.params={delay:d.delay,crowd:d.crowd,inject:!!d.inject}
      s.ids=d.offline?[0,1]:[0,1,2]
    }
    s.past??=[]
    const failures=[]
    const send=async(i,kind)=>{
      const t=performance.now()
      const payload={runId,action:kind,round,...s.params}
      if(kind==='distribute')payload.past=s.past
      if(['init','distribute','evaluate'].includes(kind))payload.w=Array.from(s.model)
      try{
        const response=await fetch(urls[i]+'/api/round',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload),signal:AbortSignal.timeout(kind==='train'?900:2500)})
        const r=await response.json()
        check(response.ok&&r.city===i,r.error||'Réponse incorrecte')
        r.ms=Math.round(performance.now()-t)
        console.log(round,kind,i,'pid',r.pid,r.ms+'ms')
        return r
      }catch(e){
        if((e.name==='TimeoutError'||e.cause?.code)){
          const reason=e.name==='TimeoutError'?'timeout':'unreachable'
          console.log(round,kind,i,reason)
          failures.push({city:i,reason})
          return null
        }
        throw e
      }
    }
    let rows
    if(action==='aggregate'){
      s.model=aggregate(s.updates,round)
      rows=s.updates.map(({city})=>({city}))
      console.log('FedAvg v'+round,'clients',s.ids)
    }else{
      const ids=action==='init'?[0,1,2]:s.ids
      rows=(await Promise.all(ids.map(i=>send(i,action)))).filter(Boolean)
      check(rows.length>=2,'Quorum insuffisant. Reconnectez les sites puis recommencez.')
      s.ids=rows.map(r=>r.city)
      if(action==='train'){
        s.updates=rows
        rows=rows.map(({city,count,w,pid,ms})=>({city,count,coefficient:w[896],pid,ms}))
      }
      if(action==='evaluate')s.past.push({round,crowd:s.params.crowd})
    }
    s.next=({init:'distribute',distribute:'train',train:'aggregate',aggregate:'evaluate',evaluate:'distribute'})[action]
    s.round=round
    save(runId,s)
    return {rows,failures,model:action==='aggregate'?Array.from(s.model):undefined}
  }finally{s.busy=false}
}
const server=http.createServer(async(req,res)=>{
  res.setHeader('Cache-Control','no-store')
  res.setHeader('Content-Type','application/json')
  try{
    if(req.url==='/health')return res.end(JSON.stringify({pid:process.pid,role:site?'site'+city:'coordinator',urls}))
    if(!site&&req.url==='/'&&req.method==='GET'){
      res.setHeader('Content-Type','text/html; charset=utf-8')
      return res.end(html.replace('<header>','<body data-backend="atlas"><header>'))
    }
    check(req.method==='POST'&&req.url==='/api/round'&&req.headers['content-type']==='application/json')
    if(req.headers.origin)check(req.headers.origin==='http://'+req.headers.host)
    let data=''
    for await(const chunk of req){data+=chunk;check(data.length<50000)}
    const d=JSON.parse(data)
    res.end(JSON.stringify(await (site?local(d):coordinate(d))))
  }catch(e){res.statusCode=400;res.end(JSON.stringify({error:e.message}))}
})
async function serveAtlas(){
  fs.mkdirSync(dir,{recursive:true,mode:0o700})
  cleanup()
  setInterval(cleanup,600000).unref()
  if(site&&process.send)process.on('disconnect',()=>process.exit())
  if(!site)urls=process.env.SITES?.split(',')||await Promise.all([0,1,2].map(i=>new Promise(resolve=>{
    const child=cp.fork(__filename,['site',String(i)],{env:{...process.env,PORT:'0'}})
    child.once('message',resolve)
  })))
  server.listen(Number(process.env.PORT??8787),host,()=>{
    const url='http://'+host+':'+server.address().port
    console.log(site?'Site '+city:'Atlas',url,process.pid)
    if(process.send)process.send(url)
    if(!site&&process.argv.includes('--open'))cp.spawn('explorer.exe',[url])
  })
}
if(require.main===module)serveAtlas()
else module.exports={createClient,initial,aggregate}
