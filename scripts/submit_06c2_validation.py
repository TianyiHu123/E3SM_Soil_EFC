"""Queue bounded site validation strictly after its historical predecessor."""
import argparse
import json
import re
import subprocess
from pathlib import Path

ROOT=Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc')
PYTHON='/global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python'
SITES=('ABBY','JERC','OSBS','SOAP')


def submit(site):
    root=ROOT/'06c2_native'/site
    submission=json.loads((root/'submission.json').read_text())
    if submission['state']!='paired_submitted':
        raise ValueError(site+' has no submitted native 10+7 pair')
    historical=next(j['job_id'] for j in submission['submitted'] if j['stage']=='historical')
    script=root/'manifest/validate_after_historical.sh'
    record=root/'validation_submission.json'
    if script.exists() or record.exists():
        raise FileExistsError('refusing duplicate validation submission for '+site)
    script.write_text(f'''#!/bin/bash -e
#SBATCH --constraint=cpu
#SBATCH --qos=shared
#SBATCH --account=m4803
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=08:00:00
#SBATCH -J {site}_06c2_validate
#SBATCH --output={root}/manifest/validate_%j.out
#SBATCH --error={root}/manifest/validate_%j.err
export OMP_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export MKL_NUM_THREADS=1
ulimit -n 2048
cd {ROOT}
{PYTHON} scripts/snapshot_06c2_source.py after --sites {site}
{PYTHON} scripts/validate_06c2_production.py {site} --workers 4
''')
    script.chmod(0o750)
    with record.open('x') as handle:
        json.dump({'site':site,'state':'submitting','historical_job_id':historical,
                   'dependency':'afterok:'+str(historical),'script':str(script)},handle,indent=2)
        handle.write('\n')
    cmd=['sbatch','--parsable','--dependency=afterok:'+str(historical),str(script)]
    result=subprocess.run(cmd,cwd=script.parent,text=True,capture_output=True)
    output=result.stdout.strip()
    data=json.loads(record.read_text())
    if result.returncode or not re.fullmatch(r'[0-9]+(?:;[A-Za-z0-9_-]+)?',output):
        data['state']='submission_failed'
        data['error']=output+' '+result.stderr.strip()
        record.write_text(json.dumps(data,indent=2)+'\n')
        raise RuntimeError(data['error'])
    data['state']='submitted'
    data['job_id']=int(output.split(';')[0])
    record.write_text(json.dumps(data,indent=2)+'\n')
    return data


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--sites',nargs='+',choices=SITES,default=list(SITES))
    args=parser.parse_args()
    for site in args.sites:
        print(json.dumps(submit(site)))


if __name__=='__main__':
    main()
