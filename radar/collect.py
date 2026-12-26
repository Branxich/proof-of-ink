import json, os, urllib.request, urllib.error, pathlib, time
key=os.environ.get("OPENSEA_API_KEY","").strip()
if not key: raise SystemExit("Missing OPENSEA_API_KEY")
out=pathlib.Path("radar-output")
out.mkdir(exist_ok=True)
def get(path):
    req=urllib.request.Request("https://api.opensea.io/api/v2/"+path, headers={"X-API-KEY":key,"Accept":"application/json","User-Agent":"ProofOfInk/1.0 (+https://proofofink.fun/)"})
    try:
        with urllib.request.urlopen(req,timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as e:
        body=e.read(4096).decode(errors="ignore").lower()
        print("RADAR",path,e.code,e.headers.get_content_type(),[s for s in ("cloudflare","invalid api key","api key is invalid","not authorized","unauthorized","forbidden","invalid chain","expired","missing","permission","blocked","access denied","rate limit","upgrade","inactive","disabled","invalid","api key","api_key","subscription","not supported") if s in body])
        return {}
    except (TimeoutError,urllib.error.URLError):
        print("RADAR request timeout")
        return {}
import datetime, urllib.parse
def call(path):
    time.sleep(1.25)
    return get(path)
def clean(d,fields):
    return {k:d.get(k) for k in fields.split()}
result={"at":datetime.datetime.now(datetime.timezone.utc).isoformat(),"items":[]}
for order in ["seven_day_volume","total_volume","created_date"]:
    d=call("collections?chain=ink&limit=12&order_by="+order)
    if d.get("collections"):break
result["order"]=order
for c in d.get("collections",[])[:10]:
    slug=c.get("collection")
    if not slug or not all(ch.isalnum() or ch in "-_." for ch in slug):continue
    if not any(x.get('chain')=='ink' for x in c.get('contracts',[])):continue
    item=clean(c,"collection name image_url contracts created_date")
    stat=call("collections/"+slug+"/stats?volume_timeframe=one_year")
    item["total"]=stat.get("total",{})
    item["intervals"]=stat.get("intervals",[])
    item["history"]={k:v for k,v in stat.items() if k not in ("total","intervals")}
    if len(result["items"])<10:
        floor=call("collections/"+slug+"/floor_prices?timeframe=thirty_days&resolution=90")
        item["floor"]=floor
        sales=call("events/collection/"+slug+"?event_type=sale&limit=200")
        item["sales"]=[]
        for e in sales.get("asset_events",[]):
            nft=e.get("nft") or e.get("asset") or {}
            if nft.get("chain","ink")!="ink":continue
            item["sales"].append({**clean(e,"event_timestamp transaction buyer seller payment quantity"),"token":nft.get("identifier")})
        item["more"]=bool(sales.get("next"))
    result["items"].append(item)
print("RADAR",order,len(result["items"]))
if not result["items"]:raise SystemExit("No confirmed Ink collections")
(out/"ink.json").write_text(json.dumps(result))

end=int(datetime.datetime.fromisoformat(result['at']).timestamp())
listings={}
for slug in (i['collection'] for i in result['items']):
    res=call("events/collection/"+slug+"?event_type=listing&limit=200&before="+str(end)+"&after="+str(end-86400))
    if 'asset_events' not in res: continue
    rows=[]
    for e in res['asset_events']:
        nft=e.get("nft") or e.get("asset") or {}
        if nft.get("chain","ink")!="ink":continue
        rows.append([e.get("event_timestamp"),e.get("maker") or e.get("seller"),nft.get("identifier")])
    listings[slug]=rows
print("RADAR listing samples",len(listings))
(out/"listings.json").write_text(json.dumps(listings))

