"""Compare raw ACTV watch dates with first FINWIRE SEC posting dates."""
import sys,json,argparse
from pathlib import Path
from datetime import datetime
import duckdb
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from etl.schema import SOURCES
p=argparse.ArgumentParser(description=__doc__);p.add_argument("--scales",nargs="+",type=int,default=[3,8,12,24]);args=p.parse_args()
for sf in args.scales:
 p=ROOT/'data'/('sf%d'%sf)/'Batch1'; earliest={}
 for f in sorted(p.glob('FINWIRE*')):
  if f.name.endswith('_audit.csv'):continue
  with f.open() as stream:
   for line in stream:
    if line[15:18]!='SEC':continue
    symbol=line[18:33].strip();day=datetime.strptime(line[:8],'%Y%m%d').date()
    if symbol not in earliest or day<earliest[symbol]:earliest[symbol]=day
 c=duckdb.connect();c.execute("SET threads=2");c.execute("SET memory_limit='1GB'")
 c.execute('CREATE TABLE first_security(Symbol VARCHAR,FirstDate DATE)')
 c.executemany('INSERT INTO first_security VALUES (?,?)',list(earliest.items()))
 c.read_csv(str(p/'WatchHistory.txt'),header=False,sep='|',quotechar='',columns=SOURCES['WatchHistory'],na_values='').create_view('w')
 q="SELECT w.*,s.FirstDate FROM w LEFT JOIN first_security s ON w.W_S_SYMB=s.Symbol WHERE W_ACTION='ACTV' AND (s.Symbol IS NULL OR CAST(W_DTS AS DATE)<s.FirstDate)"
 count=c.execute('SELECT count(*) FROM ('+q+')').fetchone()[0]
 cur=c.execute(q+' LIMIT 10');cols=[x[0] for x in cur.description];samples=[dict(zip(cols,x)) for x in cur.fetchall()]
 r={'scale':sf,'raw_watch_activations_before_first_security_posting':count,'samples':samples,'source_security_symbols':len(earliest)}
 (ROOT/'results'/('watch_source_diagnostic_sf%d.json'%sf)).write_text(json.dumps(r,indent=2,default=str));print(sf,count,flush=True)
 c.close()
