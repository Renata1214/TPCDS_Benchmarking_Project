"""Fixed-width FINWIRE parsing and daily company/security histories."""
from bisect import bisect_right
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from .common import History, records, insert_records, message

CMP = [("PTS",15),("RecType",3),("CompanyName",60),("CIK",10),("Status",4),("IndustryID",2),("SPrating",4),("FoundingDate",8),("AddrLine1",80),("AddrLine2",80),("PostalCode",12),("City",25),("StateProvince",20),("Country",24),("CEOname",46),("Description",150)]
SEC = [("PTS",15),("RecType",3),("Symbol",15),("IssueType",6),("Status",4),("Name",70),("ExID",6),("ShOut",13),("FirstTradeDate",8),("FirstTradeExchg",8),("Dividend",12)]
FIN = [("PTS",15),("RecType",3),("Year",4),("Quarter",1),("QtrStartDate",8),("PostingDate",8),("Revenue",17),("Earnings",17),("EPS",12),("DilutedEPS",12),("Margin",12),("Inventory",17),("Assets",17),("Liabilities",17),("ShOut",13),("DilutedShOut",13)]
VALID_RATINGS = {"AAA","CC","C","D"} | {r+s for r in ("AA","A","BBB","BB","B","CCC") for s in ("","+","-")}


def parse_line(line):
    line = line.rstrip("\r\n")
    kind = line[15:18]
    if kind not in ("CMP","SEC","FIN"):
        raise ValueError("Invalid FINWIRE record type " + repr(kind))
    schema = {"CMP":CMP,"SEC":SEC,"FIN":FIN}[kind]
    row, offset = {}, 0
    for name,width in schema:
        value = line[offset:offset+width].strip()
        row[name] = value or None
        offset += width
    if len(line) < offset:
        raise ValueError("Short FINWIRE record")
    if kind != "CMP":
        row["CoNameOrCIK"] = line[offset:].strip()
        if not row["CoNameOrCIK"]:
            raise ValueError("Missing FINWIRE company reference")
    elif len(line) != offset:
        raise ValueError("Unexpected CMP record width")
    row["day"] = datetime.strptime(row["PTS"],"%Y%m%d-%H%M%S").date()
    return row


def parsedate(value):
    return datetime.strptime(value,"%Y%m%d").date() if value else None


def historical(con,path):
    statuses = {r["ST_ID"]:r["ST_NAME"] for r in records(con,"SELECT * FROM StatusType")}
    industries = {r["IN_ID"]:r["IN_NAME"] for r in records(con,"SELECT * FROM Industry")}
    companies = History(con,"DimCompany","CompanyID","SK_CompanyID")
    securities = History(con,"DimSecurity","Symbol","SK_SecurityID")
    raw = defaultdict(list)
    for file in sorted(path.glob("FINWIRE*")):
        if file.name.endswith("_audit.csv"):
            continue
        with file.open() as stream:
            for line in stream:
                row = parse_line(line)
                raw[row["RecType"]].append(row)
    # Files and records are chronological, but sort explicitly for equal-date merging.
    for kind in raw:
        raw[kind].sort(key=lambda r:r["PTS"])
    last = {}
    for src in raw["CMP"]:
        cid = int(src["CIK"])
        payload = tuple(v for k,v in src.items() if k not in ("PTS","day"))
        if last.get(cid) == payload:
            continue
        last[cid] = payload
        rating = src["SPrating"]
        row = {"CompanyID":cid,"Status":statuses[src["Status"]],"Name":src["CompanyName"],
               "Industry":industries[src["IndustryID"]],"SPrating":rating,
               "isLowGrade":not (rating or "").startswith(("A","BBB")),"CEO":src["CEOname"],
               "AddressLine1":src["AddrLine1"],"AddressLine2":src["AddrLine2"],
               "PostalCode":src["PostalCode"],"City":src["City"],"StateProv":src["StateProvince"],
               "Country":src["Country"],"Description":src["Description"],"FoundingDate":parsedate(src["FoundingDate"])}
        if rating not in VALID_RATINGS:
            message(con,1,"DimCompany","Invalid SPRating","CO_ID = %s, CO_SP_RATE = %s" % (cid,rating))
            row.update(SPrating=None,isLowGrade=None)
        companies.put(row,src["day"],1)
    company_history = defaultdict(list)
    names = defaultdict(set)
    for row in companies.pending.values():
        company_history[row["CompanyID"]].append(row)
        names[row["Name"]].add(row["CompanyID"])
    for rows in company_history.values():
        rows.sort(key=lambda r:r["EffectiveDate"])

    def at(cid,day):
        rows = company_history[cid]
        idx = bisect_right([r["EffectiveDate"] for r in rows],day)-1
        if idx < 0:
            raise ValueError("Company not yet effective")
        return rows[idx]

    def resolve(value,day):
        if value.isdigit():
            return at(int(value),day)
        found = [at(cid,day) for cid in names[value] if at(cid,day)["Name"] == value]
        if len(found) != 1:
            raise ValueError("Company name reference is ambiguous or missing: " + value)
        return found[0]

    security_changes = defaultdict(dict)
    for src in raw["SEC"]:
        comp = resolve(src["CoNameOrCIK"],src["day"])
        row = {"Symbol":src["Symbol"],"Issue":src["IssueType"],"Status":statuses[src["Status"]],
               "Name":src["Name"],"ExchangeID":src["ExID"],"SharesOutstanding":int(src["ShOut"]),
               "FirstTrade":parsedate(src["FirstTradeDate"]),"FirstTradeOnExchange":parsedate(src["FirstTradeExchg"]),
               "Dividend":Decimal(src["Dividend"]),"_CompanyID":comp["CompanyID"]}
        security_changes[src["Symbol"]][src["day"]] = row
    for symbol, days in security_changes.items():
        # A company history change must also version each referencing security.
        dates = set(days)
        ordered = sorted(days)
        for i,start in enumerate(ordered):
            end = ordered[i+1] if i+1 < len(ordered) else datetime.max.date()
            cid = days[start]["_CompanyID"]
            dates.update(r["EffectiveDate"] for r in company_history[cid] if start <= r["EffectiveDate"] < end)
        previous = None
        for day in sorted(dates):
            if day in days:
                previous = dict(days[day])
            row = {k:v for k,v in previous.items() if k != "_CompanyID"}
            row["SK_CompanyID"] = at(previous["_CompanyID"],day)["SK_CompanyID"]
            securities.put(row,day,1)
    financial = []
    source_names = ("Year","Quarter","QtrStartDate","Revenue","Earnings","EPS","DilutedEPS","Margin","Inventory","Assets","Liabilities","ShOut","DilutedShOut")
    target_names = ("FI_YEAR","FI_QTR","FI_QTR_START_DATE","FI_REVENUE","FI_NET_EARN","FI_BASIC_EPS","FI_DILUT_EPS","FI_MARGIN","FI_INVENTORY","FI_ASSETS","FI_LIABILITY","FI_OUT_BASIC","FI_OUT_DILUT")
    for src in raw["FIN"]:
        row = dict(zip(target_names,(src[n] for n in source_names)))
        row["FI_QTR_START_DATE"] = parsedate(src["QtrStartDate"])
        row["SK_CompanyID"] = resolve(src["CoNameOrCIK"],src["day"])["SK_CompanyID"]
        financial.append(row)
    companies.flush()
    securities.flush()
    insert_records(con,"Financial",financial)
