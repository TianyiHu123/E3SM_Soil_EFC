#!/usr/bin/env python3
"""Bounded post-generation adjustment: preserve the exact submitted Slurm logs."""
import argparse
import hashlib
import json
from pathlib import Path


def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def retain(script,runroot):
    if not script.is_file() or script.is_symlink():
        raise ValueError('not a regular generated launcher: '+str(script))
    before=script.read_text()
    line=f'[ $? -eq 0 ] && rm -v {runroot}/slurm_error_${{SLURM_JOB_ID}}.*\n'
    if before.count(line)!=1:
        raise ValueError('expected exactly one known Slurm-log cleanup line: '+str(script))
    after=before.replace(line,'# 06D: retain Slurm stdout/stderr on success for acceptance evidence.\n')
    script.write_text(after)
    return {'script':str(script),'before_sha256':hashlib.sha256(before.encode()).hexdigest(),
            'submitted_sha256':sha(script)}


def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True)
    p.add_argument('--site',choices=('ABBY','JERC','OSBS','SOAP'),required=True)
    p.add_argument('--config-case-name',required=True)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args();root=args.root;site=args.site
    if args.output.exists():raise FileExistsError(args.output)
    rows=[]
    for stage in ('I1850CNPRDCTCBC','I20TRCNPRDCTCBC'):
        name=args.config_case_name+'_'+stage
        script=root/'cases'/site/name/'case.submit_ensemble'
        rows.append(retain(script,root/site))
    args.output.write_text(json.dumps({'site':site,'scripts':rows},indent=2)+'\n')
    print(args.output)


if __name__=='__main__':main()
