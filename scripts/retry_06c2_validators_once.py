"""One bounded 06C2 validator submission attempt for a 10-minute scrontab.

Checks the restored regular-QOS balance before any submission. Already
submitted validators have exclusive records and are never submitted twice.
The original model stages and native outputs are never touched.
"""
import fcntl
import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc')
SITES=('ABBY','JERC','OSBS','SOAP')
OLD_VALIDATORS={'ABBY':62458444,'JERC':62458643,'OSBS':62458666,'SOAP':62458718}
PYTHON='/global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python'
CRON_FILE=ROOT/'06c2_native/validator_retry_10min.scron'
STATUS=ROOT/'06c2_native/validator_retry_status.json'
DONE=ROOT/'06c2_native/validator_retry_submitted.json'


def account_job(job):
    result=subprocess.check_output(['sacct','-X','-j',str(job),
        '-o','JobIDRaw,State,ExitCode','--parsable2','-n'],text=True)
    for line in result.splitlines():
        fields=line.split('|')
        if fields[0]==str(job):
            return fields[1],fields[2]
    raise ValueError('Slurm accounting missing for job '+str(job))


def write_status(state, **details):
    record={'state':state,'checked_utc':datetime.now(timezone.utc).isoformat(),**details}
    STATUS.write_text(json.dumps(record,indent=2)+'\n')
    print(json.dumps(record,sort_keys=True),flush=True)


def disable_own_schedule():
    current=subprocess.run(['scrontab','-l'],text=True,capture_output=True)
    if current.returncode:
        return 'already absent'
    if current.stdout.strip()!=CRON_FILE.read_text().strip():
        return 'schedule changed; left intact to preserve other entries'
    removed=subprocess.run(['scrontab','-r'],text=True,capture_output=True)
    if removed.returncode:
        return 'removal failed: '+removed.stderr.strip()
    return 'removed'


def main():
    lock_path=ROOT/'06c2_native/validator_retry.lock'
    with lock_path.open('a+') as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            return
        if DONE.exists():
            write_status('already_submitted',schedule=disable_own_schedule())
            return
        pending=[];submitted={}
        for site in SITES:
            root=ROOT/'06c2_native'/site
            retry=json.loads((root/'retry2_submission.json').read_text())
            jobs={item['stage']:item['job_id'] for item in retry['submitted']}
            for stage in ('final_spinup','historical'):
                if account_job(jobs[stage])!=('COMPLETED','0:0'):
                    raise RuntimeError(site+' '+stage+' has not completed successfully')
            old_state,_=account_job(OLD_VALIDATORS[site])
            if not old_state.startswith('CANCELLED'):
                raise RuntimeError(site+' old validator is not canceled')
            if (root/'manifest/validation_summary.json').exists() or \
               (root/'manifest/validated_members.jsonl').exists():
                raise FileExistsError(site+' validation output already exists')
            script=root/'manifest/retry2_validate_after_historical.sh'
            plan=json.loads((root/'manifest/retry2_review_plan.json').read_text())
            digest=hashlib.sha256(script.read_bytes()).hexdigest()
            if digest!=plan['script_sha256']['validator']:
                raise ValueError(site+' validator script differs from reviewed version')
            record=root/'validation_resubmission.json'
            if record.exists():
                prior=json.loads(record.read_text())
                if prior.get('state')!='submitted' or not isinstance(prior.get('job_id'),int):
                    raise RuntimeError(site+' ambiguous prior validator submission record')
                submitted[site]=prior['job_id']
            else:
                pending.append((site,script,digest,record,jobs['historical']))
        if pending:
            # Check every remaining site before submitting the first one.
            for site,script,_,_,_ in pending:
                test=subprocess.run(['sbatch','--test-only',str(script)],
                                    text=True,capture_output=True)
                if test.returncode:
                    write_status('waiting_for_regular_qos',site=site,
                                 error=test.stderr.strip(),submitted=submitted)
                    return
            for site,script,digest,record,historical in pending:
                # The historical predecessor is already completed, so a new
                # afterok dependency is unnecessary for this recovery.
                result=subprocess.run(['sbatch','--parsable',str(script)],
                                      text=True,capture_output=True)
                token=result.stdout.strip()
                if result.returncode or not re.fullmatch(r'\d+(?:;[A-Za-z0-9_-]+)?',token):
                    write_status('unexpected_submission_error',site=site,
                        stdout=token,stderr=result.stderr.strip(),submitted=submitted)
                    return
                job=int(token.split(';')[0])
                payload={'site':site,'state':'submitted','job_id':job,
                         'historical_predecessor_completed':historical,
                         'script':str(script),'script_sha256':digest,
                         'submitted_utc':datetime.now(timezone.utc).isoformat()}
                with record.open('x') as handle:
                    json.dump(payload,handle,indent=2);handle.write('\n')
                submitted[site]=job
        if len(submitted)==len(SITES):
            DONE.write_text(json.dumps({'submitted_utc':datetime.now(timezone.utc).isoformat(),
                'validator_jobs':submitted},indent=2)+'\n')
            write_status('all_submitted',jobs=submitted,schedule=disable_own_schedule())


if __name__=='__main__':
    main()
