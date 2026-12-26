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
def sea(path,**params):
    global last,calls
    req=http.Request('https://api.opensea.io/api/v2/'+path+'?'+url.urlencode(params),headers={'X-API-KEY':key,'Accept':'application/json','User-Agent':'ProofOfInk/1.0 (+https://proofofink.fun/)'})
    for attempt in range(3):
        time.sleep(max(0,1.35+last-time.monotonic()))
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
            if ex.code in (401,402,403,429):raise SystemExit('OpenSea access or quota issue')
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
def discover(pages):
    if p.get('catalogCompleteAt',0)>now-86400:return
    for _ in range(pages):
        q=dict(chain='ink',limit=100,order_by='created_date')
        if p.get('next'):q['next']=p['next']
        r=sea('collections',**q)
        if not r or not isinstance(r.get('collections'),list):break
        for c in r['collections']:
            addresses=[z['address'].lower() for z in c.get('contracts',[]) if z.get('chain')=='ink' and re.fullmatch('0x[a-fA-F0-9]{40}',z.get('address',''))]
            slug=c.get('collection','')
            if not addresses or not re.fullmatch('[a-zA-Z0-9_.-]+',slug):continue
            catalog[slug]=dict(name=c.get('name'),image=c.get('image_url'),contracts=addresses,firstSeen=catalog.get(slug,{}).get('firstSeen',stamp))
        if r.get('next') and p.get('next')==r['next']:raise SystemExit('Repeated catalog cursor')
        p['next']=r.get('next')
        if not p['next']:p['catalogCompleteAt']=now
        p['collections']=len(catalog)
        save('collections.json',catalog)
        save('progress.json',p)
        if not p['next']:break
    print('RADAR collections',len(catalog),'more',bool(p.get('next')))
seed={'quotrons404': ['0x69b56842c64bbeaa58a7b7659761059e34147be1'], 'wiredonink': ['0x7c701c0148e0e965065aa05e008ac9341e6efc6c'], 'templars-of-the-storm': ['0x46625e7de9894d83fca49e79cb53b5c25550ce99'], 'thinkerclub': ['0xf0eb4d1ee2278b0874fb68af83e6443c04af7300'], 'prtscn-ink': ['0x3ea71c6abde8a1b3cf6e5683761a7378b4e9e448'], 'primordiaink': ['0xcf485f69af7c7e797335279727263d1caade2134'], 'inkcelss': ['0xdb9d1c78b452232f474dcb02dcb1874f00d92d16'], 'octocore-ink': ['0x2bfd28383996a0717f50819d1a51bd2cea6f929d'], 'fuwa-angels': ['0x29177a91b8e2faff6e1a54bfcc8e82271d7faedb'], 'inkscore-zenith': ['0xd0282f4cb5c6fe4e3f2fecacfcb9477f42ce8c78']}
started=time.monotonic()
def budget():
    return time.monotonic()-started<435 and calls<85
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
    addresses=sorted(set(a for group in seed.values() for a in group))
    start=p.get('nextBlock',tip-1999)
    for _ in range(8):
        if start>tip or not budget():break
        stop=min(tip,start+1999)
        valid=False
        for node in dict.fromkeys([host]+hosts):
            try:
                if node!=host and int(rpc(node,'eth_chainId',[]),16)!=57073:continue
                logs=rpc(node,'eth_getLogs',[dict(fromBlock=hex(start),toBlock=hex(stop),address=addresses,topics=[topic])])
                if not isinstance(logs,list) or len(logs)>=10000:continue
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
        if contract and isinstance(contract,str) and contract.lower() not in (seed.get(slug) or catalog[slug]['contracts']):continue
        row={k:e.get(k) for k in ('event_timestamp','transaction','order_hash','buyer','seller','maker','quantity','expiration_date','payment') if e.get(k)!=None}
        row.update(token=token.get('identifier'),contract=contract,slug=slug)
        if not row['token'] or not row.get('event_timestamp'):continue
        ident=digest([slug,kind,row.get('transaction'),row.get('order_hash'),row['token'],contract,row['event_timestamp'],row.get('buyer'),row.get('seller'),row.get('maker'),row.get('quantity')])
        pages.setdefault(day(row['event_timestamp']),{})[ident]=row
    for d,items in pages.items():merge(kind+'s/'+d+'/'+code+'.json',items)
    cursor=res.get('next')
    if cursor and cursor==w.get('cursor'):raise SystemExit('Repeated event cursor')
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
    fresh=not (root/('history/'+code+'.json')).exists()
    res=sea(path+'/stats',**({'volume_timeframe':'one_year'} if fresh or now//86400!=overview.get(slug,{}).get('time',0)//86400 else {}))
    if not res or not res.get('total'):return
    if res.get('volume_history'):merge('history/'+code+'.json',{str(x['time']):x for x in res['volume_history']})
    t=res['total']
    item=dict(slug=slug,time=now,total=t,intervals=res.get('intervals',[]))
    overview[slug]=item
    merge('floors/'+day(now)+'.json',{str(now)+':'+code:[slug,t.get('floor_price'),t.get('floor_price_symbol'),t.get('num_owners'),t.get('num_listings')]})
    fn='floor-history/'+code+'.json'
    if slug in seed and not (root/fn).exists() and budget():
        f=sea(path+'/floor_prices',timeframe='one_year',resolution=365)
        if f and f.get('floor_prices'):save(fn,dict(slug=slug,prices=f['floor_prices']))
def main():
    host=chain()
    try:
        transfers(host)
        discover(10)
        overview=read('market.json',{})
        # Prioritize the preview cohort while discovery runs in parallel.
        for slug in seed:
            if not budget():break
            stats(slug,overview)
            save('market.json',overview)
            for kind in ['sale','listing']:
                if budget():events(slug,kind)
        for slug in seed:
            if budget():events(slug,'sale',True)
        extra=sorted(set(catalog)-set(seed),key=lambda s:(overview.get(s,{}).get('time',0),s))
        for slug in extra[:10]:
            if not budget():break
            stats(slug,overview)
            save('market.json',overview)
        print('RADAR market',len(overview),'OpenSea requests',calls)
    finally:
        p.update(updatedAt=stamp,rateHeaders=limits,requests=calls,tracked=seed)
        save('progress.json',p)
if __name__=='__main__':main()
