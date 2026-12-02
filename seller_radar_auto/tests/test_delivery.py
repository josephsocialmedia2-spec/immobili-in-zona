import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import delivery_radar as m
t=m.territory()
assert next(iter(t))=="Avigliana" and t["Avigliana"]==0 and all(0<=d<=20 for d in t.values())
assert list(t.values())==sorted(t.values())
assert m.street("Appartamento via Don Balbiano 11, Centro, Avigliana","Avigliana")=="Via Don Balbiano 11"
assert m.street("Casa bifamiliare in Vendita in Via Umberto I 2 a Avigliana","Avigliana")=="Via Umberto I 2"
assert not m.street("Appartamento in vendita, Avigliana","Avigliana")
assert not m.street("Appartamento via Testa 2, Rivoli","Avigliana")
assert not m.street("Appartamento in affitto via Testa 2, Avigliana","Avigliana")
assert not m.listing_url("https://www.immobiliare.it/agenzie-immobiliari/123/")
assert not m.listing_url("javascript:alert(1)")
seed=[{"town":"Avigliana","street":"Via Esempio QA 1","url":"https://www.immobiliare.it/annunci/12345/","source":"QA","observed":"test","status":"test","evidence":"fixture sintetica non pubblicata"}]
r=m.assemble(seed,t)
assert len(r)==1
assert len(m.assemble(seed+seed,t))==len(r)
assert all(x["town"]=="Avigliana" and x["ring"]=="0–5 km" for x in r)
p=m.DATA/"delivery_route.json"
if p.exists():
    snap=json.loads(p.read_text())
    assert snap["center"]=="Avigliana" and snap["radius_km"]==20
    assert all(x["town"] in t and 0<=x["distance_km"]<=20 and m.PAT.fullmatch(x["street"]) and x["sources"] and all(m.listing_url(s["url"]) for s in x["sources"]) for x in snap["rows"])
    assert snap["rows"]==sorted(snap["rows"],key=lambda x:(x["distance_km"],m.norm(x["town"]),m.norm(x["street"])))
print("PASS: Avigliana radius, explicit streets, valid source links, no rentals or unknown addresses, concentric order and deduplication")
