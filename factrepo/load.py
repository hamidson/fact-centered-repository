import pandas as pd, re, numpy as np
def load_nyc(paths):
    d=pd.concat([pd.read_csv(p,dtype=str) for p in paths],ignore_index=True)
    d=d.drop_duplicates('unique_key')
    d['created']=pd.to_datetime(d.created_date)
    d['closed']=pd.to_datetime(d.closed_date,errors='coerce')
    for c in ['complaint_type','descriptor','borough','incident_address','resolution_description','agency']:
        d[c]=d[c].fillna('')
    d['addr']=d.incident_address.str.upper().str.replace(r'\s+',' ',regex=True).str.strip()
    d=d[(d.complaint_type!='')].sort_values(['created','unique_key'],kind='mergesort').reset_index(drop=True)
    d['agency_dup']=d.resolution_description.str.contains('duplicate',case=False)
    return d
TOK=re.compile(r'[a-z0-9]+')
def toks(s): return frozenset(TOK.findall(s.lower()))
