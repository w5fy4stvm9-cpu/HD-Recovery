#!/usr/bin/env python3
"""Build a console-queryable iBoot panic reference JSON from the three Drive files.

Read-only over the downloaded originals. Every record keeps its source file,
sheet/table and row number.

Record kinds:
  numeric   a code -> meaning claim (a cause the reference carries for a code)
  signature a non-numeric panic text -> meaning claim
  case      a model-bound occurrence of a code/pattern (never a universal cause)
"""
import json, re, datetime
import openpyxl, docx

MASTER = "iBoot_Panic_Master_Database_UPDATED.xlsx"
UART   = "iboot panic 15:16:17.xlsx"
DOC    = "iBoot_Panic_Scientific_Reference.docx"

def clean(v):
    if v is None: return ""
    s = str(v).strip()
    return "" if s in ("—", "-", "–") else s

def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()

def to_hex(dec):
    return "0x%X" % int(dec)

def to_int(v):
    s = str(v).strip()
    return int(s) if re.fullmatch(r"\d+", s) else None

LAYER_MAP = [
    ("iboot", "iBoot"), ("bootrom", "BootROM"), ("llb", "LLB"),
    ("smc", "SMC"), ("socd", "SOCD"), ("sep", "SEP"),
    ("kernel", "kernel"), ("thermal", "thermal"),
    ("display / boot", "iBoot"), ("panic / diagnostic", "iBoot"),
]

def norm_layer(l):
    n = norm(l)
    if not n: return None
    if n.startswith("registry"): return l
    if n.startswith("hw pmu"): return l
    for pat, out in LAYER_MAP:
        if pat in n: return out
    return l

def base_model(m):
    return re.sub(r"\s*\(.*?\)", "", clean(m)).strip()

# pattern -> (canonical label, layer, match terms searched in the stream)
CANON = [
    ("ans2",                 "ANS2 crashlog",                        "iBoot / storage", ["ans2", "crashlog received"]),
    ("smc i2c",              "SMC i2c / i2c0",                       "SMC",             ["smc i2c", "smc:i2c0", "i2c0"]),
    ("smc:i2c0",             "SMC i2c / i2c0",                       "SMC",             ["smc i2c", "smc:i2c0", "i2c0"]),
    ("memory image not valid","Memory image not Valid",              "iBoot / memory",  ["memory image not valid"]),
    ("memory ca calibration", "Memory CA calibration RAM ERROR",     "iBoot / RAM",     ["memory ca calibration"]),
    ("thermalmonitord",      "thermalmonitord + Missing sensor(s): TG0B TG0V", "thermal", ["thermalmonitord", "missing sensor"]),
    ("checkinterrupts",      "i2c0::_checkInterrupts ... device ad5860", "kernel",      ["checkinterrupts", "ad5860"]),
    ("smc bsc",              "SMC BSC failure",                      "SMC",             ["smc bsc"]),
    ("sep rom boot",         "SEP ROM boot panic",                   "SEP",             ["sep rom boot"]),
    ("iomediabsdclient",     "IOMediaBSDClient busy timeout",        "kernel",          ["iomediabsdclient"]),
    ("iop nand",             "IOP NAND",                             "iBoot / NAND",    ["iop nand", "iop crashlog"]),
    ("arm ram error",        "ARM RAM Error",                        "iBoot / RAM",     ["arm ram error"]),
    ("dcs get memory",       "DCS-GET-MEMORY",                       "iBoot / RAM",     ["dcs-get-memory", "dcs get memory"]),
    ("ddr0",                 "DDR0 RAM Error",                       "iBoot / RAM",     ["ddr0"]),
    ("ddr1",                 "DDR1 RAM Error",                       "iBoot / RAM",     ["ddr1"]),
    ("ddr3",                 "DDR3 RAM Error",                       "iBoot / RAM",     ["ddr3"]),
    ("ddr4",                 "DDR4 RAM Error",                       "iBoot / RAM",     ["ddr4"]),
    ("post restore",         "Post-restore iBoot Panic transition",  "workflow",        ["post-restore"]),
    ("pmu setup write failed","i2c0 fail + PMU setup write failed",  "iBoot / I2C-PMU", ["pmu setup write failed"]),
    ("restore step monitor", "restore-step-monitor / restore-step-warnings (NVRAM)", "NVRAM", ["restore-step-monitor", "restore-step-warnings"]),
    ("dcs init",             "DCS Init / NVMe bring-up in iBoot",    "iBoot / storage", ["dcs init"]),
    ("stops at 40",          "Writing software stops at 40% and disconnects", "workflow", ["stops at 40"]),
    ("undefined kernel instruction", "Undefined kernel instruction; panicked task wifid", "kernel", ["undefined kernel instruction", "wifid"]),
]

