"""Submit one fully prepared 06C2 site pair with afterok and durable evidence.

Invoke per site. This never regenerates cases or member directories. A record is
created exclusively before sbatch, preventing duplicate submissions.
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
ORIGINAL=Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc')
OLMT=Path('/pscratch/sd/t/tianyihu/elm-olmt-efc')
sys.path.insert(0,str(OLMT))
from model_ELM.branch_ensemble import load_branch_manifest  # noqa: E402


def sha(path):
    with path.open('rb') as handle:
        return hashlib.file_digest(handle,'sha256').hexdigest()


def head(path):
    return subprocess.check_output(['git','rev-parse','HEAD'],cwd=path,text=True).strip()


def submission(site):
    root=ROOT/'06c2_native'/site
    identity=json.loads((root/'prepare_identity.json').read_text())
    if head(OLMT) not in ('b66905df35da823570eaf043fde435c6e38bbdac',
                          'bb0ce9abe78b14d4bb2e7568c4823e1771c93c05'):
        raise ValueError('OLMT workflow revision changed after 06C2 safeguards')
    if head(Path('/global/homes/t/tianyihu/E3SM_Hu')) != 'c5c57db25b68d8bc87e28f1ff60e6e849939af67':
        raise ValueError('pinned scientific source revision changed')
    for key, hash_key in (('config','config_sha256'),('manifest','manifest_sha256'),
                          ('private_executable','private_executable_sha256')):
        if sha(Path(identity[key]))!=identity[hash_key]:
            raise ValueError(site+' '+key+' identity changed')
    load_branch_manifest(Path(identity['manifest']),identity['original_case'],
                         '0201-01-01',1024,range(1,1025),
                         source_root=ORIGINAL,site=site,require_complete=True)
    if not (root/'prepared_validation.json').exists() and site=='ABBY':
        raise ValueError('ABBY prepared case validation missing')
    if site != 'ABBY':
        if not json.loads((ROOT/'06c2_smoke'/(site+'_v2')/'validation.json').read_text())['success']:
            raise ValueError('site branch compatibility smoke has not passed')
        if not (root/'prepared_validation.json').exists():
            raise ValueError('site prepared case validation missing')
    if site=='ABBY' and not json.loads((ROOT/'log/06c2_abby_pilot_reaudit.json').read_text())['acceptance']:
        raise ValueError('corrected ABBY pilot re-audit failed')
    stem=site+'_06c2_native10x7_'
    names=[stem+'I1850CNPRDCTCBC',stem+'I20TRCNPRDCTCBC']
    scripts=[root/'cases'/name/'case.submit_ensemble' for name in names]
    if sha(scripts[0]) != identity['final_script_sha256']:
        raise ValueError('final launch script changed after resource adjustment')
    if '#SBATCH --time=06:00:00' not in scripts[0].read_text() or \
       '#SBATCH --time=08:00:00' not in scripts[1].read_text():
        raise ValueError('unexpected stage scheduler time request')
    requested_nodes=int(identity.get('resource_nodes_per_stage',4))
    if any(f'#SBATCH --nodes={requested_nodes}' not in script.read_text() or
           '#SBATCH --ntasks=512' not in script.read_text() for script in scripts):
        raise ValueError('script node/task layout differs from prepared site identity')
    for name in names:
        run_member_root=root/'runs/UQ'/name
        if run_member_root.exists() and any(run_member_root.iterdir()):
            raise ValueError('refusing populated production member target: '+str(run_member_root))
        queue=subprocess.check_output(['squeue','--noheader','--me','--name',name],text=True)
        if queue.strip():
            raise ValueError('existing Slurm job has this unique production case name: '+name)
    record_path=root/'submission.json'
    record={'site':site,'phase':'06C2','state':'preflighting',
            'created_utc':datetime.now(timezone.utc).isoformat(),
            'olmt_revision':head(OLMT),'scientific_source_revision':head(Path('/global/homes/t/tianyihu/E3SM_Hu')),
            'config':identity['config'],'config_sha256':identity['config_sha256'],
            'manifest':identity['manifest'],'manifest_sha256':identity['manifest_sha256'],
            'source_executable_sha256':identity['source_executable_sha256'],
            'private_executable_sha256':identity['private_executable_sha256'],
            'case_names':names,'scripts':[str(p) for p in scripts],
            'script_sha256':[sha(p) for p in scripts],
            'final_resources':{'nodes':requested_nodes,'tasks':512,'qos':'regular','time':'06:00:00'},
            'historical_resources':{'nodes':requested_nodes,'tasks':512,'qos':'regular','time':'08:00:00'},
            'submitted':[]}
    with record_path.open('x') as handle:
        json.dump(record,handle,indent=2)
        handle.write('\n')

    def save():
        temporary=record_path.with_suffix('.json.tmp')
        temporary.write_text(json.dumps(record,indent=2)+'\n')
        temporary.replace(record_path)

    def submit(script,dependency=None):
        cmd=['sbatch','--parsable']
        if dependency: cmd.append('--dependency=afterok:'+str(dependency))
        cmd.append(str(script))
        result=subprocess.run(cmd,cwd=script.parent,text=True,capture_output=True)
        output=result.stdout.strip()
        if result.returncode or not re.fullmatch(r'[0-9]+(?:;[A-Za-z0-9_-]+)?',output):
            raise RuntimeError(' '.join(cmd)+': '+output+' '+result.stderr.strip())
        return int(output.split(';')[0])

    try:
        final_id=submit(scripts[0])
        record['submitted'].append({'stage':'final_spinup','job_id':final_id})
        record['state']='final_submitted'
        save()
        historical_id=submit(scripts[1],dependency=final_id)
        record['submitted'].append({'stage':'historical','job_id':historical_id,
                                    'dependency':'afterok:'+str(final_id)})
        record['state']='paired_submitted'
        save()
        return record
    except Exception as exc:
        record['state']='submission_failed'
        record['error']=str(exc)
        save()
        raise


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('site',choices=('ABBY','JERC','OSBS','SOAP'))
    args=parser.parse_args()
    record=submission(args.site)
    print(json.dumps({'site':args.site,'state':record['state'],
                      'submitted':record['submitted']},indent=2))


if __name__=='__main__':
    main()
