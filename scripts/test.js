const config=require('../data/source.json')
Object.assign(config,{handle:'nadohq',startDay:'2025-11-18',endDay:'2026-12-20'})
const {main,clean}=require('./fetch'),fs=require('node:fs'),assert=require('node:assert/strict'),os=require('node:os')
const dir=fs.mkdtempSync(os.tmpdir()+'/ink-'),cwd=process.cwd()
async function test(){
 process.chdir(dir);fs.mkdirSync('data')
 const read=()=>JSON.parse(fs.readFileSync('data/leaderboard.json')).data
 fs.writeFileSync('data/leaderboard.json','{"data":[]}')
 fs.writeFileSync('data/progress.json','{"pending":{}}')
 delete process.env.FETCH_DATE;process.env.PAGE_LIMIT='1'
 const a={id:'1',author:{username:'tester'},fullText:'@NadoHQ $INK',createdAt:'2025-11-18T06:00:00Z',viewCount:123,likeCount:4}
 for(const fullText of ['Nado','@NadoHQ2','@nadohq_bot','abc@nadohq','@inkonchain $INK'])assert.equal(clean({...a,fullText}),undefined)
 for(const username of ['CFBenchmarks','BitsoArg'])assert.equal(clean({...a,author:{username}}),undefined)
 for(const id of ['1062380472108568578','1483892062571302914'])assert.equal(clean({...a,author:{username:'renamed',id}}),undefined)
 assert.ok(clean({...a,fullText:'Hi @NADOHQ!'}))
 await main(async(q)=>{assert.equal(q,'@nadohq -filter:replies since_time:'+Date.parse('2025-11-18')/1000+' until_time:'+Date.parse('2025-11-19')/1000);return ({data:[a,a,{...a,id:'2',isReply:true}],pagination:{nextCursor:'abc'}})})
 assert.equal(read().length,1)
 await main(async(q,c)=>{assert.equal(c,'abc');return {data:[{...a,id:'3'}],pagination:{nextCursor:null}}})
 assert.equal(JSON.parse(fs.readFileSync('data/progress.json')).nextDay,'2025-11-19')
 process.env.FETCH_DATE='2025-11-17'
 await assert.rejects(main(async()=>{}),/Earliest/)
 process.env.FETCH_DATE='2025-11-18'
 await main(async()=>({data:[{...a,viewCount:222}],pagination:{nextCursor:null}}))
 assert.equal(read().length,2);assert.equal(read()[0].viewCount,222)
 await assert.rejects(main(async()=>{throw Error('API offline')}))
 assert.equal(read().length,2)
 const merge=require('./merge')
 const updated=merge([a,a],[{...a,likeCount:8,viewCount:undefined}])
 assert.equal(updated.length,1)
 assert.equal(updated[0].viewCount,123)
 assert.equal(updated[0].likeCount,8)
 const {endDay}=require('../data/source.json'); if(endDay){process.env.FETCH_DATE=new Date(Date.parse(endDay)+86400000).toISOString().slice(0,10);await assert.rejects(main(async()=>{}),/Outside|Expected a completed UTC day/)}
 delete process.env.FETCH_DATE
 process.env.PAGE_LIMIT='3'
 await main(async(q,c)=>{if(c)throw Error('temporary');return {data:[{...a,id:'7',createdAt:'2025-11-19T10:00:00Z'}],pagination:{nextCursor:'resume'}}})
 const checkpoint=JSON.parse(fs.readFileSync('data/progress.json'))
 assert.equal(checkpoint.nextDay,'2025-11-19')
 assert.equal(checkpoint.pending['2025-11-19'],'resume')
 assert.equal(read().length,3)
 let now=0
 const saves=[]
 process.env.PAGE_LIMIT='2'
 await main(async(q,c)=>{
  now+=301000
  return {data:[{...a,id:c==='resume'?'8':'9',createdAt:'2025-11-19T12:00:00Z'}],pagination:{nextCursor:c==='resume'?'last':null}}
 },()=>saves.push([read().length,JSON.parse(fs.readFileSync('data/progress.json')).nextDay]),()=>now)
 assert.deepEqual(saves,[[4,'2025-11-19'],[5,'2025-11-20']])
 Object.assign(config,{handle:'inkonchain',startDay:'2024-10-24'})
 delete require.cache[require.resolve('./fetch')]
 const ink=require('./fetch')
 for(const fullText of ['@InkOnChain','Ink L2','INK chain','inkonchain','$INK','$ink!'])assert.ok(ink.clean({...a,fullText}))
 for(const fullText of ['@inkonchain2','ink','pink chain','ink L23','$INKY'])assert.equal(ink.clean({...a,fullText}),undefined)
 process.env.PAGE_LIMIT='1'
 await ink.main(async q=>{
  assert.ok(q.startsWith('(@inkonchain OR "ink l2" OR "ink chain" OR "inkonchain" OR $INK) -filter:replies since_time:'+Date.parse('2024-10-24')/1000+' '))
  return {data:[{...a,id:'10',fullText:'ink L2',createdAt:'2024-10-24T00:00:00Z'}],pagination:{nextCursor:null}}
 })
 assert.equal(read().length,6)
 assert.equal(JSON.parse(fs.readFileSync('data/progress-ink.json')).nextDay,'2024-10-25')
 assert.equal(JSON.parse(fs.readFileSync('data/progress.json')).nextDay,'2025-11-20')
 const blank=async(q,c)=>({data:[],pagination:{nextCursor:c+'x'}})
 await ink.main(blank)
 await ink.main(async()=>({data:[{...a,id:'11',fullText:'$INK',createdAt:'2024-10-25T10:00:00Z'}],pagination:{nextCursor:'next'}}))
 await ink.main(blank)
 await ink.main(blank)
 const inkDay=()=>JSON.parse(fs.readFileSync('data/progress-ink.json')).nextDay
 assert.equal(inkDay(),'2024-10-25')
 await assert.rejects(ink.main(async()=>{throw Error('503')}))
 assert.equal(inkDay(),'2024-10-25')
 await ink.main(blank)
 assert.equal(inkDay(),'2024-10-26')
 assert.equal(read().length,7)
 console.log('OK')
}
test().finally(()=>{process.chdir(cwd);fs.rmSync(dir,{recursive:true})})