def canon(s):
    n = norm(s)
    for pat, label, layer, terms in CANON:
        if pat in n:
            return label, layer, terms
    return None, None, None

records = []
conflicts = []
rules = []
bootmap = []
case_index = {}

def _find(key):
    for r in records:
        if r["_key"] == key: return r
    return None

def add(kind, layer, label, *, code_dec=None, code_hex=None, signature=None, signature_norm=None,
        match_terms=None, subsystem=None, detail=None, model=None, applicable_models=None,
        soc=None, board=None, scope=None, source_status=None, evidence_status=None,
        relation=None, notes=None, repair=None, src=None, case_id=None):
    layer = norm_layer(layer)
    if kind == "case":
        key = ("case", layer or "", norm(base_model(model)), code_dec if code_dec is not None else norm(signature_norm or label or ""))
    elif kind == "numeric":
        if (layer or "").startswith("registry") or (layer or "").startswith("HW-PMU"):
            key = ("numeric", layer or "", code_dec, norm(label or ""), "")
        else:
            key = ("numeric", layer or "", code_dec, norm(label or ""), norm(subsystem or ""))
    else:
        key = ("signature", layer or "", norm(signature_norm or label or ""))
    r = _find(key)
    if r is not None:
        if src and src not in r["sources"]: r["sources"].append(src)
        if subsystem and subsystem != r["claim"]["subsystem"]:
            r["claim"].setdefault("subsystem_variants", [])
            if subsystem not in r["claim"]["subsystem_variants"]:
                r["claim"]["subsystem_variants"].append(subsystem)
        if case_id and case_id not in r["status"].get("case_ids", []):
            r["status"].setdefault("case_ids", []).append(case_id)
        if repair and not r.get("repair"):
            r["repair"] = repair
        if notes and notes not in (r["claim"].get("notes") or ""):
            r["claim"]["notes"] = ((r["claim"].get("notes") or "") + " | " + notes).strip(" |")
        return r
    rec = {
        "id": "rec-%04d" % (len(records) + 1),
        "_key": key,
        "kind": kind,
        "lookup": {"layer": layer, "match": "exact" if kind == "numeric" else ("case" if kind == "case" else "substring")},
        "claim": {"label": label, "subsystem": subsystem, "detail": detail, "model": model,
                  "applicable_models": applicable_models, "soc": soc, "board": board,
                  "scope": scope, "relation": relation, "notes": notes},
        "status": {"source_status": source_status, "evidence_status": evidence_status},
        "repair": repair or None,
        "sources": [src] if src else [],
    }
    if code_dec is not None:
        rec["lookup"]["code_dec"] = code_dec
        rec["lookup"]["code_hex"] = to_hex(code_dec)
        if code_hex: rec["lookup"]["code_hex_as_printed"] = code_hex
    if signature:
        rec["lookup"]["signature"] = signature
    if signature_norm:
        rec["lookup"]["signature_norm"] = signature_norm
    if match_terms:
        rec["lookup"]["match_terms"] = match_terms
    if case_id:
        rec["status"]["case_ids"] = [case_id]
    records.append(rec)
    return rec

def S(file, sheet, row, cols="", **extra):
    d = {"file": file, "sheet": sheet, "row": row}
    if cols: d["columns"] = cols
    d.update({k: v for k, v in extra.items() if v})
    return d

