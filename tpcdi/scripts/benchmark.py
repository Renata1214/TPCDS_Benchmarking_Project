"""Sequential fresh-database course measurements, with retained raw evidence."""
import argparse
from datetime import datetime,timezone
import json,os,signal,shutil,subprocess,sys,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--scales',nargs='+',type=int,default=[3,8,12,24])
 p.add_argument('--warmups',type=int,default=1)
 p.add_argument('--repetitions',type=int,default=3)
 p.add_argument('--run-id',default=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
 p.add_argument('--timeout-minutes',type=float,default=30)
 a=p.parse_args()
 if len(set(a.scales))!=len(a.scales) or any(s<3 for s in a.scales) or a.repetitions<1 or a.warmups<0:p.error('Invalid scales or repetition counts')
 out=ROOT/'results/benchmarks'/a.run_id
 out.mkdir(parents=True,exist_ok=False)
 summaries=[]
 for scale in a.scales:
  data=ROOT/'data'/('sf%d'%scale)
  if not (data/'digen_report.txt').is_file():raise SystemExit('Missing generated data: '+str(data))
  for index in range(a.warmups+a.repetitions):
   warmup=index<a.warmups
   label='sf%d_%s_%02d'%(scale,'warmup' if warmup else 'measured',index)
   database=ROOT/'duckdb'/('bench_'+a.run_id+'_'+label+'.duckdb')
   report=out/(label+'.json');logfile=out/(label+'.log')
   command=[sys.executable,str(ROOT/'scripts/run_etl.py'),'--data',str(data),'--database',str(database),'--report',str(report)]
   print('BEGIN',label,flush=True)
   start=time.monotonic();reason=None
   with logfile.open('w') as log:
    process=subprocess.Popen(command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
    while process.poll() is None:
     if shutil.disk_usage(ROOT).free<12*1024**3:reason='Disk reserve below 12 GiB'
     if time.monotonic()-start>a.timeout_minutes*60:reason='Run timeout'
     if reason:
      os.killpg(process.pid,signal.SIGTERM);process.wait(timeout=20);break
     time.sleep(2)
   if reason or process.returncode or not report.exists():
    raise SystemExit('Benchmark stopped: '+label+' '+str(reason)+'; inspect '+str(logfile))
   r=json.loads(report.read_text())
   if not r['completed'] or not all(b['passed'] for b in r['batches']) or not r['required_source_checks_passed']:
    raise SystemExit('Internal validation failed: '+str(report))
   failures=r['extended_audit']['failures']
   reconciliation=r['source_reconciliation']
   explanations={'DimCustomer customer tier alerts':reconciliation['tier']['source_reconciles'],
     'DimTrade date check':reconciliation['trade_date_check']['source_reconciles'],
     'DimCustomer row count':reconciliation['history_grain']['source_reconciles'],
     'DimCustomer age range alerts':all(x['source_reconciles'] for x in reconciliation['dob'])}
   unknown=[f for f in failures if not explanations.get(f['Test'],False) or (f['Test'] in ('DimCustomer row count','DimCustomer customer tier alerts') and f['Batch']!=1)]
   entry={'scale':scale,'relative_scale':scale/max(a.scales),'warmup':warmup,'iteration':index,
          'report':report.name,'log':logfile.name,'wall_seconds':time.monotonic()-start,
          'database_bytes':r['database_bytes'],'phase_metrics':r['phase_metrics'],
          'extended_audit_passed':r['extended_audit']['passed'],'extended_audit_failures':failures,
          'unknown_extended_audit_failures':unknown,'code_sha256':r['code_sha256']}
   entry['source_reconciliation']=reconciliation
   summaries.append(entry)
   (out/'manifest.json').write_text(json.dumps({'scales':a.scales,'warmups':a.warmups,'repetitions':a.repetitions,
     'runs':summaries,'completed':False,'note':'Extended audit failures are retained; this is not an official TPC result.'},indent=2))
   print('END',label,'%.2fs'%entry['wall_seconds'],'extended findings',len(failures),flush=True)
   if unknown:raise SystemExit('New external audit findings require review: '+str(report))
   # These are disposable databases created by this invocation, not user data.
   # Preserve the last measured warehouse at each scale, delete earlier repeats.
   if index<a.warmups+a.repetitions-1:
    database.unlink()
   else:entry['retained_database']=str(database.relative_to(ROOT))
 manifest={'scales':a.scales,'warmups':a.warmups,'repetitions':a.repetitions,'runs':summaries,'completed':True,
  'note':'Fresh databases; warmups excluded; extended audit discrepancies are reported, not suppressed.'}
 (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
 print('COMPLETE',out,flush=True)

if __name__=='__main__':main()
