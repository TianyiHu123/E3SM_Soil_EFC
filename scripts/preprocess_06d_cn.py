#!/usr/bin/env python3
"""Adapter for accepted PPE2 soil1–4 C/N operator on validated 06D 0251 states."""
import argparse
import hashlib
import json
import sys
import traceback
from pathlib import Path

import numpy as np
from netCDF4 import Dataset

CAMP=Path(__file__).resolve().parents[1]
PPE=Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc')
sys.path.insert(0,str(PPE/'spinup_preprocessing/scripts'))
import preprocess_spinup_cn as CN

CN_SHA='0c72828e5b0c0073a0a586603e9023506580320df5b7c0c96d6d701b952d6ad9'
NEON_SHA='1869761ef73ac9b7c7789d29c516523cfd0895d6c0c53031e6bf4a147ac22afa'
FIELDS=('member','ZSOI','DZSOI','ZISOI','NEON_OBS_DEPTH','TOTSOMC','TOTSOMN',
        'TOTSOMC_NEONDEPTH','TOTSOMN_NEONDEPTH','SOC_DEPTH_FRACTION','SON_DEPTH_FRACTION',
        'TOTSOMC_RESTART','TOTSOMC_vr','TOTSOMN_vr')


def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def need(ok,why):
    if not ok:raise ValueError(why)


def clean_active(nc,name,col):
    data=np.ma.filled(nc[name][col,:],np.nan)
    values=CN._clean(data)
    need(values.shape==(CN.NLEVGRND,) and np.isfinite(values).all(),
         f'masked/fill/nonfinite active pool {name} in {nc.filepath()}')
    return values


def process_one(record,site,zsoi,dz,zi,neon_depth):
    mid=record['member_id'];n=int(mid[1:])
    need(record['accepted'] and record['site']==site and record['sample_row']==n,
         mid+' validation/member identity mismatch')
    restart=Path(record['final_terminal']['elm.r'])
    need(restart.is_file() and restart.name.endswith('.elm.r.0251-01-01-00000.nc'),
         mid+' missing/wrong terminal 0251 land restart')
    with Dataset(restart) as nc:
        need('levgrnd' in nc.dimensions and len(nc.dimensions['levgrnd'])==CN.NLEVGRND,
             mid+' terminal levgrnd geometry mismatch')
        col=CN.select_soil_column(nc)
        carbon=sum((clean_active(nc,name,col) for name in CN.C_POOLS),
                   np.zeros(CN.NLEVGRND,dtype=float))
        nitrogen=sum((clean_active(nc,name,col) for name in CN.N_POOLS),
                     np.zeros(CN.NLEVGRND,dtype=float))
        native=float(CN._clean(np.ma.filled(nc['totsomc'][col],np.nan)))
    full_c=float(CN.integrate_full(carbon,dz));full_n=float(CN.integrate_full(nitrogen,dz))
    neon_c=float(CN.integrate_to_depth(carbon,dz,zi,neon_depth))
    neon_n=float(CN.integrate_to_depth(nitrogen,dz,zi,neon_depth))
    rel=abs(full_c-native)/abs(native) if native else (0.0 if full_c==0 else float('inf'))
    need(np.isfinite([full_c,full_n,neon_c,neon_n,native,rel]).all() and
         min(full_c,full_n,neon_c,neon_n,native)>=0 and rel<=CN.REL_TOL,
         mid+' terminal C/N stock reconstruction failed')
    need(np.array_equal(np.asarray(record['terminal_cn']['levgrnd_m']),zsoi),
         mid+' validated member depth differs from site geometry')
    need(np.isclose(full_c,record['terminal_cn']['full_C_gC_m2'],rtol=1e-12,atol=1e-9) and
         np.isclose(full_n,record['terminal_cn']['full_N_gN_m2'],rtol=1e-12,atol=1e-9),
         mid+' independent validation C/N record differs')
    return {'member':n,'column':int(col),'totsomc':full_c,'totsomn':full_n,
            'totsomc_neondepth':neon_c,'totsomn_neondepth':neon_n,
            'totsomc_restart':native,'totsomc_vr':carbon,'totsomn_vr':nitrogen,
            'restart_path':str(restart),'restart_sha256':sha(restart),
            'C_relative_difference':rel}


def schema(path):
    with Dataset(path) as nc:
        return {'dimensions':{k:len(v) for k,v in nc.dimensions.items()},
                'variables':{name:{'dimensions':nc[name].dimensions,'dtype':str(nc[name].dtype),
                        'units':getattr(nc[name],'units',None)} for name in FIELDS}}


