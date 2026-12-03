"""Execute one reviewed 06C2 timeout recovery site after owner approval.

Archives only incomplete first-attempt final-spinup members, then submits the
final retry, dependent historical stage and dependent validation. This script
is deliberately not run during the pre-submission review checkpoint.
"""
import argparse
import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from archive_06c2_timeout_members import run as archive_attempt

ROOT=Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc')
OLMT=Path('/pscratch/sd/t/tianyihu/elm-olmt-efc')
EXPECTED_OLMT='6617033ad6d614551b5500cf3a8dee0943e6b4e3'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def submit(site):
    root=ROOT/'06c2_native'/site
    plan=json.loads((root/'manifest/retry2_review_plan.json').read_text())
    if plan['site']!=site or plan['state']!='review_only_no_submission':
        raise ValueError('unexpected review plan')
    head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=OLMT,text=True).strip()
    dirty=subprocess.check_output(['git','status','--porcelain'],cwd=OLMT,text=True).strip()
    if head!=EXPECTED_OLMT or dirty:
        raise ValueError('OLMT revision or worktree differs from reviewed retry code')
    if (root/'retry2_submission.json').exists():
        raise FileExistsError('retry has already been submitted or attempted')
    for stage,path in plan['scripts'].items():
        script=Path(path)
        if sha(script)!=plan['script_sha256'][stage]:
            raise ValueError('retry script changed after review: '+str(script))
        if stage!='validator':
            source=script.read_text()
            if ('#SBATCH --nodes=2' not in source or '#SBATCH --ntasks=512' not in source or
                    '#SBATCH --mem' in source or '--cpus-per-task' in source or '--hint=' in source):
                raise ValueError('model retry allocation differs from approved layout')
    result=archive_attempt(site,False)
    if result['counts']!=plan['first_attempt_counts']:
        raise ValueError('first-attempt member counts changed after review')
    for stage in ('final_spinup','historical','validator'):
        cmd=['sbatch','--test-only',plan['scripts'][stage]]
        tested=subprocess.run(cmd,text=True,capture_output=True)
        if tested.returncode:
            raise RuntimeError('resource test failed for '+stage+': '+tested.stderr.strip())
    archived=archive_attempt(site,True)
    if archived['counts']!=plan['first_attempt_counts']:
        raise ValueError('archive count differs from reviewed plan')
    post_archive=archive_attempt(site,False)
    expected={'complete':plan['first_attempt_counts']['complete'],
              'partial':0,'missing':plan['retry_members']}
    if post_archive['counts']!=expected:
        raise ValueError('incomplete member files remain at retry run paths')
    record_path=root/'retry2_submission.json'
    record={'site':site,'state':'archived_pending_submission',
            'created_utc':datetime.now(timezone.utc).isoformat(),
            'review_plan':str(root/'manifest/retry2_review_plan.json'),
            'script_sha256':plan['script_sha256'],'first_attempt_counts':archived['counts'],
            'submitted':[]}
    with record_path.open('x') as handle:
        json.dump(record,handle,indent=2);handle.write('\n')

    def save():
        temporary=record_path.with_suffix('.json.tmp')
        temporary.write_text(json.dumps(record,indent=2)+'\n')
        temporary.replace(record_path)

    def sbatch(stage,dependency=None):
        cmd=['sbatch','--parsable']
        if dependency: cmd.append('--dependency=afterok:'+str(dependency))
        cmd.append(plan['scripts'][stage])
        result=subprocess.run(cmd,text=True,capture_output=True)
        token=result.stdout.strip()
        if result.returncode or not re.fullmatch(r'\d+(?:;[A-Za-z0-9_-]+)?',token):
            raise RuntimeError(stage+' sbatch failed: '+token+' '+result.stderr.strip())
        return int(token.split(';')[0])

    try:
        final=sbatch('final_spinup')
        record['submitted'].append({'stage':'final_spinup','job_id':final})
        record['state']='final_submitted';save()
        historical=sbatch('historical',final)
        record['submitted'].append({'stage':'historical','job_id':historical,
                                    'dependency':'afterok:'+str(final)})
        record['state']='paired_submitted';save()
        validator=sbatch('validator',historical)
        record['validator']={'job_id':validator,'dependency':'afterok:'+str(historical)}
        record['state']='validation_queued';save()
    except Exception as error:
        record['state']='submission_failed'
        record['error']=str(error)
        save()
        raise
    return record


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('site',choices=('ABBY','JERC','OSBS','SOAP'))
    args=parser.parse_args()
    record=submit(args.site)
    print(json.dumps({'site':args.site,'state':record['state'],
                      'jobs':record['submitted'],'validator':record['validator']},indent=2))
