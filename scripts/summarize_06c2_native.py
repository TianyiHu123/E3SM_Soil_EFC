"""Write a compact, immutable Git-sized 06C2 site status snapshot."""
import argparse
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc')
OLMT=Path('/pscratch/sd/t/tianyihu/elm-olmt-efc')
SITES=('ABBY','JERC','OSBS','SOAP')


def sha(path):
    with path.open('rb') as handle:
        return hashlib.file_digest(handle,'sha256').hexdigest()


def scheduler(job_id):
    result=subprocess.check_output(['sacct','-j',str(job_id),
        '--format=JobID,State,Elapsed,ExitCode,Timelimit,AllocTRES','-P','-n'],text=True)
    for line in result.splitlines():
        fields=line.split('|')
        if fields[0]==str(job_id):
            return dict(zip(('job_id','state','elapsed','exit_code','time_limit','allocated_tres'),fields))
    return {'job_id':str(job_id),'state':'UNKNOWN'}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists(): raise FileExistsError(args.output)
    result={'phase':'06C2','recorded_utc':datetime.now(timezone.utc).isoformat(),
            'campaign_plan_revision':'1524e9c5fe14b10b709bbee367778d8f1f26c632',
            'olmt_revision':subprocess.check_output(['git','rev-parse','HEAD'],
                cwd=OLMT,text=True).strip(),
            'olmt_safeguards_revision':'b66905df35da823570eaf043fde435c6e38bbdac',
            'scientific_source_revision':'c5c57db25b68d8bc87e28f1ff60e6e849939af67',
            'original_root':'/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc',
            'production_root':str(ROOT/'06c2_native'),
            'site_count':4,'declared_member_count':4096,'sites':[]}
    for site in SITES:
        root=ROOT/'06c2_native'/site
        prep=json.loads((root/'prepare_identity.json').read_text())
        submission=json.loads((root/'submission.json').read_text())
        retry_path=root/'retry2_submission.json'
        retry=json.loads(retry_path.read_text()) if retry_path.exists() else None
        source_stat=root/'manifest/source_checkpoint_stat_before.csv'
        first_jobs={j['stage']:{**j,'scheduler':scheduler(j['job_id'])}
                    for j in submission['submitted']}
        stage_jobs=({j['stage']:{**j,'scheduler':scheduler(j['job_id'])}
                     for j in retry['submitted']} if retry else first_jobs)
        record={'site':site,'members':1024,
                'original_checkpoint_case':prep['original_case'],
                'original_checkpoint_date':'0201-01-01',
                'original_component_missing_counts':prep['source_missing'],
                'sample_matrix_sha256':prep['sample_matrix_sha256'],
                'parameter_list_sha256':prep['parameter_list_sha256'],
                'original_baseline_parameter_file':prep['baseline_paramfile'],
                'native_executable_sha256':prep['private_executable_sha256'],
                'config':prep['config'],'config_sha256':prep['config_sha256'],
                'manifest':prep['manifest'],'manifest_sha256':prep['manifest_sha256'],
                'source_stat_snapshot':str(source_stat),
                'source_stat_snapshot_sha256':sha(source_stat),
                'production_cases':submission['case_names'],
                'production_runs_root':str(root/'runs/UQ'),
                'stage_jobs':stage_jobs,
                'first_attempt_stage_jobs':first_jobs,
                'stage_schedule':{'spinup_start':'0201-01-01','spinup_end':'0211-01-01',
                                  'historical_start':'2018-01-01','historical_end':'2025-01-01',
                                  'spinup_DATM':[201,2018,2022],
                                  'historical_DATM':[2018,2018,2024],
                                  'EFC':'OFF'},
                'per_variable_only':True,
                'resource_nodes_per_stage':submission.get('resource_correction',{}).get('effective_nodes',4),
                'spinup_walltime':'08:00:00' if retry else '06:00:00',
                'historical_walltime':'06:00:00' if retry else '08:00:00'}
        if 'resource_correction' in submission:
            record['resource_correction']=submission['resource_correction']
        if retry:
            record['retry_submission']=retry
        validation_job=root/'validation_submission.json'
        if validation_job.exists():
            queued=json.loads(validation_job.read_text())
            record['validation_job']={**queued,
                'scheduler':scheduler(queued['job_id']) if 'job_id' in queued else None}
        if retry and 'validator' in retry:
            record['validation_job']={**retry['validator'],
                'scheduler':scheduler(retry['validator']['job_id'])}
        shared_validation=root/'shared_validation_submission.json'
        if shared_validation.exists():
            shared=json.loads(shared_validation.read_text())
            record['validation_job']={**shared,
                'scheduler':scheduler(shared['job_id'])}
        corrected_validation=root/'corrected_validation_submission.json'
        if corrected_validation.exists():
            corrected=json.loads(corrected_validation.read_text())
            record['validation_job']={**corrected,
                'scheduler':scheduler(corrected['job_id'])}
        if site=='ABBY':
            record['technical_pilot_reaudit']=str(ROOT/'log/06c2_abby_pilot_reaudit.json')
            record['technical_pilot_pass']=json.loads((ROOT/'log/06c2_abby_pilot_reaudit.json').read_text())['acceptance']
        else:
            smoke=json.loads((ROOT/'06c2_smoke'/(site+'_v2')/'validation.json').read_text())
            record['technical_smoke_job_id']=smoke['job_id']
            record['technical_smoke_pass']=smoke['success']
        validated=root/'manifest/validation_summary.json'
        if validated.exists():
            detail=json.loads(validated.read_text())
            record['production_validation']={'site_acceptance':detail['site_acceptance'],
                'accepted_members':detail['accepted_members'],
                'failed_members':detail['failed_members'],
                'inventory':detail['inventory'],
                'inventory_sha256':detail['inventory_sha256']}
        result['sites'].append(record)
    result['accepted_member_count']=sum(
        site.get('production_validation',{}).get('accepted_members',0)
        for site in result['sites'])
    result['all_sites_accepted']=(result['accepted_member_count']==4096 and all(
        site.get('production_validation',{}).get('site_acceptance',False) and
        site.get('validation_job',{}).get('scheduler',{}).get('state')=='COMPLETED' and
        site.get('validation_job',{}).get('scheduler',{}).get('exit_code')=='0:0'
        for site in result['sites']))
    args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(args.output)


if __name__=='__main__':
    main()
