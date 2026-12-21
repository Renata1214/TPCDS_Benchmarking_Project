"""Generate and measure each scale sequentially, with optional raw-source cleanup."""
import argparse,json,os,platform,shutil,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--java',required=True,type=Path,help='Java 8 executable; accept the PDGF license interactively first')
p.add_argument('--scales',nargs='+',type=int,default=[3,8,12,24])
p.add_argument('--repetitions',type=int,default=3)
p.add_argument('--run-id',required=True)
p.add_argument('--cleanup-sources',action='store_true',help='After measurement, remove completed smaller-scale generated source directories; preserve reports/inventories and largest input')
a=p.parse_args()
if not (ROOT/'vendor/tpcdi-1.1.0/Tools/DIGen.jar').is_file():raise SystemExit('Install the official ZIP and accept its license first; see README.md')
results=ROOT/'results';results.mkdir(exist_ok=True)
subprocess.run([sys.executable,str(ROOT/'scripts/check_environment.py'),'--etl-only'],check=True,cwd=ROOT)
tests=subprocess.run([sys.executable,'-m','unittest','discover','-s','tests','-v'],cwd=ROOT,capture_output=True,text=True)
(results/'final_unit_tests.log').write_text(tests.stdout+tests.stderr);print(tests.stdout+tests.stderr);tests.check_returncode()
hardware={'machine_name':platform.machine(),'chip_type':platform.processor() or platform.machine(),'platform':platform.platform()}
try:hardware['physical_memory']='%.1f GiB'%(os.sysconf('SC_PAGE_SIZE')*os.sysconf('SC_PHYS_PAGES')/1024**3)
except (ValueError,OSError):hardware['physical_memory']='Unavailable'
if platform.system()=='Darwin':
 try:
  item=json.loads(subprocess.run(['system_profiler','SPHardwareDataType','-json'],capture_output=True,text=True,check=True).stdout)['SPHardwareDataType'][0]
  hardware.update({k:v for k,v in item.items() if k in ['machine_name','chip_type','physical_memory','number_processors']})
 except (ValueError,KeyError,subprocess.CalledProcessError):pass
(results/'hardware.json').write_text(json.dumps(hardware,indent=2))
out=results/'benchmarks'/a.run_id;out.mkdir(parents=True,exist_ok=False)
saved=results/'retained_generator_reports';saved.mkdir(exist_ok=True)
combined={'scales':a.scales,'warmups':1,'repetitions':a.repetitions,'runs':[],'completed':False,'cleanup_sources':a.cleanup_sources}
for scale in a.scales:
 data=ROOT/'data'/('sf%d'%scale)
 if not (data/'digen_report.txt').is_file():
  subprocess.run([sys.executable,str(ROOT/'scripts/generate_data.py'),'--java',str(a.java.resolve()),'--sf',str(scale)],check=True,cwd=ROOT)
 subprocess.run([sys.executable,str(ROOT/'scripts/inventory_data.py'),str(data),'--report',str(results/('inventory_sf%d.json'%scale))],check=True,cwd=ROOT)
 subprocess.run([sys.executable,str(ROOT/'scripts/diagnose_watch_dates.py'),'--scales',str(scale)],check=True,cwd=ROOT)
 diagnostic=json.loads((results/('watch_source_diagnostic_sf%d.json'%scale)).read_text())
 if diagnostic['raw_watch_activations_before_first_security_posting']:
  raise SystemExit('Raw temporal-reference qualification failed; review source diagnostic before benchmarking')
 shutil.copy2(data/'digen_report.txt',saved/('sf%d_digen_report.txt'%scale))
 child_id=a.run_id+'_sf%d'%scale
 subprocess.run([sys.executable,str(ROOT/'scripts/benchmark.py'),'--scales',str(scale),'--warmups','1','--repetitions',str(a.repetitions),'--run-id',child_id],check=True,cwd=ROOT)
 child=results/'benchmarks'/child_id
 manifest=json.loads((child/'manifest.json').read_text())
 for entry in manifest['runs']:
  entry['relative_scale']=scale/max(a.scales)
  for key in ['report','log']:shutil.copy2(child/entry[key],out/entry[key])
  combined['runs'].append(entry)
 (out/'manifest.json').write_text(json.dumps(combined,indent=2)+'\n')
 if a.cleanup_sources and scale!=max(a.scales):shutil.rmtree(data)
combined['completed']=True
(out/'manifest.json').write_text(json.dumps(combined,indent=2)+'\n')
print('Complete benchmark manifest:',out/'manifest.json')
