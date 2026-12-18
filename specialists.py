"""Deterministic logistics rules. No model calls or external actions."""
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP, localcontext
from typing import Literal
import csv, io, json, re
from pydantic import BaseModel, ConfigDict, Field, model_validator

class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

class Finding(Strict):
    agent: Literal["nova","orbit","ledger"]
    code: str
    evidence: list[str] = Field(min_length=1)

class Trip(Strict):
    source_id: str
    trip_id: str | None = None
    vehicle_id: str | None = None
    driver: str | None = None
    route: str | None = None
    delivery_date: str | None = None
    pod_status: Literal["received","missing","pending"] | None = None
    trip_log: Literal["complete","incomplete"] | None = None
    quantity: Decimal | None = None
    unit_rate: Decimal | None = None
    manifest_amount: Decimal | None = None
    billed_amount: Decimal | None = None
    odometer_km: int | None = None
    service_due_km: int | None = None
    service_due_date: str | None = None
    findings: list[Finding]

    @model_validator(mode="after")
    def validate_evidence_and_fields(self):
        if not self.source_id or not re.fullmatch(r"[A-Za-z0-9_:-]{1,100}",self.source_id):
            raise ValueError("Invalid source reference")
        for field in FIELDS:
            value=getattr(self,field)
            if value is None and not any(self.source_id+"."+field in f.evidence and f.agent=="nova" for f in self.findings):
                raise ValueError("Unexplained missing field")
            if field in DATES and value is not None and normalize_date(value)!=value:
                raise ValueError("Date not canonical")
            if field in MONEY|{"quantity"} and value is not None:
                if number(format(value,"f"),field)!=value:
                    raise ValueError("Invalid decimal")
            if field in KM and value is not None and not 0<=value<=9999999999:
                raise ValueError("Invalid odometer")
            if field in {"trip_id","vehicle_id"} and value is not None and not re.fullmatch(r"[A-Z0-9_-]{1,80}",value):
                raise ValueError("Invalid identifier")
            if field in {"driver","route"} and value is not None and (not value.strip() or len(value)>300):
                raise ValueError("Empty or oversized text")
        if any(f.agent!="nova" for f in self.findings):
            raise ValueError("Unexpected finding author")
        return self

class Manifest(Strict):
    rows: list[Trip] = Field(min_length=1,max_length=1000)

class CaseFindings(Strict):
    case_id: str
    findings: list[Finding]
    calculated_total: str | None

class Audit(Strict):
    role: Literal["orbit","ledger"]
    cases: list[CaseFindings]

class Decision(Strict):
    case_id: str
    source_ids: list[str]
    decision: Literal["APPROVE","BLOCK","NEEDS_REVIEW"]
    calculated_total: str | None
    findings: list[Finding]

class Report(Strict):
    fixture_version: str = "5.0-phase1"
    as_of_date: str
    currency: Literal["ZAR"] = "ZAR"
    raw_records: int
    case_count: int
    decisions: list[Decision]
    invoice_ready_records: list[str]
    blocked_invoices: list[str]
    needs_review: list[str]
    approval_queue: list[str]
    invoice_ready_total: str
    human_approved: Literal[False] = False
    invoices_issued: Literal[0] = 0

FIELDS=list(Trip.model_fields)[1:-1]
MONEY={"unit_rate","manifest_amount","billed_amount"}
DATES={"delivery_date","service_due_date"}
KM={"odometer_km","service_due_km"}
def normalize_date(v):
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}",v):
        return date.fromisoformat(v).isoformat()
    if re.fullmatch(r"\d{2}/\d{2}/\d{4}",v):
        return datetime.strptime(v,"%d/%m/%Y").date().isoformat()
    raise ValueError("unsupported date")

def number(v,field):
    if field in MONEY:
        v=re.sub(r"^[Rr]\s*","",v)
        if not re.fullmatch(r"(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d{1,2})?",v):
            raise ValueError("invalid currency")
        v=v.replace(",","")
    elif not re.fullmatch(r"\d+(?:\.\d{1,6})?",v):
        raise ValueError("invalid quantity")
    if len(v)>18: raise ValueError("numeric field too long")
    n=Decimal(v)
    if n<0 or (field in {"unit_rate","quantity"} and n<=0):
        raise ValueError("out of range")
    return n

