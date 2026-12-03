"""Match pending 06C2 model metadata to the verified original PPE2 layout.

Run after Slurm jobs are updated to two nodes, 512 tasks and 487802 MB/node.
Preserves job IDs, dependencies, case clocks, parameter rows and source state.
"""
import hashlib
import json
import os
import pickle
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc')
OLMT=Path('/pscratch/sd/t/tianyihu/elm-olmt-efc')
sys.path.insert(0,str(OLMT))
import model_ELM  # noqa: E402


def sha(path):
    with path.open('rb') as handle:
        return hashlib.file_digest(handle,'sha256').hexdigest()


def slurm(job):
    return subprocess.check_output(['scontrol','show','job',str(job)],text=True)


def reconcile(site):
    root=ROOT/'06c2_native'/site
    identity_path=root/'prepare_identity.json'
    submission_path=root/'submission.json'
    identity=json.loads(identity_path.read_text())
    submission=json.loads(submission_path.read_text())
    if 'resource_correction' in submission:
        raise FileExistsError('allocation was already reconciled: '+site)
    cfg=ROOT/'configs'/(site+'_native_06c2.cfg')
    old='slots_per_node = 128'
    new='slots_per_node = 256'
    source=cfg.read_text()
    if source.count(old)!=1 or sha(cfg)!=identity['config_sha256']:
        raise ValueError('unexpected production config state: '+site)
    stages={'final_spinup':site+'_06c2_native10x7_I1850CNPRDCTCBC',
            'historical':site+'_06c2_native10x7_I20TRCNPRDCTCBC'}
    for entry in submission['submitted']:
        effective=slurm(entry['job_id'])
        for token in ('JobState=PENDING','NumNodes=2','NumCPUs=512','NumTasks=512',
                      'mem=975604M,node=2','MinMemoryNode=487802M'):
            if token not in effective:
                raise ValueError(f'{site} {entry["stage"]} Slurm state differs: {token}')
    prepared=[]
    for stage,name in stages.items():
        case_dir=root/'cases'/name
        pkl=case_dir/(name+'.pkl')
        global_pkl=OLMT/'pklfiles'/(name+'.pkl')
        with pkl.open('rb') as handle:
            case=pickle.load(handle)
        with global_pkl.open('rb') as handle:
            global_case=pickle.load(handle)
        if (case.ensemble_slots_per_node!=128 or
            global_case.ensemble_slots_per_node!=128 or
            case.np_ensemble!=512 or case.nsamples!=1024):
            raise ValueError('unexpected prepared case metadata: '+name)
        script=case_dir/'case.submit_ensemble'
        expected_time='06:00:00' if stage=='final_spinup' else '08:00:00'
        if '#SBATCH --nodes=4' not in script.read_text() or \
           f'#SBATCH --time={expected_time}' not in script.read_text():
            raise ValueError('unexpected prepared Slurm script: '+name)
        if (root/'runs/UQ'/name).exists() and any((root/'runs/UQ'/name).iterdir()):
            raise ValueError('production member runs already populated: '+name)
        prepared.append((stage,case,script,expected_time,sha(script)))

    cfg.write_text(source.replace(old,new))
    changes={}
    current=os.getcwd()
    try:
        for stage,case,script,_,old_hash in prepared:
            case.ensemble_slots_per_node=256
            case.create_ensemble_script(walltime='02:00:00')
            regenerated=script.read_text()
            if '#SBATCH --nodes=2' not in regenerated or '#SBATCH --ntasks=512' not in regenerated:
                raise ValueError('regenerated script did not match original PPE2 layout: '+case.casename)
            case.create_pkl(outdir=case.casedir)
            case.create_pkl(outdir=str(OLMT/'pklfiles'))
            changes[stage]={'case':case.casename,'old_script_sha256':old_hash,
                            'new_script_sha256':sha(script),
                            'case_pickle_sha256':sha(Path(case.casedir)/(case.casename+'.pkl')),
                            'manager_pickle_sha256':sha(OLMT/'pklfiles'/(case.casename+'.pkl'))}
    finally:
        os.chdir(current)
    identity['config_sha256']=sha(cfg)
    identity['slots_per_node']=256
    identity['resource_nodes_per_stage']=2
    identity['final_script_sha256']=changes['final_spinup']['new_script_sha256']
    identity['historical_script_sha256']=changes['historical']['new_script_sha256']
    identity['resource_adjustment']='Original PPE2 used 2 nodes, 512 tasks and 487802 MB/node; retained 512 concurrent members with 256 logical CPU slots per node (SMT).'
    identity_path.write_text(json.dumps(identity,indent=2)+'\n')
    correction={'recorded_utc':datetime.now(timezone.utc).isoformat(),
                'reason':'Match archived PPE2 actual allocation; original final/historical jobs used 2 nodes, 512 CPUs. Slurm memory was corrected after the node reduction.',
                'previous_nodes':4,'effective_nodes':2,'tasks':512,
                'per_node_memory_mb':487802,'total_requested_memory_mb':975604,
                'slots_per_node':256,'config_sha256':identity['config_sha256'],
                'stages':changes,
                'original_reference_jobs':{'ABBY':[61634318,61634334],
                    'JERC':[61634612,61634802],
                    'OSBS':[62079304,62079326],
                    'SOAP':[62080251,62080265]}[site]}
    submission['resource_correction']=correction
    submission_path.write_text(json.dumps(submission,indent=2)+'\n')
    print(json.dumps({'site':site,'jobs':[x['job_id'] for x in submission['submitted']],
                      'effective_nodes':2,'slots_per_node':256,
                      'config_sha256':identity['config_sha256']}))


if __name__=='__main__':
    for site in ('ABBY','JERC','OSBS','SOAP'):
        reconcile(site)
