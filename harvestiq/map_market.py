"""Map an original, unmodified CSV using a reviewer-specified field mapping.
Does not scrape or invent market prices. One input raw CSV per call.
"""
import argparse,csv,hashlib,json
from pathlib import Path
from datetime import datetime,date
from .market_quality import REQUIRED
from .build import PUBLIC_COLS
def map_source(raw,config,out,provenance):
    cfg=json.loads(Path(config).read_text())
    fields=cfg['columns']; market_map=cfg['market_map']; variety_map=cfg.get('variety_map',{})
    if set(fields)|set(cfg.get('constants',{})) != set(PUBLIC_COLS):
        raise ValueError('Mapping + constants must cover canonical public fields')
    if cfg['source_price_unit']!='Rs/quintal':
        raise ValueError('Confirm price unit before mapping; only Rs/quintal supported')
    date.fromisoformat(cfg['download_date'])
    with open(raw,encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        if not set(fields.values()).issubset(reader.fieldnames or []): raise ValueError('Raw CSV columns do not match mapping')
        rows=[]
        for r in reader:
            mapped={**cfg.get('constants',{}),**{k:r[v].strip() for k,v in fields.items()}}
            if mapped['commodity'].lower()!='apple' or mapped['market'] not in market_map: continue
            mapped['market']=market_map[mapped['market']]
            mapped['variety']=variety_map.get(mapped['variety'],mapped['variety'])
            day=datetime.strptime(mapped['date'],cfg['date_format']).date()
            from .market_quality import START,END
            if not START<=day<=END: continue
            mapped['date']=day.isoformat()
            rows.append(mapped)
    if not rows: raise ValueError('No Apple records in required market and period')
    with open(out,'w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=PUBLIC_COLS);w.writeheader();w.writerows(rows)
    # Original raw file must be next to provenance; preserve its name and hash.
    if Path(raw).resolve().parent!=Path(provenance).resolve().parent:
        raise ValueError('Place provenance JSON next to the unchanged raw CSV')
    meta={'source_url':cfg['source_url'],'download_date':cfg['download_date'],'raw_file':Path(raw).name,'raw_sha256':hashlib.sha256(Path(raw).read_bytes()).hexdigest(),'mapping_notes':cfg}
    Path(provenance).write_text(json.dumps(meta,indent=2)+'\n')
def main():
    p=argparse.ArgumentParser()
    for a in ['raw','config','out','provenance']:p.add_argument('--'+a,required=True,type=Path)
    a=p.parse_args();map_source(a.raw,a.config,a.out,a.provenance)
if __name__=='__main__': main()
