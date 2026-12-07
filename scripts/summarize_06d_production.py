#!/usr/bin/env python3
"""Publish four-site 06D acceptance only after full member, C/N and source gates."""
import hashlib
import json
from pathlib import Path

from validate_06d_efc import COMPACT_SHA, ROOT_SHA, MATRIX_SHA, PARAM_SHA, PILOT_SHA, PPE, CAMP, SITES

ROOT=Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc_efc_l3s3')


def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def need(ok,why):
    if not ok:raise ValueError(why)


def main():
    target=ROOT/'manifest/production_summary.json'
    need(not target.exists(),'refusing existing four-site accepted summary')
    compact=CAMP/'log/06c3c_forcing_summary.json'
    need(sha(compact)==COMPACT_SHA,'accepted compact forcing summary changed')
    accepted_forcing=json.loads(compact.read_text())
    need(sha(Path(accepted_forcing['operational_attempt'])/'forcing_summary.json')==ROOT_SHA,
         'accepted forcing root summary changed')
    need(sha(CAMP/'log/06c4_pilot_validation.json')==PILOT_SHA,'accepted 06C4 pilot changed')
    need(sha(PPE/'params/sobol18_1024.txt')==MATRIX_SHA and
         sha(PPE/'params/NEON_ppe2_vertc_parmfile')==PARAM_SHA,
         'original PPE2 parameter design changed')
    site_rows=[];members=0;annual=0;historical_years=0;historical_products=0;historical_hours=0
    for site in SITES:
        root=ROOT/site;manifest=root/'manifest'
        validation=manifest/'full_validation/validation_summary.json'
        cn=manifest/'cn_summary.json'
        before=manifest/'source_before.json';after=manifest/'source_after.json'
        prepared=manifest/'prepared_identity.json'
        for path in (validation,cn,before,after,prepared):need(path.is_file(),site+' missing gate '+str(path))
        v=json.loads(validation.read_text());c=json.loads(cn.read_text());a=json.loads(after.read_text())
        p=json.loads(prepared.read_text())
        need(v['accepted'] and v['mode']=='full' and v['site']==site and
             v['declared_members']==v['accepted_members']==1024 and not v['failures'],
             site+' independent full population not accepted')
        need(c['accepted'] and c['site']==site and c['members']==1024 and
             c['inventory_sha256']==v['inventory_sha256'] and
             sha(c['output'])==c['output_sha256'],site+' compatible C/N gate failed')
        need(a['matches_before'] and a['site']==site and
             {k:x for k,x in a.items() if k not in ('matches_before','protected_roots')} ==
             {k:x for k,x in json.loads(before.read_text()).items() if k not in ('matches_before','protected_roots')},
             site+' protected original/forcing authority changed')
        need(p['accepted'] and p['site']==site and
             sha(p['executed_config'])==p['executed_config_sha256'],
             site+' prepared case identity changed')
        inventory=Path(v['inventory'])
        need(sha(inventory)==v['inventory_sha256'],site+' member inventory changed')
        years=int(v['historical_end_exclusive'][:4])-int(v['historical_start'][:4])
        need(years>0,site+' historical duration invalid')
        records=0
        with inventory.open() as stream:
            for line in stream:
                record=json.loads(line);records+=1
                n=records;mid=f'g{n:05d}'
                need(record['accepted'] and record['site']==site and
                     record['member_id']==mid and record['sample_row']==n,
                     site+' member order/acceptance incomplete: '+mid)
                need(record['annual_h0']['intervals']==50 and
                     record['annual_h0']['start']==v['spinup_start'] and
                     record['annual_h0']['end_exclusive']==v['spinup_end_exclusive'],
                     site+' spinup annual interval mismatch: '+mid)
                products=record['historical_products']
                need(len(products)==37 and
                     all(x['physical_hours']==years*365*24 and Path(x['path']).is_file()
                         for x in products.values()),
                     site+' historical product duration/path mismatch: '+mid)
                need(record['final_terminal']['elm.r_sha256']==sha(record['final_terminal']['elm.r']),
                     site+' final terminal restart changed: '+mid)
                historical_hours += years*365*24
        need(records==1024,site+' full validated inventory count differs')
        members+=records;annual+=records*50;historical_years+=records*years
        historical_products+=records*37
        site_rows.append({'site':site,'accepted_members':records,'historical_years_per_member':years,
            'validation_summary':str(validation),'validation_summary_sha256':sha(validation),
            'inventory':str(inventory),'inventory_sha256':v['inventory_sha256'],
            'cn_summary':str(cn),'cn_summary_sha256':sha(cn),
            'cn_output':c['output'],'cn_output_sha256':c['output_sha256'],
            'source_before_sha256':sha(before),'source_after_sha256':sha(after),
            'prepared_identity_sha256':sha(prepared),
            'source_manifest_sha256':v['source_manifest_sha256'],
            'forcing_manifest_sha256':v['forcing_manifest_sha256']})
    need(members==4096 and annual==204800 and historical_products==4096*37,
         'four-site declared population/count mismatch')
    result={'accepted':True,'phase':'06D','production_root':str(ROOT),
        'site_count':len(site_rows),'accepted_members':members,'accepted_member_stage_runs':members*2,
        'spinup_member_years':annual,'spinup_annual_intervals':annual,
        'historical_member_years':historical_years,
        'total_member_years':annual+historical_years,
        'historical_per_variable_products':historical_products,
        'historical_physical_member_hours':historical_hours,
        'sites':site_rows,'accepted_forcing_compact_sha256':COMPACT_SHA,
        'accepted_forcing_root_sha256':ROOT_SHA,'accepted_pilot_sha256':PILOT_SHA,
        'original_parameter_matrix_sha256':MATRIX_SHA,
        'original_parameter_list_sha256':PARAM_SHA}
    tmp=target.with_suffix('.json.tmp');need(not tmp.exists(),'refusing existing summary temp')
    tmp.write_text(json.dumps(result,indent=2)+'\n');tmp.replace(target)
    print(json.dumps({'accepted':True,'members':members,'member_stage_runs':members*2,
                      'annual_intervals':annual,'historical_products':historical_products,
                      'summary_sha256':sha(target)}))


if __name__=='__main__':main()
