#!/usr/bin/env python3
"""One-site, one-shot 06D case preparation on a compute node. No model jobs."""
import argparse
import hashlib
import json
import pickle
import shutil
import subprocess
import sys
import traceback
from pathlib import Path

CAMP=Path(__file__).resolve().parents[1]
OLMT=Path('/pscratch/sd/t/tianyihu/elm-olmt-efc')
PYTHON=Path('/global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python')
SITES=('ABBY','JERC','OSBS','SOAP')


def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def need(ok,why):
    if not ok:raise ValueError(why)


def prepare(root,site):
    gate=root/'manifest/authority_preflight.json'
    authority=json.loads(gate.read_text())
    need(authority['accepted'] and len(authority['authority']['sites'])==4 and
         all(x['members']==1024 and len(x['selected_checked'])==1024 for x in authority['authority']['sites']),
         'full source/forcing authority gate has not passed')
    cfg=CAMP/'configs'/f'{site}_ppe2_vertc_efc_l3s3.cfg'
    site_root=root/site;case_root=root/'cases'/site
    stem=f'{site}_ppe2_vertc_efc_l3s3_'
    cases=(stem+'I1850CNPRDCTCBC',stem+'I20TRCNPRDCTCBC')
    for case in cases:
        for path in (case_root/case,site_root/case,site_root/'UQ'/case):
            need(not path.exists() and not path.is_symlink(),
                 'refusing populated/unexpected 06D case/member target: '+str(path))
    for path in (site_root/'config',site_root/'manifest',site_root/'logs'):
        path.mkdir(parents=True,exist_ok=True)
    executed=site_root/'config'/cfg.name
    need(not executed.exists(),'refusing existing executed config snapshot')
    shutil.copyfile(cfg,executed)
    need(sha(cfg)==sha(executed),'executed config copy differs')
    source_before=site_root/'manifest/source_before.json'
    subprocess.run([str(PYTHON),str(CAMP/'scripts/snapshot_06d_source.py'),
         '--site',site,'--output',str(source_before)],check=True)
    command=[str(PYTHON),'elm_olmt_Tianyi.py','--config',str(executed),'--prepare-only']
    subprocess.run(command,cwd=OLMT,check=True)
    from retain_06d_slurm_logs import retain
    retained=[retain(case_root/case/'case.submit_ensemble',site_root) for case in cases]
    retention=site_root/'manifest/slurm_log_retention.json'
    retention.write_text(json.dumps({'site':site,'scripts':retained},indent=2)+'\n')
    pickles={}
    sys.path.insert(0,str(OLMT))
    import model_ELM  # noqa: F401
    for case in cases:
        prepared=case_root/case/(case+'.pkl')
        active=OLMT/'pklfiles'/(case+'.pkl')
        need(prepared.is_file() and active.is_file() and sha(prepared)==sha(active),
             'full prepared case/manager pickle differs: '+case)
        with prepared.open('rb') as stream:obj=pickle.load(stream)
        need(obj.selected_members==list(range(1,1025)),
             'prepared pickle does not select all original members: '+case)
        copy=site_root/'manifest'/(case+'.full_prepared.pkl')
        shutil.copyfile(prepared,copy)
        need(sha(copy)==sha(prepared),'full prepared pickle archive differs')
        pickles[case]={'case':str(prepared),'active':str(active),'archive':str(copy),
                       'sha256':sha(prepared)}
    prepared_audit=site_root/'manifest/prepared_validation.json'
    subprocess.run([str(PYTHON),str(CAMP/'scripts/check_06d_prepared.py'),
        '--site',site,'--root',str(root),'--config',str(executed),
        '--output',str(prepared_audit)],check=True)
    audit=json.loads(prepared_audit.read_text())
    need(audit['accepted'],'prepared case audit failed')
    result={'accepted':True,'site':site,'authority_preflight':str(gate),
            'authority_preflight_sha256':sha(gate),'executed_config':str(executed),
            'executed_config_sha256':sha(executed),'source_before':str(source_before),
            'source_before_sha256':sha(source_before),'command':command,
            'olmt_revision':subprocess.check_output(['git','-C',str(OLMT),'rev-parse','HEAD'],text=True).strip(),
            'campaign_revision':subprocess.check_output(['git','-C',str(CAMP),'rev-parse','HEAD'],text=True).strip(),
            'code_sha256':{str(path):sha(path) for path in
                (OLMT/'elm_olmt_Tianyi.py',OLMT/'model_ELM/ensemble.py',
                 OLMT/'model_ELM/set_histvars.py',OLMT/'manage_ensemble.py')},
            'retained_scripts':retained,'full_prepared_pickles':pickles,
            'prepared_audit':str(prepared_audit),'prepared_audit_sha256':sha(prepared_audit),
            'executable_sha256':audit['executable_sha256']}
    output=site_root/'manifest/prepared_identity.json'
    output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'accepted':True,'site':site,'prepared_identity':str(output),
                      'executable_sha256':result['executable_sha256']}))


def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True)
    p.add_argument('--site',choices=SITES,required=True);args=p.parse_args()
    try:prepare(args.root,args.site)
    except BaseException as error:
        evidence=args.root/args.site/'manifest/preparation_failure.json'
        evidence.parent.mkdir(parents=True,exist_ok=True)
        evidence.write_text(json.dumps({'accepted':False,'site':args.site,
            'error':f'{type(error).__name__}: {error}','traceback':traceback.format_exc()},indent=2)+'\n')
        raise


if __name__=='__main__':main()