def finding(role,code,*refs):
    return Finding(agent=role,code=code,evidence=list(refs))

def raw_records(raw,fmt):
    if len(raw)>1_000_000: raise ValueError("Manifest too large")
    if fmt=="json":
        def strict_object(pairs):
            result={}
            for k,v in pairs:
                if k in result: raise ValueError("Duplicate JSON key")
                result[k]=v
            return result
        data=json.loads(raw,object_pairs_hook=strict_object,parse_float=Decimal,parse_constant=lambda x: (_ for _ in ()).throw(ValueError("Invalid numeric constant")))
        if not isinstance(data,list): raise ValueError("JSON manifest must be an array")
        return [(x if isinstance(x,dict) else {},not isinstance(x,dict)) for x in data]
    if fmt=="csv":
        reader=csv.reader(io.StringIO(raw.lstrip("\ufeff")),strict=True)
        header=next(reader,None)
        if not header: raise ValueError("Missing CSV header")
        header=[x.strip().lower() for x in header]
        if len(set(header))!=len(header) or not set(header)&set(FIELDS):
            raise ValueError("Invalid CSV header")
        return [(dict(zip(header,row)),len(row)!=len(header)) for row in reader]
    if fmt=="text":
        result=[]
        for block in re.split(r"\n\s*\n",raw.strip()):
            record={}; malformed=False
            for line in block.splitlines():
                k,sep,v=line.partition(":")
                k=k.strip().lower().replace(" ","_")
                if not sep or k in record or k not in FIELDS+["source_id"]:
                    malformed=True
                else: record[k]=v.strip()
            result.append((record,malformed))
        return result
    raise ValueError("Unsupported manifest format")

def nova(raw,fmt):
    records=raw_records(raw,fmt)
    if not 1<=len(records)<=1000: raise ValueError("Expected 1–1000 rows")
    rows=[]; used=set()
    for pos,(r,bad) in enumerate(records,1):
        raw_id=r.get("source_id")
        supplied=raw_id.strip() if isinstance(raw_id,str) else ""
        valid_id=bool(re.fullmatch(r"[A-Za-z0-9_-]{1,80}",supplied)) and supplied not in used
        sid=supplied if valid_id else f"ROW:{pos}"
        while sid in used: sid+=":"
        used.add(sid)
        findings=[]; values={}
        if bad: findings.append(finding("nova","MALFORMED_ROW",sid+".source_row"))
        if raw_id is not None and not valid_id: findings.append(finding("nova","INVALID_SOURCE_ID",sid+".source_id"))
        for field in FIELDS:
            v=r.get(field)
            if v is None or (isinstance(v,str) and not v.strip()):
                findings.append(finding("nova","MISSING_REQUIRED_FIELD",sid+"."+field)); continue
            try:
                if isinstance(v,bool) or not isinstance(v,(str,int,Decimal)): raise ValueError()
                if field not in MONEY|KM|{"quantity"} and not isinstance(v,str): raise ValueError()
                v=str(v).strip()
                if len(v)>300: raise ValueError()
                if field in DATES: value=normalize_date(v)
                elif field in MONEY or field=="quantity": value=number(v,field)
                elif field in KM:
                    if not re.fullmatch(r"\d{1,10}",v): raise ValueError()
                    value=int(v)
                elif field in {"trip_id","vehicle_id"}:
                    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",v): raise ValueError()
                    value=v.upper()
                elif field=="pod_status":
                    value=v.lower()
                    if value not in {"received","missing","pending"}: raise ValueError()
                elif field=="trip_log":
                    value=v.lower()
                    if value not in {"complete","incomplete"}: raise ValueError()
                else: value=" ".join(v.split())
                values[field]=value
            except (ValueError,ArithmeticError):
                code="INVALID_DATE" if field in DATES else "INVALID_FIELD"
                findings.append(finding("nova",code,sid+"."+field))
        rows.append(Trip(source_id=sid,findings=findings,**values))
    return Manifest(rows=rows)

def groups(m):
    cases=defaultdict(list)
    seen=set()
    for r in m.rows:
        if r.source_id in seen: raise ValueError("Duplicate source reference")
        seen.add(r.source_id)
        cases[r.trip_id or "UNIDENTIFIED:"+r.source_id].append(r)
    return cases