def add_pattern(text, **kw):
    label, layer, terms = canon(text)
    return add("signature", kw.pop("layer", None) or layer or "panic",
               label or text, signature=text, signature_norm=label or text,
               match_terms=terms or [norm(text)], **kw)

# ---------------------------------------------------------------- master xlsx
wb = openpyxl.load_workbook(MASTER, data_only=True)

ws = wb["Master Database"]
for row in range(5, ws.max_row + 1):
    v = [clean(c) for c in next(ws.iter_rows(min_row=row, max_row=row, values_only=True))]
    if not any(v): continue
    code, ctx, model, board, soc, panic, sub, notes = (v + [""] * 8)[:8]
    dec = to_int(code)
    src = S(MASTER, "Master Database", row, "A:H")
    if "Non-numeric" in ctx:
        add_pattern(panic, subsystem=sub, model=model or None, soc=soc or None,
                    source_status=ctx, notes=notes, src=src)
    elif "Explicit iBoot Panic" in ctx or ("Numeric occurrence" in ctx and model):
        layer = "SMC" if "SMC" in ctx or "SMC" in panic else ("SOCD" if "SOCD" in panic else "iBoot")
        add("case", layer, panic, code_dec=dec, subsystem=sub, model=model or None,
            board=board or None, soc=soc or None, scope="model-bound occurrence",
            source_status=ctx, evidence_status="technician case", notes=notes, src=src)
    elif dec is not None:
        add("numeric", "iBoot", panic, code_dec=dec, subsystem=sub, source_status=ctx,
            evidence_status="no independent evidence recorded", notes=notes, src=src)
    else:
        add_pattern(panic, subsystem=sub, model=model or None, soc=soc or None,
                    source_status=ctx, notes=notes, src=src)

ws = wb["Diagnostic Patterns"]
for row in list(range(5, 19)) + list(range(21, 25)):
    v = [clean(c) for c in next(ws.iter_rows(min_row=row, max_row=row, values_only=True))]
    if not any(v): continue
    pat, mdl, sub, interp, ev, numeric, conf, rule, basis, notes = (v + [""] * 10)[:10]
    add_pattern(pat, subsystem=sub, detail=interp, model=mdl or None,
                scope="non-numeric pattern; carries no numeric code",
                source_status=conf, evidence_status=ev,
                notes=(rule + " " + notes).strip(), src=S(MASTER, "Diagnostic Patterns", row, "A:J"))

ws = wb["HW-PMU Candidates"]
for row in range(6, 70):
    v = [clean(c) for c in next(ws.iter_rows(min_row=row, max_row=row, values_only=True))]
    if not any(v): continue
    hexv, decs, title, desc, dom, sstat, estat, vpath, rule = (v + [""] * 9)[:9]
    dec = to_int(decs)
    if dec is None: continue
    add("numeric", "HW-PMU candidate registry", title, code_dec=dec, code_hex=hexv,
        subsystem=dom, detail=desc,
        scope="source-claimed PMIC candidate; not a confirmed iBoot panic meaning",
        source_status=sstat, evidence_status=estat, notes=vpath,
        src=S(MASTER, "HW-PMU Candidates", row, "A:I"))

ws = wb["Registry \u2022 HEX-DEC XRef"]
for row in range(5, ws.max_row + 1):
    v = [clean(c) for c in next(ws.iter_rows(min_row=row, max_row=row, values_only=True))]
    if not any(v): continue
    decs, hexv, meaning, cat, rstat, existing, rel, rule, srcf = (v + [""] * 9)[:9]
    dec = to_int(decs)
    if dec is None: continue
    add("numeric", "diagnostic registry", meaning, code_dec=dec, code_hex=hexv,
        subsystem=cat, relation=rel, source_status=rstat,
        evidence_status="registry entry only; not our case evidence",
        notes=(rule + " | " + existing).strip(" |"),
        src=S(MASTER, "Registry \u2022 HEX-DEC XRef", row, "A:J", registry_source=srcf))

