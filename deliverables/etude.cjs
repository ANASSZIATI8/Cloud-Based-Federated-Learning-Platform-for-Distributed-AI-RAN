const {createClient,initial,aggregate}=require('./atlas-server.cjs')
const rows=['seed,day,site,scenario,method,n,mae,rmse,deficit,spare']
const mean=a=>a.reduce((x,y)=>x+y,0)/a.length
for(const base of [42,142,242,342,442]){
  let w=initial()
  const clients=[0,1,2].map(city=>{
    let result
    const worker=createClient(r=>result=r)
    return (type,round,crowd=0)=>{
      worker({data:{type,round,city,crowd,base,horizon:576,w:w.slice()}})
      return result
    }
  })
  clients.forEach(c=>c('init',0))
  for(let n=1;n<=10;n++){
    clients.forEach(c=>c('distribute',n))
    w=aggregate(clients.map(c=>c('train',n)),n)
  }
  for(let day=1;day<=6;day++){
    clients.forEach((client,site)=>{
      const observations=Array.from({length:96},(_,i)=>{
        const crowd=site===2&&day%2===0?100*Math.max(0,Math.min(4,i+1,14-i)):0
        return client('evaluate',(day-1)*96+i+1,crowd)
      })
      for(const method of ['forecast','localForecast','persistence']){
        const err=observations.map(r=>Math.abs(r[method]-r.actual))
        const margin=observations.map(r=>Math.min(100,Math.max(20,10*Math.ceil(1.15*r[method]/10)))-r.actual)
        rows.push([base,day,site,site===2&&day%2===0?'match':'normal',method,96,mean(err),Math.sqrt(mean(err.map(x=>x*x))),mean(margin.map(x=>Math.max(0,-x))),mean(margin.map(x=>Math.max(0,x)))].join(','))
      }
    })
  }
}
require('node:fs').writeFileSync(__dirname+'/etude.csv',rows.join('\n'))
console.log(rows.length-1,'mesures')
