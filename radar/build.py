from pathlib import Path
import datetime as dt, json,hashlib,re,statistics
root=Path('snapshot/data/nft')
def read(k):
 p=root/(k+'.json')
 return json.loads(p.read_text()) if p.exists() else {}
def date(t):return dt.datetime.fromtimestamp(t,dt.timezone.utc)
def label(t):return date(t).strftime('%d %b %Y %H:%M UTC')
def js(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'),allow_nan=False).replace('<',r'\u003c')
catalog=read('collections')
market=read('market')
holder_data=read('top-holders')
schedule=read('schedule')
now=max(x['time'] for x in market.values())
days=[date(now-86400*i).date().isoformat() for i in range(91)]
items=[];listings={};rates=[];points={}
for day in days[:34]:
 for key,row in read('floors/'+day).items():
  if row[1] and row[2]=='ETH':points.setdefault(row[0],[]).append(dict(time=int(key.split(':')[0]),token_unit=row[1]))
def recent(kind,code):
 a=[]
 for day in days[:2 if kind=='listings' else 91]:
  a.extend(read(f'{kind}/{day}/{code}').values())
  if len(a)>=200:break
 return sorted(a,key=lambda e:e['event_timestamp'],reverse=True)[:200]
def wallet(w):return isinstance(w,str) and re.fullmatch('0x[a-fA-F0-9]{40}',w)
launches=read('launches')
import time
verified=read('opensea-pages')
final=read('progress').get('finalized',0)
from collections import Counter
samples=read('launch-trades')
def activity(sample,first):
 at=sample.get('at',0)
 if at<now-3600:return
 deals={};pairs=set()
 for ts,contract,token,buyer,seller,tx,value in sample.get('rows',[]):
  if not ts or not max(first,at-86400)<=ts<=at or not wallet(buyer) or not wallet(seller) or not value or value<=0:continue
  buyer,seller=buyer.lower(),seller.lower()
  if buyer==seller or '0x'+'0'*40 in (buyer,seller) or not isinstance(tx,str) or not re.fullmatch('0x[a-fA-F0-9]{64}',tx):continue
  key=(contract,token,buyer,seller)
  pairs.add(key)
  deals[tx.lower(),key]=value
 counts=Counter();amount=Counter();seen=set()
 for (tx,(addr,token,buyer,seller)),v in deals.items():
  if (addr,token,seller,buyer) in pairs:continue
  amount[buyer]+=v
  if (tx,buyer) not in seen:
   seen.add((tx,buyer))
   counts[buyer]+=1
 if len(counts)<3 or len({tx for tx,b in seen})<3:return
 if max(counts.values())*2>sum(counts.values()) or max(amount.values())*2>sum(amount.values()):return
 return dict(buyers=len(counts),sales=len(seen),volume=sum(amount.values())/1e18)
fresh=[]
for slug,x in launches.items():
 if verified.get(slug,0)<time.time()-86400:continue
 if not now-259200<=x.get('first',0)<=now or slug not in catalog or not re.fullmatch('[a-zA-Z0-9_.-]+',slug):continue
 c=catalog[slug]
 t=market.get(slug,{}).get('total',{})
 if not t.get('sales') or not (t.get('floor_price') or 0)>0 or t.get('floor_price_symbol') not in ('ETH','WETH'):continue
 pulse=activity(samples.get(slug,{}),x['first'])
 if not pulse:continue
 fresh.append(dict(**pulse,slug=slug,name=re.sub(r"""[<>&"']""",'',c.get('name') or slug)[:65],minted=x['minted'],partial=x.get('next',0)<=final,first=x['first'],holders=t.get('num_owners'),floor=t.get('floor_price') if t.get('floor_price_symbol') in ('ETH','WETH') else None))
fresh.sort(key=lambda f:-f['first'])
def compare(code):
 state=read('state/'+code)
 sale=state.get('sale',{})
 hist=state.get('sale_history',{})
 end=sale.get('through',0)
 if now-end>86400:return None
 start=end-14*86400
 rows=[]
 for day in days[:17]:
  for e in read('sales/'+day+'/'+code).values():
   if start-86400<e['event_timestamp']<=end:rows.append(e)
 rows.sort(key=lambda e:e['event_timestamp'])
 oldest=min(sale.get('first',end),hist.get('oldest',end))
 if hist.get('complete'):oldest=0
 elif hist.get('cursor') and rows:oldest=min(oldest,rows[0]['event_timestamp'])
 if oldest>end-6*86400:return None
 last={}
 for e in rows:
  token=(str(e.get('contract')),e['token'])
  prev=last.get(token)
  if e.get('buyer')==e.get('seller'):e['flag']=True
  if prev and prev.get('buyer')==e.get('seller') and prev.get('seller')==e.get('buyer') and 0<e['event_timestamp']-prev['event_timestamp']<=86400 and prev.get('quantity')==e.get('quantity')==1:
   prev['flag']=e['flag']=True
  last[token]=e
 def calc(organic):
  counts=[0 if start+k*86400>=oldest else None for k in range(14)]
  buyers=set();volume=0
  for e in rows:
   if e['event_timestamp']<=start or (organic and e.get('flag')):continue
   k=13-(end-e['event_timestamp'])//86400
   if counts[k]!=None:counts[k]+=1
   if k>=11:
    if e.get('buyer'):buyers.add(e['buyer'])
    pay=e.get('payment') or {}
    if pay.get('symbol') in ('ETH','WETH'):volume+=float(pay['quantity'])/10**int(pay['decimals'])
  return dict(daily=counts,buy=len(buyers),v3=volume)
 return [calc(False),calc(True)]
for slug,m in market.items():
 st=schedule.get(slug,{})
 if not st.get('detailAt') or not st.get('active') or slug not in catalog:continue
 t=m['total']
 if t.get('volume_symbol') not in ('ETH','WETH'):continue
 c=catalog[slug];code=hashlib.sha256(json.dumps(slug).encode()).hexdigest()[:16]
 hist=[]
 for v in read('history/'+code).values():
  native=v.get('native') or {}
  if native.get('symbol') in ('ETH','WETH') and native.get('unit') is not None:
   hist.append(dict(time=v['time'],native=dict(unit=float(native['unit']))))
 prices=[]
 for f in read('floor-history/'+code).get('prices',[]):
  if not f.get('token_unit'):continue
  if f.get('usd_price') and float(f['token_unit'])>=0.01:rates.append((f['time'],float(f['usd_price'])/float(f['token_unit'])))
  if f['time']<=m['time']:prices.append(dict(time=f['time'],token_unit=float(f['token_unit'])))
 prices=sorted(prices+points.get(slug,[]),key=lambda v:v['time'])
 data=[]
 for e in recent('sales',code):
  p=e.get('payment') or {}
  if wallet(e.get('buyer')) and wallet(e.get('seller')) and p.get('symbol') in ('ETH','WETH') and p.get('quantity') and p.get('decimals')!=None:
   data.append(dict(event_timestamp=e['event_timestamp'],token=str(e['token']),quantity=e.get('quantity',1),buyer=e['buyer'],seller=e['seller'],payment=dict(quantity=p['quantity'],decimals=p['decimals'])))
 listings[slug]=[[e['event_timestamp'],e['maker'],str(e['token'])] for e in recent('listings',code) if wallet(e.get('maker'))]
 name=re.sub(r"""[<>&"'\x00-\x1f]""",'',c.get('name') or slug)[:80]
 pic=c.get('image') or ''
 if not re.fullmatch(r'https://[a-zA-Z0-9.-]+\.seadn\.io/[a-zA-Z0-9./_?=%&+-]+',pic):pic='https://proofofink.fun/favicon.ico'
 intervals={v['interval']:v for v in m['intervals']}
 sale=read('state/'+code).get('sale',{})
 incomplete=st.get('pending') or sale.get('first',now)>now-6*86400 or (len(data)==200 and data[-1]['event_timestamp']>now-6*86400)
 ref=[]
 for hours in (1,24,168,720):
  cutoff=m['time']-hours*3600
  pt=next((x for x in reversed(prices) if x['time']<=cutoff),None)
  ref.append(pt['token_unit'] if pt and cutoff-pt['time']<=min(hours*3600,86400) else None)
 ref.append(prices[0]['token_unit'] if prices and prices[0]['time']<m['time'] else None)
 prices=[x for x in prices if x['time']>=m['time']-30*86400]
 leader=holder_data.get(slug)
 if leader and (not wallet(leader.get('address')) or not isinstance(leader.get('quantity'),int) or leader['quantity']<=0 or leader.get('at',0)<now-10800):leader=None
 items.append(dict(holder=leader,floorRefs=ref,name=name,pic=pic,collection=slug,total=t,updated=label(m['time']),intervals=[intervals[w] for w in ('one_day','seven_day','thirty_day')],floor=dict(floor_prices=prices),history=dict(volume_history=hist),sales=data,more=bool(incomplete),trend=compare(code),asof=sale.get("through")))
items.sort(key=lambda b:b['intervals'][1]['volume'] or 0,reverse=True)
assert items and rates
rate=round(statistics.median([r for _,r in sorted(rates,reverse=True)[:5]]),2)
index={x['collection']:i for i,x in enumerate(items)}
posts={x['id']:x for x in json.loads(Path('radar/archive.json').read_text())}
for file in sorted((root/'mentions').glob('????-??-??.json')):
 for k,x in json.loads(file.read_text()).items():
  if not k.isdigit() or x['author'].lower() not in ('cruelhandeth','ottosuwen'):continue
  e=dict(u='OttoSuwen' if x['author'].lower()=='ottosuwen' else 'cruelhandeth',date=x['createdAt'],id=k,msg=x['text'],type='Reply' if x['reply'] else 'Post',collections=x['collections'])
  if x['via']=='parent' and x['parentId'].isdigit():e.update(parent=x['parentId'],source='View original post')
  posts[k]=e
events=[]
for e in posts.values():
 e['ids']=[index[s] for s in e.pop('collections') if s in index]
 if e['ids']:events.append(e)
events.sort(key=lambda e:e['date'],reverse=True)
values=dict(SNAP=js(dict(at=date(now).isoformat(),fresh=fresh,items=items,mentions=read('mentions/checkpoint')['until'])),EVENTS=js(events),LIST=js(listings),DATE=label(now),XDATE=label(read('mentions/checkpoint')['until']),COUNT=len(items),RATE=rate)
page=re.sub(r'__(SNAP|EVENTS|LIST|DATE|XDATE|COUNT|RATE)__',lambda m:str(values[m[1]]),Path('radar/page.html').read_text())
out=Path('_site/radar');out.mkdir(exist_ok=True,parents=True)
(out/'index.html').write_text(page)
(out/'version.json').write_text(js(dict(market=now,mentions=read('mentions/checkpoint')['until'])))
print('Radar',label(now),len(items),'collections',len(events),'mentions',rate,'USD per ETH')