def orbit(m,as_of):
    cutoff=normalize_date(as_of); results=[]
    for case,rows in groups(m).items():
        fs=[]
        for r in rows:
            s=r.source_id+"."
            if r.pod_status in {"missing","pending"}: fs.append(finding("orbit","POD_"+r.pod_status.upper(),s+"pod_status"))
            if r.trip_log=="incomplete": fs.append(finding("orbit","TRIP_LOG_INCOMPLETE",s+"trip_log"))
            if r.odometer_km is not None and r.service_due_km is not None and r.odometer_km>=r.service_due_km:
                fs.append(finding("orbit","SERVICE_KM_DUE",s+"odometer_km",s+"service_due_km"))
            if r.service_due_date is not None and r.service_due_date<=cutoff:
                fs.append(finding("orbit","SERVICE_DATE_DUE",s+"service_due_date","as_of_date"))
        results.append(CaseFindings(case_id=case,findings=fs,calculated_total=None))
    return Audit(role="orbit",cases=results)

def money(n):
    with localcontext() as c:
        c.prec=80
        return format(n.quantize(Decimal("0.01"),rounding=ROUND_HALF_UP),".2f")

def line_total(quantity,rate):
    with localcontext() as c:
        c.prec=80
        return money(quantity*rate)

def ledger(m):
    g=groups(m); signatures=defaultdict(list); results=[]
    for case,rows in g.items():
        for r in rows:
            if r.trip_id and r.route and r.delivery_date and r.manifest_amount is not None:
                signatures[(r.route.casefold(),r.delivery_date,r.manifest_amount)].append((case,r))
    duplicate_refs=defaultdict(list)
    for signature,items in signatures.items():
        if len({case for case,_ in items})>1:
            refs=[r.source_id+"."+f for _,r in items for f in ("route","delivery_date","manifest_amount")]
            for case in dict(items): duplicate_refs[case].extend(refs)
    for case,rows in g.items():
        fs=[]; total=None
        if len(rows)>1:
            fs.append(finding("ledger","DUPLICATE_TRIP_ID",*(r.source_id+".trip_id" for r in rows)))
        if duplicate_refs[case]: fs.append(finding("ledger","DUPLICATE_SIGNATURE",*dict.fromkeys(duplicate_refs[case])))
        for r in rows:
            if r.findings: continue
            s=r.source_id+"."
            calc=line_total(r.quantity,r.unit_rate)
            if len(rows)==1: total=calc
            refs=[s+x for x in ("quantity","unit_rate","manifest_amount","billed_amount")]
            if Decimal(calc)!=r.manifest_amount: fs.append(finding("ledger","MANIFEST_AMOUNT_MISMATCH",*refs[:3]))
            if Decimal(calc)!=r.billed_amount: fs.append(finding("ledger","BILLED_AMOUNT_MISMATCH",*refs))
        results.append(CaseFindings(case_id=case,findings=fs,calculated_total=total))
    return Audit(role="ledger",cases=results)

def sage(m,orbit_result,ledger_result,as_of):
    # Independently recalculate the deterministic domain rules; do not trust unchecked specialist output.
    if orbit_result!=orbit(m,as_of) or ledger_result!=ledger(m):
        raise ValueError("Specialist evidence or coverage mismatch; report withheld")
    decisions=[]
    for (case,rows),o,l in zip(groups(m).items(),orbit_result.cases,ledger_result.cases,strict=True):
        fs=[f for r in rows for f in r.findings]+o.findings+l.findings
        decision="BLOCK" if o.findings or l.findings else ("NEEDS_REVIEW" if fs else "APPROVE")
        decisions.append(Decision(case_id=case,source_ids=[r.source_id for r in rows],decision=decision,calculated_total=l.calculated_total,findings=fs))
    ready=[d.case_id for d in decisions if d.decision=="APPROVE"]
    total=sum((Decimal(d.calculated_total) for d in decisions if d.decision=="APPROVE"),Decimal(0))
    return Report(as_of_date=normalize_date(as_of),raw_records=len(m.rows),case_count=len(decisions),decisions=decisions,invoice_ready_records=ready,blocked_invoices=[d.case_id for d in decisions if d.decision=="BLOCK"],needs_review=[d.case_id for d in decisions if d.decision=="NEEDS_REVIEW"],approval_queue=ready,invoice_ready_total=money(total))
