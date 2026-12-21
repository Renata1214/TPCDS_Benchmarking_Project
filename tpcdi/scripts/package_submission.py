"""Assemble code and measured evidence, excluding the report, licensed tools and data."""
import argparse,hashlib,json,shutil,tempfile,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def package(manifest):
 manifest=manifest.resolve()
 m=json.loads(manifest.read_text())
 if not m['completed']:raise ValueError('Refusing to package incomplete measurements')
 deliver=ROOT/'deliverables'
 files={}
 for name in ['README.md','PROJECT_STATUS.md','ETL_IMPLEMENTATION.md','KNOWN_DIFFERENCES.md','requirements.txt','requirements-report.txt','Dockerfile','compose.yaml','reproduce.sh']:
  files[name]=ROOT/name
 for folder in ['etl','scripts','tests','sql']:
  for p in (ROOT/folder).rglob('*'):
   if p.is_file() and '__pycache__' not in p.parts and (p.suffix in ('.py','.sql','.md','.json','.txt') or p.name in ('LICENSE','UPSTREAM_LICENSE')):
    files[str(p.relative_to(ROOT))]=p
 for p in deliver.rglob('*'):
  if p.is_file() and p.suffix in ('.json','.csv'):
   files['evidence/summary/'+str(p.relative_to(deliver))]=p
  elif p.is_file() and p.parent == deliver/'figures' and p.suffix in ('.png','.pdf'):
   files[str(p.relative_to(ROOT))]=p
 for p in manifest.parent.iterdir():
  if p.is_file() and p.suffix in ('.json','.log'):
   files['evidence/benchmark/'+p.name]=p
 for scale in m['scales']:
  p=ROOT/'data'/('sf%d'%scale)/'digen_report.txt'
  if not p.exists():p=ROOT/'results/retained_generator_reports'/('sf%d_digen_report.txt'%scale)
  files['evidence/generator/sf%d_digen_report.txt'%scale]=p
  inv=ROOT/'results'/('inventory_sf%d.json'%scale)
  if inv.exists():files['evidence/inventory/'+inv.name]=inv
 for p in (ROOT/'results/excluded_scales').glob('*'):
  if p.is_file():files['evidence/excluded_scales/'+p.name]=p
 for p in (ROOT/'results').glob('watch_source_diagnostic_*.json'):
  files['evidence/source_diagnostics/'+p.name]=p
 for name in ['hardware.json','final_unit_tests.log','environment_packages.txt','java8_package.json','tools_download.json','audit_reconciliation_sf3.json','audit_reconciliation_sf8.json','asof_output_parity.json']:
  p=ROOT/'results'/name
  if p.exists():files['evidence/provenance/'+name]=p
 hashes={name:hashlib.sha256(p.read_bytes()).hexdigest() for name,p in sorted(files.items())}
 checksum=''.join(v+'  '+k+'\n' for k,v in hashes.items())
 archive=deliver/'TPCDI_Implementation.zip'
 with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
  for name,p in sorted(files.items()):z.write(p,'TPCDI_Project/'+name)
  z.writestr('TPCDI_Project/SHA256SUMS.txt',checksum)
 with zipfile.ZipFile(archive) as z:
  assert z.testzip() is None
  assert not any('/vendor/' in n or '/.venv/' in n or n.endswith('.duckdb') for n in z.namelist())
  assert not any(n.endswith('/TPCDI_Report.pdf') for n in z.namelist())
 sha=hashlib.sha256(archive.read_bytes()).hexdigest()
 (deliver/'SHA256SUMS.txt').write_text(sha+'  '+archive.name+'\n')
 print('Submission:',archive,'bytes:',archive.stat().st_size,'sha256:',sha)

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('manifest',type=Path);a=p.parse_args();package(a.manifest)
