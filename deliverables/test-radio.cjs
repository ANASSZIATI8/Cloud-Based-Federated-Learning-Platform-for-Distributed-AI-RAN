const fs=require('node:fs'),assert=require('node:assert/strict')
const src=fs.readFileSync(__dirname+'/Atlas-AI-RAN.html','utf8')
const plan=new Function(src.slice(src.indexOf('function physicalPlan('),src.indexOf('function radioView('))+';return physicalPlan')()
let n=0
for(const e of [2,4,6])for(const forecast of [null,0,10,30,60,90,150])for(let a=0;a<=150;a+=.5){
 const r=plan(forecast,a,e)
 assert(Number.isInteger(r.blocks)&&r.blocks>=0&&r.blocks<=100)
 assert(Math.abs(a-r.served-r.avoidable-r.unavoidable)<1e-9)
 assert(Math.abs(r.served+r.spare-r.blocks*.18*e)<1e-9)
 assert(Math.abs(r.unavoidable-Math.max(0,a-e*18))<1e-9)
 if(forecast===null)assert.equal(r.avoidable,0)
 else assert.equal(r.blocks,Math.min(100,Math.ceil(forecast*1.15/(.18*e))))
 n++
}
console.log('PASS',n,'cas radio')
