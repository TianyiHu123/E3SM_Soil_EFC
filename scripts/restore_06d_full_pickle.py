#!/usr/bin/env python3
"""Restore exact ABBY full prepared manager bytes after accepted readiness subset."""
import hashlib
import json
import os
import pickle
import subprocess
import sys
from pathlib import Path

import numpy as np

CAMP=Path(__file__).resolve().parents[1]
OLMT=Path('/pscratch/sd/t/tianyihu/elm-olmt-efc')
sys.path.insert(0,str(OLMT))
import model_ELM  # noqa: F401
from manage_ensemble import strict_resume_members

ROOT=Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc_efc_l3s3')
SITE='ABBY';CASE='ABBY_ppe2_vertc_efc_l3s3_I1850CNPRDCTCBC'


def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def need(ok,why):
    if not ok:raise ValueError(why)


def main():
    site=ROOT/SITE;manifest=site/'manifest';logs=site/'logs'
    output=manifest/'full_pickle_restored.json'
    need(not output.exists(),'refusing existing full pickle restoration evidence')
    readiness=manifest/'readiness_validation/validation_summary.json'
    gate=json.loads(readiness.read_text())
    need(gate['accepted'] and gate['mode']=='readiness' and gate['site']==SITE and
         gate['declared_members']==gate['accepted_members']==2 and not gate['failures'],
         'annual-only readiness validation has not passed')
    records=[json.loads(line) for line in Path(gate['inventory']).read_text().splitlines()]
    need([x['member_id'] for x in records]==['g00237','g00819'] and
         all(x['accepted'] and x['annual_h0']['intervals']==50 for x in records),
         'readiness inventory IDs/annual intervals mismatch')
    prepared=json.loads((manifest/'prepared_identity.json').read_text())
    plan=json.loads((manifest/'readiness_plan.json').read_text())
    need(prepared['accepted'] and plan['selected_members']==['g00237','g00819'],
         'prepared/readiness input authority missing')
    need(prepared['olmt_revision']==subprocess.check_output(
        ['git','-C',str(OLMT),'rev-parse','HEAD'],text=True).strip(),
         'OLMT runtime code changed after readiness')
    queued=subprocess.check_output(['squeue','-u',os.environ['USER'],'-h','-o','%j'],text=True)
    need(CASE not in queued,'ABBY final case active/queued during pickle restoration')
    archive=manifest/(CASE+'.full_prepared.pkl')
    case_copy=ROOT/'cases'/SITE/CASE/(CASE+'.pkl')
    active=OLMT/'pklfiles'/(CASE+'.pkl')
    expected=prepared['full_prepared_pickles'][CASE]['sha256']
    need(sha(archive)==sha(case_copy)==expected,
         'authoritative full prepared pickle changed')
    with active.open('rb') as stream:subset=pickle.load(stream)
    need(subset.selected_members==[237,819] and
         subset.output_member_ids==['g00237','g00819'] and
         subset.output_sample_rows==[237,819] and not subset.output,
         'completed subset manager metadata differs')
    with archive.open('rb') as stream:full=pickle.load(stream)
    need(subset.nsamples==full.nsamples==1024 and
         np.array_equal(subset.samples,full.samples) and
         subset.branch_manifest==full.branch_manifest and
         subset.efc_manifest==full.efc_manifest and
         subset.efc_manifest_sha256==full.efc_manifest_sha256 and
         subset.postproc_vars==full.postproc_vars==[] and
         subset.spinup_annual_only==full.spinup_annual_only==True and
         subset.exeroot==full.exeroot and subset.run_n==full.run_n and
         subset.startyear==full.startyear,
         'readiness subset changed full scientific input identity')
    temp=active.with_suffix('.pkl.06drestore')
    need(not temp.exists(),'refusing existing active-pickle restoration temp')
    temp.write_bytes(archive.read_bytes());temp.replace(active)
    need(sha(active)==expected,'active full manager pickle not restored byte-identically')
    launch,retained=strict_resume_members(full,list(range(1,1025)))
    need(retained==[237,819] and len(launch)==1022 and
         launch==[n for n in range(1,1025) if n not in (237,819)],
         'strict resume would not retain exactly readiness members')
    generated=ROOT/'cases'/SITE/CASE/'case.submit_ensemble'
    body=generated.read_text()
    old=f'./manage_ensemble.py --case {CASE} --n_postproc_workers 8'
    need(body.count(old)==1 and '--resume_strict' not in body and
         '#SBATCH --time=06:00:00' in body and '#SBATCH --qos=regular' in body and
         '#SBATCH --nodes=2' in body and '#SBATCH --ntasks=512' in body and
         '#SBATCH --mem=' not in body,'full generated final launcher differs')
    script=logs/'full_final_resume.sbatch'
    need(not script.exists(),'refusing existing full final resume script')
    script.write_text(body.replace(old,old+' --resume_strict'))
    result={'accepted':True,'site':SITE,'case':CASE,
        'readiness_validation':str(readiness),'readiness_validation_sha256':sha(readiness),
        'readiness_inventory_sha256':gate['inventory_sha256'],
        'retained_members':['g00237','g00819'],'retained_count':len(retained),
        'remaining_to_launch':len(launch),'remaining_member_ids':[f'g{n:05d}' for n in launch],
        'full_prepared_pickle':str(archive),'full_prepared_pickle_sha256':expected,
        'active_full_pickle':str(active),'active_full_pickle_sha256':sha(active),
        'full_final_resume_script':str(script),'full_final_resume_script_sha256':sha(script),
        'full_generated_script_sha256':sha(generated)}
    output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'accepted':True,'retained':len(retained),'remaining':len(launch),
                      'script':str(script)}))


if __name__=='__main__':main()
