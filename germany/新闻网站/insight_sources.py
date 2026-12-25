"""Carry numeric input coordinates through KPI parsing. Never guess a cell by its value."""
from __future__ import annotations
from pathlib import Path
import hashlib
import math
import re
from openpyxl.utils import get_column_letter

def position(row, column):
    if not row or column is None or row<1 or column<0:return ""
    return f"{get_column_letter(column+1)}{row}"


def point(sheet,cell,value,book="current",scale=1.0):
    if not cell or value is None:return {}
    return {"sheet":str(sheet),"cell":cell,"book":book,"number":round(float(value),7),
            "scale":float(scale)}


def matrix(sheet,row,block,pos,periods,scale=1.):
    loc={}
    for k,label in periods.items():
        if not label or label not in row.values[pos]:continue
        address=position(row.line,block.column_of(label))
        if address:
            loc[k]=point(sheet.title,address,row.values[pos][label]*scale,scale=scale)
    return loc


def attach(records,table):
    for r in records:
        for p in r.locations.values():
            if p and not p.get('sheet'):p['sheet']=table


def file_hash(filename):
    if not filename:return ""
    h=hashlib.sha256()
    with Path(filename).open('rb') as stream:
        for chunk in iter(lambda:stream.read(256*1024),b''):h.update(chunk)
    return h.hexdigest()


def source_files(run):
    labels=str(run.get("source_filename") or "").split(" → ")
    return {slot:{"name":Path(label.replace("\\","/")).name,"digest":file_hash(file)}
            for slot,label,file in (("current",labels[-1],run.get("upload_path")),
                                   ("previous",labels[0],run.get("prev_upload_path"))) if file}


def names(run):
    files=run.get("input_sources") or {}
    split=str(run.get("source_filename") or "").split(" → ")
    return {kind:(files.get(kind) or {}).get("name") or Path(label.replace("\\","/")).name
            for kind,label in (("current",split[-1]),("previous",split[0]))}


def changed_inputs(run,uploads):
    invalid=[]
    for kind,source in (run.get("input_sources") or {}).items():
        path=Path(run.get("prev_upload_path" if kind=="previous" else "upload_path") or "")
        try:
            if not path.resolve().is_relative_to(Path(uploads).resolve()) or not path.is_file():
                invalid.append(("warning","原始文件已不可用，按导入快照核对。"))
            elif source.get("digest") and file_hash(path)!=source["digest"]:
                invalid.append(("error","原始文件已更改，请重新导入后核对。"))
        except (OSError,ValueError):
            invalid.append(("warning","当前无法读取原表，按导入快照核对。"))
    return invalid


def trace(row,run,long=False):
    ends=['baseline','curr'] if long else ['prev','curr']
    files=names(run)
    periods=[]
    for field in ends:
        item=(row.get('locations') or {}).get(field) or {}
        coord=item.get('cell') or ''
        if not re.fullmatch(r"[A-Z]{1,3}[1-9]\d{0,6}",coord):coord=""
        periods.append(dict(field=field,period=row.get(field+'_period') or
                 {'prev':'上期','curr':'本期','baseline':'基期'}[field],
                 source=files.get(item.get("book","current"),""),sheet=item.get('sheet',''),cell=coord,book=item.get('book','current'),
                 value=row.get(field),number=item.get("number"),scale=item.get("scale",1)))
    a,b=[p['value'] for p in periods]
    gap=round(float(b)-float(a),2) if a is not None and b is not None else None
    return dict(label=row.get('label'),qid=row.get('question_id'),brand=row.get('brand'),
                segment=row.get('segment_label') or row.get('segment'),pair=periods,delta=gap,long=long)


def preview(run,slot,sheet,cell,uploads):
    """Expose only mapped cells in this account's imported snapshot. No free-form file reader."""
    if slot not in ("previous","current") or not re.fullmatch(r'[A-Z]{1,3}[1-9]\d{0,6}',cell):
        raise ValueError("无效的来源位置")
    from openpyxl.utils.cell import coordinate_to_tuple
    target_r,target_c=coordinate_to_tuple(cell)
    grid={}
    for row in run.get("kpi_rows",[]):
        for k,p in (row.get("locations") or {}).items():
            if not p or p.get("book")!=slot or p.get("sheet")!=sheet or not p.get("cell"):continue
            r,c=coordinate_to_tuple(p["cell"])
            if abs(r-target_r)>2 or abs(c-target_c)>2: continue
            grid[p["cell"]]={"value":row.get(k),"label":row.get("label"),"brand":row.get("brand"),
                          "period":row.get(k+"_period"),"number":p.get("number")}
    if cell not in grid:raise ValueError("找不到当前分析对应的单元格")
    return dict(source=names(run)[slot],sheet=sheet,cell=cell,cells=grid,
                rows=list(range(max(1,target_r-2),target_r+3)),
                columns=[get_column_letter(i) for i in range(max(1,target_c-2),target_c+3)],
                warnings=[t for _,t in changed_inputs(run,uploads)])
