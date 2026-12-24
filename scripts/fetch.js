'use strict'
const fs=require('node:fs'), {setTimeout:sleep}=require('node:timers/promises')
const merge=require('./merge')
const DAY=86400, path='data/leaderboard.json'
const config=require('../data/source.json')
function selectSource(source){
 if(source.handle!=='queue')return source
 for(const item of source.projects){
  const file='data/progress-'+item.handle+'.json'
  if(!fs.existsSync(file))return item
  const p=JSON.parse(fs.readFileSync(file))
  if(!p.nextDay||p.nextDay<=item.endDay)return item
  if(Object.keys(p.pending).length)throw Error('Review unresolved days for '+item.handle)
 }
 return source.projects.at(-1)
}
let nextRequest=0
function collector({handle,startDay,endDay},batch=null){
if(require.main===module)console.log('Project',handle,startDay,endDay)
if(!/^\w{1,15}$/.test(handle))throw Error('Invalid handle')
const extra={
 krakenpro:['(@krakenpro OR "krakenpro" OR "kraken pro")',/(?:^|[^\w@])(?:@?krakenpro|kraken\s+pro)\b/i],
 xstocksfi:['(@xStocksFi OR "xstocks")',/(?:^|[^\w@])(?:@xstocksfi|xstocks)\b/i],
 tydrohq:['(@tydrohq OR "tydro")',/(?:^|[^\w@])(?:@tydrohq|tydro)\b/i]
}[handle]
const ink=handle==='inkonchain'||!!extra
const state=extra?'data/progress-'+handle+'.json':ink?'data/progress-ink.json':'data/progress.json'
const terms=extra?extra[0]+' -filter:replies':ink?'(@inkonchain OR "ink l2" OR "ink chain" OR "inkonchain" OR $INK) -filter:replies':'@'+handle+' -filter:replies'
const mention=extra?extra[1]:ink?/(?:^|[^\w@])(?:@?inkonchain|\$ink|ink\s+(?:l2|chain))\b/i:new RegExp('(?:^|[^a-z0-9_@])@'+handle+'(?![a-z0-9_])','i')
const handles=['inkonchain','nadohq','tydrohq','krakenpro']
const midnight=()=>Math.floor(Date.now()/86400000)*DAY
const label=t=>new Date(t*1000).toISOString().slice(0,10)
function parseDay(s){
 const t=Date.parse(s+'T00:00:00Z')/1000
 if(!Number.isFinite(t)||label(t)!==s||t>=midnight())throw Error('Expected a completed UTC day YYYY-MM-DD')
 return t
}
function removedAccount(name,id){
 return /^(cfbenchmarks|bitsoarg)$/i.test(name)||['1062380472108568578','1483892062571302914'].includes(String(id))
}
function excludedCreator(name,id){
 if(removedAccount(name,id))return true
 return 'cpencoreteam deep_on_ink gelatonetwork tenet_network ethbeat_org vindicatedchidi inkcurrency optimism krakenfx velodromefi inkfndhq zerion chainlink pythnetwork tokenterminal owlto_finance znsconnect layer3xyz layerzero_core ethereumfndn xstocksfi aave wormhole orbiter_finance acrossprotocol rhinofi dune defillama vertex_protocol superboard_ superswapink hyperlane infinex cointelegraph concero_io bungeeexchange ink_networkteam ripple blockscout catoninkchain eth_daily otomate_trade inkscore nfts2me opensea superchaineco hatn_network routescan_io fortanetwork gt_protocol tread_fi miracletrade insilicotrading krakenfx_zh mangrove_ai krakenlistings payward ethena chaoslabs solvprotocol redstone_defi ether_fi kelpdao'.split(' ').includes(String(name).toLowerCase()) ||
 '1182591601593454592 1664019145715855362 1872241443139698688 1653572407364288513 843511366451380224 1413088055162978306 926361325 1044836083530452992 1399148563 1511770076738990082 1922932429620387840 895030804383969283 1530530365 1376553581508059144 1204315977720221696 2754844977 413828220 1393335143188762624 1395504028910424065 1529875152460193794 1914699395175432192 867100084248469505 1417845872436547587 2313584726 1438782829287116802 872454019402346496 1039449274344529920 1321585610654687241 1461399406620688390 1498723593470889984 1708276164073025536 1489737129546551296 1681540721684389888 2207129125 1656709850234077194 1491783252570357763 1051053836 1115938604788998145 1173358638 1272470397179564032 1294053547630362630 1370632070926536704 1390323555569524738 1437900694514806789 1440388115470827530 1448582611996135425 1452902430690136064 1575879004820631552 1617988046565134341 1637885519374721035 1686733020705787904 1696467632424181760 1707302676202229760 1873371144163655680 1895143178962919424 1946249424226959361 1995922496248578050 2003487591748997120 2014754466004647936 2021531859302133760 2032804349223776257 2075309168228007936 946213559213555712'.split(' ').includes(String(id))
}
function clean(p){
 if(p.isReply||p.isRetweet||p.isPromoted)return
 const {username,id:uid,avatar}=p.author||{},text=p.fullText||p.text||''
 if(!/^\w{1,15}$/.test(username||'')||handles.includes(username.toLowerCase()))return
 if(excludedCreator(username,uid)||!mention.test(text))return
 if(typeof p.id!=='string'||!/^\d+$/.test(p.id)||!Number.isFinite(Date.parse(p.createdAt)))throw Error('Invalid post ID or date')
 const metric=x=>Number.isSafeInteger(+x)&&+x>=0?+x:0
 return {id:p.id,createdAt:p.createdAt,author:{id:uid,username,avatar:avatar||''},fullText:text,likeCount:p.likeCount==null?undefined:metric(p.likeCount),viewCount:p.viewCount==null?undefined:metric(p.viewCount)}
}

async function search(query,cursor){
 const url=new URL('https://api.tweetapi.com/tw-v2/search')
 url.searchParams.set('query',query);url.searchParams.set('type','Latest')
 if(cursor)url.searchParams.set('cursor',cursor)
 for(let i=0;i<4;i++){
  if(Date.now()<nextRequest)await sleep(nextRequest-Date.now())
  nextRequest=Date.now()+6300
  const res=await fetch(url,{headers:{'X-API-Key':process.env.TWEETAPI_API_KEY},signal:AbortSignal.timeout(45000)})
  if(res.ok){
   const page=await res.json()
   if(!Array.isArray(page.data)||!page.pagination||!('nextCursor' in page.pagination))throw Error('Unexpected TweetAPI response')
   return page
  }
  if(![429,500,502,503,504].includes(res.status)||i===3)throw Error('TweetAPI HTTP '+res.status)
  const seconds=Math.max(10*2**i,Number(res.headers.get('retry-after'))||0)
  if(seconds>300)throw Error('Long retry delay, rerun later')
  await sleep(seconds*1000)
 }
}
async function recoverPage(request,query,cursor,stopAt,wait=sleep){
 for(let attempt=0;;attempt++){
  try{return await request(query,cursor)}
  catch(err){
   const delay=[120000,240000][attempt]
   if(!delay||Date.now()+delay>=stopAt||!['TweetAPI HTTP 503','TimeoutError'].includes(err.message)&&err.name!=='TimeoutError')throw err
   console.warn('::warning::Transient search outage. Retrying same page in '+delay/1000+'s')
   await wait(delay)
  }
 }
}
async function main(request=search,checkpoint=null,clock=Date.now){
 const db=JSON.parse(fs.readFileSync(path)), progress=!batch&&ink&&!fs.existsSync(state)?{pending:{}}:JSON.parse(fs.readFileSync(state))
 if(ink&&progress.terms!==terms){
  if(progress.nextDay&&progress.nextDay!==startDay)throw Error('Review previous Ink range before changing query')
  progress.pending={}
  progress.terms=terms
 }
 const manual=process.env.FETCH_DATE||'',limit=batch?.left??Number(process.env.PAGE_LIMIT||20)
 if(!Number.isInteger(limit)||limit<1||limit>600)throw Error('PAGE_LIMIT must be 1..600')
 const start=manual?parseDay(manual):progress.nextDay?Date.parse(progress.nextDay+"T00:00:00Z")/1000:parseDay(startDay)
 if(!Number.isFinite(start)||start<parseDay(startDay))throw Error('Earliest allowed day: '+startDay)
 const boundary=endDay?parseDay(endDay)+DAY:midnight()
 if(manual&&start>=boundary)throw Error('Outside configured interval')
 const end=manual?start+DAY:boundary
 if(start>=end){console.log('Interval already collected');return}
 if(!process.env.TWEETAPI_API_KEY&&request===search)throw Error('Missing Actions secret TWEETAPI_API_KEY')
 const incoming=[]
 let pages=0
 const stopAt=batch?.deadline??Date.now()+Number(process.env.BATCH_SECONDS||1200)*1000
 let interrupted=false,saved=0,nextSave=clock()+300000
 function save(){
 const rows=merge(db.data,incoming)
 db.data=rows
 incoming.length=0
 if(batch)batch.progress.set(handle,progress)
 const out={updatedAt:new Date().toISOString(),partial:batch?batch.partial():[...new Set([...Object.keys(progress.pending),...((progress.nextDay||startDay)<label(boundary)?[progress.nextDay||startDay]:[])])],data:rows}
 fs.writeFileSync(path,JSON.stringify(out,null,1)+'\n')
 fs.writeFileSync(state,JSON.stringify(progress,null,2)+'\n')
 console.log(pages,'pages;',rows.length,'unique posts. Pending days:',out.partial)
  saved=pages
  if(checkpoint)checkpoint()
 }

 const retained=db.data.filter(p=>!removedAccount(p.author?.username,p.author?.id))
 if(retained.length!==db.data.length){
  console.log('Removing excluded posts:',db.data.length-retained.length)
  db.data=retained
  save()
 }
 for(let t=start;t<end;t+=DAY){
  const day=label(t),query=terms+' since_time:'+t+' until_time:'+(t+DAY)
  let cursor=progress.pending[day]||'',seen=new Set()
  console.log('Collecting UTC',day)
  do{
   if(seen.has(cursor))throw Error('Repeated cursor, no changes saved')
   seen.add(cursor)

   let page
   try { page=await ((ink||batch)&&request===search?recoverPage(request,query,cursor,stopAt):request(query,cursor)) }
   catch (err) {
    if(!pages)throw err
    console.warn('::warning::Incomplete batch, retaining last good cursor: '+err.message)
    interrupted=true
    break
   }
   if(ink||batch)console.log(handle+' page',pages+1,'rows',page.data.length,'in UTC day',page.data.filter(p=>Date.parse(p.createdAt)>=t*1000&&Date.parse(p.createdAt)<(t+DAY)*1000).length,'has next',!!page.pagination.nextCursor)
   for(const raw of page.data){
    const p=clean(raw)
    if(p&&Date.parse(p.createdAt)>=t*1000&&Date.parse(p.createdAt)<(t+DAY)*1000)incoming.push(p)
   }
   pages++
   cursor=page.pagination.nextCursor||''
   if(ink||batch){
    const empty=progress.emptyPages??={}
    if(!cursor||page.data.length)delete empty[day]
    else if((empty[day]=(empty[day]||0)+1)>=3){
     console.log('Ending UTC day after three consecutive empty pages',day)
     delete empty[day]
     cursor=''
    }
   }
   if(cursor)progress.pending[day]=cursor
   else delete progress.pending[day]
   if(!manual)progress.nextDay=label(cursor?t:t+DAY)
   if(checkpoint&&clock()>=nextSave){
    save()
    nextSave=clock()+300000
   }
   if(!cursor||pages>=limit||Date.now()>=stopAt)break

  }while(cursor)
  if(!manual)progress.nextDay=label((interrupted||cursor)?t:t+DAY)
  if(interrupted||pages>=limit||Date.now()>=stopAt)break
 }
 if(pages>saved)save()
 if(batch){
  batch.left-=pages
  if(interrupted)batch.interrupted=true
 }
}
function commitBatch(){
 const {execFileSync}=require('node:child_process')
 const git=(...args)=>execFileSync('git',args,{encoding:'utf8'})
 git('add','--',path,state)
 if(!git('diff','--cached','--name-only').trim())return
 git('commit','-m','Save verified project posts and pagination progress')
 for(let attempt=0;attempt<3;attempt++){
  try { git('push','origin','HEAD:main'); break }
  catch(err){
   if(attempt===2||!/fetch first|non-fast-forward/.test(String(err.stderr)))throw err
   git('fetch','--no-tags','origin','refs/heads/main')
   const base=git('rev-parse','HEAD^').trim()
   if(git('diff','--name-only',base,'FETCH_HEAD','--',path,state,'data/source.json').trim())
    throw Error('Remote collection data changed; refusing to overwrite it')
   git('rebase','--onto','FETCH_HEAD',base)
  }
 }
 console.log('Checkpoint saved to main')
}
return {main,clean,state,commitBatch}
}
async function daily(request,now=Date.now()){
 const today=new Date(now).toISOString().slice(0,10)
 const endDay=new Date(now-DAY*1000).toISOString().slice(0,10)
 const batch={
  left:Number(process.env.PAGE_LIMIT||600), deadline:Date.now()+Number(process.env.BATCH_SECONDS||3600)*1000,
  progress:new Map(),
  partial(){
   const days=new Set()
   for(const p of this.progress.values()){
    if(p.nextDay<today)days.add(p.nextDay)
    for(const d of Object.keys(p.pending))days.add(d)
   }
   return [...days].sort()
  }
 }
 const jobs=config.projects.map(item=>{
  const job=collector({...item,endDay},batch)
  const p=JSON.parse(fs.readFileSync(job.state))
  if(!p.nextDay||!p.pending)throw Error('Missing progress for '+item.handle)
  batch.progress.set(item.handle,p)
  return {...job,handle:item.handle}
 })
 for(const job of jobs){
  if(batch.left<=0||Date.now()>=batch.deadline||batch.interrupted)break
  if(!process.env.FETCH_DATE&&batch.progress.get(job.handle).nextDay>=today)continue
  console.log('Daily collection',job.handle,'through',endDay)
  await job.main(request,process.env.SAVE_BATCHES==='yes'?job.commitBatch:null)
 }
 console.log('Remaining UTC days',batch.partial())
}
const active=config.handle==='daily'?{main:daily}:collector(selectSource(config))
if(require.main===module)active.main(undefined,active.commitBatch&&process.env.SAVE_BATCHES==='yes'?active.commitBatch:undefined).catch(e=>{console.error(e.message);process.exitCode=1})
module.exports=active
