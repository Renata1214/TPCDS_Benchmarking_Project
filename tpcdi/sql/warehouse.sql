-- Course warehouse schema; source: TPC-DI v1.1.0, clause 3.2.

-- Generated from etl/schema.py. Exact decimal storage is used for money.

CREATE TABLE "DimDate" (
  "SK_DateID" BIGINT,
  "DateValue" DATE,
  "DateDesc" VARCHAR,
  "CalendarYearID" BIGINT,
  "CalendarYearDesc" VARCHAR,
  "CalendarQtrID" BIGINT,
  "CalendarQtrDesc" VARCHAR,
  "CalendarMonthID" BIGINT,
  "CalendarMonthDesc" VARCHAR,
  "CalendarWeekID" BIGINT,
  "CalendarWeekDesc" VARCHAR,
  "DayOfWeekNum" BIGINT,
  "DayOfWeekDesc" VARCHAR,
  "FiscalYearID" BIGINT,
  "FiscalYearDesc" VARCHAR,
  "FiscalQtrID" BIGINT,
  "FiscalQtrDesc" VARCHAR,
  "HolidayFlag" BOOLEAN
);

CREATE TABLE "DimTime" (
  "SK_TimeID" BIGINT,
  "TimeValue" TIME,
  "HourID" BIGINT,
  "HourDesc" VARCHAR,
  "MinuteID" BIGINT,
  "MinuteDesc" VARCHAR,
  "SecondID" BIGINT,
  "SecondDesc" VARCHAR,
  "MarketHoursFlag" BOOLEAN,
  "OfficeHoursFlag" BOOLEAN
);

CREATE TABLE "Industry" (
  "IN_ID" VARCHAR,
  "IN_NAME" VARCHAR,
  "IN_SC_ID" VARCHAR
);

CREATE TABLE "StatusType" (
  "ST_ID" VARCHAR,
  "ST_NAME" VARCHAR
);

CREATE TABLE "TaxRate" (
  "TX_ID" VARCHAR,
  "TX_NAME" VARCHAR,
  "TX_RATE" DECIMAL(6,5)
);

CREATE TABLE "TradeType" (
  "TT_ID" VARCHAR,
  "TT_NAME" VARCHAR,
  "TT_IS_SELL" BIGINT,
  "TT_IS_MRKT" BIGINT
);

CREATE TABLE "DimBroker" (
  "SK_BrokerID" BIGINT,
  "BrokerID" BIGINT,
  "ManagerID" BIGINT,
  "FirstName" VARCHAR,
  "LastName" VARCHAR,
  "MiddleInitial" VARCHAR,
  "Branch" VARCHAR,
  "Office" VARCHAR,
  "Phone" VARCHAR,
  "IsCurrent" BOOLEAN,
  "BatchID" BIGINT,
  "EffectiveDate" DATE,
  "EndDate" DATE
);

CREATE TABLE "DimCompany" (
  "SK_CompanyID" BIGINT,
  "CompanyID" BIGINT,
  "Status" VARCHAR,
  "Name" VARCHAR,
  "Industry" VARCHAR,
  "SPrating" VARCHAR,
  "isLowGrade" BOOLEAN,
  "CEO" VARCHAR,
  "AddressLine1" VARCHAR,
  "AddressLine2" VARCHAR,
  "PostalCode" VARCHAR,
  "City" VARCHAR,
  "StateProv" VARCHAR,
  "Country" VARCHAR,
  "Description" VARCHAR,
  "FoundingDate" DATE,
  "IsCurrent" BOOLEAN,
  "BatchID" BIGINT,
  "EffectiveDate" DATE,
  "EndDate" DATE
);

CREATE TABLE "DimSecurity" (
  "SK_SecurityID" BIGINT,
  "Symbol" VARCHAR,
  "Issue" VARCHAR,
  "Status" VARCHAR,
  "Name" VARCHAR,
  "ExchangeID" VARCHAR,
  "SK_CompanyID" BIGINT,
  "SharesOutstanding" BIGINT,
  "FirstTrade" DATE,
  "FirstTradeOnExchange" DATE,
  "Dividend" DECIMAL(15,2),
  "IsCurrent" BOOLEAN,
  "BatchID" BIGINT,
  "EffectiveDate" DATE,
  "EndDate" DATE
);

CREATE TABLE "DimCustomer" (
  "SK_CustomerID" BIGINT,
  "CustomerID" BIGINT,
  "TaxID" VARCHAR,
  "Status" VARCHAR,
  "LastName" VARCHAR,
  "FirstName" VARCHAR,
  "MiddleInitial" VARCHAR,
  "Gender" VARCHAR,
  "Tier" BIGINT,
  "DOB" DATE,
  "AddressLine1" VARCHAR,
  "AddressLine2" VARCHAR,
  "PostalCode" VARCHAR,
  "City" VARCHAR,
  "StateProv" VARCHAR,
  "Country" VARCHAR,
  "Phone1" VARCHAR,
  "Phone2" VARCHAR,
  "Phone3" VARCHAR,
  "Email1" VARCHAR,
  "Email2" VARCHAR,
  "NationalTaxRateDesc" VARCHAR,
  "NationalTaxRate" DECIMAL(6,5),
  "LocalTaxRateDesc" VARCHAR,
  "LocalTaxRate" DECIMAL(6,5),
  "AgencyID" VARCHAR,
  "CreditRating" BIGINT,
  "NetWorth" BIGINT,
  "MarketingNameplate" VARCHAR,
  "IsCurrent" BOOLEAN,
  "BatchID" BIGINT,
  "EffectiveDate" DATE,
  "EndDate" DATE
);

