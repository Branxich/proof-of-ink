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
def main():
    host=chain()
    discover(10)
    p.update(updatedAt=stamp,rateHeaders=limits,requests=calls)
    save('progress.json',p)
    print('RADAR limits',limits)
if __name__=='__main__':main()
