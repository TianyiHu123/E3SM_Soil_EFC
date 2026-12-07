#!/usr/bin/env python3
"""Independent, fail-closed 06D site member audit. Run on a shared compute allocation."""
import argparse
import configparser
import csv
import hashlib
import json
import pickle
import re
import sys
import traceback
from pathlib import Path

import numpy as np
from netCDF4 import Dataset

CAMP = Path(__file__).resolve().parents[1]
PPE = Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc')
OLMT = Path('/pscratch/sd/t/tianyihu/elm-olmt-efc')
sys.path[:0] = [str(CAMP/'scripts'), str(OLMT), str(PPE/'spinup_preprocessing/scripts')]
import model_ELM  # noqa: F401; pickle class registration
from manage_ensemble import require_completed_member
from model_ELM.efc_manifest import member_sidecar_text
import preprocess_spinup_cn as CN
import validate_06c1_abby_pilot as C1
import validate_06c4_efc_pilot as C4
from annual_06d import audit_annual_h0

COMPACT_SHA = '0aaa99394e263c2111542a7e321cad0e1ae3c8caf8280a43f2e08180477df7e1'
ROOT_SHA = 'a5216ec303eb1011605edb9e9314cb8c00f1f089cbb07a130c8e65fb114cdb4a'
MATRIX_SHA = 'fc5524902e98b801f5130147779eb38f44695143b1f30e10555e7a8156905b23'
PARAM_SHA = '77faf93901e6cb0d7a8d8f31ed161161d573ac26f12515b36e61f979ecea87bf'
PILOT_SHA = 'fe7896d8c49adfecba45018085c5c1edbefd24df449194bee6ba399aeeab2aa5'
SITES = ('ABBY', 'JERC', 'OSBS', 'SOAP')


def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def need(test, message):
    if not test:
        raise ValueError(message)


def declared_schedule(cfg, site, forcing_summary, native_summary):
    """Resolve expected dates from independent accepted authorities and config."""
    f = next((x for x in forcing_summary['sites'] if x['site'] == site), None)
    n = next((x for x in native_summary['sites'] if x['site'] == site), None)
    need(f is not None and n is not None, site + ' missing accepted site authority')
    need(f['members'] == n['members'] == 1024, site + ' incomplete accepted population')
    runs = cfg['run_lengths']; ext = cfg['external_initialization']
    spin_year = int(ext['refdate'][:4]); final_years = int(runs['nyears_final'])
    hist_year = int(runs['trans_startyear']); hist_years = int(runs['nyears_trans'])
    s = f['schedule']
    need(int(runs['nyears_ad']) == 0 and final_years == 50 and int(runs['nyear_spinup_cycle']) == 5,
         site + ' final duration differs from 06D design')
    need(s['spinup_start'] == f'{spin_year:04d}-01-01' and
         s['spinup_end'] == f'{spin_year+final_years-1:04d}-12-31',
         site + ' spinup schedule differs from accepted forcing')
    need(s['historical_start'] == f'{hist_year:04d}-01-01' and
         s['historical_end'] == f'{hist_year+hist_years-1:04d}-12-31' and
         int(s['historical_days']) == hist_years * 365,
         site + ' historical duration differs from accepted forcing')
    need(n['stage_schedule']['historical_start'] == f'{hist_year:04d}-01-01' and
         n['stage_schedule']['historical_end'] == f'{hist_year+hist_years:04d}-01-01',
         site + ' historical duration differs from accepted native')
    return {'spinup_start_year': spin_year, 'spinup_years': final_years,
            'historical_start_year': hist_year, 'historical_years': hist_years,
            'spinup_terminal_year': spin_year+final_years,
            'historical_terminal_year': hist_year+hist_years,
            'forcing_summary': f, 'native_summary': n}