ws = wb["Numeric Cross-Reference"]
for row in range(5, 15):
    v = [clean(c) for c in next(ws.iter_rows(min_row=row, max_row=row, values_only=True))]
    if not any(v): continue
    decs, hexv, cat, meaning, masterinterp, rel, caution = (v + [""] * 7)[:7]
    dec = to_int(decs)
    if dec is None: continue
    layer = "registry: DDR training" if "DDR" in meaning else "diagnostic registry"
    add("numeric", layer, None if "No matching" in meaning else meaning,
        code_dec=dec, code_hex=hexv, subsystem=cat or None, relation=rel,
        source_status="registry cross-reference", evidence_status="registry only",
        detail=masterinterp, notes=caution,
        src=S(MASTER, "Numeric Cross-Reference", row, "A:G"))

ws = wb["Code Conflict Matrix"]
for row in range(5, 10):
    v = [clean(c) for c in next(ws.iter_rows(min_row=row, max_row=row, values_only=True))]
    if not any(v): continue
    decs, hexv, a, da, b, db, ctype, estat, rule, srch = (v + [""] * 10)[:10]
    conflicts.append({
        "code_dec": to_int(decs), "code_hex_as_printed": hexv,
        "code_hex_computed": to_hex(to_int(decs)),
        "interpretation_a": {"label": a, "domain": da},
        "interpretation_b": {"label": b, "domain": db},
        "conflict_type": ctype, "evidence_status": estat, "rule": rule,
        "source": S(MASTER, "Code Conflict Matrix", row, "A:J", sheets_cited=srch)})

ws = wb["Device \u2022 SoC \u2022 Matrix"]
for row in range(5, 9):
    v = [clean(c) for c in next(ws.iter_rows(min_row=row, max_row=row, values_only=True))]
    if not any(v): continue
    model, soc, code, layer, sub, casesrc, conf, caseid, known, notes = (v + [""] * 10)[:10]
    dec = to_int(code)
    if dec is not None:
        add("case", layer or "iBoot", None, code_dec=dec, subsystem=sub, model=model or None,
            soc=soc or None, scope="model-bound occurrence", source_status=conf,
            evidence_status=casesrc, notes=known + ((" | " + notes) if notes else ""),
            case_id=caseid, src=S(MASTER, "Device \u2022 SoC \u2022 Matrix", row, "A:J"))
    else:
        label, lyr, terms = canon(code)
        add("case", layer or lyr or "kernel", label or code, signature=code,
            signature_norm=label or code, match_terms=terms, subsystem=sub,
            model=model or None, soc=soc or None, scope="model-bound occurrence",
            source_status=conf, evidence_status=casesrc, notes=known + ((" | " + notes) if notes else ""),
            case_id=caseid, src=S(MASTER, "Device \u2022 SoC \u2022 Matrix", row, "A:J"))

ws = wb["Evidence \u2022 Confidence"]
for row in range(5, 9):
    v = [clean(c) for c in next(ws.iter_rows(min_row=row, max_row=row, values_only=True))]
    if not any(v): continue
    caseid, ref, model, soc, code, level, conf, ev, outcome, promo = (v + [""] * 10)[:10]
    dec = to_int(code)
    hit = None
    for r in records:
        if r["kind"] != "case": continue
        if norm(base_model(r["claim"]["model"])) != norm(base_model(model)): continue
        if dec is not None and r["lookup"].get("code_dec") == dec: hit = r; break
        if dec is None and r["lookup"].get("signature_norm") and norm(r["lookup"]["signature_norm"]) == norm(canon(code)[0] or code): hit = r; break
    if hit:
        hit["status"]["evidence_level"] = level
        hit["status"]["evidence_note"] = ev
        hit["status"]["repair_outcome"] = outcome
        hit["status"]["promotion_rule"] = promo
        hit["sources"].append(S(MASTER, "Evidence \u2022 Confidence", row, "A:J", case_id=caseid))

