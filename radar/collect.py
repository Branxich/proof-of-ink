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

end=1798309022
listings={}
for slug in ["quotrons404","wiredonink","templars-of-the-storm","thinkerclub","prtscn-ink","primordiaink","inkcelss","octocore-ink","fuwa-angels","inkscore-zenith"]:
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

if False:
    pass