def cn_reconstruction(restart, history, site):
    depths = CN.load_zsoi(history)
    need(depths.shape==(CN.NLEVGRND,) and np.isfinite(depths).all() and
         np.all(np.diff(depths)>0), f'{history} invalid native depth geometry')
    dz, zi = CN.elm_thickness(depths)
    depth = CN.load_neon_table(CN.NEON_CSV)[site]['effectiveDepth_m']
    with Dataset(restart) as nc:
        col = CN.select_soil_column(nc)
        def sum_pools(names):
            values = []
            for name in names:
                a = CN._clean(np.ma.filled(nc[name][col, :], np.nan)).astype(float)
                need(a.shape == (CN.NLEVGRND,) and np.isfinite(a).all(),
                     f'{restart} masked/nonfinite {name} active column')
                values.append(a)
            return np.sum(values, axis=0)
        carbon = sum_pools(CN.C_POOLS)
        nitrogen = sum_pools(CN.N_POOLS)
        native = float(CN._clean(np.ma.filled(nc['totsomc'][col], np.nan)))
    full_c = CN.integrate_full(carbon, dz); full_n = CN.integrate_full(nitrogen, dz)
    rel = abs(full_c-native)/abs(native) if native else (0 if full_c == 0 else float('inf'))
    need(np.isfinite([full_c,full_n,native,rel]).all() and min(full_c,full_n,native) >= 0
         and rel <= CN.REL_TOL, f'{restart} C/N terminal reconstruction failed')
    return {'column': int(col), 'full_C_gC_m2': float(full_c), 'full_N_gN_m2': float(full_n),
            'restart_totsomc_gC_m2': native, 'C_relative_difference': float(rel),
            'NEON_effective_depth_m': float(depth),
            'NEON_C_gC_m2': float(CN.integrate_to_depth(carbon,dz,zi,depth)),
            'NEON_N_gN_m2': float(CN.integrate_to_depth(nitrogen,dz,zi,depth)),
            'levgrnd_m': depths.tolist()}


def terminal_set(run, case, year):
    stamp = f'{year:04d}-01-01-00000'
    files = {k: run/f'{case}.{k}.{stamp}.{ext}' for k, ext in
             (('elm.r','nc'), ('cpl.r','nc'), ('datm.rs1','bin'))}
    for kind, path in files.items():
        need(path.is_file() and path.stat().st_size > 0, f'{kind} missing/empty: {path}')
        if kind != 'datm.rs1':
            with Dataset(path) as nc:
                need(bool(nc.dimensions), f'unreadable {kind}: {path}')
    lnd=(run/'rpointer.lnd').read_text().strip()
    drv=(run/'rpointer.drv').read_text().strip()
    atm=[line.strip() for line in (run/'rpointer.atm').read_text().splitlines()]
    need(lnd=='./'+files['elm.r'].name and drv==files['cpl.r'].name and
         len(atm)==2 and atm[1]==files['datm.rs1'].name,
         f'{run} terminal pointers do not target exact same-case component files')
    land=C4.terminal(files['elm.r'])
    from validate_06c2_production import check_completed_log_and_launcher
    check_completed_log_and_launcher(run, case, f'{year:04d}')
    return {**{kind: str(path) for kind, path in files.items()},
            'elm.r_sha256':land['sha256']}


