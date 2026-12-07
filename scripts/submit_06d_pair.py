#!/usr/bin/env python3
"""Submit one verified full final + afterok historical pair; persist each ID."""
import argparse
import hashlib
import json
import os
import pickle
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

CAMP=Path(__file__).resolve().parents[1]
OLMT=Path('/pscratch/sd/t/tianyihu/elm-olmt-efc')
sys.path.insert(0,str(OLMT))
import model_ELM  # noqa: F401
ROOT=Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc_efc_l3s3')
SITES=('ABBY','JERC','OSBS','SOAP')


def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def need(ok,why):
    if not ok:raise ValueError(why)


def sbatch(script,dependency=None,test=False):
    cmd=['sbatch']
    if test:cmd.append('--test-only')
    else:cmd.append('--parsable')
    if dependency:cmd.append('--dependency=afterok:'+str(dependency))
    cmd.append(str(script))
    output=subprocess.check_output(cmd,text=True).strip()
    if test:return {'command':cmd,'output':output}
    job=output.split(';',1)[0]
    need(re.fullmatch(r'[0-9]+',job),'Slurm returned nonnumeric job ID: '+output)
    return {'job_id':job,'command':cmd,'output':output}


def script_gate(path,expect_resume):
    body=path.read_text()
    for token in ('#SBATCH --time=06:00:00','#SBATCH --qos=regular',
                  '#SBATCH --account=m4803','#SBATCH --nodes=2','#SBATCH --ntasks=512',
                  '--n_postproc_workers 8'):
        need(token in body,str(path)+' missing '+token)
    need('#SBATCH --mem=' not in body and 'rm -v' not in body,
         str(path)+' has explicit full-node memory or log cleanup')
    need(('--resume_strict' in body)==expect_resume,
         str(path)+' resume mode differs')
    return sha(path)


def persist(path,record):
    temp=path.with_suffix('.json.tmp')
    temp.write_text(json.dumps(record,indent=2)+'\n')
    temp.replace(path)


def main(site):
    root=ROOT/site;manifest=root/'manifest'
    records=manifest/'job_records.json'
    need(not records.exists(),'refusing existing site job record; inspect before resubmission')
    for x in SITES:
        p=ROOT/x/'manifest/prepared_identity.json'
        need(p.is_file() and json.loads(p.read_text())['accepted'],
             'all four prepared site audits must pass before full submission: '+x)
    prepared=json.loads((manifest/'prepared_identity.json').read_text())
    stem=site+'_ppe2_vertc_efc_l3s3_'
    final=stem+'I1850CNPRDCTCBC';historical=stem+'I20TRCNPRDCTCBC'
    queued=subprocess.check_output(['squeue','-u',os.environ['USER'],'-h','-o','%j'],text=True)
    need(final not in queued and historical not in queued,
         site+' predecessor or dependent case already active/queued')
    for case in (final,historical):
        full=manifest/(case+'.full_prepared.pkl')
        active=OLMT/'pklfiles'/(case+'.pkl')
        case_copy=ROOT/'cases'/site/case/(case+'.pkl')
        expected=prepared['full_prepared_pickles'][case]['sha256']
        need(sha(full)==sha(active)==sha(case_copy)==expected,
             site+' full original-member pickle changed: '+case)
        with active.open('rb') as stream:obj=pickle.load(stream)
        matrix=np.loadtxt('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc/params/sobol18_1024.txt')
        need(obj.selected_members==list(range(1,1025)) and obj.nsamples==1024 and
             np.array_equal(obj.samples,matrix.T) and obj.per_variable_only,
             site+' active full original member selection differs: '+case)
    if site=='ABBY':
        restored=json.loads((manifest/'full_pickle_restored.json').read_text())
        need(restored['accepted'] and restored['retained_count']==2 and
             restored['remaining_to_launch']==1022,'ABBY readiness/full restoration incomplete')
        final_script=Path(restored['full_final_resume_script'])
        need(sha(final_script)==restored['full_final_resume_script_sha256'],
             'ABBY final resume script changed')
    else:
        final_script=ROOT/'cases'/site/final/'case.submit_ensemble'
        need(not any((root/'UQ'/final).glob('g*')) if (root/'UQ'/final).exists() else True,
             site+' unexpected final member directories before fresh launch')
    hist_script=ROOT/'cases'/site/historical/'case.submit_ensemble'
    need(not any((root/'UQ'/historical).glob('g*')) if (root/'UQ'/historical).exists() else True,
         site+' unexpected historical member directories before dependency')
    final_sha=script_gate(final_script,expect_resume=site=='ABBY')
    hist_sha=script_gate(hist_script,expect_resume=False)
    need(hist_sha==prepared['retained_scripts'][1]['submitted_sha256'],
         site+' historical prepared script changed')
    if site!='ABBY':
        need(final_sha==prepared['retained_scripts'][0]['submitted_sha256'],
             site+' final prepared script changed')
    tests=[sbatch(final_script,test=True),sbatch(hist_script,test=True)]
    record={'site':site,'status':'before_submission','prepared_identity_sha256':sha(manifest/'prepared_identity.json'),
            'full_final_script':str(final_script),'full_final_script_sha256':final_sha,
            'full_historical_script':str(hist_script),'full_historical_script_sha256':hist_sha,
            'test_only':tests,'effective_requested':{'qos':'regular','time':'06:00:00',
                'nodes':2,'tasks':512,'explicit_memory':False},'jobs':[]}
    persist(records,record)
    first=sbatch(final_script)
    record['jobs'].append({'stage':'final_spinup',**first})
    record['status']='final_submitted';persist(records,record)
    second=sbatch(hist_script,dependency=first['job_id'])
    record['jobs'].append({'stage':'historical',**second,
                           'dependency':'afterok:'+first['job_id']})
    record['status']='paired_submitted'
    for job in record['jobs']:
        job['scontrol']=subprocess.check_output(['scontrol','show','job',job['job_id']],text=True)
    persist(records,record)
    print(json.dumps({'site':site,'final_job_id':first['job_id'],
                      'historical_job_id':second['job_id'],
                      'dependency':'afterok:'+first['job_id'],'record':str(records)}))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--site',choices=SITES,required=True)
    args=p.parse_args();main(args.site)
