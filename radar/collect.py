import json, os, urllib.request, pathlib
key=os.environ.get("OPENSEA_API_KEY")
if not key: raise SystemExit("Missing OPENSEA_API_KEY")
out=pathlib.Path("radar-output")
out.mkdir(exist_ok=True)
req=urllib.request.Request("https://api.opensea.io/api/v2/collections?chain=ink&limit=10",headers={"x-api-key":key,"accept":"application/json"})
with urllib.request.urlopen(req,timeout=30) as response:
    data=json.load(response)
items=data["collections"]
print("Ink collections:",len(items))
(out/"collections.json").write_text(json.dumps([{"slug":i.get("collection"),"name":i.get("name")} for i in items]))