def check_member(site, n, root, cfg, schedule, matrix, entries, forcing, final_case, hist_case,
                 final_pkl, hist_pkl, variables, native_schema, mode, rate_members):
    mid = f'g{n:05d}'; source_case = cfg['external_initialization']['refcase']
    source = PPE/site/'UQ'/source_case/mid
    final = root/site/'UQ'/final_case/mid
    historical = root/site/'UQ'/hist_case/mid
    record = {'site': site, 'member_id': mid, 'sample_row': n, 'source_checkpoint_dir': str(source),
              'spinup_run_dir': str(final), 'historical_run_dir': str(historical), 'accepted': False}
    try:
        need(final.is_dir(), 'missing final member directory: ' + str(final))
        require_completed_member(final_pkl, n)
        row = forcing[mid]
        need(row['site'] == site and row['member_id'] == mid and int(row['sample_row']) == n,
             mid + ' wrong forcing site/member/sample row')
        for kind, ext in (('elm.r','nc'), ('cpl.r','nc'), ('datm.rs1','bin'),
                          ('elm.rh0','nc'), ('elm.rh1','nc')):
            name = f'{source_case}.{kind}.0201-01-01-00000.{ext}'
            a,b=source/name,final/name
            need(a.is_file() and b.is_file() and a.stat().st_size > 0 and
                 a.stat().st_size == b.stat().st_size, f'{mid} original branch component missing/mismatch: {name}')
        need(C1.effective(final/'lnd_in','nrevsn').strip("'\"") ==
             f'{source_case}.elm.r.0201-01-01-00000.nc', mid+' original nrevsn mismatch')
        need(C1.effective(final/'drv_in','start_type') == '"branch"', mid+' final not branch')
        need(C1.effective(final/'lnd_in','dtime') == '3600' and
             C1.effective(final/'lnd_in','spinup_state') == '0', mid+' final land clock/state mismatch')
        need(C1.effective(final/'lnd_in','hist_nhtfrq') == '-8760' and
             C1.effective(final/'lnd_in','hist_mfilt') == '1', mid+' annual-only effective tape mismatch')
        need(not list(final.glob(final_case+'.elm.h1.*.nc')) and
             not any((final/(v+'.nc')).exists() for v in variables),
             mid+' unexpected spinup h1 or per-variable diagnostic')
        for stage, run in (('spinup',final),):
            need((run/'efc_lignin.nml').read_text() ==
                 member_sidecar_text(row[stage+'_efc_lignin_file']), mid+' spinup EFC sidecar mismatch')
            need(sha(row[stage+'_efc_lignin_file']) == row[stage+'_sha256'],
                 mid+' accepted spinup forcing hash mismatch')
            reader=(run/'efc_reader.log').read_text()
            need('EFC lignin forcing ENABLED' in reader and 'EFC coverage OK' in reader and
                 re.search(r'records=\s*'+str(schedule['spinup_years']*365)+r'\s+layers=\s*10',reader) and
                 re.search(r'segment \[\s*'+str(schedule['spinup_start_year']*10000+101)+
                           r'\s*\.\.\s*'+str((schedule['spinup_terminal_year']-1)*10000+1231),reader),
                 mid+' spinup EFC reader/coverage/geometry/date evidence missing')
        s_year=schedule['spinup_start_year']; s_end=schedule['spinup_terminal_year']
        checkpoints={}
        for year in range(s_year+5,s_end+1,5):
            stamp=f'{year:04d}-01-01-00000'
            paths=[final/f'{final_case}.{kind}.{stamp}.{ext}' for kind,ext in
                   (('elm.r','nc'),('cpl.r','nc'),('datm.rs1','bin'))]
            need(all(p.is_file() and p.stat().st_size > 0 for p in paths),
                 mid+' missing five-year checkpoint '+stamp)
            checkpoints[f'{year:04d}']=[str(p) for p in paths]
        final_terminal=terminal_set(final,final_case,s_end)
        annual=audit_annual_h0(final,final_case,s_year,schedule['spinup_years'])
        param_final=final/f'clm_params_{n:05d}.nc'
        pfinal=C1.check_parameters(param_final,n,entries,matrix)
        h0=sorted(final.glob(final_case+'.elm.h0.*.nc'))[0]
        cn=cn_reconstruction(Path(final_terminal['elm.r']),h0,site)
        record.update({'source_checkpoint': str(source), 'final_terminal': final_terminal,
                       'five_year_checkpoints': checkpoints, 'annual_h0': annual,
                       'parameters_spinup': pfinal, 'terminal_cn': cn,
                       'forcing_spinup': {k:row[k] for k in
                          ('spinup_efc_lignin_file','spinup_sha256','reference_sha256')}})
        if mode == 'full':
            need(historical.is_dir(), 'missing historical member directory: '+str(historical))
            require_completed_member(hist_pkl,n)
            need(C1.effective(historical/'drv_in','start_type') == '"startup"', mid+' historical not startup')
            need(str(final_terminal['elm.r']) in C1.effective(historical/'lnd_in','finidat'),
                 mid+' historical finidat not same-member new 0251 state')
            need(C1.effective(historical/'lnd_in','dtime') == '3600', mid+' historical dtime mismatch')
            need((historical/'efc_lignin.nml').read_text() ==
                 member_sidecar_text(row['historical_efc_lignin_file']), mid+' historical EFC sidecar mismatch')
            need(sha(row['historical_efc_lignin_file']) == row['historical_sha256'],
                 mid+' accepted historical forcing hash mismatch')
            reader=(historical/'efc_reader.log').read_text()
            need('EFC lignin forcing ENABLED' in reader and 'EFC coverage OK' in reader and
                 re.search(r'records=\s*'+str(schedule['historical_years']*365)+r'\s+layers=\s*10',reader) and
                 re.search(r'segment \[\s*'+str(schedule['historical_start_year']*10000+101)+
                           r'\s*\.\.\s*'+str((schedule['historical_terminal_year']-1)*10000+1231),reader),
                 mid+' historical EFC reader/coverage/geometry/date evidence missing')
            hyear=schedule['historical_start_year']; hend=schedule['historical_terminal_year']
            hist_terminal=terminal_set(historical,hist_case,hend)
            phist=C1.check_parameters(historical/f'clm_params_{n:05d}.nc',n,entries,matrix)
            need(pfinal['sha256']==phist['sha256'], mid+' stage parameter-file identity differs')
            products={}
            for var in variables:
                path=historical/(var+'.nc')
                rec,_=C1.audit_product(path,var,hyear,hend-1,
                         full_depth=var in ('TSOI','H2OSOI'),
                         read_values=var in ('GPP','SR','NPP','TSOI','H2OSOI'))
                with Dataset(path) as nc:
                    field=nc[var]; ref=native_schema[var]
                    need((field.dimensions,str(field.dtype),getattr(field,'units',None),
                          getattr(field,'cell_methods',None)) == ref['field'],
                         mid+' historical native schema differs: '+var)
                    for axis, values in ref['axes'].items():
                        need(axis in nc.variables and np.array_equal(nc[axis][:],values),
                             mid+' historical native axis differs: '+var+'/'+axis)
                if var in ('GPP','SR'):
                    need(rec['min'] >= -1e-10, mid+' negative '+var)
                if var=='TSOI':need(180 <= rec['min'] <= rec['max'] <= 350,mid+' TSOI range')
                if var=='H2OSOI':need(0 <= rec['min'] <= rec['max'] <= 1,mid+' H2OSOI range')
                products[var]={'path':str(path),'physical_hours':rec['physical_hours'],
                               'shape':rec['variable_shape'],'units':rec['variable_units']}
            record.update({'historical_terminal':hist_terminal,'parameters_historical':phist,
                           'historical_products':products,
                           'forcing_historical': {k:row[k] for k in
                             ('historical_efc_lignin_file','historical_sha256','reference_sha256')}})
            if n in rate_members:
                record['historical_rate']=C4.rate_check(historical,'historical',hist_case,row,
                    historical/f'clm_params_{n:05d}.nc',hyear,hend-1)
        record['accepted']=True
    except Exception as error:
        record['error']=f'{type(error).__name__}: {error}'
    return record


