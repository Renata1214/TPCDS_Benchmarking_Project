"""Independent warehouse invariants and selected source-to-target checks."""
from .schema import TABLES

HISTORIES = {"DimCompany":("CompanyID","SK_CompanyID"),"DimSecurity":("Symbol","SK_SecurityID"),
             "DimBroker":("BrokerID","SK_BrokerID"),"DimCustomer":("CustomerID","SK_CustomerID"),
             "DimAccount":("AccountID","SK_AccountID")}


def validate(con,batch,before_watches=0):
    checks = []

    def zero(name,sql,params=None):
        value = con.execute(sql,params or []).fetchone()[0]
        checks.append({"check":name,"violations":value,"passed":value == 0})

    for table,(natural,sk) in HISTORIES.items():
        zero(table+" unique surrogate keys", 'SELECT count(*) FROM (SELECT "%s" FROM "%s" GROUP BY 1 HAVING count(*)<>1)' % (sk,table))
        zero(table+" one current row",'SELECT count(*) FROM (SELECT "%s" FROM "%s" GROUP BY 1 HAVING count(*) FILTER(WHERE IsCurrent)<>1)' % (natural,table))
        zero(table+" daily history continuity",'''SELECT count(*) FROM (SELECT *,lead(EffectiveDate) OVER(PARTITION BY "%s" ORDER BY EffectiveDate) next_date FROM "%s")
             WHERE EndDate<=EffectiveDate OR (IsCurrent AND EndDate<>DATE '9999-12-31')
             OR (NOT IsCurrent AND (next_date IS NULL OR EndDate<>next_date))''' % (natural,table))
    zero("DimTrade unique identifiers","SELECT count(*) FROM (SELECT TradeID FROM DimTrade GROUP BY 1 HAVING count(*)<>1)")
    zero("Prospect unique agencies","SELECT count(*) FROM (SELECT AgencyID FROM Prospect GROUP BY 1 HAVING count(*)<>1)")
    dimensions = {"SK_AccountID":"DimAccount","SK_CustomerID":"DimCustomer","SK_SecurityID":"DimSecurity",
                  "SK_CompanyID":"DimCompany","SK_BrokerID":"DimBroker","SK_DateID":"DimDate","SK_TimeID":"DimTime",
                  "SK_CreateDateID":"DimDate","SK_CloseDateID":"DimDate","SK_CreateTimeID":"DimTime","SK_CloseTimeID":"DimTime",
                  "SK_FiftyTwoWeekHighDate":"DimDate","SK_FiftyTwoWeekLowDate":"DimDate",
                  "SK_DateID_DatePlaced":"DimDate","SK_DateID_DateRemoved":"DimDate"}
    for table,columns in TABLES.items():
        if not (table.startswith("Fact") or table in ("DimTrade","DimAccount","DimSecurity","Financial")):
            continue
        for column in columns:
            if column not in dimensions:
                continue
            target_column = "SK_DateID" if dimensions[column]=="DimDate" else "SK_TimeID" if dimensions[column]=="DimTime" else column
            optional = (table == "DimTrade" and column in ("SK_BrokerID","SK_CloseDateID","SK_CloseTimeID")) or column=="SK_DateID_DateRemoved"
            nulls = "" if optional else 't."%s" IS NULL OR ' % column
            zero(table+"."+column+" references",'SELECT count(*) FROM "%s" t LEFT JOIN "%s" d ON t."%s"=d."%s" WHERE %s(t."%s" IS NOT NULL AND d."%s" IS NULL)' % (table,dimensions[column],column,target_column,nulls,column,target_column))
    zero("Current accounts reference current customers","SELECT count(*) FROM DimAccount a JOIN DimCustomer c USING(SK_CustomerID) WHERE a.IsCurrent AND NOT c.IsCurrent")
    zero("Current securities reference current companies","SELECT count(*) FROM DimSecurity s JOIN DimCompany c USING(SK_CompanyID) WHERE s.IsCurrent AND NOT c.IsCurrent")
    zero("Trade creation date/time populated","SELECT count(*) FROM DimTrade WHERE SK_CreateDateID IS NULL OR SK_CreateTimeID IS NULL")
    zero("Daily balance uniqueness","SELECT count(*) FROM (SELECT a.AccountID,f.SK_DateID FROM FactCashBalances f JOIN DimAccount a USING(SK_AccountID) GROUP BY 1,2 HAVING count(*)<>1)")
    zero("Market natural key uniqueness","SELECT count(*) FROM (SELECT s.Symbol,f.SK_DateID FROM FactMarketHistory f JOIN DimSecurity s USING(SK_SecurityID) GROUP BY 1,2 HAVING count(*)<>1)")
    expected = con.execute("SELECT count(*) FROM src_DailyMarket").fetchone()[0]
    actual = con.execute("SELECT count(*) FROM FactMarketHistory WHERE BatchID=?",[batch]).fetchone()[0]
    checks.append({"check":"All DailyMarket input rows loaded","expected":expected,"actual":actual,"passed":actual==expected})
    expected = con.execute("SELECT count(*) FROM src_HoldingHistory").fetchone()[0]
    actual = con.execute("SELECT count(*) FROM FactHoldings WHERE BatchID=?",[batch]).fetchone()[0]
    checks.append({"check":"All HoldingHistory input rows loaded","expected":expected,"actual":actual,"passed":actual==expected})
    expected = before_watches + con.execute("SELECT count(*) FROM src_WatchHistory WHERE W_ACTION='ACTV'").fetchone()[0]
    actual = con.execute("SELECT count(*) FROM FactWatches").fetchone()[0]
    checks.append({"check":"Every activated watch retained","expected":expected,"actual":actual,"passed":actual==expected})
    order = "CDC_DSN DESC" if batch>1 else "T_DTS DESC"
    zero("Every final source trade state loaded","""SELECT count(*) FROM
      (SELECT * FROM src_Trade QUALIFY row_number() OVER(PARTITION BY T_ID ORDER BY %s)=1) s
      LEFT JOIN DimTrade t ON s.T_ID=t.TradeID
      WHERE t.TradeID IS NULL OR t.TradePrice IS DISTINCT FROM s.T_TRADE_PRICE
      OR t.Fee IS DISTINCT FROM s.T_CHRG OR t.Commission IS DISTINCT FROM s.T_COMM
      OR t.Quantity IS DISTINCT FROM s.T_QTY OR t.Tax IS DISTINCT FROM s.T_TAX""" % order)
    # Cumulative balance must equal all daily transaction changes, including
    # when an account's surrogate key changes between batches.
    if batch == 1:
        zero("Latest cash equals historical source total","""SELECT count(*) FROM
          (SELECT CT_CA_ID,sum(CT_AMT) expected FROM src_CashTransaction GROUP BY 1) x
          LEFT JOIN (SELECT a.AccountID,f.Cash FROM FactCashBalances f JOIN DimAccount a USING(SK_AccountID)
            QUALIFY row_number() OVER(PARTITION BY AccountID ORDER BY SK_DateID DESC)=1) y
          ON x.CT_CA_ID=y.AccountID WHERE y.Cash IS DISTINCT FROM x.expected""")
    else:
        zero("Incremental cash equals prior plus source total","""SELECT count(*) FROM
          (SELECT CT_CA_ID,sum(CT_AMT) amount FROM src_CashTransaction GROUP BY 1) x
          LEFT JOIN prior_cash p ON x.CT_CA_ID=p.AccountID
          LEFT JOIN (SELECT a.AccountID,f.Cash FROM FactCashBalances f JOIN DimAccount a USING(SK_AccountID) WHERE f.BatchID=?) n
          ON x.CT_CA_ID=n.AccountID WHERE n.Cash IS DISTINCT FROM coalesce(p.Cash,0)+x.amount""",[batch])
    return {"batch":batch,"checks":checks,"passed":all(c["passed"] for c in checks),
            "counts":{t:con.execute('SELECT count(*) FROM "%s"' % t).fetchone()[0] for t in TABLES},
            "official_comparison_performed":False}


