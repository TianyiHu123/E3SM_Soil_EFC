#!/usr/bin/env python3
"""Compute-node full-population authority and real-parser preflight for 06D."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

CAMP=Path(__file__).resolve().parents[1]
OLMT=Path('/pscratch/sd/t/tianyihu/elm-olmt-efc')
sys.path.insert(0,str(OLMT))
from elm_olmt_Tianyi import load_config, validate_spinup_postprocessing
from model_ELM.set_histvars import set_histvars


def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def main(out):
    if out.exists():raise FileExistsError(out)
    rows=[]
    for site in ('ABBY','JERC','OSBS','SOAP'):
        path=CAMP/'configs'/f'{site}_ppe2_vertc_efc_l3s3.cfg'
        example=CAMP/'configs'/f'{site}_ppe2_vertc_efc_l3s3.example.cfg'
        cfg=load_config(path);original=load_config(example)
        validate_spinup_postprocessing(cfg)
        expected=original.copy();expected['run_lengths']=original['run_lengths'].copy()
        expected['run_lengths']['walltime_final']='02:00:00'
        expected['run_lengths']['walltime_trans']='01:30:00'
        if cfg!=expected:raise ValueError(site+' production config differs from accepted example beyond bounded walltime correction')
        section=cfg['spinup_postprocessing']
        if section['annual_only'] is not True or section['variables']!=[]:
            raise ValueError(site+' real parser does not resolve annual-only empty list')
        values={}
        case=SimpleNamespace(branch_manifest={'g00001':'source'},spinup_annual_only=True,
            postproc_vars=section['variables'],case_options=cfg['case_options'],
            compset='I1850CNPRDCTCBC',customize_namelist=lambda variable,value:values.__setitem__(variable,value))
        set_histvars(case,spinup=True)
        if (values['hist_nhtfrq']!='-8760' or values['hist_mfilt']!='1' or
            'hist_fincl2' in values or not {'TOTSOMC','TOTSOMN'} <=
            set(values['hist_fincl1'].replace("'",'').split(','))):
            raise ValueError(site+' real-parser annual history contract mismatch')
        if len(cfg['postprocessing']['variables'])!=37:
            raise ValueError(site+' historical diagnostic count mismatch')
        rows.append({'site':site,'config':str(path),'config_sha256':sha(path),
            'annual_fields':len(values['hist_fincl1'].split(',')),
            'historical_variables':len(cfg['postprocessing']['variables']),
            'walltime_final_base':cfg['run_lengths']['walltime_final'],
            'walltime_trans_base':cfg['run_lengths']['walltime_trans']})
    members=','.join(f'g{x:05d}' for x in range(1,1025))
    command=[sys.executable,str(CAMP/'scripts/preflight_06c4_efc.py'),
             '--olmt',str(OLMT),'--members',members]
    output=subprocess.check_output(command,text=True)
    authority=json.loads(output)
    if not authority['accepted'] or any(row['members']!=1024 or
         len(row['selected_checked'])!=1024 for row in authority['sites']):
        raise ValueError('full-population authority preflight failed')
    result={'accepted':True,'config_checks':rows,'authority':authority,
            'olmt_revision':subprocess.check_output(['git','-C',str(OLMT),'rev-parse','HEAD'],text=True).strip()}
    tmp=out.with_suffix(out.suffix+'.tmp')
    tmp.write_text(json.dumps(result,indent=2)+'\n')
    tmp.replace(out)
    print(json.dumps({'accepted':True,'config_sites':len(rows),
                      'source_and_forcing_members':sum(x['members'] for x in authority['sites'])}))


if __name__=='__main__':main(Path(sys.argv[1]))
