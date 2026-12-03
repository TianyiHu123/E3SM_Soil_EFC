"""Prepare reviewable retry scripts after four 06C2 final-spinup timeouts.

This script only reads first-attempt member runs and writes retry plans/scripts.
It does not move member data or call sbatch. Approval precedes archiving and
submission. The original full-population case pickles/configs remain in use.
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc')
sys.path.insert(0,str(ROOT/'scripts'))
from archive_06c2_timeout_members import run as audit  # noqa: E402

SITES=('ABBY','JERC','OSBS','SOAP')
TIMES={'final_spinup':'08:00:00','historical':'06:00:00'}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def render_model(source, site, stage):
    old=source.read_text()
    case=f'{site}_06c2_native10x7_'+('I1850CNPRDCTCBC' if stage=='final_spinup'
                                    else 'I20TRCNPRDCTCBC')
    if (old.count('#SBATCH --nodes=2')!=1 or old.count('#SBATCH --ntasks=512')!=1 or
            '#SBATCH --mem' in old or '--hint=' in old or '--cpus-per-task=' in old or
            old.count('manage_ensemble.py --case '+case)!=1):
        raise ValueError('model script differs from verified PPE2 layout: '+str(source))
    oldtime='06:00:00' if stage=='final_spinup' else '08:00:00'
    if old.count('#SBATCH --time='+oldtime)!=1 or old.count('#SBATCH -J '+case)!=1:
        raise ValueError('model script time/name differs: '+str(source))
    revised=old.replace('#SBATCH --time='+oldtime,
                        '#SBATCH --time='+TIMES[stage],1)
    revised=revised.replace('#SBATCH -J '+case,
                            '#SBATCH -J '+case+'_retry2',1)
    if stage=='final_spinup':
        revised=revised.replace('manage_ensemble.py --case '+case+
                                ' --n_postproc_workers 8',
                                'manage_ensemble.py --case '+case+
                                ' --resume_strict --n_postproc_workers 8',1)
    return revised


def prepare(site, revise=False):
    root=ROOT/'06c2_native'/site
    plan_path=root/'manifest/retry2_review_plan.json'
    if plan_path.exists():
        if not revise:
            raise FileExistsError(str(plan_path))
        if (root/'retry2_submission.json').exists() or (root/'manifest/attempt1_archive.json').exists():
            raise ValueError('cannot revise after archive or submission')
        prior=json.loads(plan_path.read_text())
        if prior['state']!='review_only_no_submission' or prior['site']!=site:
            raise ValueError('unexpected prior review plan')
        for stage,path in prior['scripts'].items():
            if sha(Path(path))!=prior['script_sha256'][stage]:
                raise ValueError('prior review script changed: '+str(path))
        prior_backup=plan_path.with_name('retry2_review_plan_12h.json')
        historical_backup=root/'manifest/retry2_historical_12h.sh'
        if prior_backup.exists() or historical_backup.exists():
            raise FileExistsError('12h review backup already exists')
        prior_backup.write_text(plan_path.read_text())
        historical_backup.write_text(Path(prior['scripts']['historical']).read_text())
        historical_backup.chmod(0o750)
    audited=audit(site,False)
    hist_case=f'{site}_06c2_native10x7_I20TRCNPRDCTCBC'
    historical_runs=root/'runs/UQ'/hist_case
    if historical_runs.exists() and any(historical_runs.iterdir()):
        raise ValueError('historical first-attempt population is populated: '+str(historical_runs))
    scripts={};hashes={}
    for stage in TIMES:
        case=f'{site}_06c2_native10x7_'+('I1850CNPRDCTCBC' if stage=='final_spinup'
                                        else 'I20TRCNPRDCTCBC')
        source=root/'cases'/case/'case.submit_ensemble'
        target=root/'manifest'/('retry2_'+stage+'.sh')
        target.write_text(render_model(source,site,stage))
        target.chmod(0o750)
        scripts[stage]=str(target);hashes[stage]=sha(target)
    original=root/'manifest/validate_after_historical.sh'
    target=root/'manifest/retry2_validate_after_historical.sh'
    validator=original.read_text()
    if validator.count('#SBATCH -J '+site+'_06c2_validate')!=1:
        raise ValueError('validator script differs: '+str(original))
    validator=validator.replace('#SBATCH -J '+site+'_06c2_validate',
                                '#SBATCH -J '+site+'_06c2_validate_retry2',1)
    target.write_text(validator)
    target.chmod(0o750)
    scripts['validator']=str(target);hashes['validator']=sha(target)
    record={'site':site,'prepared_utc':datetime.now(timezone.utc).isoformat(),
            'state':'review_only_no_submission','first_attempt_final_job':audited['first_final_job'],
            'first_attempt_counts':audited['counts'],
            'complete_first_attempt_ids_sha256':hashlib.sha256(
                ('\n'.join(audited['complete'])+'\n').encode()).hexdigest(),
            'partial_first_attempt_ids_sha256':hashlib.sha256(
                ('\n'.join(audited['archived_partial'])+'\n').encode()).hexdigest(),
            'retry_members':audited['counts']['partial']+audited['counts']['missing'],
            'archive_path':audited['archive_root'],
            'original_member_root':audited['member_root'],
            'scripts':scripts,'script_sha256':hashes,
            'model_resources':{'nodes':2,'tasks':512,'rank_per_member':1,
                               'actual_concurrent_steps_expected':256,
                               'explicit_memory':False,'final_time':TIMES['final_spinup'],
                               'historical_time':TIMES['historical'],
                               'postprocess_workers':8},
            'dependency_plan':'historical afterok:retry2_final; validator afterok:retry2_historical',
            'approval_required_before_archive_or_sbatch':True,
            'revised_from_12h_historical':bool(revise)}
    plan_path.write_text(json.dumps(record,indent=2)+'\n')
    return {'site':site,'counts':audited['counts'],'retry_members':record['retry_members'],
            'plan':str(plan_path),'script_sha256':hashes}


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--revise',action='store_true',
                        help='revise an unsubmitted, unarchived 12h review plan to 6h historical')
    args=parser.parse_args()
    for site in SITES:
        print(json.dumps(prepare(site,args.revise),sort_keys=True),flush=True)
