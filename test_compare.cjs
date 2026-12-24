const compare=require('./assess.js'),assert=require('node:assert/strict'),test=require('node:test'),fs=require('node:fs')
const views=JSON.parse(fs.readFileSync('index.html','utf8').split('const reports=')[1].split(';\n')[0])
for(const view of views.filter(v=>v.work)){
 test('browser matches Python on all rows for SN'+view.netuid,()=>{
  const result=compare(require('./cases/sn'+view.netuid+'.json'))
  const {work,source,...baseline}=view
  assert.deepEqual({...result,source},view.work?{...baseline,source}:view)
 })
}
const input={netuid:1,start:1,end:3,before:[[0,'A',0],[1,'B',1]],after:[[0,'A',2],[1,'B',1]],scores:[[0,1],[1,.5]]}
test('re-registration and normalization',()=>{
 const v=compare(input)
 assert.deepEqual(v.stale,[0])
 assert.equal(v.rows[1].units,32768)
 assert.equal(v.retained_units,65535)
 assert.equal(compare({...input,scores:[[0,1],[1,2.5/65535]]}).rows[1].units,2)
})
test('tiny stale score still blocks release',()=>{
 const v=compare({...input,scores:[[0,1e-12],[1,1]]})
 assert.equal(v.status,'HOLD');assert.equal(v.exposed,0)
})
test('fail closed for invalid or ambiguous data',()=>{
 for(const scores of [[[0,0]],[[0,-1]],[[0,1],[0,1]],[[2,1]],[[1,Infinity]],[[0,true]]])assert.throws(()=>compare({...input,scores}))
 for(const after of [[],[[1,'A',1],[1,'B',0]],[[0,'A',1],[1,'A',0]],[[0,'A',4]]])assert.throws(()=>compare({...input,after}))
})
