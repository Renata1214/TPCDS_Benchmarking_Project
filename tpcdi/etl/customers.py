"""Customer/account SCD2, XML patches, demographics and incremental CDC."""
from collections import defaultdict
from datetime import date, datetime
import xml.etree.ElementTree as ET
from .common import History, records, message, phone, gender, date_id
from .schema import PROSPECT, fields

MATCH = ("LastName", "FirstName", "AddressLine1", "AddressLine2", "PostalCode")
DEMOGRAPHICS = ("AgencyID", "CreditRating", "NetWorth", "MarketingNameplate")


def match_key(row):
    return tuple((row.get(k) or "").upper() for k in MATCH)


def load_prospects(con, path, batch, day):
    con.read_csv(str(path / "Prospect.csv"), header=False, sep=",", quotechar="",
                 na_values="", columns=PROSPECT).create_view("src_Prospect", replace=True)
    changed = " OR ".join('s."%s" IS DISTINCT FROM p."%s"' % (n, n) for n in PROSPECT if n != "AgencyID")
    con.execute("""CREATE OR REPLACE TEMP TABLE prospect_changes AS
      SELECT s.*, p.AgencyID IS NULL new_row, (p.AgencyID IS NOT NULL AND (%s)) changed_row,
      CASE WHEN p.AgencyID IS NULL OR (%s) THEN %d ELSE p.SK_UpdateDateID END update_date
      FROM src_Prospect s LEFT JOIN Prospect p USING(AgencyID)""" % (changed, changed, date_id(day)))
    new, changed_count, source = con.execute("SELECT count(*) FILTER(WHERE new_row),count(*) FILTER(WHERE changed_row),count(*) FROM prospect_changes").fetchone()
    con.execute("DELETE FROM Prospect WHERE AgencyID IN (SELECT AgencyID FROM src_Prospect)")
    con.execute("""INSERT INTO Prospect BY NAME SELECT * EXCLUDE(new_row,changed_row,update_date),
      %d SK_RecordDateID,update_date SK_UpdateDateID,%d BatchID,false IsCustomer,
      nullif(concat_ws('+',
        CASE WHEN NetWorth>1000000 OR Income>200000 THEN 'HighValue' END,
        CASE WHEN NumberChildren>3 OR NumberCreditCards>5 THEN 'Expenses' END,
        CASE WHEN Age>45 THEN 'Boomer' END,
        CASE WHEN Income<50000 OR CreditRating<600 OR NetWorth<100000 THEN 'MoneyAlert' END,
        CASE WHEN NumberCars>3 OR NumberCreditCards>7 THEN 'Spender' END,
        CASE WHEN Age<25 AND NetWorth>1000000 THEN 'Inherited' END),'') MarketingNameplate
      FROM prospect_changes""" % (date_id(day), batch))
    if batch > 1:
        message(con,batch,"Prospect","Source rows",source,"Status")
        message(con,batch,"Prospect","Updated rows",changed_count,"Status")
    message(con,batch,"Prospect","Inserted rows",new,"Status")
    mapping = {}
    for row in records(con, "SELECT * FROM Prospect ORDER BY SK_UpdateDateID,AgencyID"):
        key = match_key(row)
        if key in mapping and any(mapping[key][f] != row[f] for f in DEMOGRAPHICS):
            raise ValueError("Ambiguous demographic match: " + repr(key))
        mapping[key] = row
    return mapping


def demographics(row, prospects, preserve=False):
    match = prospects.get(match_key(row))
    if match:
        row.update({k: match[k] for k in DEMOGRAPHICS})
    elif not preserve:
        row.update(dict.fromkeys(DEMOGRAPHICS))


def customer_alerts(con, row, batch, day, check_tier=True, check_dob=True):
    if check_tier and row.get("Tier") not in (1, 2, 3):
        message(con,batch,"DimCustomer","Invalid customer tier", "C_ID = %s, C_TIER = %s" % (row["CustomerID"], row.get("Tier")))
    birthday = row.get("DOB")
    # Calendar-year subtraction; February 29 becomes February 28 in a non-leap year.
    try:
        earliest = day.replace(year=day.year-100)
    except ValueError:
        earliest = day.replace(year=day.year-100, day=28)
    if check_dob and birthday and not earliest <= birthday <= day:
        message(con,batch,"DimCustomer","DOB out of range", "C_ID = %s, C_DOB = %s" % (row["CustomerID"], birthday))


XML_FIELDS = {
    "TaxID":"@C_TAX_ID", "LastName":"Name/C_L_NAME", "FirstName":"Name/C_F_NAME",
    "MiddleInitial":"Name/C_M_NAME", "Gender":"@C_GNDR", "Tier":"@C_TIER", "DOB":"@C_DOB",
    "AddressLine1":"Address/C_ADLINE1", "AddressLine2":"Address/C_ADLINE2",
    "PostalCode":"Address/C_ZIPCODE", "City":"Address/C_CITY", "StateProv":"Address/C_STATE_PROV",
    "Country":"Address/C_CTRY", "Email1":"ContactInfo/C_PRIM_EMAIL", "Email2":"ContactInfo/C_ALT_EMAIL",
    "NationalTax":"TaxInfo/C_NAT_TX_ID", "LocalTax":"TaxInfo/C_LCL_TX_ID"}