def verify_csv_population(rows, site):
    need(len(rows)==1024, site+' forcing CSV incomplete population')
    for i,row in enumerate(rows,1):
        mid=f'g{i:05d}'
        need(row['site']==site and row['member_id']==mid and int(row['sample_row'])==i,
             site+' forcing CSV wrong site/member/sample row or order: '+mid)


def verify_pickle(case, stage, matrix, forcing_sha, site):
    need(case.nsamples==1024 and case.samples.shape==(18,1024) and
         np.array_equal(case.samples,matrix.T) and
         case.selected_members==list(range(1,1025)) and
         case.per_variable_only and case.efc_stage==stage and
         case.efc_manifest_sha256==forcing_sha,
         site+' full prepared '+stage+' pickle identity mismatch')


def load_native_schema(site, variables):
    root=PPE/site/'UQ'/(site+'_ppe2_vertc_I20TRCNPRDCTCBC')/'g00237'
    result={}
    for var in variables:
        with Dataset(root/(var+'.nc')) as nc:
            field=nc[var]
            axes={axis:np.asarray(nc[axis][:]) for axis in ('levgrnd','levdcmp')
                  if axis in field.dimensions}
            result[var]={'field':(field.dimensions,str(field.dtype),getattr(field,'units',None),
                                  getattr(field,'cell_methods',None)), 'axes':axes}
    return result