ws = wb["Integrated Additions"]
for row in range(6, ws.max_row + 1):
    v = [clean(c) for c in next(ws.iter_rows(min_row=row, max_row=row, values_only=True))]
    if not any(v): continue
    code, typ, sub, panic, hexv, decs, status, notes = (v + [""] * 8)[:8]
    dec = to_int(decs)
    src = S(MASTER, "Integrated Additions", row, "A:H")
    if dec is not None:
        add("numeric", "iBoot", panic, code_dec=dec, code_hex=hexv, subsystem=sub,
            source_status=status, evidence_status="integrated; no registry cross-reference",
            notes=notes, src=src)
    else:
        add_pattern(code, subsystem=sub, detail=panic, scope="non-numeric pattern",
                    source_status=status, notes=notes, src=src)

# ---------------------------------------------------------------- 15:16 workbook
wb2 = openpyxl.load_workbook(UART, data_only=True)
ws = wb2["iBoot_UART_Panic_Strings"]
for row in range(2, ws.max_row + 1):
    v = [clean(c) for c in next(ws.iter_rows(min_row=row, max_row=row, values_only=True))]
    if not any(v): continue
    num, stage, string, models, circuit, cause, steps, ip17 = (v + [""] * 8)[:8]
    add_pattern(string, subsystem=circuit, detail=cause, applicable_models=models or None,
                scope=stage, source_status="UART string table",
                evidence_status="engineering reference; no case evidence",
                notes=(("Steps: " + steps) if steps else "") + ((" | iPhone 17: " + ip17) if ip17 else ""),
                repair=({"kind": "diagnostic_and_repair_steps", "steps": steps,
                         "source": {"file": UART, "sheet": "iBoot_UART_Panic_Strings",
                                    "row": row, "column": "G", "header": "Practical Diagnostic & Repair Steps"}}
                        if steps else None),
                src=S(UART, "iBoot_UART_Panic_Strings", row, "A:H", entry_number=num))

ws = wb2["iBoot_Numeric_Codes_And_Rules"]
for row in range(2, 18):
    v = [clean(c) for c in next(ws.iter_rows(min_row=row, max_row=row, values_only=True))]
    if not any(v): continue
    num, decs, hexv, socs, meaning, circuit, action = (v + [""] * 7)[:7]
    dec = to_int(decs)
    if dec is None: continue
    add("numeric", "iBoot", meaning, code_dec=dec, code_hex=hexv, subsystem=circuit,
        applicable_models=socs, scope="declared applicable family: " + socs,
        source_status="numeric code table",
        evidence_status="engineering reference; no case evidence", notes=action,
        repair=({"kind": "diagnostic_and_repair_action", "steps": action,
                 "source": {"file": UART, "sheet": "iBoot_Numeric_Codes_And_Rules",
                            "row": row, "column": "G", "header": "Practical Diagnostic & Repair Action"}}
                if action else None),
        src=S(UART, "iBoot_Numeric_Codes_And_Rules", row, "A:G"))
for row in range(22, 26):
    v = [clean(c) for c in next(ws.iter_rows(min_row=row, max_row=row, values_only=True))]
    if not any(v): continue
    rid, rule, trigger, fam, diff, path, warn = (v + [""] * 7)[:7]
    rules.append({"id": rid, "rule": rule, "trigger": trigger, "family": fam,
                  "differentiation": diff, "repair_path": path, "warning": warn,
                  "source": S(UART, "iBoot_Numeric_Codes_And_Rules", row, "A:G")})

ws = wb2["iBoot_Source_File_Line_Map"]
for row in range(2, 11):
    v = [clean(c) for c in next(ws.iter_rows(min_row=row, max_row=row, values_only=True))]
    if not any(v): continue
    bootmap.append({"generation": v[0], "cpid": v[1], "power_c": v[2], "init_c": v[3],
                    "display_driver": v[4], "framebuffer": v[5], "logo_render": v[6],
                    "meaning": v[7] if len(v) > 7 else "",
                    "source": S(UART, "iBoot_Source_File_Line_Map", row, "A:H")})