def flatten(element, prefix=""):
    values = {prefix + "@" + k: v or None for k,v in element.attrib.items()}
    for child in element:
        name = child.tag.rsplit("}",1)[-1]
        if name == "Account":
            continue
        if len(child):
            values.update(flatten(child, prefix + name + "/"))
        else:
            values[prefix + name] = child.text or None
    return values


def xml_customer(raw, cid, taxes):
    row = {key: raw.get(path) for key,path in XML_FIELDS.items()}
    row.update(CustomerID=cid, Status=raw.get("Status", "ACTIVE").title())
    row["Gender"] = gender(row["Gender"])
    row["Tier"] = int(row["Tier"]) if row["Tier"] is not None else None
    row["DOB"] = date.fromisoformat(row["DOB"]) if row["DOB"] else None
    for n in (1,2,3):
        row["Phone%d" % n] = phone(*(raw.get("ContactInfo/C_PHONE_%d/%s" % (n,k)) for k in ("C_CTRY_CODE","C_AREA_CODE","C_LOCAL","C_EXT")))
    for key in ("National", "Local"):
        rate = taxes.get(row.pop(key + "Tax"))
        row[key + "TaxRateDesc"] = rate["TX_NAME"] if rate else None
        row[key + "TaxRate"] = rate["TX_RATE"] if rate else None
    return row


def historical(con, path, day, prospects):
    customers = History(con,"DimCustomer","CustomerID","SK_CustomerID")
    accounts = History(con,"DimAccount","AccountID","SK_AccountID")
    brokers = {r["BrokerID"]:r["SK_BrokerID"] for r in records(con,"SELECT * FROM DimBroker")}
    taxes = {r["TX_ID"]:r for r in records(con,"SELECT * FROM TaxRate")}
    raw_customers, raw_accounts = {}, {}
    owned = defaultdict(set)
    actions = []
    for _, action in ET.iterparse(str(path / "CustomerMgmt.xml"), events=("end",)):
        if action.tag.rsplit("}",1)[-1] == "Action":
            customer = action.find("Customer")
            actions.append((datetime.fromisoformat(action.attrib["ActionTS"]),len(actions),action.attrib["ActionType"],
                            int(customer.attrib["C_ID"]),flatten(customer),
                            [(a.attrib, {c.tag:c.text or None for c in a}) for a in customer.findall("Account")]))
            action.clear()
    actions.sort(key=lambda a:a[:2])
    for timestamp, _, kind, cid, patch, acct_patches in actions:
        effective = timestamp.date()
        if kind in ("NEW", "UPDCUST", "INACT"):
            raw = raw_customers.setdefault(cid,{})
            raw.update(patch)
            if kind == "INACT":
                raw["Status"] = "INACTIVE"
            row = xml_customer(raw,cid,taxes)
            if kind != "INACT":
                customer_alerts(con,row,1,day,check_tier=(kind=="NEW" or "@C_TIER" in patch),
                                check_dob=(kind=="NEW" or "@C_DOB" in patch))
            customers.put(row,effective,1)
            # Preserve natural account ownership internally; all referencing
            # current account versions must follow a customer version change.
            for aid in owned[cid]:
                old = dict(accounts.current[aid])
                old["SK_CustomerID"] = customers.current[cid]["SK_CustomerID"]
                if kind == "INACT":
                    old["Status"] = "Inactive"
                    raw_accounts[aid]["Status"] = "INACTIVE"
                accounts.put(old,effective,1)
        for attrs, vals in acct_patches:
            aid = int(attrs["CA_ID"])
            raw = raw_accounts.setdefault(aid,{"Status":"ACTIVE"})
            raw.update({**attrs, **vals})
            if kind == "CLOSEACCT":
                raw["Status"] = "INACTIVE"
            owned[cid].add(aid)
            row = {"AccountID":aid,"SK_BrokerID":brokers[int(raw["CA_B_ID"])],
                   "SK_CustomerID":customers.current[cid]["SK_CustomerID"],"Status":raw["Status"].title(),
                   "AccountDesc":raw.get("CA_NAME"),"TaxStatus":int(raw["CA_TAX_ST"]) if raw.get("CA_TAX_ST") else None}
            accounts.put(row,effective,1)
    # Only the newest historical customer version receives current demographics.
    for row in customers.current.values():
        demographics(row,prospects)
    customers.flush()
    accounts.flush()


