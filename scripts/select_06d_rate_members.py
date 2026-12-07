#!/usr/bin/env python3
"""Select two deterministic nonconsecutive historical dual-pool rate checks per site."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
from netCDF4 import Dataset

CAMP=Path(__file__).resolve().parents[1]
FORCING=CAMP/'efc-prediction/ensemble/06c3c_joint_v1/operational/attempt1'


def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def need(ok,why):
    if not ok:raise ValueError(why)


def select(site):
    root=FORCING/site
    ref=json.loads((root/'manifest/shared_reference.json').read_text())
    rows={row['member_id']:row for row in csv.DictReader((root/'manifest/forcing_members.csv').open())}
    need(ref['site']==site and len(rows)==1024,site+' frozen reference/population mismatch')
    historic=[x for x in ref['lower_at'] if x['phase']=='historical']
    need(historic,site+' no historical lower-bound member')
    first=historic[0]
    first_id=int(first['member_id'][1:])
    candidates=[x for x in ref['lower_at'] if abs(int(x['member_id'][1:])-first_id)>1]
    need(candidates,site+' no nonconsecutive reference member')
    second=candidates[0]
    result=[]
    for entry in (first,second):
        mid=entry['member_id'];row=rows[mid]
        path=Path(row['historical_efc_lignin_file'])
        need(sha(path)==row['historical_sha256'],site+' historical forcing changed: '+mid)
        with Dataset(path) as nc:
            values=np.ma.filled(nc['efc_lignin_scalar'][:],np.nan)
            need(np.isfinite(values).all() and values.shape[1]==10,
                 site+' historical forcing values/geometry invalid: '+mid)
            zeros=np.argwhere(values==0)
            on_layer=int(np.count_nonzero(values[:,entry['soil_layer']-1]==0))
        result.append({'member_id':mid,'sample_row':int(row['sample_row']),
                       'forcing_file':str(path),'forcing_sha256':row['historical_sha256'],
                       'historical_zero_cells':int(len(zeros)),
                       'reference_layer_zero_cells':on_layer,'reference_entry':entry})
    need(result[0]['reference_layer_zero_cells']>0,
         site+' frozen historical lower_at did not yield exact zero EFC')
    return {'site':site,'member_ids':[x['member_id'] for x in result],
            'rate_member_numbers':[int(x['member_id'][1:]) for x in result],
            'members':result,'reference_sha256':sha(root/'manifest/shared_reference.json')}


def main():
    p=argparse.ArgumentParser();p.add_argument('--site',choices=('ABBY','JERC','OSBS','SOAP'),required=True)
    p.add_argument('--output',type=Path,required=True);args=p.parse_args()
    if args.output.exists():raise FileExistsError(args.output)
    result=select(args.site)
    args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'site':args.site,'member_ids':result['member_ids'],
                      'historical_zero_cells':result['members'][0]['historical_zero_cells']}))


if __name__=='__main__':main()
