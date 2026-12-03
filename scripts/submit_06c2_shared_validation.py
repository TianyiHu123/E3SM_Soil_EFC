"""Replace canceled regular-QOS 06C2 validators with shared-QOS jobs only.

Keeps the canceled scripts and records as provenance. Requires both model
stages to have completed and refuses existing validation output. Run once;
exclusive per-site records prevent duplicate submissions.
"""
import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc')
SITES=('ABBY','JERC','OSBS','SOAP')


def job_state(job):
    text=subprocess.check_output(['sacct','-X','-j',str(job),
        '-o','JobIDRaw,State,ExitCode,Elapsed','--parsable2','-n'],text=True)
    for line in text.splitlines():
        fields=line.split('|')
        if fields[0]==str(job):
            return fields[1:]
    raise ValueError('Slurm job missing: '+str(job))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(site):
    root=ROOT/'06c2_native'/site
    retry=json.loads((root/'retry2_submission.json').read_text())
    stages={entry['stage']:entry['job_id'] for entry in retry['submitted']}
    for stage in ('final_spinup','historical'):
        if job_state(stages[stage])[:2]!=['COMPLETED','0:0']:
            raise RuntimeError(site+' '+stage+' has not completed successfully')
    prior=json.loads((root/'validation_resubmission.json').read_text())
    if prior['state']!='submitted' or not job_state(prior['job_id'])[0].startswith('CANCELLED') or \
       job_state(prior['job_id'])[2]!='00:00:00':
        raise ValueError(site+' prior regular validator was not canceled before running')
    for name in ('validation_summary.json','validated_members.jsonl'):
        if (root/'manifest'/name).exists():
            raise FileExistsError(site+' validation output already exists: '+name)
    old=Path(prior['script'])
    if sha(old)!=prior['script_sha256']:
        raise ValueError(site+' prior validator script changed')
    source=old.read_text()
    old_name=f'{site}_06c2_validate_retry2'
    if source.count('#SBATCH --qos=regular')!=1 or source.count('#SBATCH -J '+old_name)!=1:
        raise ValueError(site+' prior validator script differs from expected')
    replacement=source.replace('#SBATCH --qos=regular','#SBATCH --qos=shared',1)
    replacement=replacement.replace('#SBATCH -J '+old_name,
                                    '#SBATCH -J '+site+'_06c2_validate_shared3',1)
    script=root/'manifest/validate_shared_after_historical.sh'
    if script.exists():
        if script.read_text()!=replacement:
            raise ValueError(site+' shared validator script changed')
    else:
        script.write_text(replacement)
        script.chmod(0o750)
    record=root/'shared_validation_submission.json'
    if record.exists():
        previous=json.loads(record.read_text())
        if (previous.get('state')=='submitted' and
                previous.get('script_sha256')==sha(script) and
                job_state(previous['job_id'])[0] in ('PENDING','RUNNING','COMPLETED')):
            return None
        raise FileExistsError(site+' shared validator has an ambiguous prior submission')
    return site,script,sha(script),record,stages


def main():
    prepared=[item for site in SITES if (item:=prepare(site)) is not None]
    # Validate every site before the first scheduler mutation.
    for site,script,_,_,_ in prepared:
        result=subprocess.run(['sbatch','--test-only',str(script)],
                              text=True,capture_output=True)
        if result.returncode:
            raise RuntimeError(site+' shared validator preflight: '+result.stderr.strip())
    for site,script,digest,record,stages in prepared:
        result=subprocess.run(['sbatch','--parsable',str(script)],
                              text=True,capture_output=True)
        token=result.stdout.strip()
        if result.returncode or not re.fullmatch(r'\d+(?:;[A-Za-z0-9_-]+)?',token):
            raise RuntimeError(site+' shared validator submission: '+
                               token+' '+result.stderr.strip())
        job=int(token.split(';')[0])
        payload={'site':site,'state':'submitted','job_id':job,'qos':'shared',
                 'script':str(script),'script_sha256':digest,
                 'completed_model_jobs':stages,
                 'submitted_utc':datetime.now(timezone.utc).isoformat()}
        with record.open('x') as handle:
            json.dump(payload,handle,indent=2);handle.write('\n')
        print(json.dumps({'site':site,'job_id':job,'qos':'shared'}),flush=True)


if __name__=='__main__':
    main()
