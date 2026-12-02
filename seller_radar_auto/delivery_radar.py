#!/usr/bin/env python3
"""Public sale-listing street index, ordered from Avigliana.
No inferred addresses, private contact data, login, CAPTCHA or robots bypass.
Distances refer to the municipality centre, not to the house."""
import csv, datetime as dt, json, math, re, time, unicodedata, urllib.parse as u, urllib.request as req, urllib.robotparser as robots
from html.parser import HTMLParser
from pathlib import Path
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT=Path(__file__).resolve().parent
DATA=ROOT/"data"
UA="SellerRadarPublicIndex/2.0"
CENTER="Avigliana"
NOW=dt.datetime.now(ZoneInfo("Europe/Rome"))
RADIUS=20
DEADLINE=time.monotonic()+360
HOSTS={"www.immobiliare.it","immobiliare.it","www.casa.it","casa.it","avigliana1.tecnocasa.it","avigliana1.tecnorete.it"}
AGENCY_HOSTS=("avigliana1.tecnocasa.it","avigliana1.tecnorete.it","almese1.tecnocasa.it","almese1.tecnorete.it","rosta1.tecnocasa.it","giaveno1.tecnocasa.it","giaveno1.tecnorete.it","rivoli1.tecnocasa.it","rivoli2.tecnocasa.it","rivoli3.tecnorete.it","alpignano1.tecnocasa.it","pianezza1.tecnocasa.it","collegno1.tecnocasa.it","collegno2.tecnocasa.it","collegno3.tecnocasa.it")
HOSTS.update(AGENCY_HOSTS)
PAT=re.compile(r"\b(?:via|viale|corso|piazza|piazzale|strada|vicolo|largo|borgata|frazione|localit[aà])\s+[^\n,;|<>]{2,90}",re.I)
SALE=re.compile(r"\b(?:vendita|vendesi|appartamento|bilocale|trilocale|quadrilocale|villa|casa|rustico|attico|terreno|locale|box|monolocale|palazzo)\b",re.I)
BAD=re.compile(r"\b(?:affitto|locazione|affittasi|indirizzo (?:riservato|non disponibile|indicativo)|posizione indicativa|asta|venduto|non disponibile)\b",re.I)

def norm(s):
    return " ".join("".join(c for c in unicodedata.normalize("NFKD",str(s or "")) if not unicodedata.combining(c)).casefold().split())
def clean(s):return " ".join(str(s or "").split()).strip(" ,;.")
def hav(a,b):
    x,y=map(math.radians,(a["lat"],b["lat"]));p=y-x;q=math.radians(b["lon"]-a["lon"])
    z=math.sin(p/2)**2+math.cos(x)*math.cos(y)*math.sin(q/2)**2
    return 6371.0088*2*math.asin(min(1,math.sqrt(z)))
def territory():
    geo=json.loads((DATA/"municipality_geocodes.json").read_text())
    c=geo[CENTER]; result={}
    with (ROOT/"municipalities.csv").open(encoding="utf-8-sig") as f:
        for x in csv.DictReader(f):
            name=x["comune"];g=geo.get(name,{})
            if "lat" not in g or name in {"San Valeriano","Ferriera di Buttigliera Alta","Novaretto"}:continue
            d=hav(c,g)
            if d<=RADIUS:result[name]=round(d,2)
    return dict(sorted(result.items(),key=lambda x:(x[1],x[0])))

def listing_url(url):
    p=u.urlsplit(url)
    if p.scheme!="https" or p.hostname not in HOSTS or p.username or p.password:return ""
    if p.hostname in AGENCY_HOSTS:
        if not re.fullmatch(r"/[a-z0-9-]+/[a-z0-9-]+-in-vendita-\d+/?",p.path):return ""
        return u.urlunsplit(("https",p.netloc,p.path.rstrip("/"),"",""))
    if not re.fullmatch(r"/(?:annunci|immobili)/\d+/?",p.path):return ""
    return u.urlunsplit(("https",p.netloc,p.path.rstrip("/")+"/","",""))