def produce(site,inventory,summary,out_root,output):
    need(sha(PPE/'spinup_preprocessing/scripts/preprocess_spinup_cn.py')==CN_SHA,
         'accepted original PPE2 stock operator changed')
    need(sha(CN.NEON_CSV)==NEON_SHA,'accepted NEON observation table changed')
    gate=json.loads(summary.read_text())
    need(gate['site']==site and gate['mode']=='full' and gate['accepted'] and
         gate['accepted_members']==gate['declared_members']==1024 and
         gate['inventory_sha256']==sha(inventory),
         site+' complete independent validation not accepted')
    records=[json.loads(line) for line in inventory.read_text().splitlines()]
    need(len(records)==1024,site+' inventory incomplete')
    for n,record in enumerate(records,1):
        need(record['member_id']==f'g{n:05d}' and record['sample_row']==n and
             record['accepted'],site+' inventory order/member/acceptance mismatch')
    first=records[0]
    case=first['spinup_run_dir'].split('/')[-2]
    first_h0=sorted(Path(first['spinup_run_dir']).glob(case+'.elm.h0.*.nc'))[0]
    zsoi=CN.load_zsoi(first_h0)
    need(zsoi.shape==(CN.NLEVGRND,) and np.isfinite(zsoi).all() and
         np.all(np.diff(zsoi)>0),site+' native depth geometry invalid')
    dz,zi=CN.elm_thickness(zsoi)
    neon=CN.load_neon_table(CN.NEON_CSV)
    need(site in neon and np.isfinite(neon[site]['effectiveDepth_m']) and
         neon[site]['effectiveDepth_m']>0,site+' NEON depth missing/invalid')
    depth=neon[site]['effectiveDepth_m']
    results=[]
    for n,record in enumerate(records,1):
        results.append(process_one(record,site,zsoi,dz,zi,depth))
        if n%64==0:print(site,'C/N',n,flush=True)
    members=np.arange(1,1025,dtype=np.int32)
    data={key:np.array([row[key] for row in results],dtype=np.float64) for key in
          ('totsomc','totsomn','totsomc_neondepth','totsomn_neondepth',
           'totsomc_restart','totsomc_vr','totsomn_vr')}
    data['soc_frac']=CN.fraction(data['totsomc_neondepth'],data['totsomc'])
    data['son_frac']=CN.fraction(data['totsomn_neondepth'],data['totsomn'])
    need(not CN.reconstruction_failures(data['totsomc'],data['totsomc_restart'],members),
         site+' accepted PPE2 reconstruction rule failed')
    target=out_root/'spinup_preprocessing'/site/(site+'_spinup_preprocessing.nc')
    need(not target.exists() and not target.is_symlink(),'refusing existing compatible C/N output')
    target.parent.mkdir(parents=True,exist_ok=True)
    tmp=target.with_suffix('.nc.tmp')
    need(not tmp.exists(),'refusing existing compatible C/N temporary output')
    provenance={'source_operator_sha256':CN_SHA,'neon_observation_sha256':NEON_SHA,
                'source_validated_inventory':str(inventory),
                'source_validated_inventory_sha256':sha(inventory),
                'source_validation_summary':str(summary),
                'case_stage':case+'/final_spinup','terminal_date':'0251-01-01',
                'member_mapping':'g00001..g01024 = original PPE2 sample rows 1..1024'}
    CN.write_site_netcdf(tmp,site,members,zsoi,dz,zi,depth,data,provenance)
    native_schema=schema(PPE/'spinup_preprocessing'/site/(site+'_spinup_preprocessing.nc'))
    current_schema=schema(tmp)
    need(current_schema==native_schema,site+' compatible output schema differs from accepted PPE2 writer')
    with Dataset(tmp) as nc:
        need(np.array_equal(nc['member'][:],members),site+' output member order differs')
        for key in FIELDS[1:]:
            values=np.ma.filled(nc[key][:],np.nan)
            if key in ('SOC_DEPTH_FRACTION','SON_DEPTH_FRACTION'):
                denom=data['totsomc'] if key.startswith('SOC') else data['totsomn']
                need(np.array_equal(np.isnan(values),denom==0),site+' zero-denominator fraction convention changed')
            else:need(np.isfinite(values).all(),site+' nonfinite output '+key)
    tmp.replace(target)
    rows=out_root/'spinup_preprocessing'/site/'terminal_cn_members.jsonl'
    with rows.open('x') as f:
        for row in results:
            f.write(json.dumps({k:v for k,v in row.items() if k not in ('totsomc_vr','totsomn_vr')})+'\n')
    result={'accepted':True,'site':site,'members':1024,'output':str(target),
            'output_sha256':sha(target),'member_evidence':str(rows),'member_evidence_sha256':sha(rows),
            'operator_sha256':CN_SHA,'neon_csv_sha256':NEON_SHA,'neon_depth_m':depth,
            'inventory_sha256':sha(inventory),'schema_matches_original':True,
            'max_C_relative_difference':max(row['C_relative_difference'] for row in results),
            'ranges':{key:[float(np.min(value)),float(np.max(value))] for key,value in data.items()
                      if key not in ('totsomc_vr','totsomn_vr')}}
    output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'accepted':True,'site':site,'output_sha256':result['output_sha256']}))


def main():
    p=argparse.ArgumentParser();p.add_argument('--site',choices=('ABBY','JERC','OSBS','SOAP'),required=True)
    p.add_argument('--inventory',type=Path,required=True);p.add_argument('--summary',type=Path,required=True)
    p.add_argument('--root',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    if args.output.exists():raise FileExistsError(args.output)
    try:produce(args.site,args.inventory,args.summary,args.root,args.output)
    except BaseException as error:
        failure=args.output.with_suffix('.failure.json')
        failure.write_text(json.dumps({'accepted':False,'site':args.site,
           'error':f'{type(error).__name__}: {error}','traceback':traceback.format_exc()},indent=2)+'\n')
        raise


if __name__=='__main__':main()
