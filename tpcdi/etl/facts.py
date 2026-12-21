"""Set-based trade and fact transformations (TPC-DI clauses 4.5 / 4.6)."""
from .common import date_id


def trade(con,batch):
    historical = batch == 1
    if historical:
        con.execute("""CREATE OR REPLACE TEMP TABLE trade_input AS
          SELECT t.*, h.first_time,h.create_time,h.close_time FROM src_Trade t JOIN (
            SELECT h.TH_T_ID, min(TH_DTS) first_time,
              min(TH_DTS) FILTER(WHERE TH_ST_ID='PNDG' OR (TH_ST_ID='SBMT' AND t.T_TT_ID IN ('TMB','TMS'))) create_time,
              max(TH_DTS) FILTER(WHERE TH_ST_ID IN ('CMPT','CNCL')) close_time
            FROM src_TradeHistory h JOIN src_Trade t ON h.TH_T_ID=t.T_ID GROUP BY h.TH_T_ID
          ) h ON h.TH_T_ID=t.T_ID""")
        existing = "LEFT JOIN DimTrade old ON false"
        sec_range = "CAST(t.first_time AS DATE)>=s.EffectiveDate AND CAST(t.first_time AS DATE)<s.EndDate"
        acct_range = "CAST(t.first_time AS DATE)>=a.EffectiveDate AND CAST(t.first_time AS DATE)<a.EndDate"
    else:
        con.execute("""CREATE OR REPLACE TEMP TABLE trade_input AS
          SELECT * EXCLUDE(rn),coalesce(insert_time,T_DTS) first_time, insert_time create_time,
            CASE WHEN T_ST_ID IN ('CMPT','CNCL') THEN T_DTS END close_time
          FROM (SELECT *,min(T_DTS) FILTER(WHERE CDC_FLAG='I') OVER(PARTITION BY T_ID) insert_time,
            row_number() OVER(PARTITION BY T_ID ORDER BY CDC_DSN DESC) rn FROM src_Trade) WHERE rn=1""")
        existing = "LEFT JOIN DimTrade old ON old.TradeID=t.T_ID"
        sec_range,acct_range = "s.IsCurrent","a.IsCurrent"
    con.execute("""CREATE OR REPLACE TEMP TABLE trade_changes AS SELECT
      t.T_ID TradeID,coalesce(old.SK_BrokerID,a.SK_BrokerID) SK_BrokerID,
      coalesce(old.SK_CreateDateID,CAST(strftime(t.create_time,'%%Y%%m%%d') AS BIGINT)) SK_CreateDateID,
      coalesce(old.SK_CreateTimeID,CAST(strftime(t.create_time,'%%H%%M%%S') AS BIGINT)) SK_CreateTimeID,
      coalesce(CAST(strftime(t.close_time,'%%Y%%m%%d') AS BIGINT),old.SK_CloseDateID) SK_CloseDateID,
      coalesce(CAST(strftime(t.close_time,'%%H%%M%%S') AS BIGINT),old.SK_CloseTimeID) SK_CloseTimeID,
      st.ST_NAME Status, tt.TT_NAME "Type",t.T_IS_CASH CashFlag,
      coalesce(old.SK_SecurityID,s.SK_SecurityID) SK_SecurityID,
      coalesce(old.SK_CompanyID,s.SK_CompanyID) SK_CompanyID,
      t.T_QTY Quantity,t.T_BID_PRICE BidPrice,
      coalesce(old.SK_CustomerID,a.SK_CustomerID) SK_CustomerID,
      coalesce(old.SK_AccountID,a.SK_AccountID) SK_AccountID,
      t.T_EXEC_NAME ExecutedBy,t.T_TRADE_PRICE TradePrice,t.T_CHRG Fee,t.T_COMM Commission,t.T_TAX Tax,
      coalesce(old.BatchID,%d) BatchID
      FROM trade_input t %s
      LEFT JOIN DimSecurity s ON t.T_S_SYMB=s.Symbol AND %s
      LEFT JOIN DimAccount a ON t.T_CA_ID=a.AccountID AND %s
      JOIN StatusType st ON t.T_ST_ID=st.ST_ID JOIN TradeType tt ON t.T_TT_ID=tt.TT_ID
      """ % (batch,existing,sec_range,acct_range))
    for column,text,source in (("Commission","Invalid trade commission","T_COMM"),("Fee","Invalid trade fee","T_CHRG")):
        con.execute("""INSERT INTO DImessages SELECT current_timestamp,?,'DimTrade',?,'Alert',
          'T_ID = '||TradeID||', %s = '||%s FROM trade_changes WHERE %s>TradePrice*Quantity""" % (source,column,column),[batch,text])
    con.execute("DELETE FROM DimTrade WHERE TradeID IN (SELECT TradeID FROM trade_changes)")
    con.execute("INSERT INTO DimTrade BY NAME SELECT * FROM trade_changes")
    con.execute("DROP TABLE trade_changes")
    con.execute("DROP TABLE trade_input")


