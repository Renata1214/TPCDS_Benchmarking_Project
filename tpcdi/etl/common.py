import csv
import json
import tempfile
from datetime import date, datetime
from pathlib import Path
from .schema import TABLES, SOURCES, fields


def records(con, sql, params=None):
    cursor = con.execute(sql, params or [])
    names = [c[0] for c in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]


def insert_records(con, table, rows):
    if not rows:
        return
    # Bulk load rather than one persistent database transaction per row.
    with tempfile.TemporaryDirectory(prefix="tpcdi_") as tmp:
        path = Path(tmp) / "rows.json"
        with path.open("w") as stream:
            for row in rows:
                stream.write(json.dumps(row, default=str) + "\n")
        relation = con.read_json(str(path), columns=dict(TABLES[table]), format="newline_delimited")
        con.register("_bulk", relation)
        con.execute('INSERT INTO "%s" BY NAME SELECT * FROM _bulk' % table)
        con.unregister("_bulk")


def stage(con, path, batch):
    for name, columns in SOURCES.items():
        file = path / (name + ".txt")
        if not file.exists():
            continue
        if batch > 1 and name != "TradeHistory":
            columns = {**fields("CDC_FLAG CDC_DSN:i"), **columns}
        con.read_csv(str(file), header=False, sep="|", quotechar="", escapechar="",
                     columns=columns, na_values="", parallel=False).create_view("src_" + name, replace=True)


def static_load(con, path):
    for table, file in [("DimDate", "Date"), ("DimTime", "Time"), ("Industry", "Industry"),
                        ("StatusType", "StatusType"), ("TaxRate", "TaxRate"), ("TradeType", "TradeType")]:
        con.read_csv(str(path / (file + ".txt")), header=False, sep="|", quotechar="",
                     columns=TABLES[table], na_values="").create_view("_static", replace=True)
        con.execute('INSERT INTO "%s" SELECT * FROM _static' % table)


def message(con, batch, source, text, data, kind="Alert"):
    con.execute("INSERT INTO DImessages VALUES (current_timestamp,?,?,?,?,?)",
                [batch, source, text, kind, str(data)])


def import_audits(con, path, batch):
    rows = []
    audit_rows = []
    for file in sorted(path.glob("*_audit.csv")):
        with file.open(newline="") as stream:
            reader = csv.reader(stream)
            next(reader)
            for row in reader:
                if len(row) != 6:
                    raise ValueError("Invalid source audit: " + str(file))
                rows.append([batch, file.name, row[0], row[2], row[3], row[4], row[5]])
                audit_rows.append([row[0],int(row[1]) if row[1].strip() else None,
                                   row[2] or None,row[3],row[4] or None,row[5] or None])
    if rows:
        con.executemany("INSERT INTO SourceAudit VALUES (?,?,?,?,?,?,?)", rows)
        con.executemany('INSERT INTO Audit VALUES (?,?,?,?,?,?)',audit_rows)


class History:
    """SCD2 with one version per natural key/day, including same-day patch merging."""
    def __init__(self, con, table, natural, surrogate):
        self.con, self.table, self.natural, self.surrogate = con, table, natural, surrogate
        self.current = {r[natural]: r for r in records(con, 'SELECT * FROM "%s" WHERE IsCurrent' % table)}
        self.next_id = con.execute('SELECT coalesce(max("%s"),0)+1 FROM "%s"' % (surrogate, table)).fetchone()[0]
        self.pending = {}
        self.expire = {}

    def put(self, row, day, batch):
        key = row[self.natural]
        previous = self.current.get(key)
        new = dict(row)
        if previous and previous["EffectiveDate"] == day:
            sk = previous[self.surrogate]
            if sk not in self.pending:
                raise ValueError("Cannot repeat an already committed dimension day")
        else:
            sk = self.next_id
            self.next_id += 1
            if previous:
                previous["IsCurrent"] = False
                previous["EndDate"] = day
                if previous[self.surrogate] not in self.pending:
                    self.expire[previous[self.surrogate]] = day
        new.update({self.surrogate: sk, "IsCurrent": True, "BatchID": batch,
                    "EffectiveDate": day, "EndDate": date(9999, 12, 31)})
        self.current[key] = new
        self.pending[sk] = new
        return new

    def flush(self):
        if self.expire:
            self.con.executemany('UPDATE "%s" SET IsCurrent=false, EndDate=? WHERE "%s"=?' % (self.table, self.surrogate),
                                 [(d, sk) for sk, d in self.expire.items()])
        insert_records(self.con, self.table, list(self.pending.values()))
        self.pending.clear()
        self.expire.clear()


def date_id(day):
    return int(day.strftime("%Y%m%d"))


def phone(country, area, local, extension):
    if not local:
        return None
    value = ("+%s (%s) %s" % (country, area, local) if country and area else
             "(%s) %s" % (area, local) if area else local)
    return value + (extension or "")


def gender(value):
    value = (value or "").upper()
    return value if value in ("M", "F") else "U"
