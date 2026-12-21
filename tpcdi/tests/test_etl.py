import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import unittest
from datetime import date
from decimal import Decimal
import xml.etree.ElementTree as ET
import duckdb
from etl.common import History, phone
from etl.customers import flatten
from etl.schema import create_warehouse,SOURCES,fields
from etl.customers import incremental
from etl import facts


class TransformationTests(unittest.TestCase):
    def setUp(self):
        self.con=duckdb.connect()
        create_warehouse(self.con)

    def tearDown(self):
        self.con.close()

    def test_daily_dimension_and_expiry(self):
        history=History(self.con,'DimAccount','AccountID','SK_AccountID')
        first=history.put({'AccountID':8,'AccountDesc':'start'},date(2024,1,1),1)
        second=history.put({'AccountID':8,'AccountDesc':'amended'},date(2024,1,1),1)
        self.assertEqual(first['SK_AccountID'],second['SK_AccountID'])
        history.flush()
        history=History(self.con,'DimAccount','AccountID','SK_AccountID')
        history.put({'AccountID':8,'AccountDesc':'next'},date(2024,1,2),2)
        history.flush()
        rows=self.con.execute('SELECT AccountDesc,IsCurrent,EndDate FROM DimAccount ORDER BY EffectiveDate').fetchall()
        self.assertEqual(rows,[('amended',False,date(2024,1,2)),('next',True,date(9999,12,31))])

    def test_xml_missing_and_empty_differ(self):
        row=flatten(ET.fromstring('<Customer C_ID="1"><Name><C_M_NAME/></Name></Customer>'))
        self.assertIn('Name/C_M_NAME',row)
        self.assertIsNone(row['Name/C_M_NAME'])
        self.assertNotIn('Name/C_F_NAME',row)

    def test_phone_rules(self):
        self.assertEqual(phone('1','212','555-0123','99'),'+1 (212) 555-012399')
        self.assertEqual(phone(None,'212','555-0123',None),'(212) 555-0123')
        self.assertEqual(phone('1',None,'555-0123',None),'555-0123')
        self.assertIsNone(phone('1','212',None,'9'))

    def test_exact_ratio_rounding_and_zero(self):
        row=self.con.execute('''SELECT rounded_ratio(0.01::DECIMAL(15,2),2.00::DECIMAL(15,2),1),
           rounded_ratio(-0.01::DECIMAL(15,2),2.00::DECIMAL(15,2),1),
           rounded_ratio(1.00::DECIMAL(15,2),0.00::DECIMAL(15,2),1)''').fetchone()
        self.assertEqual(row,(Decimal('0.01'),Decimal('-0.01'),None))

    def test_cash_carries_across_changed_surrogate(self):
        c=self.con
        c.execute("INSERT INTO DimAccount(SK_AccountID,AccountID,SK_CustomerID,IsCurrent,EffectiveDate,EndDate) VALUES (10,7,100,false,'2024-01-01','2024-01-02'),(11,7,101,true,'2024-01-02','9999-12-31')")
        c.execute("INSERT INTO DimDate(SK_DateID,DateValue) VALUES (20240102,'2024-01-02')")
        c.execute('INSERT INTO FactCashBalances VALUES (100,10,20240101,100.10,1)')
        c.execute("CREATE TABLE src_CashTransaction AS SELECT 7::BIGINT CT_CA_ID,TIMESTAMP '2024-01-02 12:00:00' CT_DTS,3.21::DECIMAL(15,2) CT_AMT")
        facts.cash(c,2,date(2024,1,2))
        self.assertEqual(c.execute('SELECT SK_AccountID,Cash FROM FactCashBalances WHERE BatchID=2').fetchone(),(11,Decimal('103.31')))

    def test_market_calendar_year_boundary_and_tie(self):
        c=self.con
        c.execute("INSERT INTO DimCompany(SK_CompanyID,CompanyID) VALUES (1,1)")
        c.execute("INSERT INTO DimSecurity(SK_SecurityID,Symbol,SK_CompanyID,Dividend,IsCurrent,EffectiveDate,EndDate) VALUES (1,'X',1,1,true,'2000-01-01','9999-12-31')")
        c.execute("INSERT INTO Financial(SK_CompanyID,FI_QTR_START_DATE,FI_BASIC_EPS) VALUES (1,'2023-10-01',2)")
        c.execute("""CREATE TABLE src_DailyMarket(DM_DATE DATE,DM_S_SYMB VARCHAR,DM_CLOSE DECIMAL(15,2),DM_HIGH DECIMAL(15,2),DM_LOW DECIMAL(15,2),DM_VOL BIGINT)""")
        c.execute("INSERT INTO src_DailyMarket VALUES ('2023-03-01','X',10,99,1,1),('2023-03-02','X',10,20,5,1),('2024-02-29','X',10,20,5,1),('2024-03-01','X',10,15,7,1)")
        facts.market(c,1)
        row=c.execute('SELECT FiftyTwoWeekHigh,SK_FiftyTwoWeekHighDate,FiftyTwoWeekLow,SK_FiftyTwoWeekLowDate,PERatio FROM FactMarketHistory WHERE SK_DateID=20240301').fetchone()
        self.assertEqual(row,(Decimal('20.00'),20230302,Decimal('5.00'),20230302,Decimal('5.00')))

    def test_trade_update_keeps_original_dimension_references(self):
        c=self.con
        c.execute("INSERT INTO DimSecurity(SK_SecurityID,Symbol,SK_CompanyID,IsCurrent) VALUES (11,'X',21,true)")
        c.execute("INSERT INTO DimAccount(SK_AccountID,AccountID,SK_CustomerID,SK_BrokerID,IsCurrent) VALUES (31,7,41,51,true)")
        c.execute("INSERT INTO StatusType VALUES ('CMPT','Completed')")
        c.execute("INSERT INTO TradeType VALUES ('TMB','Market Buy',0,1)")
        c.execute('''INSERT INTO DimTrade(TradeID,SK_SecurityID,SK_CompanyID,SK_AccountID,SK_CustomerID,SK_BrokerID,
          SK_CreateDateID,SK_CreateTimeID,BatchID) VALUES (1,10,20,30,40,50,20240101,120000,1)''')
        c.execute("""CREATE TABLE src_Trade AS SELECT 'U' CDC_FLAG,1 CDC_DSN,1 T_ID,TIMESTAMP '2024-01-02 13:00:00' T_DTS,
          'CMPT' T_ST_ID,'TMB' T_TT_ID,true T_IS_CASH,'X' T_S_SYMB,2 T_QTY,5::DECIMAL(15,2) T_BID_PRICE,
          7 T_CA_ID,'person' T_EXEC_NAME,5::DECIMAL(15,2) T_TRADE_PRICE,0::DECIMAL(15,2) T_CHRG,
          0::DECIMAL(15,2) T_COMM,0::DECIMAL(15,2) T_TAX""")
        facts.trade(c,2)
        row=c.execute('SELECT SK_SecurityID,SK_CompanyID,SK_AccountID,SK_CustomerID,SK_BrokerID,SK_CreateDateID,SK_CloseDateID,BatchID FROM DimTrade').fetchone()
        self.assertEqual(row,(10,20,30,40,50,20240101,20240102,1))

    def test_watch_cancellation_finds_original_surrogates(self):
        c=self.con
        c.execute("INSERT INTO DimCustomer(SK_CustomerID,CustomerID,IsCurrent) VALUES (100,7,false),(101,7,true)")
        c.execute("INSERT INTO DimSecurity(SK_SecurityID,Symbol,IsCurrent) VALUES (10,'X',false),(11,'X',true)")
        c.execute("INSERT INTO FactWatches VALUES (100,10,20240101,NULL,1)")
        c.execute("""CREATE TABLE src_WatchHistory AS SELECT 1 CDC_DSN,7 W_C_ID,'X' W_S_SYMB,
          TIMESTAMP '2024-01-02 12:00:00' W_DTS,'CNCL' W_ACTION UNION ALL
          SELECT 2,7,'X',TIMESTAMP '2024-01-02 13:00:00','ACTV'""")
        facts.watches(c,2)
        rows=c.execute('SELECT * FROM FactWatches ORDER BY SK_DateID_DatePlaced').fetchall()
        self.assertEqual(rows,[(100,10,20240101,20240102,2),(101,11,20240102,None,2)])

    def test_customer_insert_then_update_same_batch(self):
        c=self.con
        c.execute("INSERT INTO StatusType VALUES ('ACTV','Active')")
        columns={**fields('CDC_FLAG CDC_DSN:i'),**SOURCES['Customer']}
        c.execute('CREATE TABLE src_Customer ('+','.join('"'+n+'" '+t for n,t in columns.items())+')')
        acols={**fields('CDC_FLAG CDC_DSN:i'),**SOURCES['Account']}
        c.execute('CREATE TABLE src_Account ('+','.join('"'+n+'" '+t for n,t in acols.items())+')')
        base={'C_ID':1,'C_TAX_ID':'123-45-6789','C_ST_ID':'ACTV','C_L_NAME':'Test','C_F_NAME':'First',
              'C_TIER':1,'C_DOB':date(1980,1,1),'C_ADLINE1':'Street','C_ZIPCODE':'12345','C_CITY':'City','C_STATE_PROV':'State'}
        rows=[]
        for flag,dsn,name in [('I',1,'First'),('U',2,'Final')]:
            row=dict(base,CDC_FLAG=flag,CDC_DSN=dsn,C_F_NAME=name)
            if flag=='I':row.update(C_TIER=9,C_DOB=date(2100,1,1))
            rows.append([row.get(n) for n in columns])
        c.executemany('INSERT INTO src_Customer VALUES ('+','.join('?' for _ in columns)+')',rows)
        incremental(c,None,2,date(2024,1,2),{})
        self.assertEqual(c.execute('SELECT CustomerID,FirstName,BatchID,IsCurrent FROM DimCustomer').fetchall(),[(1,'Final',2,True)])
        self.assertEqual(c.execute('SELECT count(*) FROM DImessages WHERE MessageType=\'Alert\'').fetchone()[0],2)


if __name__=='__main__':
    unittest.main()