for row in range(14, 21):
    v = [clean(c) for c in next(ws.iter_rows(min_row=row, max_row=row, values_only=True))]
    if not any(v): continue
    bootmap.append({"generation": v[0], "cpid": v[1], "common_issue": v[2],
                    "explanation": v[3], "uart_pattern": v[4], "map_to_ref": v[5],
                    "fix": v[6], "notes": v[7] if len(v) > 7 else "",
                    "source": S(UART, "iBoot_Source_File_Line_Map", row, "A:H")})

# ---------------------------------------------------------------- docx
d = docx.Document(DOC)
def drow(ti, ri):
    return [c.text.strip() for c in d.tables[ti].rows[ri].cells]

for ri in range(1, len(d.tables[1].rows)):
    code, ctx, model, board, soc, panic, sub, notes = (drow(1, ri) + [""] * 8)[:8]
    dec = to_int(code)
    src = {"file": DOC, "table": 1, "row": ri, "columns": 8}
    if ("Explicit" in ctx or "Numeric occurrence" in ctx or "SOCD" in ctx) and (model or "").strip():
        layer = "SMC" if "SMC" in ctx else ("SOCD" if "SOCD" in panic else "iBoot")
        add("case", layer, panic, code_dec=dec, subsystem=sub, model=model or None,
            board=board or None, soc=soc or None, scope="model-bound occurrence",
            source_status=ctx, evidence_status="technician case", notes=notes, src=src)
    elif dec is not None:
        add("numeric", "iBoot", panic, code_dec=dec, subsystem=sub, source_status=ctx,
            evidence_status="no independent evidence recorded", notes=notes, src=src)
    else:
        add_pattern(panic, subsystem=sub, model=model or None, soc=soc or None,
                    source_status=ctx, notes=notes, src=src)

for ri in range(1, len(d.tables[2].rows)):
    pat, sub, interp, dist = (drow(2, ri) + [""] * 4)[:4]
    add_pattern(pat, subsystem=sub, detail=interp, notes=dist,
                src={"file": DOC, "table": 2, "row": ri, "columns": 4})

for ri in range(1, len(d.tables[3].rows)):
    decs, hexv, meaning, rel = (drow(3, ri) + [""] * 4)[:4]
    dec = to_int(decs)
    if dec is None: continue
    layer = "registry: DDR training" if "DDR" in meaning else "diagnostic registry"
    add("numeric", layer, None if "No matching" in meaning else meaning, code_dec=dec,
        code_hex=hexv, relation=rel, source_status="registry cross-reference",
        evidence_status="registry only",
        src={"file": DOC, "table": 3, "row": ri, "columns": 4})

for ri in range(1, len(d.tables[4].rows)):
    v = drow(4, ri)
    if len(v) < 8: continue
    inp, rep, hexv, decs, regm, ourm, rel, note = v[:8]
    dec = to_int(decs)
    if dec is None: continue
    layer = "registry: DDR training" if "DDR" in regm else "diagnostic registry"
    add("numeric", layer, None if ("No matching" in regm or "No direct" in regm) else regm,
        code_dec=dec, code_hex=hexv, relation=rel, notes=note,
        source_status="HEX/DEC verification table", evidence_status="registry only",
        src={"file": DOC, "table": 4, "row": ri, "columns": 8})

# ---------------------------------------------------------------- post-process
hex_mismatches = {}
for r in records:
    lp = r["lookup"]
    printed = lp.pop("code_hex_as_printed", None)
    if lp.get("kind") if "kind" in lp else False: pass
    if "code_dec" in lp:
        if printed and printed.startswith("0x"):
            try:
                if int(printed, 16) != lp["code_dec"]:
                    lp["code_hex_matches_dec"] = False
                    hex_mismatches.setdefault((lp["code_dec"], printed), set()).add(r["id"])
                else:
                    lp["code_hex_matches_dec"] = True
            except ValueError:
                pass

hex_mismatch_list = [
    {"code_dec": k[0], "printed_hex": k[1], "computed_hex": to_hex(k[0]), "records": sorted(v)}
    for k, v in sorted(hex_mismatches.items())]