def incremental(con,path,batch,day,prospects):
    customers = History(con,"DimCustomer","CustomerID","SK_CustomerID")
    accounts = History(con,"DimAccount","AccountID","SK_AccountID")
    taxes = {r["TX_ID"]:r for r in records(con,"SELECT * FROM TaxRate")}
    statuses = {r["ST_ID"]:r["ST_NAME"] for r in records(con,"SELECT * FROM StatusType")}
    brokers = {r["BrokerID"]:r["SK_BrokerID"] for r in records(con,"SELECT * FROM DimBroker WHERE IsCurrent")}
    changed_customers = set()
    # Validate each incoming CDC record before daily state consolidation; an
    # invalid value can be corrected by a later record on the same day.
    for src in records(con,"SELECT C_ID,C_TIER,C_DOB FROM src_Customer ORDER BY CDC_DSN"):
        customer_alerts(con,{"CustomerID":src['C_ID'],"Tier":src['C_TIER'],"DOB":src['C_DOB']},batch,day)
    latest = records(con,"""SELECT *,first_value(CDC_FLAG) OVER(PARTITION BY C_ID ORDER BY CDC_DSN) first_flag
      FROM src_Customer QUALIFY row_number() OVER(PARTITION BY C_ID ORDER BY CDC_DSN DESC)=1""")
    for src in latest:
        cid = src["C_ID"]
        exists = cid in customers.current
        if (src["first_flag"] == "I") == exists:
            raise ValueError("Customer CDC insert/update does not match existing key")
        row = dict(zip(("TaxID","LastName","FirstName","MiddleInitial","Tier","DOB","Email1","Email2"),
                       (src[n] for n in ("C_TAX_ID","C_L_NAME","C_F_NAME","C_M_NAME","C_TIER","C_DOB","C_EMAIL_1","C_EMAIL_2"))))
        row.update(CustomerID=cid,Status=statuses[src["C_ST_ID"]],Gender=gender(src["C_GNDR"]))
        row.update(dict(zip(("AddressLine1","AddressLine2","PostalCode","City","StateProv","Country"),
                            (src[n] for n in ("C_ADLINE1","C_ADLINE2","C_ZIPCODE","C_CITY","C_STATE_PROV","C_CTRY")))))
        for n in (1,2,3):
            row["Phone%d" % n] = phone(*(src["C_%s_%d" % (k,n)] for k in ("CTRY","AREA","LOCAL","EXT")))
        for key,source in (("National","C_NAT_TX_ID"),("Local","C_LCL_TX_ID")):
            rate = taxes.get(src[source])
            row[key+"TaxRateDesc"] = rate["TX_NAME"] if rate else None
            row[key+"TaxRate"] = rate["TX_RATE"] if rate else None
        demographics(row,prospects)
        customers.put(row,day,batch)
        changed_customers.add(cid)
    # Prospect-only changes can also create a customer history version.
    for cid, old in list(customers.current.items()):
        if cid in changed_customers:
            continue
        new = dict(old)
        demographics(new,prospects,preserve=True)
        if any(new.get(k) != old.get(k) for k in DEMOGRAPHICS):
            customers.put(new,day,batch)
            changed_customers.add(cid)
    owners = {r["AccountID"]:r["CustomerID"] for r in records(con,"SELECT a.AccountID,c.CustomerID FROM DimAccount a JOIN DimCustomer c USING(SK_CustomerID) WHERE a.IsCurrent")}
    for aid, old in list(accounts.current.items()):
        cid = owners[aid]
        if cid in changed_customers:
            row = dict(old)
            row["SK_CustomerID"] = customers.current[cid]["SK_CustomerID"]
            if customers.current[cid]["Status"].upper() == "INACTIVE":
                row["Status"] = "Inactive"
            accounts.put(row,day,batch)
    for src in records(con,"SELECT * FROM src_Account QUALIFY row_number() OVER(PARTITION BY CA_ID ORDER BY CDC_DSN DESC)=1"):
        cid = src["CA_C_ID"]
        customer = customers.current[cid]
        row = {"AccountID":src["CA_ID"],"SK_BrokerID":brokers[src["CA_B_ID"]],
               "SK_CustomerID":customer["SK_CustomerID"],"AccountDesc":src["CA_NAME"],
               "TaxStatus":src["CA_TAX_ST"],"Status":statuses[src["CA_ST_ID"]]}
        if customer["Status"].upper() == "INACTIVE":
            row["Status"] = "Inactive"
        accounts.put(row,day,batch)
    customers.flush()
    accounts.flush()


def set_prospect_customer_flags(con):
    comparison = " AND ".join("upper(coalesce(p.%s,''))=upper(coalesce(c.%s,''))" % (n,n) for n in MATCH)
    con.execute("UPDATE Prospect p SET IsCustomer=EXISTS(SELECT 1 FROM DimCustomer c WHERE c.IsCurrent AND upper(c.Status)='ACTIVE' AND %s)" % comparison)
