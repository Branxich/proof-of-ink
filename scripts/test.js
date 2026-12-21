const {main}=require('./fetch'),fs=require('node:fs'),assert=require('node:assert/strict'),os=require('node:os')
const dir=fs.mkdtempSync(os.tmpdir()+'/ink-'),cwd=process.cwd()
async function test(){
 process.chdir(dir);fs.mkdirSync('data')
 const read=()=>JSON.parse(fs.readFileSync('data/leaderboard.json')).data
 fs.writeFileSync('data/leaderboard.json','{"data":[]}')
 fs.writeFileSync('data/progress.json','{"pending":{}}')
 process.env.FETCH_DATE='2025-01-01';process.env.PAGE_LIMIT='1'
 const a={id:'1',author:{username:'tester'},fullText:'@NadoHQ $INK',createdAt:'2025-01-01T06:00:00Z',viewCount:123,likeCount:4}
 await main(async()=>({data:[a,a,{...a,id:'2',isReply:true}],pagination:{nextCursor:'abc'}}))
 assert.equal(read().length,1)
 await main(async(q,c)=>{assert.equal(c,'abc');return {data:[{...a,id:'3'}],pagination:{nextCursor:null}}})
 await main(async()=>({data:[{...a,viewCount:222}],pagination:{nextCursor:null}}))
 assert.equal(read().length,2);assert.equal(read()[0].viewCount,222)
 await assert.rejects(main(async()=>{throw Error('API offline')}))
 assert.equal(read().length,2)
 console.log('OK')
}
test().finally(()=>{process.chdir(cwd);fs.rmSync(dir,{recursive:true})})
