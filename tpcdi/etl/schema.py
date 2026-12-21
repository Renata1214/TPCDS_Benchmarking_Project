"""Explicit warehouse/source types. Monetary fields never use floating point."""
from collections import OrderedDict


def fields(spec):
    result = OrderedDict()
    for item in spec.split():
        name, _, kind = item.partition(":")
        result[name] = {"": "VARCHAR", "i": "BIGINT", "b": "BOOLEAN", "d": "DATE",
                        "t": "TIMESTAMP", "time": "TIME", "m": "DECIMAL(15,2)",
                        "p": "DECIMAL(6,5)"}.get(kind, kind)
    return result


HISTORY = fields("IsCurrent:b BatchID:i EffectiveDate:d EndDate:d")
DATE = fields("SK_DateID:i DateValue:d DateDesc CalendarYearID:i CalendarYearDesc CalendarQtrID:i CalendarQtrDesc CalendarMonthID:i CalendarMonthDesc CalendarWeekID:i CalendarWeekDesc DayOfWeekNum:i DayOfWeekDesc FiscalYearID:i FiscalYearDesc FiscalQtrID:i FiscalQtrDesc HolidayFlag:b")
TIME = fields("SK_TimeID:i TimeValue:time HourID:i HourDesc MinuteID:i MinuteDesc SecondID:i SecondDesc MarketHoursFlag:b OfficeHoursFlag:b")
PROSPECT = fields("AgencyID LastName FirstName MiddleInitial Gender AddressLine1 AddressLine2 PostalCode City State Country Phone Income:i NumberCars:i NumberChildren:i MaritalStatus Age:i CreditRating:i OwnOrRentFlag Employer NumberCreditCards:i NetWorth:i")
CUSTOMER = fields("SK_CustomerID:i CustomerID:i TaxID Status LastName FirstName MiddleInitial Gender Tier:i DOB:d AddressLine1 AddressLine2 PostalCode City StateProv Country Phone1 Phone2 Phone3 Email1 Email2 NationalTaxRateDesc NationalTaxRate:p LocalTaxRateDesc LocalTaxRate:p AgencyID CreditRating:i NetWorth:i MarketingNameplate")
COMPANY = fields("SK_CompanyID:i CompanyID:i Status Name Industry SPrating isLowGrade:b CEO AddressLine1 AddressLine2 PostalCode City StateProv Country Description FoundingDate:d")
SECURITY = fields("SK_SecurityID:i Symbol Issue Status Name ExchangeID SK_CompanyID:i SharesOutstanding:i FirstTrade:d FirstTradeOnExchange:d Dividend:m")
ACCOUNT = fields("SK_AccountID:i AccountID:i SK_BrokerID:i SK_CustomerID:i Status AccountDesc TaxStatus:i")
TRADE = fields("TradeID:i SK_BrokerID:i SK_CreateDateID:i SK_CreateTimeID:i SK_CloseDateID:i SK_CloseTimeID:i Status Type CashFlag:b SK_SecurityID:i SK_CompanyID:i Quantity:i BidPrice:m SK_CustomerID:i SK_AccountID:i ExecutedBy TradePrice:m Fee:m Commission:m Tax:m BatchID:i")
FINANCIAL = fields("SK_CompanyID:i FI_YEAR:i FI_QTR:i FI_QTR_START_DATE:d FI_REVENUE:m FI_NET_EARN:m FI_BASIC_EPS:m FI_DILUT_EPS:m FI_MARGIN:m FI_INVENTORY:m FI_ASSETS:m FI_LIABILITY:m FI_OUT_BASIC:i FI_OUT_DILUT:i")
TABLES = {
    "DimDate": DATE, "DimTime": TIME,
    "Industry": fields("IN_ID IN_NAME IN_SC_ID"),
    "StatusType": fields("ST_ID ST_NAME"),
    "TaxRate": fields("TX_ID TX_NAME TX_RATE:p"),
    "TradeType": fields("TT_ID TT_NAME TT_IS_SELL:i TT_IS_MRKT:i"),
    "DimBroker": {**fields("SK_BrokerID:i BrokerID:i ManagerID:i FirstName LastName MiddleInitial Branch Office Phone"), **HISTORY},
    "DimCompany": {**COMPANY, **HISTORY}, "DimSecurity": {**SECURITY, **HISTORY},
    "DimCustomer": {**CUSTOMER, **HISTORY}, "DimAccount": {**ACCOUNT, **HISTORY},
    "Financial": FINANCIAL, "DimTrade": TRADE,
    "Prospect": {**PROSPECT, **fields("SK_RecordDateID:i SK_UpdateDateID:i BatchID:i IsCustomer:b MarketingNameplate")},
    "FactCashBalances": fields("SK_CustomerID:i SK_AccountID:i SK_DateID:i Cash:m BatchID:i"),
    "FactHoldings": fields("TradeID:i CurrentTradeID:i SK_CustomerID:i SK_AccountID:i SK_SecurityID:i SK_CompanyID:i SK_DateID:i SK_TimeID:i CurrentPrice:m CurrentHolding:i BatchID:i"),
    "FactMarketHistory": fields("SK_SecurityID:i SK_CompanyID:i SK_DateID:i PERatio:m Yield:m FiftyTwoWeekHigh:m SK_FiftyTwoWeekHighDate:i FiftyTwoWeekLow:m SK_FiftyTwoWeekLowDate:i ClosePrice:m DayHigh:m DayLow:m Volume:i BatchID:i"),
    "FactWatches": fields("SK_CustomerID:i SK_SecurityID:i SK_DateID_DatePlaced:i SK_DateID_DateRemoved:i BatchID:i"),
    "DImessages": fields("MessageDateAndTime:t BatchID:i MessageSource MessageText MessageType MessageData"),
    "Audit": fields("DataSet BatchID:i Date:d Attribute Value:i DValue:DECIMAL(20,5)"),
}
SOURCES = {
    "CashTransaction": fields("CT_CA_ID:i CT_DTS:t CT_AMT:m CT_NAME"),
    "DailyMarket": fields("DM_DATE:d DM_S_SYMB DM_CLOSE:m DM_HIGH:m DM_LOW:m DM_VOL:i"),
    "HoldingHistory": fields("HH_H_T_ID:i HH_T_ID:i HH_BEFORE_QTY:i HH_AFTER_QTY:i"),
    "WatchHistory": fields("W_C_ID:i W_S_SYMB W_DTS:t W_ACTION"),
    "Trade": fields("T_ID:i T_DTS:t T_ST_ID T_TT_ID T_IS_CASH:b T_S_SYMB T_QTY:i T_BID_PRICE:m T_CA_ID:i T_EXEC_NAME T_TRADE_PRICE:m T_CHRG:m T_COMM:m T_TAX:m"),
    "TradeHistory": fields("TH_T_ID:i TH_DTS:t TH_ST_ID"),
    "Account": fields("CA_ID:i CA_B_ID:i CA_C_ID:i CA_NAME CA_TAX_ST:i CA_ST_ID"),
    "Customer": fields("C_ID:i C_TAX_ID C_ST_ID C_L_NAME C_F_NAME C_M_NAME C_GNDR C_TIER:i C_DOB:d C_ADLINE1 C_ADLINE2 C_ZIPCODE C_CITY C_STATE_PROV C_CTRY C_CTRY_1 C_AREA_1 C_LOCAL_1 C_EXT_1 C_CTRY_2 C_AREA_2 C_LOCAL_2 C_EXT_2 C_CTRY_3 C_AREA_3 C_LOCAL_3 C_EXT_3 C_EMAIL_1 C_EMAIL_2 C_LCL_TX_ID C_NAT_TX_ID"),
}


