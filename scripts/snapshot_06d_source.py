#!/usr/bin/env python3
"""Read-only per-site 06D original checkpoint/authority fingerprint; no history sweep."""
import argparse
import configparser
import csv
import hashlib
import json
import subprocess
from pathlib import Path

CAMP=Path(__file__).resolve().parents[1]
BASE=CAMP.parent
PPE=BASE/'NEON_ppe2_vertc'
FORCING=CAMP/'efc-prediction/ensemble/06c3c_joint_v1/operational/attempt1'
EFC=BASE/'NEON_ppe2_vertc_efc_l3s3'
PARTS=(('elm.r','nc'),('cpl.r','nc'),('datm.rs1','bin'),('elm.rh0','nc'),('elm.rh1','nc'))
FINGERPRINT_KEYS=('site','members','authority','pinned_revisions')


def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def stat(path,hash_payload=False):
    s=path.stat()
    return {'path':str(path),'size':s.st_size,'mtime_ns':s.st_mtime_ns,'inode':s.st_ino,
            'sha256':sha(path) if hash_payload else None}


def snapshot(site):
    case=f'{site}_ppe2_vertc_I1850CNPRDCTCBC';stamp='0201-01-01-00000'
    names=[f'{case}.{part}.{stamp}.{ext}' for part,ext in PARTS]
    names+=['rpointer.lnd','rpointer.drv','rpointer.atm']
    members=[]
    for n in range(1,1025):
        mid=f'g{n:05d}';directory=PPE/site/'UQ'/case/mid
        records=[]
        for name in names+[f'clm_params_{n:05d}.nc']:
            path=directory/name
            records.append(stat(path,name.startswith('rpointer.') or
                                n in (1,421,1024) and (name in names[:5] or name.startswith('clm_params_'))))
        members.append({'member_id':mid,'files':records})
    authority=[CAMP/'log/06c3c_forcing_summary.json',CAMP/'log/06c4_pilot_validation.json',
        CAMP/'log/06c2_completion_summary.json',CAMP/'06c2_native'/site/'manifest'/f'{site}_final_0201.csv',
        FORCING/'forcing_summary.json',FORCING/site/'manifest/forcing_members.csv',
        FORCING/site/'manifest/forcing_index.jsonl',FORCING/site/'manifest/shared_reference.json',
        FORCING/site/'manifest/validation_summary.json',
        PPE/'params/sobol18_1024.txt',PPE/'params/NEON_ppe2_vertc_parmfile',
        PPE/site/'config'/f'{site}_ppe2_vertc.cfg',
        CAMP/'configs'/f'{site}_native_06c2.cfg',
        CAMP/'configs'/f'{site}_ppe2_vertc_efc_l3s3.cfg']
    cfg=configparser.ConfigParser(interpolation=None)
    cfg.read(CAMP/'configs'/f'{site}_ppe2_vertc_efc_l3s3.cfg')
    authority += [Path(cfg['case_options'][key].strip().strip("'\""))
                  for key in ('domainfile','surffile','paramfile')]
    authority += [PPE/'spinup_preprocessing/scripts/preprocess_spinup_cn.py',
                  Path('/pscratch/sd/t/tianyihu/CTSM_Hu/neon_surffiles/NEON_soilC_N_CN.csv')]
    authority+=sorted((CAMP/'SourceMods/control-efc-l3s3/src.elm').iterdir())
    return {'site':site,'members':members,'authority':{str(path):sha(path) for path in authority},
            'pinned_revisions':{
              'E3SM_Hu':subprocess.check_output(['git','-C','/global/homes/t/tianyihu/E3SM_Hu','rev-parse','HEAD'],text=True).strip(),
              'upstream':subprocess.check_output(['git','-C','/pscratch/sd/t/tianyihu/efc-model-refactor','rev-parse','HEAD'],text=True).strip()},
            'protected_roots':{str(path):{'inode':path.stat().st_ino,'mtime_ns':path.stat().st_mtime_ns}
               for path in (PPE,CAMP/'SourceMods/control-efc-l3s3/src.elm',FORCING,
                            BASE/'NEON_ppe2_vertc_efc_l3s3_pilot/attempt1')}}


def fingerprint_changes(current, before):
    """Compare protected evidence, excluding snapshot bookkeeping metadata."""
    for key in FINGERPRINT_KEYS:
        if key not in current or key not in before:
            raise ValueError('missing protected fingerprint field: '+key)
    old_members={x['member_id']:x for x in before['members']}
    new_members={x['member_id']:x for x in current['members']}
    member_changes=[]
    for mid in sorted(set(old_members)|set(new_members)):
        if old_members.get(mid)!=new_members.get(mid):
            member_changes.append(mid)
    old_authority=before['authority'];new_authority=current['authority']
    authority_changes=[path for path in sorted(set(old_authority)|set(new_authority))
                       if old_authority.get(path)!=new_authority.get(path)]
    return {'site_changed':before['site']!=current['site'],
            'member_list_changed':before['members']!=current['members'],
            'member_change_count':len(member_changes),'member_ids':member_changes,
            'authority_change_count':len(authority_changes),'authority_paths':authority_changes,
            'pinned_revisions_changed':before['pinned_revisions']!=current['pinned_revisions']}


def main():
    p=argparse.ArgumentParser();p.add_argument('--site',choices=('ABBY','JERC','OSBS','SOAP'),required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--compare',type=Path)
    args=p.parse_args()
    if args.output.exists():raise FileExistsError(args.output)
    current=snapshot(args.site)
    if args.compare:
        old=json.loads(args.compare.read_text())
        changes=fingerprint_changes(current,old)
        if (changes['site_changed'] or changes['member_list_changed'] or
            changes['authority_change_count'] or changes['pinned_revisions_changed']):
            failure=args.output.with_suffix(args.output.suffix+'.failure.json')
            if failure.exists():raise FileExistsError(failure)
            failure.write_text(json.dumps({'site':args.site,'matches_before':False,
                'before':str(args.compare),'changes':changes},indent=2)+'\n')
            raise ValueError(args.site+' protected source/authority fingerprint changed')
    args.output.write_text(json.dumps({'matches_before':bool(args.compare),**current})+'\n')
    print(json.dumps({'site':args.site,'members':len(current['members']),
                      'authority_files':len(current['authority']),
                      'matches_before':bool(args.compare)}))


if __name__=='__main__':main()