CREATE TABLE "DimAccount" (
  "SK_AccountID" BIGINT,
  "AccountID" BIGINT,
  "SK_BrokerID" BIGINT,
  "SK_CustomerID" BIGINT,
  "Status" VARCHAR,
  "AccountDesc" VARCHAR,
  "TaxStatus" BIGINT,
  "IsCurrent" BOOLEAN,
  "BatchID" BIGINT,
  "EffectiveDate" DATE,
  "EndDate" DATE
);

CREATE TABLE "Financial" (
  "SK_CompanyID" BIGINT,
  "FI_YEAR" BIGINT,
  "FI_QTR" BIGINT,
  "FI_QTR_START_DATE" DATE,
  "FI_REVENUE" DECIMAL(15,2),
  "FI_NET_EARN" DECIMAL(15,2),
  "FI_BASIC_EPS" DECIMAL(15,2),
  "FI_DILUT_EPS" DECIMAL(15,2),
  "FI_MARGIN" DECIMAL(15,2),
  "FI_INVENTORY" DECIMAL(15,2),
  "FI_ASSETS" DECIMAL(15,2),
  "FI_LIABILITY" DECIMAL(15,2),
  "FI_OUT_BASIC" BIGINT,
  "FI_OUT_DILUT" BIGINT
);

CREATE TABLE "DimTrade" (
  "TradeID" BIGINT,
  "SK_BrokerID" BIGINT,
  "SK_CreateDateID" BIGINT,
  "SK_CreateTimeID" BIGINT,
  "SK_CloseDateID" BIGINT,
  "SK_CloseTimeID" BIGINT,
  "Status" VARCHAR,
  "Type" VARCHAR,
  "CashFlag" BOOLEAN,
  "SK_SecurityID" BIGINT,
  "SK_CompanyID" BIGINT,
  "Quantity" BIGINT,
  "BidPrice" DECIMAL(15,2),
  "SK_CustomerID" BIGINT,
  "SK_AccountID" BIGINT,
  "ExecutedBy" VARCHAR,
  "TradePrice" DECIMAL(15,2),
  "Fee" DECIMAL(15,2),
  "Commission" DECIMAL(15,2),
  "Tax" DECIMAL(15,2),
  "BatchID" BIGINT
);

CREATE TABLE "Prospect" (
  "AgencyID" VARCHAR,
  "LastName" VARCHAR,
  "FirstName" VARCHAR,
  "MiddleInitial" VARCHAR,
  "Gender" VARCHAR,
  "AddressLine1" VARCHAR,
  "AddressLine2" VARCHAR,
  "PostalCode" VARCHAR,
  "City" VARCHAR,
  "State" VARCHAR,
  "Country" VARCHAR,
  "Phone" VARCHAR,
  "Income" BIGINT,
  "NumberCars" BIGINT,
  "NumberChildren" BIGINT,
  "MaritalStatus" VARCHAR,
  "Age" BIGINT,
  "CreditRating" BIGINT,
  "OwnOrRentFlag" VARCHAR,
  "Employer" VARCHAR,
  "NumberCreditCards" BIGINT,
  "NetWorth" BIGINT,
  "SK_RecordDateID" BIGINT,
  "SK_UpdateDateID" BIGINT,
  "BatchID" BIGINT,
  "IsCustomer" BOOLEAN,
  "MarketingNameplate" VARCHAR
);

CREATE TABLE "FactCashBalances" (
  "SK_CustomerID" BIGINT,
  "SK_AccountID" BIGINT,
  "SK_DateID" BIGINT,
  "Cash" DECIMAL(15,2),
  "BatchID" BIGINT
);

CREATE TABLE "FactHoldings" (
  "TradeID" BIGINT,
  "CurrentTradeID" BIGINT,
  "SK_CustomerID" BIGINT,
  "SK_AccountID" BIGINT,
  "SK_SecurityID" BIGINT,
  "SK_CompanyID" BIGINT,
  "SK_DateID" BIGINT,
  "SK_TimeID" BIGINT,
  "CurrentPrice" DECIMAL(15,2),
  "CurrentHolding" BIGINT,
  "BatchID" BIGINT
);

CREATE TABLE "FactMarketHistory" (
  "SK_SecurityID" BIGINT,
  "SK_CompanyID" BIGINT,
  "SK_DateID" BIGINT,
  "PERatio" DECIMAL(15,2),
  "Yield" DECIMAL(15,2),
  "FiftyTwoWeekHigh" DECIMAL(15,2),
  "SK_FiftyTwoWeekHighDate" BIGINT,
  "FiftyTwoWeekLow" DECIMAL(15,2),
  "SK_FiftyTwoWeekLowDate" BIGINT,
  "ClosePrice" DECIMAL(15,2),
  "DayHigh" DECIMAL(15,2),
  "DayLow" DECIMAL(15,2),
  "Volume" BIGINT,
  "BatchID" BIGINT
);

CREATE TABLE "FactWatches" (
  "SK_CustomerID" BIGINT,
  "SK_SecurityID" BIGINT,
  "SK_DateID_DatePlaced" BIGINT,
  "SK_DateID_DateRemoved" BIGINT,
  "BatchID" BIGINT
);

CREATE TABLE "DImessages" (
  "MessageDateAndTime" TIMESTAMP,
  "BatchID" BIGINT,
  "MessageSource" VARCHAR,
  "MessageText" VARCHAR,
  "MessageType" VARCHAR,
  "MessageData" VARCHAR
);

CREATE TABLE "Audit" (
  "DataSet" VARCHAR,
  "BatchID" BIGINT,
  "Date" DATE,
  "Attribute" VARCHAR,
  "Value" BIGINT,
  "DValue" DECIMAL(20,5)
);
