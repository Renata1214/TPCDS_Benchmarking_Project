"""Per-phase validation logs, PCR timestamps, and independent visibility reads."""
from datetime import datetime, timezone
from pathlib import Path
import threading
from .common import records

SQL_DIR=Path(__file__).resolve().parents[1]/'sql/validation'


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def batch_validation(con,batch):
    sql=(SQL_DIR/'batch_validation.sql').read_text().replace('{{batch_id}}',str(batch))
    con.execute(sql)


def phase_complete(con,batch):
    stamp=now()
    con.execute("INSERT INTO DImessages VALUES (?,?,'Phase Complete Record','Batch Complete','PCR',NULL)",[stamp,batch])
    return stamp


class Visibility:
    """Use a separate session that can see only committed warehouse versions.

    Read a consistent snapshot in one transaction. This is a course visibility
    observer; it is not claimed to be the original Appendix-C SQL verbatim.
    """
    def __init__(self,con):
        self.session=con.cursor()
        self.stop_event=threading.Event()
        self.batch=0
        self.thread=None
        self.errors=[]
        self.samples=[]

    def sample(self):
        try:
            self.session.execute('BEGIN TRANSACTION')
            rows=records(self.session,"""SELECT 'FactCashBalances' Dataset,count(*) n FROM FactCashBalances
              UNION ALL SELECT 'FactHoldings',count(*) FROM FactHoldings
              UNION ALL SELECT 'FactMarketHistory',count(*) FROM FactMarketHistory
              UNION ALL SELECT 'FactWatches',count(*) FROM FactWatches""")
            # A second query in the same read snapshot checks all four fact joins.
            joined=self.session.execute("""SELECT
              (SELECT count(*) FROM FactCashBalances f JOIN DimAccount a ON f.SK_AccountID=a.SK_AccountID JOIN DimCustomer c ON f.SK_CustomerID=c.SK_CustomerID JOIN DimDate d ON f.SK_DateID=d.SK_DateID),
              (SELECT count(*) FROM FactHoldings f JOIN DimAccount a ON f.SK_AccountID=a.SK_AccountID JOIN DimCustomer c ON f.SK_CustomerID=c.SK_CustomerID JOIN DimSecurity s ON f.SK_SecurityID=s.SK_SecurityID JOIN DimCompany c2 ON f.SK_CompanyID=c2.SK_CompanyID JOIN DimDate d ON f.SK_DateID=d.SK_DateID JOIN DimTime t ON f.SK_TimeID=t.SK_TimeID),
              (SELECT count(*) FROM FactMarketHistory f JOIN DimSecurity s ON f.SK_SecurityID=s.SK_SecurityID JOIN DimCompany c ON f.SK_CompanyID=c.SK_CompanyID JOIN DimDate d ON f.SK_DateID=d.SK_DateID),
              (SELECT count(*) FROM FactWatches f JOIN DimCustomer c ON f.SK_CustomerID=c.SK_CustomerID JOIN DimSecurity s ON f.SK_SecurityID=s.SK_SecurityID JOIN DimDate d ON f.SK_DateID_DatePlaced=d.SK_DateID)
              """).fetchone()
            self.session.execute('COMMIT')
            sample={'batch_in_progress':self.batch,'utc':now().isoformat(),'rows':rows,'joined_counts':list(joined),
                    'passed':all(r['n']==n for r,n in zip(rows,joined))}
            self.samples.append(sample)
            if not sample['passed']:
                self.errors.append('A committed visibility snapshot had missing fact references')
        except Exception as exc:
            try:self.session.execute('ROLLBACK')
            except Exception:pass
            self.errors.append(str(exc))

    def _loop(self):
        while not self.stop_event.wait(30):
            self.sample()

    def start(self,batch):
        self.batch=batch
        self.sample()
        self.stop_event.clear()
        self.thread=threading.Thread(target=self._loop,daemon=True)
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        if self.thread:self.thread.join()
        self.sample()

    def close(self):
        self.session.close()


def extended_audit(con):
    sql=(SQL_DIR/'appendix_a_duckdb.sql').read_text()
    rows=records(con,sql)
    failures=[r for r in rows if r['Result']!='OK']
    # Keep every original failure visible. Do not remove/reword audit checks or
    # change transformations merely to hide generator/specification conflicts.
    return {'checks':rows,'passed':not failures,'failures':failures,
            'source':'Community DuckDB port of TPC-DI Appendix A; see sql/validation/NOTICE.md',
            'certified':False}