def street(title,town):
    t=clean(title)
    if BAD.search(t) or not SALE.search(t):return ""
    # Municipality must be explicitly present after the address.
    m=PAT.search(t)
    if not m:return ""
    tail=t[m.start():]
    hit=re.search(r"(?:,\s*|\s+a\s+|\s+in\s+|\s+)"+re.escape(town)+r"(?:\s*\(TO\))?(?:\s*[-,|.]|\s*$)",tail,re.I)
    if not hit:return ""
    part=tail[:hit.start()]
    # Remove the explicitly separated district name, never infer a house number.
    part=clean(part.split(",")[0])
    part=re.sub(r"\s+(?:centro storico|centro)$","",part,flags=re.I)
    if not PAT.fullmatch(part) or BAD.search(part) or len(part)>85:return ""
    if re.search(r"\b(?:mq|m²|locali|bagni|euro|agenzia|rif)\b",part,re.I):return ""
    return part[0].upper()+part[1:]

class Links(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.a=None;self.buf=[];self.items=[]
    def handle_starttag(self,tag,attrs):
        if tag=="a":
            d=dict(attrs);self.a=d.get("href");self.buf=[d.get("title",""),d.get("aria-label","")]
    def handle_data(self,d):
        if self.a:self.buf.append(d)
    def handle_endtag(self,tag):
        if tag=="a" and self.a:
            self.items.append((self.a,[clean(t) for t in self.buf if clean(t)]));self.a=None;self.buf=[]

def get(url):
    if time.monotonic()>DEADLINE:raise TimeoutError("budget esaurito")
    r=req.Request(url,headers={"User-Agent":UA,"Accept-Language":"it-IT,it;q=.9"})
    with req.urlopen(r,timeout=12) as res:
        if res.status!=200:raise ValueError(f"HTTP {res.status}")
        return res.read(3_500_000).decode("utf-8","replace")

def allowed(host):
    p=robots.RobotFileParser();p.set_url("https://"+host+"/robots.txt")
    try:p.parse(get(p.url).splitlines());return p
    except Exception:return None

def discover(town,distance,policies):
    slug=re.sub(r"[^a-z0-9]+","-",norm(town)).strip("-")
    url="https://www.immobiliare.it/vendita-case/"+slug+"/"
    policy=policies.get("www.immobiliare.it")
    if not policy or not policy.can_fetch(UA,url):return town,"robots/non disponibile",[]
    try:
        page=get(url)
        if re.search(r"captcha|access denied|verify you are human",page[:4000],re.I):return town,"accesso limitato",[]
        parser=Links();parser.feed(page); found={}
        for href,labels in parser.items:
            dest=listing_url(u.urljoin(url,href))
            if not dest:continue
            for title in labels:
                addr=street(title,town)
                if addr:
                    found[dest]={"town":town,"street":addr,"url":dest,"source":"Immobiliare.it","evidence":"Titolo scheda pubblica nella pagina vendita","observed":NOW.isoformat(),"status":"pubblicato nella pagina consultata","distance_km":distance}
                    break
        return town,"ok" if found else "nessuna via esplicita estraibile",list(found.values())
    except Exception as e:return town,"fonte non accessibile: "+str(e)[:100],[]

def discover_agency(host,t):
    url="https://"+host+"/immobili-in-vendita"
    policy=allowed(host)
    if not policy or not policy.can_fetch(UA,url):return host,"robots/non disponibile",[]
    try:
        page=get(url)
        if re.search(r"captcha|access denied|verify you are human",page[:4000],re.I):return host,"accesso limitato",[]
        parser=Links();parser.feed(page);found={}
        for href,labels in parser.items:
            dest=listing_url(u.urljoin(url,href))
            if not dest or not any("in vendita" in norm(s) for s in labels):continue
            for label in labels:
                for town,distance in t.items():
                    m=re.match(re.escape(town)+r",\s*(.+)$",label,re.I)
                    if not m:continue
                    addr=clean(re.split(r"\s+-\s+",m.group(1),maxsplit=1)[0])
                    if not PAT.fullmatch(addr) or BAD.search(addr) or re.search(r"\b(?:mq|m²|locali|bagni|euro|agenzia)\b",addr,re.I):continue
                    found[dest]={"town":town,"street":addr,"url":dest,"source":host,"evidence":"Indirizzo dichiarato nella scheda della pagina vendita","observed":NOW.isoformat(),"status":"pubblicato nella pagina consultata","distance_km":distance}
        return host,"ok" if found else "nessuna via esplicita estraibile",list(found.values())
    except Exception as e:return host,"fonte non accessibile: "+str(e)[:100],[]
def ring(d):return "0–5 km" if d<=5 else "5–10 km" if d<=10 else "10–15 km" if d<=15 else "15–20 km"

def assemble(rows,territory):
    grouped={}
    for x in rows:
        t=x.get("town");a=clean(x.get("street"));url=listing_url(x.get("url",""))
        if t not in territory or not a or not PAT.fullmatch(a) or BAD.search(a) or not url:continue
        d=territory[t];key=(norm(t),norm(a))
        if key not in grouped:grouped[key]={"town":t,"street":a,"distance_km":d,"ring":ring(d),"sources":[]}
        src={"url":url,"source":x.get("source",""),"observed":x.get("observed",""),"status":x.get("status",""),"evidence":x.get("evidence","")}
        if not any(z["url"]==url for z in grouped[key]["sources"]):grouped[key]["sources"].append(src)
    return sorted(grouped.values(),key=lambda x:(x["distance_km"],norm(x["town"]),norm(x["street"])))

def write(rows,status,territory,checks,generated=None):
    snapshot={"schema":1,"center":CENTER,"radius_km":20,"distance_method":"Distanza in linea d'aria fra centri comunali; non distanza del singolo immobile.","generated_at":generated or NOW.isoformat(),"last_attempt":NOW.isoformat(),"status":status,"territory": [{"town":t,"distance_km":d,"ring":ring(d)} for t,d in territory.items()],"checks":checks,"rows":rows}
    DATA.mkdir(exist_ok=True)
    (DATA/"delivery_route.json").write_text(json.dumps(snapshot,ensure_ascii=False,indent=2)+"\n")
    with (DATA/"delivery_route.csv").open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.writer(f);w.writerow(["FASCIA","KM_CENTRO_COMUNE","COMUNE","VIA_E_CIVICO_PUBBLICATO","FONTE","RILEVAZIONE"])
        for x in rows:w.writerow([x["ring"],x["distance_km"],x["town"],x["street"]," | ".join(s["url"] for s in x["sources"]),x["sources"][0]["observed"]])
    print(json.dumps({"status":status,"streets":len(rows),"municipalities":len(territory),"checks":len(checks)},ensure_ascii=False))

def main():
    import sys
    t=territory()
    if "--seed" in sys.argv:
        rows=json.loads((DATA/"delivery_seed.json").read_text())
        write(assemble(rows,t),"rilevazione iniziale da indice pubblico; disponibilità da ricontrollare",t,[])
        return
    old=None
    try:old=json.loads((DATA/"delivery_route.json").read_text())
    except Exception:pass
    policy={"www.immobiliare.it":allowed("www.immobiliare.it")}
    found=[];checks=[]
    for host in AGENCY_HOSTS:
        if time.monotonic()>DEADLINE:break
        name,state,rows=discover_agency(host,t);checks.append({"source":name,"status":state});found.extend(rows)
    # Concentric order, bounded small batches, no retry around a refusal.
    for town,d in t.items():
        if time.monotonic()>DEADLINE:break
        name,state,rows=discover(town,d,policy);checks.append({"town":name,"status":state});found.extend(rows)
        if state.startswith("robots") or state=="accesso limitato" or "HTTP Error 403" in state or "HTTP Error 429" in state:break
        time.sleep(1.5)
    result=assemble(found,t)
    if result:write(result,"aggiornamento parziale" if len([x for x in checks if x.get("town")])<len(t) or any(x["status"]!="ok" for x in checks) else "aggiornato",t,checks)
    elif old and old.get("rows"):
        write(old["rows"],"nessun risultato nuovo verificabile; ultima rilevazione conservata, non attuale",t,checks,old.get("generated_at"))
    else:write([],"nessun indirizzo pubblicato verificabile",t,checks)
if __name__=="__main__":main()
