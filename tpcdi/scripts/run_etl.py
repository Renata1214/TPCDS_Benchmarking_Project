"""Load a fresh warehouse from the three official TPC-DI data batches."""
import argparse
import hashlib
from datetime import date, datetime, timezone
import json
from pathlib import Path
import shutil
import sys
import platform
import re
import math
import resource
import time
import traceback

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import duckdb
from etl import customers, finwire, facts
from etl.common import stage, static_load, import_audits
from etl.schema import create_warehouse, fields
from etl.validate import validate,audit_counts
from etl.phases import Visibility,batch_validation,phase_complete,extended_audit
from scripts.reconcile_audit import reconcile


def run(data,database,report,memory_limit='4GB'):
    if database.exists():
        raise ValueError("Database already exists: use a fresh filename, never overwrite a prior run")
    for batch in (1,2,3):
        path = data / ("Batch%d" % batch)
        if not (path / "BatchDate.txt").is_file():
            raise ValueError("Missing batch source directory: " + str(path))
    database.parent.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(database.parent).free < 12*1024**3:
        raise ValueError("Less than 12 GiB free")
    evidence = {"started_utc":datetime.now(timezone.utc).isoformat(),"data":str(data),"database":str(database),
                "duckdb_version":duckdb.__version__,"threads":4,"memory_limit":memory_limit,"batches":[],
                "python_version":platform.python_version(),"platform":platform.platform(),
                "claim":"Development run, not an official audited TPC-DI result"}
    code_root=Path(__file__).resolve().parents[1]
    code_files=sorted((code_root/'etl').glob('*.py'))+[Path(__file__).resolve()]
    code_files+=sorted((code_root/'sql/validation').glob('*.sql'))
    code_files+=[code_root/'scripts/benchmark.py',code_root/'scripts/reconcile_audit.py',code_root/'tests/test_etl.py']
    evidence['code_sha256']={str(p.relative_to(code_root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in code_files}
    con = duckdb.connect(str(database))
    con.execute("SET threads=4")
    con.execute("SET memory_limit=?",[memory_limit])
    # Newly loaded tables inside one transaction can have small cardinality
    # estimates. Prevent an ASOF nested-loop plan for the bulk market/EPS join.
    con.execute("SET asof_loop_join_threshold=0")
    evidence['asof_loop_join_threshold']=0
    create_warehouse(con)
    batch_validation(con,0)
    phase_stamps=[phase_complete(con,0)]
    observer=Visibility(con)
    try:
        for batch in (1,2,3):
            path = data / ("Batch%d" % batch)
            day = date.fromisoformat((path / "BatchDate.txt").read_text().strip())
            print("Starting batch",batch,day,flush=True)
            observer.start(batch)
            start = time.perf_counter()
            before_watches=con.execute("SELECT count(*) FROM FactWatches").fetchone()[0]
            con.execute("BEGIN TRANSACTION")
            stage(con,path,batch)
            if batch == 1:
                static_load(con,path)
                hr = fields("EmployeeID:i ManagerID:i EmployeeFirstName EmployeeLastName EmployeeMI EmployeeJobCode:i EmployeeBranch EmployeeOffice EmployeePhone")
                con.read_csv(str(path/"HR.csv"),header=False,sep=",",quotechar="",columns=hr,na_values="").create_view("src_HR",replace=True)
                con.execute("""INSERT INTO DimBroker SELECT row_number() OVER(ORDER BY EmployeeID),EmployeeID,ManagerID,
                  EmployeeFirstName,EmployeeLastName,EmployeeMI,EmployeeBranch,EmployeeOffice,EmployeePhone,
                  true,1,(SELECT min(DateValue) FROM DimDate),DATE '9999-12-31' FROM src_HR WHERE EmployeeJobCode=314""")
                print("  Static tables loaded; processing FINWIRE",flush=True)
                finwire.historical(con,path)
            prospects = customers.load_prospects(con,path,batch,day)
            print("  Processing customers/accounts",flush=True)
            if batch == 1:
                customers.historical(con,path,day,prospects)
            else:
                customers.incremental(con,path,batch,day,prospects)
            customers.set_prospect_customer_flags(con)
            print("  Processing trades and facts",flush=True)
            for name, operation in (("DimTrade",lambda:facts.trade(con,batch)),
                                    ("FactCashBalances",lambda:facts.cash(con,batch,day)),
                                    ("FactHoldings",lambda:facts.holdings(con,batch)),
                                    ("FactMarketHistory",lambda:facts.market(con,batch)),
                                    ("FactWatches",lambda:facts.watches(con,batch))):
                step_start=time.perf_counter()
                operation()
                print("   ",name,"%.2fs" % (time.perf_counter()-step_start),flush=True)
            transform_seconds = time.perf_counter()-start
            validation = validate(con,batch,before_watches)
            validation["transform_seconds"] = transform_seconds
            evidence["batches"].append(validation)
            if not validation["passed"]:
                bad = [x for x in validation["checks"] if not x["passed"]]
                raise ValueError("Warehouse validation failed: " + repr(bad))
            batch_validation(con,batch)
            phase_stamps.append(phase_complete(con,batch))
            con.execute("INSERT INTO ETLBatch VALUES (?,?,current_timestamp)",[batch,day])
            con.execute("COMMIT")
            observer.stop()
            con.execute("CHECKPOINT")
            validation["commit_and_validation_inclusive_seconds"] = time.perf_counter()-start
            print("Batch",batch,"committed; validation passed",flush=True)
        if observer.errors:
            raise ValueError('Visibility checks failed: '+repr(observer.errors))
        con.execute("BEGIN TRANSACTION")
        for batch in (1,2,3):
            import_audits(con,data/("Batch%d" % batch),batch)
        import_audits(con,data,0)
        con.execute("COMMIT")
        con.execute("CHECKPOINT")
        evidence["audit_counts"]=audit_counts(con)
        evidence['source_reconciliation']=reconcile(data,database,connection=con)
        stable_counts=all(x['passed'] for x in evidence['audit_counts']['checks'] if x['check']!='DOB alerts')
        dob_source=all(x['source_reconciles'] for x in evidence['source_reconciliation']['dob'])
        evidence['required_source_checks_passed']=stable_counts and dob_source
        if not evidence['required_source_checks_passed']:
            raise ValueError("Source audit count checks failed: "+repr(evidence["audit_counts"]))
        evidence['extended_audit']=extended_audit(con)
        print('Extended audit failures:',len(evidence['extended_audit']['failures']),flush=True)
        source_text=(data/'digen_report.txt').read_text()
        source_rows=[int(re.search(r'TotalRecords for Batch%d: (\d+)' % b,source_text).group(1)) for b in (1,2,3)]
        seconds=[(phase_stamps[i+1]-phase_stamps[i]).total_seconds() for i in range(3)]
        observed=[n/s for n,s in zip(source_rows,seconds)]
        capped=[source_rows[1]/max(seconds[1],1800),source_rows[2]/max(seconds[2],1800)]
        evidence['phase_metrics']={'source_rows':source_rows,'pcr_utc':[x.isoformat() for x in phase_stamps],
             'pcr_elapsed_seconds':seconds,'observed_rows_per_second':observed,
             'incremental_spec_capped_rows_per_second':capped,
             'combined_spec_formula_rps':math.trunc(math.sqrt(observed[0]*min(capped))),
             'official_result':False,'note':'Course measurement includes internal validation and a custom independent visibility observer. Not an audited TPC-DI result.'}
        evidence['visibility']={'samples':observer.samples,'errors':observer.errors,'passed':not observer.errors}
        evidence["completed"] = True
    except BaseException as exc:
        try:
            con.execute("ROLLBACK")
        except duckdb.Error:
            pass
        evidence.update(completed=False,error=str(exc),traceback=traceback.format_exc())
        raise
    finally:
        observer.close()
        con.close()
        evidence["database_bytes"] = database.stat().st_size
        rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        evidence['peak_process_rss_bytes']=rss if platform.system()=='Darwin' else rss*1024
        evidence["free_disk_bytes"] = shutil.disk_usage(database.parent).free
        report.parent.mkdir(exist_ok=True,parents=True)
        report.write_text(json.dumps(evidence,indent=2,default=str)+"\n")
        print("Evidence:",report,flush=True)


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data",type=Path,default=root/"data/sf3")
    parser.add_argument("--database",type=Path,required=True)
    parser.add_argument("--report",type=Path,required=True)
    parser.add_argument("--memory-limit",choices=['2GB','3GB','4GB','6GB'],default='4GB')
    args = parser.parse_args()
    run(args.data.resolve(),args.database.resolve(),args.report.resolve(),args.memory_limit)
