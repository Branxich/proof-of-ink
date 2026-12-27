import threading,concurrent.futures as futures
import os,time,json,pathlib,urllib.request as http,urllib.error as err,urllib.parse as url,datetime as dt,hashlib,re
root=pathlib.Path('snapshot/data/nft')
def read(name,default):
    f=root/name
    return json.loads(f.read_text()) if f.exists() else default
def save(name,obj):
    f=root/name
    f.parent.mkdir(parents=True,exist_ok=True)
    temp=f.with_suffix('.tmp')
    temp.write_text(json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n')
    temp.replace(f)
now=int(time.time())
stamp=dt.datetime.fromtimestamp(now,dt.timezone.utc).isoformat()
p=read('progress.json',{})
key=os.environ.get('OPENSEA_API_KEY','').strip()
if not key:raise SystemExit('Missing OPENSEA_API_KEY')
class NoRedirect(http.HTTPRedirectHandler):
    def redirect_request(self,*args):return None
client=http.build_opener(NoRedirect())
last=0
limits={}
calls=0
lock=threading.Lock()
stop=threading.Event()
started=time.monotonic()
def budget():
    return not stop.is_set() and calls<500 and time.monotonic()-started<515
def sea(path,**params):
    global last,calls
    req=http.Request('https://api.opensea.io/api/v2/'+path+'?'+url.urlencode(params),headers={'X-API-KEY':key,'Accept':'application/json','User-Agent':'ProofOfInk/1.0 (+https://proofofink.fun/)'})
    for attempt in range(3):
        with lock:
            if not budget():return None
            time.sleep(max(0,.68+last-time.monotonic()))
            last=time.monotonic()
            calls+=1
        try:
            with client.open(req,timeout=16) as res:
                for k,v in res.headers.items():
                    if 'ratelimit' in k.lower().replace('-','') and re.fullmatch('[0-9. ,;/=a-zA-Z-]{1,100}',v):
                        limits[k.lower()]=v
                return json.load(res)
        except err.HTTPError as ex:
            print('RADAR OpenSea HTTP',ex.code)
            if ex.code in (401,402,403,429):
                stop.set()
                return None
            if ex.code<500:return None
        except (err.URLError,TimeoutError,ValueError):pass
        if attempt<2:time.sleep(3*2**attempt)
    return None
def rpc(host,method,params):
    req=http.Request(host,data=json.dumps(dict(jsonrpc='2.0',id=1,method=method,params=params)).encode(),headers={'Content-Type':'application/json','User-Agent':'ProofOfInk/1.0'})
    with client.open(req,timeout=14) as res:
        obj=json.load(res)
        if 'result' not in obj or obj['result'] is None:raise ValueError()
        return obj['result']
hosts=[h for h in [os.getenv('INK_RPC_URL','').strip(),'https://rpc-gel.inkonchain.com','https://rpc-qnd.inkonchain.com'] if h.startswith('https://')]
topic='0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
def chain():
    for host in hosts:
        try:
            if int(rpc(host,'eth_chainId',[]),16)!=57073:continue
            head=int(rpc(host,'eth_blockNumber',[]),16)
            final=int(rpc(host,'eth_getBlockByNumber',['finalized',False])['number'],16)
            if not 0<final<=head:continue
            p.update(chainId=57073,head=head,finalized=final,rpcAt=stamp)
            print('RADAR Ink',head,final)
            return host
        except Exception:continue
    print('::warning::Ink RPC unavailable')
catalog=read('collections.json',{})
def collect_page(order,cursor=None):
    args=dict(chain='ink',limit=100,order_by=order)
    if cursor:args['next']=cursor
    res=sea('collections',**args)
    if not res or not isinstance(res.get('collections'),list):return None,[]
    names=[]
    for c in res['collections']:
        addresses=[z['address'].lower() for z in c.get('contracts',[]) if z.get('chain')=='ink' and re.fullmatch('0x[a-fA-F0-9]{40}',z.get('address',''))]
        slug=c.get('collection','')
        if not addresses or not re.fullmatch('[a-zA-Z0-9_.-]+',slug) or slug in ('.','..'):continue
        catalog[slug]=dict(name=c.get('name'),image=c.get('image_url'),contracts=addresses,firstSeen=catalog.get(slug,{}).get('firstSeen',stamp))
        names.append(slug)
    return res,names

def discover():
    old=set(catalog)
    front,new=collect_page('created_date')
    if p.get('catalogCompleteAt',0)<=now-86400:
        for _ in range(10):
            cursor=p.get('next')
            res=collect_page('created_date',cursor)[0] if cursor else front
            if not res:break
            if cursor and res.get('next')==cursor:break
            p['next']=res.get('next')
            if not p['next']:
                p['catalogCompleteAt']=now
                break
    first,ranking=collect_page('seven_day_volume')
    if front:p["newest"]=new
    if first and first.get('next'):
        second,more=collect_page('seven_day_volume',first['next'])
        ranking.extend(more)
    if ranking:
        p['ranking']=list(dict.fromkeys(ranking+p.get('ranking',[])))[:200]
    hot,daily=collect_page('one_day_volume')
    if hot:p['daily']=daily
    p['collections']=len(catalog)
    save('collections.json',catalog)
    save('progress.json',p)
    print('RADAR catalog',len(catalog),'ranked',len(ranking),'daily',len(daily),'new page',len(new),flush=True)
    return [k for k in new if k not in old]

def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:32]
def pathid(slug):
    return digest(slug)[:16]