for r in records:
    r.pop("_key", None)
    for k in ("model", "soc", "board", "subsystem", "detail", "scope", "relation", "notes"):
        if r["claim"].get(k) in ("", "—", None):
            r["claim"][k] = None
    if not r["claim"]["label"]:
        r["claim"]["label"] = None

numeric_records = [r for r in records if r["kind"] == "numeric"]
sig_records     = [r for r in records if r["kind"] == "signature"]
case_records    = [r for r in records if r["kind"] == "case"]

by_code = {}
for r in records:
    if "code_dec" in r["lookup"]:
        by_code.setdefault(str(r["lookup"]["code_dec"]), []).append(r["id"])

meaning_map = {}
for r in numeric_records:
    meaning_map.setdefault(r["lookup"]["code_dec"], set()).add(r["claim"]["label"])

code_conflicts = []
for code, labels in sorted(meaning_map.items()):
    real = {l for l in labels if l}
    if len(real) > 1:
        code_conflicts.append({
            "code_dec": code, "code_hex": to_hex(code),
            "distinct_meanings": sorted(real),
            "records": [r["id"] for r in numeric_records if r["lookup"]["code_dec"] == code],
        })
for r in numeric_records:
    for c in code_conflicts:
        if c["code_dec"] == r["lookup"]["code_dec"]:
            r["conflict_group"] = "code-%d" % c["code_dec"]

REG_LAYERS = {"diagnostic registry", "HW-PMU candidate registry", "registry: DDR training"}
reg_codes = {r["lookup"]["code_dec"] for r in numeric_records if r["lookup"]["layer"] in REG_LAYERS}
iboot_codes = {r["lookup"]["code_dec"] for r in numeric_records if r["lookup"]["layer"] == "iBoot"}
no_registry = sorted(iboot_codes - reg_codes)
registry_only = sorted(reg_codes - iboot_codes)

counts = {
    "records_total": len(records),
    "numeric_meaning_records": len(numeric_records),
    "signature_meaning_records": len(sig_records),
    "model_bound_case_records": len(case_records),
    "distinct_numeric_codes": len(by_code),
    "codes_with_conflicting_meanings": len(code_conflicts),
    "codes_with_no_registry_entry": len(no_registry),
    "codes_only_in_registry": len(registry_only),
    "rules": len(rules),
    "boot_stage_rows": len(bootmap),
    "hex_dec_arithmetic_mismatches": len(hex_mismatch_list),
    "source_rows_ingested": sum(len(r["sources"]) for r in records),
    "records_with_repair_steps": sum(1 for r in records if r.get("repair")),
    "records_without_repair_steps": sum(1 for r in records if not r.get("repair")),
}