def run(args):
    site=args.site; root=args.root; cfg=configparser.ConfigParser(interpolation=None)
    need(cfg.read(args.config), 'config missing: '+str(args.config))
    need(cfg['simulation']['sites']==site,site+' config site mismatch')
    need(sha(CAMP/'log/06c4_pilot_validation.json')==PILOT_SHA,'accepted 06C4 pilot summary changed')
    need(sha(CAMP/'log/06c3c_forcing_summary.json')==COMPACT_SHA,
         'accepted compact forcing summary changed')
    forcing_summary=json.loads((CAMP/'log/06c3c_forcing_summary.json').read_text())
    need(sha(Path(forcing_summary['operational_attempt'])/'forcing_summary.json')==ROOT_SHA,
         'accepted root forcing summary changed')
    native_summary=json.loads((CAMP/'log/06c2_completion_summary.json').read_text())
    schedule=declared_schedule(cfg,site,forcing_summary,native_summary)
    f=schedule['forcing_summary']; native_site=schedule['native_summary']
    need(sha(native_site['manifest'])==native_site['manifest_sha256'],'original source manifest changed')
    need(sha(f['forcing_members_csv'])==f['forcing_members_csv_sha256']==
         cfg['efc']['member_manifest_sha256'],'accepted forcing member manifest changed')
    need(sha(PPE/'params/sobol18_1024.txt')==MATRIX_SHA,'original sample matrix changed')
    need(sha(PPE/'params/NEON_ppe2_vertc_parmfile')==PARAM_SHA,'original parameter list changed')
    matrix=np.loadtxt(PPE/'params/sobol18_1024.txt')
    need(matrix.shape==(1024,18) and np.isfinite(matrix).all(),'original sample matrix shape/value mismatch')
    entries=[line.split()[:2] for line in (PPE/'params/NEON_ppe2_vertc_parmfile').read_text().splitlines()
             if line.strip() and not line.lstrip().startswith('#')]
    need(len(entries)==18,'original parameter order/count mismatch')
    with Path(f['forcing_members_csv']).open() as stream:
        rows=list(csv.DictReader(stream))
    verify_csv_population(rows,site)
    forcing={row['member_id']:row for row in rows}
    with Path(native_site['manifest']).open() as stream:
        source_rows=list(csv.DictReader(stream))
    need(len(source_rows)==1024,'original source CSV incomplete population')
    for i,row in enumerate(source_rows,1):
        mid=f'g{i:05d}'
        need(row['member_id']==mid and row['refcase']==cfg['external_initialization']['refcase']
             and row['refdate']==cfg['external_initialization']['refdate'] and
             row['restart_dir']==str(PPE/site/'UQ'/row['refcase']/mid),
             site+' original source CSV member/order/stage mismatch: '+mid)
    variables=[v.strip() for v in cfg['postprocessing']['variables'].split(',') if v.strip()]
    need(len(variables)==37 and len(set(variables))==37,'historical 37-variable contract changed')
    stem=cfg['simulation']['case_names']+'_'
    final_case=stem+'I1850CNPRDCTCBC';hist_case=stem+'I20TRCNPRDCTCBC'
    def pkl(case):
        path=root/'cases'/site/case/(case+'.pkl')
        with path.open('rb') as f:return pickle.load(f)
    final_pkl=pkl(final_case);hist_pkl=pkl(hist_case)
    for case,stage in ((final_pkl,'spinup'),(hist_pkl,'historical')):
        verify_pickle(case,stage,matrix,f['forcing_members_csv_sha256'],site)
    need(final_pkl.spinup_annual_only and final_pkl.postproc_vars==[] and
         hist_pkl.postproc_vars==variables,site+' stage diagnostics contract mismatch')
    if args.mode=='full':
        for case_name,stage in ((final_case,'spinup'),(hist_case,'historical')):
            active=OLMT/'pklfiles'/(case_name+'.pkl')
            with active.open('rb') as stream:completed=pickle.load(stream)
            verify_pickle(completed,stage,matrix,f['forcing_members_csv_sha256'],site)
            need(completed.output_member_ids==[f'g{x:05d}' for x in range(1,1025)] and
                 completed.output_sample_rows==list(range(1,1025)) and not completed.output,
                 site+' '+stage+' completed pickle labels/rows/aggregate state mismatch')
        members=list(range(1,1025))
    else:
        members=[int(x) for x in args.members.split(',') if x]
        need(members and len(set(members))==len(members) and
             all(1<=x<=1024 for x in members), 'invalid readiness member IDs')
        active=OLMT/'pklfiles'/(final_case+'.pkl')
        with active.open('rb') as stream:completed=pickle.load(stream)
        need(completed.selected_members==members and
             completed.output_member_ids==[f'g{x:05d}' for x in members] and
             completed.output_sample_rows==members and not completed.output,
             site+' readiness pickle output IDs/rows or aggregate state mismatch')
    rates={int(x) for x in args.rate_members.split(',') if x}
    if args.mode=='full':need(len(rates)>=2 and rates<=set(members),'rate sample missing/invalid')
    schema=load_native_schema(site,variables) if args.mode=='full' else {}
    inventory=args.output_dir/'validated_members.jsonl'
    failures=[];accepted=0
    with inventory.open('x') as stream:
        for n in members:
            record=check_member(site,n,root,cfg,schedule,matrix,entries,forcing,final_case,hist_case,
                                final_pkl,hist_pkl,variables,schema,args.mode,rates)
            stream.write(json.dumps(record,sort_keys=True)+'\n')
            if record['accepted']:accepted+=1
            else:failures.append({'member_id':record['member_id'],'error':record['error']})
            if n%64==0:stream.flush();print(site,args.mode,n,accepted,len(failures),flush=True)
    result={'phase':'06D','site':site,'mode':args.mode,'accepted':not failures and accepted==len(members),
            'declared_members':len(members),'accepted_members':accepted,'failures':failures,
            'inventory':str(inventory),'inventory_sha256':sha(inventory),
            'config':str(args.config),'config_sha256':sha(args.config),
            'source_manifest_sha256':native_site['manifest_sha256'],
            'forcing_manifest_sha256':f['forcing_members_csv_sha256'],
            'spinup_start':f'{schedule["spinup_start_year"]:04d}-01-01',
            'spinup_end_exclusive':f'{schedule["spinup_terminal_year"]:04d}-01-01',
            'historical_start':f'{schedule["historical_start_year"]:04d}-01-01',
            'historical_end_exclusive':f'{schedule["historical_terminal_year"]:04d}-01-01',
            'rate_members':[f'g{x:05d}' for x in sorted(rates)]}
    (args.output_dir/'validation_summary.json').write_text(json.dumps(result,indent=2)+'\n')
    if not result['accepted']:
        raise SystemExit(1)
    return result


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--site',choices=SITES,required=True)
    parser.add_argument('--config',type=Path,required=True)
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--mode',choices=('readiness','full'),required=True)
    parser.add_argument('--members',default='')
    parser.add_argument('--rate-members',default='')
    parser.add_argument('--output-dir',type=Path,required=True)
    args=parser.parse_args()
    args.output_dir.mkdir(parents=True,exist_ok=False)
    try:
        result=run(args)
        print(json.dumps({'site':args.site,'mode':args.mode,'accepted':result['accepted'],
                          'accepted_members':result['accepted_members']}))
    except BaseException as error:
        if not (args.output_dir/'validation_summary.json').exists():
            (args.output_dir/'validation_failure.json').write_text(json.dumps({
                'site':args.site,'mode':args.mode,'accepted':False,
                'error':f'{type(error).__name__}: {error}',
                'traceback':traceback.format_exc()},indent=2)+'\n')
        raise


if __name__=='__main__':main()