def cash(con,batch,day):
    if batch == 1:
        con.execute("""CREATE OR REPLACE TEMP TABLE cash_changes AS
          SELECT CT_CA_ID,CAST(CT_DTS AS DATE) cash_day,sum(CT_AMT) amount
          FROM src_CashTransaction GROUP BY CT_CA_ID,cash_day""")
        cash_expr = "sum(c.amount) OVER(PARTITION BY c.CT_CA_ID ORDER BY c.cash_day ROWS UNBOUNDED PRECEDING)"
        previous = ""
        account_range = "c.cash_day>=a.EffectiveDate AND c.cash_day<a.EndDate"
    else:
        con.execute("""CREATE OR REPLACE TEMP TABLE cash_changes AS
          SELECT CT_CA_ID,?::DATE cash_day,sum(CT_AMT) amount FROM src_CashTransaction GROUP BY CT_CA_ID""",[day])
        con.execute("""CREATE OR REPLACE TEMP TABLE prior_cash AS SELECT a.AccountID,f.Cash FROM FactCashBalances f
          JOIN DimAccount a USING(SK_AccountID)
          QUALIFY row_number() OVER(PARTITION BY a.AccountID ORDER BY f.SK_DateID DESC)=1""")
        previous = "LEFT JOIN prior_cash p ON p.AccountID=c.CT_CA_ID"
        cash_expr = "coalesce(p.Cash,0)+c.amount"
        account_range = "a.IsCurrent"
    con.execute("""INSERT INTO FactCashBalances SELECT a.SK_CustomerID,a.SK_AccountID,d.SK_DateID,%s,%d
      FROM cash_changes c LEFT JOIN DimAccount a ON c.CT_CA_ID=a.AccountID AND %s
      JOIN DimDate d ON c.cash_day=d.DateValue %s""" % (cash_expr,batch,account_range,previous))
    con.execute("DROP TABLE cash_changes")


def holdings(con,batch):
    con.execute("""INSERT INTO FactHoldings SELECT h.HH_H_T_ID,h.HH_T_ID,t.SK_CustomerID,t.SK_AccountID,
      t.SK_SecurityID,t.SK_CompanyID,t.SK_CloseDateID,t.SK_CloseTimeID,t.TradePrice,h.HH_AFTER_QTY,?
      FROM src_HoldingHistory h LEFT JOIN DimTrade t ON h.HH_T_ID=t.TradeID""",[batch])


