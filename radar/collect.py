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
data=get("collections?chain=ink&limit=10")
if "collections" not in data:
    time.sleep(2)
    control=get("collections?chain=ethereum&limit=1")
    print("RADAR control", "collections" in control)
    raise SystemExit("Ink collection list unavailable")
items=data["collections"]
print("Ink collections:",len(items))
(out/"collections.json").write_text(json.dumps([{"slug":i.get("collection"),"name":i.get("name")} for i in items]))