def audit_counts(con):
    """Use only audit attributes with a direct, unambiguous target-count meaning."""
    mappings = [
      ("Broker count",["HR_BROKERS"],"SELECT count(*) FROM DimBroker"),
      ("Financial source records",["FW_FIN"],"SELECT count(*) FROM Financial"),
      ("Customer natural identifiers",["C_NEW"],"SELECT count(DISTINCT CustomerID) FROM DimCustomer"),
      ("Trade identifiers",["T_NEW"],"SELECT count(*) FROM DimTrade"),
      ("Market rows",["DM_RECORDS"],"SELECT count(*) FROM FactMarketHistory"),
      ("Holding rows",["HH_RECORDS"],"SELECT count(*) FROM FactHoldings"),
      ("Activated watches",["WH_ACTIVE"],"SELECT count(*) FROM FactWatches"),
      ("Prospect agencies",["P_NEW"],"SELECT count(*) FROM Prospect"),
      ("Trade commission alerts",["T_InvalidCommision"],"SELECT count(*) FROM DImessages WHERE MessageText='Invalid trade commission'"),
      ("Trade fee alerts",["T_InvalidCharge"],"SELECT count(*) FROM DImessages WHERE MessageText='Invalid trade fee'"),
      ("DOB alerts",["C_DOB_TO","C_DOB_TY"],"SELECT count(*) FROM DImessages WHERE MessageText='DOB out of range'"),
    ]
    checks=[]
    for label,attributes,sql in mappings:
        placeholders=','.join('?' for _ in attributes)
        expected=con.execute('SELECT sum(Value) FROM Audit WHERE Attribute IN (%s)' % placeholders,attributes).fetchone()[0]
        actual=con.execute(sql).fetchone()[0]
        checks.append({"check":label,"expected":expected,"actual":actual,"passed":expected is not None and actual==expected})
    return {"checks":checks,"passed":all(c["passed"] for c in checks),
            "scope":"Selected source audit counts, not official Appendix A/B or a full expected-results comparison"}
