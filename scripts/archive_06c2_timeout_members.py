"""Preserve incomplete first-attempt final-spinup runs for a strict retry.

Run once per site after its timed-out job has left Slurm. This never deletes a
member run. Complete original-ID members remain in place; incomplete populated
runs are renamed into attempt1_partial for audit. Missing IDs stay absent so
OLMT can stage them normally. The dry-run default performs the entire gate.
"""
import argparse
import json
import pickle
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc')
OLMT=Path('/pscratch/sd/t/tianyihu/elm-olmt-efc')
PPE=Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc')
sys.path.insert(0,str(OLMT))
from manage_ensemble import require_completed_member  # noqa: E402

FIRST_JOBS={'ABBY':62414855,'JERC':62414864,'OSBS':62414867,'SOAP':62414872}


def run(site, apply=False):
    root=ROOT/'06c2_native'/site
    case_name=f'{site}_06c2_native10x7_I1850CNPRDCTCBC'
    source_case=f'{site}_ppe2_vertc_I1850CNPRDCTCBC'
    with (OLMT/'pklfiles'/f'{case_name}.pkl').open('rb') as handle:
        case=pickle.load(handle)
    if (case.casename!=case_name or case.nsamples!=1024 or
            not case.strict_member_paths or len(case.branch_manifest)!=1024 or
            Path(case.runroot).resolve()!= (root/'runs').resolve()):
        raise ValueError('strict production case identity differs')
    for n in range(1,1025):
        mid=f'g{n:05d}'
        if Path(case.branch_manifest[mid]).resolve()!= \
                (PPE/site/'UQ'/source_case/mid).resolve():
            raise ValueError('original source/member identity differs: '+mid)
    job=FIRST_JOBS[site]
    output=subprocess.check_output(['sacct','-X','-j',str(job),
                                    '-o','JobIDRaw,State','--parsable2','-n'],text=True)
    if not any(line.split('|')[:2]==[str(job),'TIMEOUT'] for line in output.splitlines()):
        raise ValueError('first attempt is not confirmed TIMEOUT: '+str(job))
    if subprocess.check_output(['squeue','-h','--me','--name',case_name],text=True).strip():
        raise ValueError('a final-spinup job is active in Slurm: '+case_name)
    member_root=root/'runs'/'UQ'/case_name
    archive=root/'attempt1_partial'/'UQ'/case_name
    complete=[];partial=[];missing=[]
    for n in range(1,1025):
        mid=f'g{n:05d}'
        path=member_root/mid
        if path.is_symlink():
            raise ValueError('symlink member directory: '+str(path))
        if not path.exists():
            missing.append(mid)
            continue
        if not path.is_dir():
            raise ValueError('member path is not directory: '+str(path))
        if not any(path.iterdir()):
            partial.append(mid)
            continue
        try:
            require_completed_member(case,n)
            complete.append(mid)
        except (RuntimeError,OSError,ValueError):
            partial.append(mid)
    if len(complete)+len(partial)+len(missing)!=1024:
        raise AssertionError('population count mismatch')
    for mid in partial:
        if (archive/mid).exists() or (archive/mid).is_symlink():
            raise FileExistsError('attempt archive target exists: '+str(archive/mid))
    record={'site':site,'first_final_job':job,
            'recorded_utc':datetime.now(timezone.utc).isoformat(),
            'case':case_name,'member_root':str(member_root),
            'archive_root':str(archive),'complete':complete,
            'archived_partial':partial,'missing':missing,
            'counts':{'complete':len(complete),'partial':len(partial),'missing':len(missing)},
            'mode':'applied' if apply else 'dry_run'}
    if apply:
        record_path=root/'manifest'/'attempt1_archive.json'
        if record_path.exists():
            raise FileExistsError(str(record_path))
        archive.mkdir(parents=True,exist_ok=True)
        for mid in partial:
            source=member_root/mid
            original_stat=source.stat()
            source.rename(archive/mid)
            if (source.exists() or source.is_symlink() or
                    (archive/mid).stat().st_ino!=original_stat.st_ino or
                    (archive/mid).stat().st_dev!=original_stat.st_dev):
                raise RuntimeError('archive move did not preserve directory identity: '+mid)
        record_path.write_text(json.dumps(record,indent=2)+'\n')
    return record


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('site',choices=FIRST_JOBS)
    parser.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    result=run(args.site,args.apply)
    print(json.dumps({'site':result['site'],'mode':result['mode'],
                      'counts':result['counts']},sort_keys=True))