def market(con,batch):
    # Natural symbol partitioning preserves the year window across SCD key changes.
    old = "" if batch == 1 else """UNION ALL SELECT d.DateValue,s.Symbol,f.ClosePrice,f.DayHigh,f.DayLow,f.Volume, false is_new
       FROM FactMarketHistory f JOIN DimSecurity s USING(SK_SecurityID) JOIN DimDate d USING(SK_DateID)
       WHERE d.DateValue > (SELECT min(DM_DATE)-INTERVAL 1 YEAR FROM src_DailyMarket)"""
    con.execute("""CREATE OR REPLACE TEMP TABLE market_window AS
      SELECT *, max(DM_HIGH) OVER w high52,min(DM_LOW) OVER w low52,
        arg_min(DM_DATE,-CAST(DM_HIGH*100 AS BIGINT)*100000000+CAST(strftime(DM_DATE,'%%Y%%m%%d') AS BIGINT)) OVER w high_date,
        arg_min(DM_DATE,CAST(DM_LOW*100 AS BIGINT)*100000000+CAST(strftime(DM_DATE,'%%Y%%m%%d') AS BIGINT)) OVER w low_date
      FROM (SELECT * EXCLUDE(CDC_FLAG,CDC_DSN),true is_new FROM src_DailyMarket %s)
      WINDOW w AS (PARTITION BY DM_S_SYMB ORDER BY DM_DATE RANGE BETWEEN INTERVAL '1 year -1 day' PRECEDING AND CURRENT ROW)
      """ % old if batch > 1 else """CREATE OR REPLACE TEMP TABLE market_window AS
      SELECT *,true is_new,max(DM_HIGH) OVER w high52,min(DM_LOW) OVER w low52,
        arg_min(DM_DATE,-CAST(DM_HIGH*100 AS BIGINT)*100000000+CAST(strftime(DM_DATE,'%Y%m%d') AS BIGINT)) OVER w high_date,
        arg_min(DM_DATE,CAST(DM_LOW*100 AS BIGINT)*100000000+CAST(strftime(DM_DATE,'%Y%m%d') AS BIGINT)) OVER w low_date
      FROM src_DailyMarket
      WINDOW w AS (PARTITION BY DM_S_SYMB ORDER BY DM_DATE RANGE BETWEEN INTERVAL '1 year -1 day' PRECEDING AND CURRENT ROW)""")
    con.execute("""CREATE OR REPLACE TEMP TABLE earnings AS
      SELECT c.CompanyID,f.FI_QTR_START_DATE+INTERVAL 3 MONTH earnings_date,
        sum(FI_BASIC_EPS) OVER(PARTITION BY c.CompanyID ORDER BY FI_QTR_START_DATE ROWS BETWEEN 3 PRECEDING AND CURRENT ROW) eps
      FROM Financial f JOIN DimCompany c USING(SK_CompanyID)""")
    condition = "s.IsCurrent" if batch > 1 else "m.DM_DATE>=s.EffectiveDate AND m.DM_DATE<s.EndDate"
    con.execute("""CREATE OR REPLACE TEMP TABLE market_changes AS SELECT m.*,s.SK_SecurityID,s.SK_CompanyID,s.Dividend,e.eps
      FROM market_window m LEFT JOIN DimSecurity s ON m.DM_S_SYMB=s.Symbol AND %s
      LEFT JOIN DimCompany c ON s.SK_CompanyID=c.SK_CompanyID
      ASOF LEFT JOIN earnings e ON c.CompanyID=e.CompanyID AND m.DM_DATE>=e.earnings_date
      WHERE m.is_new""" % condition)
    con.execute("DROP TABLE market_window")
    con.execute("DROP TABLE earnings")
    con.execute("""INSERT INTO FactMarketHistory SELECT SK_SecurityID,SK_CompanyID,
      CAST(strftime(DM_DATE,'%Y%m%d') AS BIGINT),rounded_ratio(DM_CLOSE,eps,1),
      rounded_ratio(Dividend,DM_CLOSE,100),high52,CAST(strftime(high_date,'%Y%m%d') AS BIGINT),
      low52,CAST(strftime(low_date,'%Y%m%d') AS BIGINT),DM_CLOSE,DM_HIGH,DM_LOW,DM_VOL,? FROM market_changes""",[batch])
    con.execute("""INSERT INTO DImessages SELECT current_timestamp,?,'FactMarketHistory','No earnings for company','Alert',
      'DM_S_SYMB = '||DM_S_SYMB FROM market_changes WHERE eps IS NULL""",[batch])
    con.execute("DROP TABLE market_changes")


def watches(con,batch):
    seq = ",CDC_DSN" if batch > 1 else ""
    con.execute("""CREATE OR REPLACE TEMP TABLE watch_events AS SELECT *,
      sum(CASE WHEN W_ACTION='ACTV' THEN 1 ELSE 0 END) OVER(PARTITION BY W_C_ID,W_S_SYMB ORDER BY W_DTS%s ROWS UNBOUNDED PRECEDING) watch_cycle
      FROM src_WatchHistory""" % seq)
    if batch > 1:
        con.execute("""UPDATE FactWatches f SET SK_DateID_DateRemoved=CAST(strftime(e.W_DTS,'%Y%m%d') AS BIGINT),BatchID=?
          FROM watch_events e,DimCustomer c,DimSecurity s
          WHERE f.SK_CustomerID=c.SK_CustomerID AND f.SK_SecurityID=s.SK_SecurityID
          AND c.CustomerID=e.W_C_ID AND s.Symbol=e.W_S_SYMB AND e.watch_cycle=0 AND e.W_ACTION='CNCL'
          AND f.SK_DateID_DateRemoved IS NULL""",[batch])
    customer_condition = "c.IsCurrent" if batch > 1 else "CAST(w.W_DTS AS DATE)>=c.EffectiveDate AND CAST(w.W_DTS AS DATE)<c.EndDate"
    security_condition = "s.IsCurrent" if batch > 1 else "CAST(w.W_DTS AS DATE)>=s.EffectiveDate AND CAST(w.W_DTS AS DATE)<s.EndDate"
    con.execute("""INSERT INTO FactWatches SELECT c.SK_CustomerID,s.SK_SecurityID,
      CAST(strftime(w.W_DTS,'%%Y%%m%%d') AS BIGINT),CAST(strftime(r.removed,'%%Y%%m%%d') AS BIGINT),%d
      FROM watch_events w LEFT JOIN (SELECT W_C_ID,W_S_SYMB,watch_cycle,max(W_DTS) removed FROM watch_events
        WHERE W_ACTION='CNCL' GROUP BY W_C_ID,W_S_SYMB,watch_cycle) r USING(W_C_ID,W_S_SYMB,watch_cycle)
      LEFT JOIN DimCustomer c ON w.W_C_ID=c.CustomerID AND %s
      LEFT JOIN DimSecurity s ON w.W_S_SYMB=s.Symbol AND %s WHERE w.W_ACTION='ACTV'""" % (batch,customer_condition,security_condition))
