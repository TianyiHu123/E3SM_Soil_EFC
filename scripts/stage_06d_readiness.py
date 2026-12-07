#!/usr/bin/env python3
"""Stage controlled ABBY annual-only subset from the immutable full prepared pickle."""
import hashlib
import json
import os
import pickle
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
from netCDF4 import Dataset

CAMP=Path(__file__).resolve().parents[1]
OLMT=Path('/pscratch/sd/t/tianyihu/elm-olmt-efc')
sys.path.insert(0,str(OLMT))
import model_ELM  # noqa: F401

ROOT=Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc_efc_l3s3')
SITE='ABBY';SELECTED=[237,819]
CASE='ABBY_ppe2_vertc_efc_l3s3_I1850CNPRDCTCBC'


def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def need(ok,why):
    if not ok:raise ValueError(why)


def one(text,old,new):
    need(text.count(old)==1,'launcher expected exactly once: '+old)
    return text.replace(old,new)


def main():
    site_root=ROOT/SITE;manifest=site_root/'manifest';logs=site_root/'logs'
    prepared=json.loads((manifest/'prepared_identity.json').read_text())
    need(prepared['accepted'] and prepared['site']==SITE,'ABBY prepared audit not accepted')
    need(prepared['olmt_revision']==subprocess.check_output(
         ['git','-C',str(OLMT),'rev-parse','HEAD'],text=True).strip(),
         'OLMT code revision changed after preparation')
    queued=subprocess.check_output(['squeue','-u',os.environ['USER'],'-h','-o','%j'],text=True)
    need(CASE not in queued,'ABBY final case active or queued')
    archive=manifest/(CASE+'.full_prepared.pkl')
    active=OLMT/'pklfiles'/(CASE+'.pkl')
    case_copy=ROOT/'cases'/SITE/CASE/(CASE+'.pkl')
    expected=prepared['full_prepared_pickles'][CASE]['sha256']
    need(sha(archive)==sha(case_copy)==sha(active)==expected,
         'full prepared pickle bytes differ before readiness staging')
    with archive.open('rb') as stream:obj=pickle.load(stream)
    need(obj.selected_members==list(range(1,1025)) and obj.np_ensemble==512 and
         obj.samples.shape==(18,1024) and obj.spinup_annual_only and obj.postproc_vars==[],
         'authoritative full prepared science/resource identity mismatch')
    reference=json.loads((CAMP/'efc-prediction/ensemble/06c3c_joint_v1/operational/attempt1/ABBY/manifest/shared_reference.json').read_text())
    zero=next((x for x in reference['lower_at'] if x['phase']=='spinup' and x['member_id']=='g00819'
               and x['soil_layer']==1),None)
    need(zero is not None,'frozen ABBY g00819 spinup zero reference missing')
    row=obj.efc_manifest['g00819'];file=Path(row['spinup_efc_lignin_file'])
    need(sha(file)==row['spinup_sha256'],'accepted ABBY g00819 forcing changed')
    with Dataset(file) as nc:
        scalar=nc['efc_lignin_scalar'][:]
        need(np.any(scalar[:,0]==0),'ABBY g00819 has no exact zero in accepted spinup forcing')
        zeros=int(np.count_nonzero(scalar==0))
    need(zeros==10,'ABBY g00819 zero count differs from verified frozen reference')
    obj.selected_members=SELECTED[:]
    obj.np_ensemble=2
    subset=manifest/'readiness_subset.pkl'
    need(not subset.exists(),'refusing existing readiness subset pickle')
    with subset.open('xb') as stream:pickle.dump(obj,stream)
    with subset.open('rb') as stream:check=pickle.load(stream)
    need(check.selected_members==SELECTED and check.np_ensemble==2 and
         check.samples.shape==(18,1024) and check.efc_manifest==obj.efc_manifest and
         check.branch_manifest==obj.branch_manifest and check.postproc_vars==[],
         'readiness subset changed scientific inputs')
    temporary=active.with_suffix('.pkl.06dtmp')
    need(not temporary.exists(),'stale active pickle staging temp')
    temporary.write_bytes(subset.read_bytes())
    temporary.replace(active)
    need(sha(active)==sha(subset),'active readiness pickle differs from retained subset')
    generated=ROOT/'cases'/SITE/CASE/'case.submit_ensemble'
    text=generated.read_text()
    text=one(text,'#SBATCH --time=06:00:00','#SBATCH --time=02:00:00')
    text=one(text,'#SBATCH --qos=regular','#SBATCH --qos=shared')
    text=one(text,'#SBATCH --nodes=2','#SBATCH --nodes=1')
    text=one(text,'#SBATCH --ntasks=512','#SBATCH --ntasks=2')
    text=one(text,'#SBATCH --account=m4803','#SBATCH --account=m4803\n#SBATCH --mem=32G')
    text=one(text,f'#SBATCH --output={site_root}/slurm_error_%j.out',
                  f'#SBATCH --output={logs}/readiness_%j.out')
    text=one(text,f'#SBATCH --error={site_root}/slurm_error_%j.err',
                  f'#SBATCH --error={logs}/readiness_%j.err')
    text=one(text,'--n_postproc_workers 8','--n_postproc_workers 2')
    need('rm -v' not in text and '--resume_strict' not in text and
         re.search(r'./manage_ensemble.py --case '+CASE+r' --n_postproc_workers 2',text),
         'readiness launcher has unexpected cleanup/recovery/science command')
    script=logs/'readiness_subset.sbatch'
    need(not script.exists(),'refusing existing readiness launcher')
    script.write_text(text)
    plan={'site':SITE,'case':CASE,'selected_members':['g00237','g00819'],
          'zero_member':'g00819','zero_layer':1,'zero_forcing_sha256':sha(file),
          'zero_cells':zeros,'zero_reference_entry':zero,
          'full_prepared_pickle':str(archive),'full_prepared_pickle_sha256':expected,
          'subset_pickle':str(subset),'subset_pickle_sha256':sha(subset),
          'active_pickle':str(active),'active_pickle_sha256':sha(active),
          'full_generated_script_sha256':sha(generated),'readiness_script':str(script),
          'readiness_script_sha256':sha(script),
          'changes_from_full':['selected_members=[237,819]','np_ensemble=2',
                               'shared Slurm resources','postprocessing workers=2']}
    out=manifest/'readiness_plan.json'
    need(not out.exists(),'refusing existing readiness plan')
    out.write_text(json.dumps(plan,indent=2)+'\n')
    print(json.dumps({'staged':True,'plan':str(out),'script':str(script),
                      'subset_sha256':plan['subset_pickle_sha256']}))


if __name__=='__main__':main()
