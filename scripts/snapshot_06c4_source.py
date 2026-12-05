#!/usr/bin/env python3
"""Read-only selected original PPE2 restart fingerprint before/after 06C4 pilot."""
import argparse
import hashlib
import json
from pathlib import Path

PPE=Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc')
CASE='ABBY_ppe2_vertc_I1850CNPRDCTCBC'


def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def snapshot():
    records={}
    for n in (1,421):
        mid=f'g{n:05d}';root=PPE/'ABBY/UQ'/CASE/mid
        paths=[root/f'{CASE}.{part}.0201-01-01-00000.{ext}' for part,ext in
               (('elm.r','nc'),('cpl.r','nc'),('datm.rs1','bin'),('elm.rh0','nc'),('elm.rh1','nc'))]
        paths += [root/'rpointer.lnd',root/'rpointer.drv',root/'rpointer.atm',
                  root/f'clm_params_{n:05d}.nc']
        records[mid]={str(p):{'sha256':sha(p),'size':p.stat().st_size,
                              'mtime_ns':p.stat().st_mtime_ns} for p in paths}
    return records


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--compare',type=Path)
    args=parser.parse_args();current=snapshot()
    if args.compare:
        before=json.loads(args.compare.read_text())['files']
        if current!=before:raise ValueError('original PPE2 selected source files changed')
    if args.output.exists():raise FileExistsError(args.output)
    args.output.write_text(json.dumps({'files':current,'matches_before':bool(args.compare)},indent=2)+'\n')
    print(args.output)


if __name__=='__main__':main()