out = {
    "schema": "iboot-panic-reference/1",
    "generated_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
    "generated_from": [
        {"file": MASTER, "drive_file_id": "16kPS-L7YpfwpouZxz7XIgd-VGxUmkte_", "bytes": 49671},
        {"file": DOC, "drive_file_id": "1umVPoB2YMzLabiPPL11sp17p2mFx-ZnG", "bytes": 46771},
        {"file": UART, "drive_file_id": "1A23VKqzEQwlZLOzt1-QqM_3a4gKOw_-U", "bytes": 24430},
    ],
    "drive_folder": "1ZI19ZrjDT7ZIjd7qVq5zbFRDO0grOTNg",
    "drive_account": "hamedomohnd@gmail.com",
    "lookup_contract": {
        "primary_key": "decimal panic code from the literal 'iBoot Panic :<DEC>' token in the panic block, qualified by panic layer",
        "why_dec": "every numeric table in these files is decimal; the HEX column in the cross-reference sheets is not arithmetically the same value, so a stream code must never be converted before lookup",
        "layer_is_part_of_the_key": "the same DEC sits in iBoot, SMC, SOCD and registry layers with different meanings; a match in the wrong layer is a wrong answer",
        "secondary_key": "normalised signature substring (match_terms) for non-numeric panic text",
        "context_keys_that_rank_but_never_assign_a_cause": ["Board (d10ap, d27ap ...)", "Chip / SoC (8010, 8110, T8020 ...)", "Build", "UUID"],
        "resolution_order": [
            "1. classify the layer from the block (iBoot / SMC / SOCD / SEP / kernel / thermal / BootROM)",
            "2. if a DEC is present, look it up in that layer; else match signature text by match_terms",
            "3. if conflict_group is set, show every candidate with its layer and scope; do not choose",
            "4. annotate with Board / Chip / Build when they narrow the declared applicable_models",
            "5. if nothing matches, say 'not in reference' and stop",
        ],
        "never_do": [
            "never present a case record as a general cause for a code",
            "never convert DEC to HEX and re-look-up",
            "never let Board, Chip, Build, UUID or a stack address pick a cause",
            "never fall back to a nearest numeric match",
        ],
        "on_miss": {"result": "not_in_reference", "show": "the parsed key only", "cause": None},
        "panic_code_regex": r"iBoot Panic\s*:\s*(\d+)",
        "layer_markers": {
            "iBoot": ["iBoot Panic :", "iBoot1", "LLB", "BootROM"],
            "SMC": ["SMC PANIC", "SMC BSC"],
            "SOCD": ["SOCD report", "SOCD panic"],
            "SEP": ["SEP ROM boot panic", "SEP:"],
            "kernel": ["panic(cpu", "Kernel panic", "IOMediaBSDClient", "_checkInterrupts"],
            "thermal": ["thermalmonitord", "Missing sensor"],
        },
        "worked_example": {
            "stream_block": "iBoot Panic :224 | Board: d10ap | Chip: 8010 | Build: 16A366",
            "parsed": {"code_dec": 224, "layer": "iBoot", "board": "d10ap", "chip": "8010"},
            "answer_shape": "show all 3 iBoot-layer candidates for 224 (224 NAND ERROR; PMIC sequence failure; DDR deskew final check fail) plus the iPhone 7 / d10ap case as a case, ranked by matching board and chip; say the reference does not decide between them",
        },
    },
    "status_vocabulary": {
        "source_status": "the label the source file used ('Source: Confirmed', 'CORRELATED', 'SOURCE-CLAIMED', 'Estimated / Candidate', 'Integrated'). Kept as a claim, never promoted.",
        "evidence_status": "the file's own statement about independent evidence.",
        "evidence_level": "Level 1 direct hardware proof .. Level 5 engineering inference (master workbook, Evidence sheet).",
    },
    "counts": counts,
    "index_by_code": by_code,
    "code_conflicts": code_conflicts,
    "codes_without_registry_entry": no_registry,
    "codes_only_in_registry": registry_only,
    "hex_dec_mismatches": hex_mismatch_list,
    "records": records,
    "conflict_matrix": conflicts,
    "rules": rules,
    "boot_stage_map": bootmap,
}

with open("/downloads/iboot-panic-reference.json", "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=1)

print(json.dumps(counts, indent=1))
print("\nCONFLICT CODES:", [c["code_dec"] for c in code_conflicts])
print("HEX MISMATCHES:", [(m["code_dec"], m["printed_hex"], m["computed_hex"]) for m in hex_mismatch_list])
print("NO REGISTRY MATCH:", no_registry)
from collections import Counter
print("SOURCES PER RECORD:", sorted(Counter(len(r["sources"]) for r in records).items()))
print("\n224 records:")
for r in records:
    if r["lookup"].get("code_dec") == 224:
        print(" ", r["id"], r["kind"], r["lookup"].get("layer"), "|", r["claim"]["label"], "|", r["claim"]["subsystem"], "|", len(r["sources"]))
print("\n190 records:")
for r in records:
    if r["lookup"].get("code_dec") == 190:
        print(" ", r["id"], r["kind"], r["lookup"].get("layer"), "|", r["claim"]["label"], "|", r["claim"]["subsystem"], "|", len(r["sources"]))
