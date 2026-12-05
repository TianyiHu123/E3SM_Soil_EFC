#!/usr/bin/env python3
"""Freeze successful 06C3-C site Slurm evidence before root finalization."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

SITES=('ABBY','JERC','OSBS','SOAP')

def sha(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for chunk in iter(lambda:f.read(1<<20),b''): h.update(chunk)
    return h.hexdigest()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--attempt-root',type=Path,required=True)
    for site in SITES:p.add_argument(f'--{site.lower()}-job',required=True,type=int)
    a=p.parse_args();root=a.attempt_root.resolve()
    base=Path(__file__).resolve().parents[1]/'efc-prediction/ensemble/06c3c_joint_v1/operational'
    if root.parent!=base or not root.name.startswith('attempt') or not root.name[7:].isdigit():
        raise ValueError('unsafe operational attempt root')
    target=root/'job_records.json'
    if target.exists():raise FileExistsError(target)
    records=[]
    for site in SITES:
        jobid=getattr(a,f'{site.lower()}_job')
        out=subprocess.check_output(['sacct','-j',str(jobid),'-X','-n','-P',
            '--format=JobIDRaw,State,ExitCode,Elapsed,MaxRSS,AllocTRES,QOS,Account,TimeLimit'],text=True).strip().splitlines()
        rows=[x.split('|') for x in out if x.split('|')[0]==str(jobid)]
        if len(rows)!=1 or len(rows[0])!=9:raise ValueError(f'{site}: ambiguous Slurm result {out}')
        jid,state,exit_code,elapsed,rss,tres,qos,account,limit=rows[0]
        script=root/site/'logs/export_validate.slurm'
        if not script.is_file():raise FileNotFoundError(script)
        if state!='COMPLETED' or exit_code!='0:0' or qos!='shared' or account!='m4803':
            raise ValueError(f'{site}: unsuccessful Slurm result {rows[0]}')
        records.append({'site':site,'job_id':int(jid),'state':state,'exit_code':exit_code,
            'elapsed':elapsed,'max_rss':rss,'allocated_tres':tres,'qos':qos,'account':account,
            'time_limit':limit,'script':str(script),'script_sha256':sha(script),
            'stdout':str(root/site/'logs'/f'export_validate_{jid}.out'),
            'stderr':str(root/site/'logs'/f'export_validate_{jid}.err')})
    with target.open('x') as f:f.write(json.dumps(records,indent=2)+'\n')
    print(target)

if __name__=='__main__':main()