def day(t):
    return dt.datetime.fromtimestamp(t,dt.timezone.utc).date().isoformat()
def merge(name,changes):
    if changes:
        data=read(name,{})
        data.update(changes)
        save(name,data)
def transfers(host):
    if not host:return
    tip=p['finalized']
    addresses=sorted({a for group in p.get('tracked',{}).values() for a in group})
    if not addresses:return
    start=p.get('nextBlock',tip-1999)
    for _ in range(8):
        if start>tip or not budget():break
        stop=min(tip,start+1999)
        valid=False
        for node in dict.fromkeys([host]+hosts):
            try:
                if time.monotonic()-started>565:return
                if node!=host and int(rpc(node,'eth_chainId',[]),16)!=57073:continue
                logs=[]
                for pos in range(0,len(addresses),70):
                    if time.monotonic()-started>565:return
                    chunk=rpc(node,'eth_getLogs',[dict(fromBlock=hex(start),toBlock=hex(stop),address=addresses[pos:pos+70],topics=[topic])])
                    if not isinstance(chunk,list) or len(chunk)>=10000:raise ValueError()
                    logs.extend(chunk)
                rows={}
                for log in logs:
                    topics=log['topics']
                    if len(topics)!=4 or topics[0].lower()!=topic:continue
                    block=int(log['blockNumber'],16)
                    addr=log['address'].lower()
                    if addr not in addresses or not start<=block<=stop or log.get('removed'):raise ValueError()
                    rows[log['transactionHash']+':'+str(int(log['logIndex'],16))]=[block,addr,'0x'+topics[1][-40:],'0x'+topics[2][-40:],str(int(topics[3],16))]
                valid=True
                break
            except Exception:continue
        if not valid:
            print('::warning::RPC logs unavailable, keeping block',start)
            p['nextBlock']=start
            break
        merge('transfers/'+str(start//20000)+'.json',rows)
        p.setdefault('firstBlock',start)
        p['nextBlock']=stop+1
        p['transferLogs']=p.get('transferLogs',0)+len(rows)
        print('RADAR blocks',start,stop,'ERC721 logs',len(rows))
        start=stop+1
        save('progress.json',p)
        time.sleep(.6)
def events(slug,kind,history=False):
    code=pathid(slug)
    state='state/'+code+'.json'
    st=read(state,{'slug':slug})
    field=kind+('_history' if history else '')
    w=st.get(field,{})
    if w.get('complete'):return
    if history:
        if 'first' not in st.get(kind,{}):return
        before=st[kind]['first']+1
        after=0
    else:
        before=w.get('until',now)
        after=w.get('since',before-86400)
    args=dict(event_type=kind,limit=200,before=before)
    if after:args['after']=max(0,after-1)
    if w.get('cursor'):args['next']=w['cursor']
    res=sea('events/collection/'+url.quote(slug,safe=''),**args)
    if not res or not isinstance(res.get('asset_events'),list):
        print('::warning::Events not advanced',slug,field)
        return
    pages={}
    for e in res['asset_events']:
        token=e.get('nft') or e.get('asset') or {}
        if token.get('chain','ink')!='ink' or e.get('chain','ink')!='ink':continue
        contract=token.get('contract')
        if contract and isinstance(contract,str) and contract.lower() not in (catalog.get(slug,{}).get('contracts') or p['tracked'][slug]):continue
        row={k:e.get(k) for k in ('event_timestamp','transaction','from_address','to_address','order_hash','buyer','seller','maker','quantity','expiration_date','payment') if e.get(k)!=None}
        row.update(token=token.get('identifier'),contract=contract,slug=slug)
        if row['token'] is None or not row.get('event_timestamp'):
            print('::warning::Unexpected event schema; keeping cursor',slug,kind)
            return None
        ident=digest([slug,kind,row.get('transaction'),row.get('order_hash'),row['token'],contract,row['event_timestamp'],row.get('buyer'),row.get('seller'),row.get('maker'),row.get('quantity')])
        pages.setdefault(day(row['event_timestamp']),{})[ident]=row
    for d,items in pages.items():merge(('ownership-events' if kind=='transfer' else kind+'s')+'/'+d+'/'+code+'.json',items)
    cursor=res.get('next')
    if cursor and cursor==w.get('cursor'):raise SystemExit('Repeated event cursor')
    if history and pages:
        w['oldest']=min(w.get('oldest',now),min(e['event_timestamp'] for group in pages.values() for e in group.values()))
    w.update(until=before,since=after,cursor=cursor,updatedAt=stamp)
    if not history:w.setdefault('first',after)
    if not cursor:
        if history:w['complete']=True
        else:
            w.pop('until')
            w['since']=before-300
            w['through']=before
    st[field]=w
    save(state,st)
    return len(res['asset_events'])
def stats(slug,overview):
    code=pathid(slug)
    path='collections/'+url.quote(slug,safe='')
    fresh=slug not in overview
    res=sea(path+'/stats',**({'volume_timeframe':'one_year'} if fresh or now//86400!=overview.get(slug,{}).get('time',0)//86400 else {}))
    if not res or not res.get('total'):return
    if res.get('volume_history'):merge('history/'+code+'.json',{str(x['time']):x for x in res['volume_history']})
    t=res['total']
    item=dict(slug=slug,time=now,total=t,intervals=res.get('intervals',[]))
    overview[slug]=item
    if t.get('sales') or t.get('floor_price') is not None:
        with lock:
            points[str(now)+':'+code]=[slug,t.get('floor_price'),t.get('floor_price_symbol'),t.get('num_owners'),t.get('num_listings')]
    return item
def floor_history(slug):
    code=pathid(slug)
    path='collections/'+url.quote(slug,safe='')
    fn='floor-history/'+code+'.json'
    if not (root/fn).exists() and budget():
        f=sea(path+'/floor_prices',timeframe='one_year',resolution=365)
        if f and f.get('floor_prices'):save(fn,dict(slug=slug,prices=f['floor_prices']))
points={}
def count(item,window):
    return next((x.get('sales',0) or 0 for x in item.get('intervals',[]) if x.get('interval')==window),0)
def active(item):
    return bool(count(item,'thirty_day') or count(item,'seven_day') or count(item,'one_day'))
def cadence(item,rank,hot):
    if not active(item):return 86400
    if rank<=50 or hot:return 900
    if rank<=200:return 3600
    return 21600
def jobplan(overview,status,new):
    ranks={s:i+1 for i,s in enumerate(p.get('ranking',[]))}
    daily=set(p.get('daily',[]))
    queue=[[],[],[],[],[]]
    for s in set(catalog)|set(p.get('tracked',{})):
        item=overview.get(s,{})
        r=ranks.get(s,10**9)
        state=status.get(s,{})
        promoted=s in daily and (not item or not active(item) or r>200 and count(item,'one_day')>0)
        seconds=cadence(item,r,promoted)
        last=state.get('last',item.get('time',0))
        if s in daily and not state.get('inDaily') and not active(item):last=0
        due=last+seconds
        if s in daily and not state.get('inDaily') and not active(item):due=0
        if state.get('pending'):due=0
        if due>now and not (s in ranks and not state and active(item)):continue
        tier=0 if r<=50 or promoted else 1 if r<=200 else 2 if active(item) else 3 if s in new else 4
        if item and not active(item) and s not in daily:tier=4
        queue[tier].append((last,r,s))
    for q in queue:q.sort(reverse=True)
    result=[]
    # Reserve turns even for cold discovery when hot queues are long.
    while any(queue):
        for i,n in [(0,14),(1,7),(2,3),(3,2),(4,5)]:
            for _ in range(min(n,len(queue[i]))):result.append(queue[i].pop()[2])
    return result

def mint_quantity(log):
    ts=log['topics']
    zero='0x'+'0'*64
    if len(ts)!=4:return 0
    if ts[0]==topic:return int(ts[1]==zero and ts[2]!=zero)
    if ts[2]!=zero or ts[3]==zero:return 0
    data=bytes.fromhex(log['data'][2:])
    def word(i):
        if i+32>len(data):raise ValueError()
        return int.from_bytes(data[i:i+32],'big')
    if ts[0]==single:return word(32)
    if ts[0]!=batch:return 0
    offset=word(32)
    n=word(offset)
    if n>len(data)//32:raise ValueError()
    return sum(word(offset+32*(k+1)) for k in range(n))
single='0xc3d58168c5ae7397731d063d5bbf3d657854427343f4c083240f7aacaa2d0f62'
batch='0x4a39dc06d4c0dbc64b70af90fd698a233a518aa5d07e595d983b8c0526c8f7fb'
def launches(host):
    if not host:return
    db=read('launches.json',{})
    tip=p['finalized']
    def call(method,args):
        if time.monotonic()-started>485:raise TimeoutError()
        for node in dict.fromkeys([host]+hosts):
            try:
                if node!=host and int(rpc(node,'eth_chainId',[]),16)!=57073:continue
                return rpc(node,method,args)
            except Exception as exc:last_error=exc
        raise last_error
    def timestamp(n):return int(call('eth_getBlockByNumber',[hex(n),False])['timestamp'],16)
    try:
        cutoff=now-72*3600
        lo,hi=0,tip
        while lo+1<hi:
            mid=(lo+hi)//2
            if timestamp(mid)<cutoff:lo=mid
            else:hi=mid
        def check(s):
            addrs=catalog[s]['contracts']
            old=db.get(s,{})
            if old.get('contracts')==addrs and old.get('old'):return
            if old.get('contracts')==addrs and old.get('next',0)>lo:
                return s,old
            for a in addrs:
                code=call('eth_getCode',[a,hex(lo)])
                if not isinstance(code,str) or not code.startswith('0x'):raise ValueError()
                if code!='0x':
                    db[s]=dict(old=True,contracts=addrs)
                    return
            return s,dict(contracts=addrs,next=lo+1,minted=0)
        candidates=list(dict.fromkeys(p.get('newest',[])+[s for s,v in db.items() if not v.get('old') and s in catalog]))
        def scan(s):
            try:
                result=check(s)
                if not result:return
                _,v=result
                db[s]=v
                if v['next']>tip:return
                if not v.get('first') and not v.get('located'):
                    def exists(n):
                        for a in v['contracts']:
                            code=call('eth_getCode',[a,hex(n)])
                            if not re.fullmatch(r'0x[0-9a-fA-F]*',code):raise ValueError()
                            if code!='0x':return True
                        return False
                    left,right=v['next']-1,tip
                    if not exists(right):return
                    while right-left>800:
                        mid=(right+left)//2
                        if exists(mid):right=mid
                        else:left=mid
                    v.update(next=left+1,located=True)
                for _ in range(160):
                    start=v['next']
                    if start>tip:break
                    end=min(start+999,tip)
                    address=v['contracts'][0] if len(v['contracts'])==1 else v['contracts']
                    logs=call('eth_getLogs',[dict(fromBlock=hex(start),toBlock=hex(end),address=address)])
                    if not isinstance(logs,list) or len(logs)>=10000:raise ValueError()
                    work=v.copy()
                    for log in sorted(logs,key=lambda x:int(x['blockNumber'],16)):
                        n=mint_quantity(log)
                        if not n or log.get('removed'):continue
                        height=int(log['blockNumber'],16)
                        if not start<=height<=end or log['address'].lower() not in v['contracts']:raise ValueError()
                        if not work.get('first'):
                            work.update(first=timestamp(height),block=height,tx=log['transactionHash'])
                        work['minted']+=n
                    work['next']=end+1
                    db[s]=v=work
                    if not v.get('first') and _>=2:break
                    if _>=5:break
                if v['next']>tip:v['caughtUp']=True
            except Exception as exc:
                if not isinstance(exc,TimeoutError):print('Mint scan retry',type(exc).__name__,getattr(exc,'code',''))
        with futures.ThreadPoolExecutor(max_workers=4) as pool:
            for k in range(0,len(candidates),12):
                list(pool.map(scan,candidates[k:k+12]))
                save('launches.json',db)
        print('RADAR verified launches',sum(bool(x.get('first')) for x in db.values()))
    except Exception as e:print('::warning::Mint scan paused',type(e).__name__)
    finally:save('launches.json',db)

def verify_pages():
    verified=read('opensea-pages.json',{})
    recent=[s for s,v in read('launches.json',{}).items() if now-259200<=v.get('first',0)<=now and re.fullmatch('[a-zA-Z0-9_.-]+',s) and s not in ('.','..')]
    def check_page(slug):
        if verified.get(slug,0)>now-21600 or time.monotonic()-started>560:return
        link='https://opensea.io/collection/'+slug
        try:
            req=http.Request(link,headers={'Accept':'text/html','User-Agent':'ProofOfInk/1.0 (+https://proofofink.fun/)'})
            with client.open(req,timeout=9) as res:
                if res.status!=200:return
                html=res.read(512000).decode('utf8','ignore')
            if ('<link rel="canonical" href="'+link+'"') in html and 'Collection | OpenSea' in html:
                verified[slug]=now
            elif '<link rel="canonical"' in html or 'Page not found' in html:
                verified.pop(slug,None)
        except err.HTTPError as e:
            if e.code in (404,410):verified.pop(slug,None)
        except Exception:pass
    with futures.ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(check_page,recent))
    save('opensea-pages.json',{s:t for s,t in verified.items() if t>now-86400})
    print('RADAR verified OpenSea pages',sum(verified.get(s,0)>now-86400 for s in recent))
def main():
    host=chain()
    overview=read('market.json',{})
    status=read('schedule.json',{})
    changed=set()
    def update(s):
        item=stats(s,overview)
        if not item:
            if budget():status.setdefault(s,{})['last']=now
            return
        changed.add(s)
        st=status.setdefault(s,{})
        st.update(last=now,active=active(item),inDaily=s in p.get('daily',[]))
        if not active(item) and not st.get('pending'):return
        st['pending']=True
        for kind in ['sale','listing']:
            if not budget() or events(s,kind) is None:return
        detail=read('state/'+pathid(s)+'.json',{})
        st.update(detailAt=now,pending=any(detail[k].get('cursor') for k in ['sale','listing']))
    def backfill(s):
        st=status[s]
        floor_history(s)
        state=read('state/'+pathid(s)+'.json',{})
        if now-st.get('transferAt',0)>=3600 or state.get('transfer',{}).get('cursor'):
            if budget() and events(s,'transfer') is not None:st['transferAt']=now
        for kind in ('sale','listing','transfer'):
            if budget():events(s,kind,True)
        if budget():st['historyAt']=now
    def run(pool,func,names,cap):
        for n in range(0,len(names),5):
            if not budget() or calls>=cap:return
            list(pool.map(func,names[n:n+5]))
    try:
        new=discover()
        for s,st in status.items():
            if s not in p.get('daily',[]):st['inDaily']=False
        scan=futures.ThreadPoolExecutor(max_workers=1)
        task=scan.submit(launches,host)
        jobs=jobplan(overview,status,set(new))
        print('RADAR queued',len(jobs),flush=True)
        initial=not status
        with futures.ThreadPoolExecutor(max_workers=5) as pool:
            # Fetch an independent, recent sample even while historic cursors are pending.
            samples=read('launch-trades.json',{})
            eligible=[s for s,v in read('launches.json',{}).items() if s in catalog and now-259200<=v.get('first',0)<=now]
            eligible.sort(key=lambda s:samples.get(s,{}).get('at',0))
            def pulse(s):
                item=stats(s,overview)
                if not item:return
                total=item['total']
                if not total.get('sales') or not total.get('floor_price'):
                    samples[s]=dict(at=now,rows=[])
                    return
                result=sea('events/collection/'+url.quote(s,safe=''),event_type='sale',after=now-86401,before=now,limit=200)
                if not result or not isinstance(result.get('asset_events'),list):return
                rows=[]
                for e in result['asset_events']:
                    nft=e.get('nft') or e.get('asset') or {}
                    contract=str(nft.get('contract') or '').lower()
                    if contract not in catalog[s]['contracts'] or nft.get('identifier') is None:continue
                    pay=e.get('payment') or {}
                    if pay.get('symbol') not in ('ETH','WETH') or not str(pay.get('quantity','')).isdigit() or not pay.get('quantity'):continue
                    rows.append([e.get('event_timestamp'),contract,str(nft['identifier']),e.get('buyer'),e.get('seller'),e.get('transaction'),int(pay['quantity'])])
                samples[s]=dict(at=now,rows=rows)
            run(pool,pulse,eligible,130)
            save('launch-trades.json',{s:samples[s] for s in eligible if s in samples})
            holders=read('top-holders.json',{})
            first_pass=not holders
            run(pool,update,jobs,135 if initial else (190 if first_pass else 270))
            def holder(slug):
                result=sea('collections/'+url.quote(slug,safe='')+'/holders',limit=20,sort_direction='desc')
                if not result or not isinstance(result.get('holders'),list):return
                candidates=[]
                for row in result['holders']:
                    w=str(row.get('address','')).lower()
                    if not re.fullmatch('0x[a-f0-9]{40}',w) or int(w,16) in (0,57005):continue
                    n=row.get('quantity')
                    if str(n).isdigit() and int(n)>0:candidates.append((int(n),w))
                if candidates:
                    quantity,address=max(candidates)
                    holders[slug]=dict(address=address,quantity=quantity,at=int(time.time()))
                else:holders.pop(slug,None)
            ranked=[s for s,v in status.items() if v.get('active') and v.get('detailAt')]
            ranks={s:k for k,s in enumerate(p.get('ranking',[]))}
            ranked.sort(key=lambda s:(holders.get(s,{}).get('at',0),ranks.get(s,9999)))
            run(pool,holder,ranked,465 if first_pass else min(345,calls+70))
            save('top-holders.json',holders)
            print('RADAR holder coverage',sum(s in holders for s in ranked),len(ranked))
            def history14(s):
                if budget():events(s,'sale',True)
            def needed(s):
                st=read('state/'+pathid(s)+'.json',{})
                h=st.get('sale_history',{})
                return 'first' in st.get('sale',{}) and not h.get('complete') and h.get('oldest',now)>now-14*86400
            active_slugs=[s for s in status if status[s].get('active')]
            for _ in range(3):
                todo=sorted(filter(needed,active_slugs),key=lambda s:read('state/'+pathid(s)+'.json',{}).get('sale_history',{}).get('updatedAt',''))
                if not todo or calls>=383:break
                run(pool,history14,todo,383)
            eligible=sorted([s for s,st in status.items() if st.get('detailAt') and st.get('active')],key=lambda s:(status[s].get('historyAt',0),s))
            run(pool,backfill,eligible,185 if initial else 421)
            for slug,v in sorted(read('launches.json',{}).items(),key=lambda x:-x[1].get('first',0)):
                if v.get('first',0)>=now-259200 and budget() and calls<455 and slug not in changed:
                    if stats(slug,overview):changed.add(slug)
            remaining=[s for s in jobs if s not in changed and status.get(s,{}).get('last')!=now]
            run(pool,update,remaining,190 if initial else 475)
        task.result()
        scan.shutdown()
        verify_pages()
        for s,v in read('launches.json',{}).items():
            if v.get('first',0)>=now-259200 and budget() and s not in changed:stats(s,overview)
        tracked=p.setdefault('tracked',{})
        for s,st in status.items():
            if st.get('detailAt') and s in catalog:tracked[s]=catalog[s]['contracts']
        if host and not stop.is_set():transfers(host)
    finally:
        save('market.json',overview)
        save('schedule.json',status)
        merge('floors/'+day(now)+'.json',points)
        p.update(updatedAt=stamp,rateHeaders=limits,requests=calls,summary=dict(stats=len(overview),updated=len(changed),
            detailed=sum('detailAt' in x for x in status.values()),pending=sum(bool(x.get('pending')) for x in status.values()),
            histories=sum('historyAt' in x for x in status.values()),active=sum(active(x) for x in overview.values())))
        save('progress.json',p)
        print('RADAR summary',p['summary'],'requests',calls)
    if stop.is_set():raise SystemExit('OpenSea access or quota issue; saved finished pages')
if __name__=='__main__':main()