def create_warehouse(con):
    # DuckDB decimal division returns DOUBLE. Use integer arithmetic to round
    # ratios to cents (half away from zero), including exact halfway cases.
    # Valid source maxima (S_PRICE_T / VALUE_T) keep the scaled numerator
    # below 2e14 and the four-quarter EPS denominator below signed BIGINT.
    con.execute("""CREATE MACRO rounded_ratio(n,d,multiplier) AS
      CASE WHEN d IS NULL OR d=0 THEN NULL ELSE CAST(
        sign(n)*sign(d)*((abs(CAST(n*100 AS BIGINT))*multiplier*200+abs(CAST(d*100 AS BIGINT)))
        // (abs(CAST(d*100 AS BIGINT))*2))*0.01 AS DECIMAL(15,2)) END""")
    for name, columns in TABLES.items():
        ddl = ", ".join('"%s" %s' % (k, v) for k, v in columns.items())
        con.execute('CREATE TABLE "%s" (%s)' % (name, ddl))
    con.execute("CREATE TABLE ETLBatch(BatchID INTEGER PRIMARY KEY, BatchDate DATE NOT NULL, CompletedAt TIMESTAMP NOT NULL)")
    con.execute("CREATE TABLE SourceAudit(BatchID INTEGER, SourceFile VARCHAR, DataSet VARCHAR, AuditDate VARCHAR, Attribute VARCHAR, Value VARCHAR, DValue VARCHAR)")

