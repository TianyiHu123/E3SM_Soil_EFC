#!/usr/bin/env python3
"""Read-only four-site 06C4 source/forcing and configuration preflight."""
import argparse
import configparser
import hashlib
import json
import sys
from pathlib import Path

CAMP=Path(__file__).resolve().parents[1]
SITES=('ABBY','JERC','OSBS','SOAP')
COMPACT_SHA='0aaa99394e263c2111542a7e321cad0e1ae3c8caf8280a43f2e08180477df7e1'
ROOT_SHA='a5216ec303eb1011605edb9e9314cb8c00f1f089cbb07a130c8e65fb114cdb4a'
MATRIX_SHA='fc5524902e98b801f5130147779eb38f44695143b1f30e10555e7a8156905b23'
PARAM_SHA='77faf93901e6cb0d7a8d8f31ed161161d573ac26f12515b36e61f979ecea87bf'


def digest(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for block in iter(lambda:f.read(1<<20),b''):h.update(block)
    return h.hexdigest()


def need(ok,message):
    if not ok:raise ValueError(message)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--olmt',required=True,type=Path)
    parser.add_argument('--members',default='g00001,g00421')
    args=parser.parse_args()
    sys.path.insert(0,str(args.olmt))
    from model_ELM.branch_ensemble import load_branch_manifest
    from model_ELM.efc_manifest import load_efc_manifest
    compact=CAMP/'log/06c3c_forcing_summary.json'
    need(digest(compact)==COMPACT_SHA,'accepted compact summary changed')
    summary=json.loads(compact.read_text())
    root=Path(summary['operational_attempt'])
    need(digest(root/'forcing_summary.json')==ROOT_SHA,'accepted forcing root summary changed')
    native=json.loads((CAMP/'log/06c2_completion_summary.json').read_text())
    need(len(summary['sites'])==len(native['sites'])==4,'site population mismatch')
    ppe=Path(native['original_root'])
    need(digest(ppe/'params/sobol18_1024.txt')==MATRIX_SHA,'original matrix changed')
    need(digest(ppe/'params/NEON_ppe2_vertc_parmfile')==PARAM_SHA,'original parameter list changed')
    chosen=[int(mid[1:]) for mid in args.members.split(',')]
    result=[]
    for site,s,n in zip(SITES,summary['sites'],native['sites']):
        need(s['site']==n['site']==site and s['members']==n['members']==1024,'site/native population mismatch')
        cfg=configparser.ConfigParser(interpolation=None);cfg.read(CAMP/'configs'/f'{site}_ppe2_vertc_efc_l3s3.example.cfg')
        sec=cfg['external_initialization'];efc=cfg['efc'];runs=cfg['run_lengths']
        need(digest(n['manifest'])==n['manifest_sha256'],'original checkpoint manifest changed')
        need(digest(s['forcing_members_csv'])==s['forcing_members_csv_sha256']==efc['member_manifest_sha256'],
             'forcing member manifest changed')
        for key,hashkey in (('forcing_index','forcing_index_sha256'),
                            ('reference_copy','reference_sha256'),
                            ('validation_summary','validation_summary_sha256')):
            need(digest(s[key])==s[hashkey],f'{site} {key} changed')
        need(digest(n['config'])==n['config_sha256'],'native site config changed')
        nativecfg=configparser.ConfigParser(interpolation=None);nativecfg.read(n['config'])
        for section,keys in (('simulation',('metdir','mettype','sites','res','use_cpl_bypass')),
                             ('biogeochemistry',('nutrients','nutrient_comp','soil_decomp','use_fates')),
                             ('case_options',('domainfile','surffile','flanduse_timeseries',
                                              'paramfile','use_nofire','use_vertsoilc'))):
            for key in keys:
                need(cfg[section].get(key)==nativecfg[section].get(key),
                     f'{site} static scientific input changed: {section}/{key}')
        need(runs['trans_startyear']==nativecfg['run_lengths']['trans_startyear'] and
             runs['nyears_trans']==nativecfg['run_lengths']['nyears_trans'],
             'historical config differs from accepted native site schedule')
        windows={'spinup':(s['schedule']['spinup_start'],s['schedule']['spinup_end']),
                 'historical':(s['schedule']['historical_start'],s['schedule']['historical_end'])}
        need(int(runs['nyears_final'])==50 and sec['refdate']==windows['spinup'][0] and
             int(runs['nyears_trans'])*365==s['schedule']['historical_days'],
             'EFC stage schedule differs from accepted forcing')
        branch=load_branch_manifest(n['manifest'],sec['refcase'],sec['refdate'],1024,chosen,
            source_root=sec['source_root'],site=site,require_complete=True)
        forcing=load_efc_manifest(efc['member_manifest'],efc['member_manifest_sha256'],
            efc['forcing_root'],site,1024,chosen,windows,require_complete=True)
        need(set(branch)==set(forcing),'original restart and forcing member population mismatch')
        need(cfg['case_options']['paramfile']==n['original_baseline_parameter_file'],
             'site baseline parameter file changed')
        result.append({'site':site,'members':len(forcing),'historical_start':windows['historical'][0],
            'historical_end':windows['historical'][1],'historical_days':s['schedule']['historical_days'],
            'source_manifest_sha256':n['manifest_sha256'],
            'forcing_manifest_sha256':s['forcing_members_csv_sha256'],
            'reference_sha256':s['reference_sha256'],
            'original_baseline_parameter_file':n['original_baseline_parameter_file'],
            'selected_checked':[f'g{x:05d}' for x in chosen]})
    print(json.dumps({'accepted':True,'sites':result,'original_matrix_sha256':MATRIX_SHA,
                      'original_parameter_list_sha256':PARAM_SHA,
                      'compact_summary_sha256':COMPACT_SHA,'root_summary_sha256':ROOT_SHA},indent=2))


if __name__=='__main__':main()
