"""Explain raw audit discrepancies from independent source evidence, without changing audit results."""
import argparse,json,sys,xml.etree.ElementTree as ET
from pathlib import Path
from datetime import date
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import duckdb
from collections import Counter
from etl.schema import SOURCES,fields


def reconcile(data,database,connection=None):
 own_connection=connection is None
 c=connection if connection is not None else duckdb.connect(str(database),read_only=True)
 new_bad=update_bad=0;days=Counter();dob_counts={1:0,2:0,3:0}
 batch_day=date.fromisoformat((data/'Batch1/BatchDate.txt').read_text().strip())
 try:earliest=batch_day.replace(year=batch_day.year-100)
 except ValueError:earliest=batch_day.replace(year=batch_day.year-100,day=28)
 for _,a in ET.iterparse(str(data/'Batch1/CustomerMgmt.xml'),events=('end',)):
  if a.tag.rsplit('}',1)[-1]!='Action':continue
  customer=a.find('Customer');kind=a.get('ActionType');tier=customer.get('C_TIER')
  if kind in ('NEW','UPDCUST','INACT'):days[(customer.get('C_ID'),a.get('ActionTS')[:10])]+=1
  if kind=='NEW' and tier not in ('1','2','3'):new_bad+=1
  if kind=='UPDCUST' and 'C_TIER' in customer.attrib and tier not in ('1','2','3'):update_bad+=1
  if kind in ('NEW','UPDCUST') and customer.get('C_DOB'):
   birthday=date.fromisoformat(customer.get('C_DOB'))
   if birthday<earliest or birthday>batch_day:dob_counts[1]+=1
  a.clear()
 expected=c.execute("SELECT sum(Value) FROM Audit WHERE BatchID=1 AND Attribute='C_TIER_INV'").fetchone()[0]
 logged=c.execute("SELECT count(*) FROM DImessages WHERE BatchID=1 AND MessageText='Invalid customer tier'").fetchone()[0]
 target_pairs={(str(cid),str(day)) for cid,day in c.execute('SELECT CustomerID,EffectiveDate FROM DimCustomer WHERE BatchID=1').fetchall()}
 target_history=len(target_pairs)
 audit_min=c.execute("SELECT sum(CASE WHEN Attribute='C_ID_HIST' THEN -Value ELSE Value END) FROM Audit WHERE DataSet='DimCustomer' AND BatchID=1 AND Attribute IN ('C_NEW','C_UPDCUST','C_INACT','C_ID_HIST')").fetchone()[0]
 cdc=[]
 for batch in (2,3):
  columns={**fields('CDC_FLAG CDC_DSN:i'),**SOURCES['Trade']}
  c.register('_cdc',c.read_csv(str(data/('Batch%d'%batch)/'Trade.txt'),header=False,sep='|',quotechar='',columns=columns,na_values=''))
  records=c.execute('''SELECT count(*) FROM _cdc s JOIN DimTrade t ON s.T_ID=t.TradeID
    WHERE s.T_ST_ID IN ('CMPT','CNCL') AND t.BatchID<? AND
      CAST(strftime(s.T_DTS,'%Y%m%d') AS BIGINT)=t.SK_CloseDateID''',[batch]).fetchone()[0]
  cdc.append({'update_batch':batch,'source_closures_of_earlier_batch_trades':records})
  c.register('_cdc%d'%batch,c.read_csv(str(data/('Batch%d'%batch)/'Trade.txt'),header=False,sep='|',quotechar='',columns=columns,na_values=''))
  customer_columns={**fields('CDC_FLAG CDC_DSN:i'),**SOURCES['Customer']}
  c.register('_customer_cdc',c.read_csv(str(data/('Batch%d'%batch)/'Customer.txt'),header=False,sep='|',quotechar='',columns=customer_columns,na_values=''))
  d=(data/('Batch%d'%batch)/'BatchDate.txt').read_text().strip()
  dob_counts[batch]=c.execute('SELECT count(*) FROM _customer_cdc WHERE C_DOB<?::DATE-INTERVAL 100 YEAR OR C_DOB>?::DATE',[d,d]).fetchone()[0]
 c.register('_terminal_cdc',c.sql("SELECT * FROM _cdc2 WHERE T_ST_ID IN ('CMPT','CNCL') UNION ALL SELECT * FROM _cdc3 WHERE T_ST_ID IN ('CMPT','CNCL')"))
 bad_sql="""SELECT t.TradeID,t.BatchID,t.SK_CloseDateID,t.SK_CloseTimeID FROM DimTrade t
   JOIN DimDate d ON t.SK_CloseDateID=d.SK_DateID JOIN DimDate created ON t.SK_CreateDateID=created.SK_DateID
   JOIN Audit first_day ON first_day.DataSet='Batch' AND first_day.Attribute='FirstDay' AND first_day.BatchID=t.BatchID
   JOIN Audit last_day ON last_day.DataSet='Batch' AND last_day.Attribute='LastDay' AND last_day.BatchID=t.BatchID
   WHERE d.DateValue<first_day.Date OR d.DateValue>last_day.Date OR d.DateValue<created.DateValue"""
 bad_count=c.execute('SELECT count(*) FROM ('+bad_sql+')').fetchone()[0]
 matched_count=c.execute("""SELECT count(DISTINCT b.TradeID) FROM ("""+bad_sql+""") b JOIN _terminal_cdc s
   ON b.TradeID=s.T_ID AND b.SK_CloseDateID=CAST(strftime(s.T_DTS,'%Y%m%d') AS BIGINT)
   AND b.SK_CloseTimeID=CAST(strftime(s.T_DTS,'%H%M%S') AS BIGINT)""").fetchone()[0]
 dob=[]
 for b,n in dob_counts.items():
  logged_dob=c.execute("SELECT count(*) FROM DImessages WHERE BatchID=? AND MessageText='DOB out of range'",[b]).fetchone()[0]
  audit_dob=c.execute("SELECT sum(Value) FROM Audit WHERE BatchID=? AND Attribute IN ('C_DOB_TO','C_DOB_TY')",[b]).fetchone()[0]
  dob.append({'batch':b,'invalid_dates_in_source':n,'logged_alerts':logged_dob,'generator_audit_expected':audit_dob,'source_reconciles':n==logged_dob})
 result={'dob':dob,'tier':{'new_invalid_input_events':new_bad,'explicit_update_invalid_events':update_bad,
   'generator_audit_expected':expected,'logged_alerts':logged,
   'source_reconciles':expected==new_bad and logged==new_bad+update_bad,
   'explanation':'The shipped CustomerMgmt-Audit.xml increments C_TIER_INV only inside an if(cdcFlag.equals("NEW")) guard. Clause 4.5.4.4 does not exempt explicit UPDCUST tier changes.'},
   'trade_closure_updates':cdc,
   'history_grain':{'input_customer_events':sum(days.values()),'unique_customer_key_days':len(days),
    'coalesced_same_day_events':sum(days.values())-len(days),'target_historical_versions':target_history,
    'raw_audit_minimum':audit_min,'source_key_day_pairs_match':target_pairs==set(days),'source_reconciles':target_pairs==set(days) and sum(days.values())==audit_min},
   'trade_date_check':{'raw_out_of_creation_window_closures':bad_count,'matching_source_terminal_updates':matched_count,
     'source_reconciles':bad_count>0 and matched_count==bad_count},
   'explanation':'Clause 4.6.7.2 keeps DimTrade.BatchID from initial creation. An existing trade may close in a later batch; the raw audit date-window check nevertheless uses its creation BatchID window.',
   'raw_audit_overridden':False}
 if own_connection:c.close()
 return result

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--data',required=True,type=Path);p.add_argument('--database',required=True,type=Path);p.add_argument('--report',required=True,type=Path)
 a=p.parse_args();r=reconcile(a.data.resolve(),a.database.resolve());a.report.write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
