#!/usr/bin/env python3
"""Finish ABBY prepared identity after the corrected, read-only audit retry."""
import hashlib
import json
import pickle
import subprocess
import sys
from pathlib import Path

CAMP=Path(__file__).resolve().parents[1]
OLMT=Path('/pscratch/sd/t/tianyihu/elm-olmt-efc')
sys.path.insert(0,str(OLMT))
import model_ELM  # noqa: F401; pickle registration

ROOT=Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc_efc_l3s3')
SITE='ABBY'
CASES=(f'{SITE}_ppe2_vertc_efc_l3s3_I1850CNPRDCTCBC',
       f'{SITE}_ppe2_vertc_efc_l3s3_I20TRCNPRDCTCBC')


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def need(ok,why):
    if not ok:raise ValueError(why)


def main():
    site_root=ROOT/SITE;manifest=site_root/'manifest'
    output=manifest/'prepared_identity.json'
    need(not output.exists(),'refusing existing prepared identity')
    failure=json.loads((manifest/'preparation_failure.json').read_text())
    need(not failure['accepted'] and 'check_06d_prepared.py' in failure['error'],
         'original preparation did not fail only at the independent prepared audit')
    audit_path=manifest/'prepared_validation.json'
    audit=json.loads(audit_path.read_text())
    need(audit['accepted'] and audit['site']==SITE and len(audit['cases'])==2,
         'corrected independent prepared audit has not passed both cases')
    authority_path=ROOT/'manifest/authority_preflight.json'
    authority=json.loads(authority_path.read_text())
    need(authority['accepted'],'accepted full source/forcing preflight missing')
    cfg=site_root/'config'/f'{SITE}_ppe2_vertc_efc_l3s3.cfg'
    need(sha(cfg)==audit['config_sha256']==
         sha(CAMP/'configs'/cfg.name),'executed site config changed')
    source=manifest/'source_before.json'
    need(json.loads(source.read_text())['site']==SITE,'original source snapshot missing')
    retained=json.loads((manifest/'slurm_log_retention.json').read_text())['scripts']
    need(len(retained)==2,'both retained Slurm scripts missing')
    pickles={}
    for case in CASES:
        casedir=ROOT/'cases'/SITE/case
        prepared=casedir/(case+'.pkl')
        active=OLMT/'pklfiles'/(case+'.pkl')
        archive=manifest/(case+'.full_prepared.pkl')
        digest=sha(prepared)
        need(digest==sha(active)==sha(archive),case+' full pickle bytes changed')
        with prepared.open('rb') as stream:obj=pickle.load(stream)
        need(obj.selected_members==list(range(1,1025)) and
             obj.samples.shape==(18,1024),case+' full population changed')
        pickles[case]={'case':str(prepared),'active':str(active),
                       'archive':str(archive),'sha256':digest}
        script=casedir/'case.submit_ensemble'
        need(any(x['script']==str(script) and x['submitted_sha256']==sha(script)
                 for x in retained),case+' retained launcher changed')
    result={'accepted':True,'site':SITE,'authority_preflight':str(authority_path),
            'authority_preflight_sha256':sha(authority_path),
            'executed_config':str(cfg),'executed_config_sha256':sha(cfg),
            'source_before':str(source),'source_before_sha256':sha(source),
            'command':['/global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python',
                       'elm_olmt_Tianyi.py','--config',str(cfg),'--prepare-only'],
            'original_preparation_job_id':62717185,
            'original_preparation_failure':str(manifest/'preparation_failure.json'),
            'corrected_audit_job_id':62720018,
            'olmt_revision':subprocess.check_output(
                ['git','-C',str(OLMT),'rev-parse','HEAD'],text=True).strip(),
            'campaign_preparation_helper_commit':'b18464aae786b48f9d65d26bd197a98d723ebf02',
            'campaign_corrected_audit_commit':'5592affa4822fbe9d66639a569fd5387a92b0e9a',
            'code_sha256':{str(path):sha(path) for path in
                (OLMT/'elm_olmt_Tianyi.py',OLMT/'model_ELM/ensemble.py',
                 OLMT/'model_ELM/set_histvars.py',OLMT/'manage_ensemble.py')},
            'retained_scripts':retained,'full_prepared_pickles':pickles,
            'prepared_audit':str(audit_path),'prepared_audit_sha256':sha(audit_path),
            'executable_sha256':audit['executable_sha256']}
    output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'accepted':True,'site':SITE,'prepared_identity':str(output),
                      'executable_sha256':result['executable_sha256']}))


if __name__=='__main__':main()
