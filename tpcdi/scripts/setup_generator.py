"""Safely extract a user-obtained official tools ZIP; never accept licenses."""
import argparse,hashlib,json,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('archive',type=Path)
a=p.parse_args();dest=ROOT/'vendor/tpcdi-1.1.0'
if dest.exists():raise SystemExit('Generator directory exists; refusing to overwrite')
with zipfile.ZipFile(a.archive) as z:
 members=z.infolist()
 for m in members:
  target=(dest/m.filename).resolve()
  if dest.resolve() not in target.parents:raise SystemExit('Unsafe archive path')
  if m.file_size>200*1024**2:raise SystemExit('Unexpectedly large archive member')
 if not {'Tools/DIGen.jar','Tools/PDGF/pdgf.jar','Tools/PDGF/LICENSE.txt'}.issubset(z.namelist()):raise SystemExit('Not the expected TPC-DI tool layout')
 dest.mkdir(parents=True)
 z.extractall(dest)
(ROOT/'results').mkdir(exist_ok=True)
(ROOT/'results/tools_download.json').write_text(json.dumps({'archive':a.archive.name,'sha256':hashlib.sha256(a.archive.read_bytes()).hexdigest(),'source':'User-obtained TPC tools ZIP'},indent=2))
print('Extracted:',dest)
print('Review Tools/PDGF/LICENSE.txt, then use an interactive terminal to start PDGF with Java 8 and accept the license yourself before generating data.')
