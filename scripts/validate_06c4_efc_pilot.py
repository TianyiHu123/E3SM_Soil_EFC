#!/usr/bin/env python3
"""Read-only two-member 06C4 EFC runtime and dual-pool acceptance audit."""
import argparse
import configparser
import hashlib
import json
import pickle
import subprocess
import sys
from pathlib import Path

import numpy as np
from cftime import DatetimeNoLeap
from netCDF4 import Dataset,date2num,num2date

HERE=Path(__file__).resolve().parent
CAMP=HERE.parent
sys.path.insert(0,str(HERE))
sys.path.insert(0,'/pscratch/sd/t/tianyihu/elm-olmt-efc')
import validate_06c1_abby_pilot as C1  # noqa: E402
import efc_hist_lib as L  # noqa: E402
from manage_ensemble import require_completed_member  # noqa: E402
from model_ELM.efc_manifest import member_sidecar_text  # noqa: E402
sys.path.insert(0,'/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc/spinup_preprocessing/scripts')
import preprocess_spinup_cn as CN  # noqa: E402 - accepted PPE2 scientific stock operator

PPE=Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc')
SOURCE='ABBY_ppe2_vertc_I1850CNPRDCTCBC'
MEMBERS=(1,421)
REL_TOL=1e-5
ABS_FLOOR=1e-18
EFF_MULT_TOL=1e-6


def sha(path):
    with open(path,'rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def job(jobid):
    output=subprocess.run(['sacct','-j',str(jobid),
        '--format=JobID,State,ExitCode,Elapsed,Timelimit,AllocTRES,MaxRSS','-P'],
        capture_output=True,text=True,check=True).stdout.splitlines()
    for row in output[1:]:
        cells=row.split('|')
        if cells[0]==str(jobid):return dict(zip(output[0].split('|'),cells))
    raise ValueError('missing Slurm job '+str(jobid))


def model_steps(jobid):
    lines=subprocess.run(['sacct','-j',str(jobid),'--format=JobID,State,ExitCode','-P'],
        capture_output=True,text=True,check=True).stdout.splitlines()
    rows=[dict(zip(lines[0].split('|'),line.split('|'))) for line in lines[1:]
          if line.startswith(str(jobid)+'.') and not line.startswith(str(jobid)+'.batch')
          and not line.startswith(str(jobid)+'.extern')]
    if len(rows)<2 or any(r['State']!='COMPLETED' or r['ExitCode']!='0:0' for r in rows):
        raise ValueError('member model steps did not all complete 0:0: '+str(rows))
    return rows


def nml(path,key):return C1.effective(path,key)


def file_count(directory):
    return sum(1 for path in directory.rglob('*') if path.is_file() and not path.is_symlink())


def terminal(path):
    with Dataset(path) as nc:
        required=[f'soil{k}{e}_vr' for k in range(1,5) for e in ('c','n')]
        required += ['totsomc','sminn_vr']
        missing=[name for name in required if name not in nc.variables]
        if missing or len(nc.dimensions['levgrnd'])!=15:
            raise ValueError('terminal C/N geometry/schema mismatch: '+str(missing))
        for name in required:
            values=np.ma.filled(nc[name][:],np.nan)
            if not np.isfinite(values).all():raise ValueError('nonfinite '+name+' in '+str(path))
        return {'path':str(path),'sha256':sha(path),'levgrnd':15,
                'required_fields':required,'active_vegetated_column':CN.select_soil_column(nc)}


def terminal_cn_reconstruction(restart,history):
    """Apply the accepted PPE2 soil1–4, 10-layer, active-column operator."""
    z=CN.load_zsoi(history)
    dz,zi=CN.elm_thickness(z)
    neon_depth=CN.load_neon_table(CN.NEON_CSV)['ABBY']['effectiveDepth_m']
    with Dataset(restart) as nc:
        col=CN.select_soil_column(nc)
        carbon=sum((CN._clean(nc[name][col,:]) for name in CN.C_POOLS),
                   np.zeros(CN.NLEVGRND,dtype=float))
        nitrogen=sum((CN._clean(nc[name][col,:]) for name in CN.N_POOLS),
                     np.zeros(CN.NLEVGRND,dtype=float))
        native=float(CN._clean(nc['totsomc'][:])[col])
    full_c=CN.integrate_full(carbon,dz)
    full_n=CN.integrate_full(nitrogen,dz)
    rel=abs(full_c-native)/abs(native) if native else (0.0 if full_c==0 else float('inf'))
    if not np.isfinite([full_c,full_n,rel]).all() or full_c<0 or full_n<0 or rel>CN.REL_TOL:
        raise ValueError('terminal C/N stock reconstruction failed established PPE2 tolerance')
    return {'active_vegetated_column':col,'levgrnd_m':z.tolist(),
            'soil_layers_integrated':CN.NLEVDECOMP,'full_C_gC_m2':full_c,
            'full_N_gN_m2':full_n,'restart_totsomc_gC_m2':native,
            'C_relative_difference':rel,'C_tolerance':CN.REL_TOL,
            'neon_effective_depth_m':neon_depth,
            'neon_depth_C_gC_m2':CN.integrate_to_depth(carbon,dz,zi,neon_depth),
            'neon_depth_N_gN_m2':CN.integrate_to_depth(nitrogen,dz,zi,neon_depth)}


def annual_h0(run,case,start,years):
    files=sorted(run.glob(case+'.elm.h0.*.nc'))
    intervals=[]
    for path in files:
        with Dataset(path) as nc:
            if not {'TOTSOMC','TOTSOMN'}<=set(nc.variables):
                raise ValueError('annual C/N fields missing: '+str(path))
            for var in ('TOTSOMC','TOTSOMN'):
                values=np.ma.filled(nc[var][:],np.nan)
                if not np.isfinite(values).all() or np.min(values)<0:
                    raise ValueError('invalid annual '+var+': '+str(path))
            time=nc['time'];bounds=np.asarray(nc['time_bounds'][:],float)
            for low,high in bounds:
                if np.isclose(high-low,365,rtol=0,atol=1e-6):
                    intervals.append((float(low),float(high),time.units,time.calendar))
    intervals.sort()
    if len(intervals)!=years:raise ValueError(f'expected {years} annual intervals, got {len(intervals)}')
    first,last=intervals[0],intervals[-1]
    if (str(num2date(first[0],first[2],calendar=first[3]))[:10]!=f'{start:04d}-01-01' or
        str(num2date(last[1],last[2],calendar=last[3]))[:10]!=f'{start+years:04d}-01-01'):
        raise ValueError('annual h0 physical bounds mismatch')
    return {'intervals':years,'start':f'{start:04d}-01-01',
            'end_exclusive':f'{start+years:04d}-01-01','files':len(files)}


def hourly_array(path,var,start,end):
    with Dataset(path) as nc:
        bounds=C1.validate_hourly_product(nc,var,start,end)
        field=nc[var]
        if (getattr(field,'units',None)!=('1' if var=='O_SCALAR' else '1/s') or
            'time: mean' not in getattr(field,'cell_methods','')):
            raise ValueError('rate/O native units or hourly averaging changed: '+str(path))
        if 'levdcmp' not in field.dimensions or len(nc.dimensions['levdcmp'])!=15:
            raise ValueError('rate/O field lacks native 15-level geometry: '+str(path))
        if field.dimensions[-1]!='lndgrid' or len(nc.dimensions['lndgrid'])!=1:
            raise ValueError('rate/O field lacks one native gridcell: '+str(path))
        z=np.asarray(nc['levdcmp'][:10],float)
        if nc['levdcmp'].units!='m' or not np.all(np.diff(z)>0):
            raise ValueError('invalid soil depth axis')
        values=np.ma.filled(field[:, :10, 0],np.nan).astype(float)
        if not np.isfinite(values).all():raise ValueError('nonfinite '+var)
        return values,bounds,time_info(nc['time']),z


def time_info(time):return (time.units,time.calendar)


def rate_check(run,stage,case,row,param,start,end):
    k_l3,bounds,clock,z=hourly_array(run/'K_LITR3.nc','K_LITR3',start,end)
    k_s3,b_s3,c_s3,z_s3=hourly_array(run/'K_SOIL3.nc','K_SOIL3',start,end)
    oxygen,b_o,c_o,z_o=hourly_array(run/'O_SCALAR.nc','O_SCALAR',start,end)
    if (not np.allclose(bounds,b_s3,rtol=0,atol=1e-6) or
        not np.allclose(bounds,b_o,rtol=0,atol=1e-6) or
        clock!=c_s3 or clock!=c_o or not np.array_equal(z,z_s3) or not np.array_equal(z,z_o)):
        raise ValueError('rate/O hourly clocks or geometry differ')
    file=Path(row[stage+'_efc_lignin_file'])
    if sha(file)!=row[stage+'_sha256']:
        raise ValueError('accepted forcing changed: '+str(file))
    with Dataset(file) as nc:
        scalar=np.asarray(nc['efc_lignin_scalar'][:],float)
        if scalar.shape[1]!=10:raise ValueError('EFC active layer geometry changed')
    days=365*(end-start+1)
    if scalar.shape[0]!=days or len(bounds)!=days*24:
        raise ValueError('EFC physical duration mismatch')
    units,calendar=clock
    origin=date2num(DatetimeNoLeap(start,1,1),units,calendar=calendar)
    day_index=np.floor(bounds[:,0]-origin+1e-6).astype(int)
    expected_index=np.repeat(np.arange(days),24)
    if not np.array_equal(day_index,expected_index):
        raise ValueError('EFC file and physical hourly intervals do not align')
    dtime=float(nml(run/'lnd_in','dtime').split(',')[0])
    if not np.isclose(dtime,3600):raise ValueError('unexpected timestep seconds')
    params=L.read_cn_decomp_params(param)
    efold=params['decomp_depth_efolding']
    depth=np.exp(-z/efold)
    prescribed=scalar[day_index]
    results={}
    for field,actual,kday in (('K_LITR3',k_l3,params['k_l3']),
                              ('K_SOIL3',k_s3,params['k_s3'])):
        ksec=L.ksec(kday,dtime)
        predicted=ksec*prescribed*depth[None,:]*oxygen
        diff=np.abs(actual-predicted)
        worst=np.unravel_index(int(np.argmax(diff)),diff.shape)
        tol=max(REL_TOL*float(np.max(np.abs(actual))),ABS_FLOOR)
        denominator=ksec*depth[None,:]*oxygen
        valid=denominator>1e-25
        effective=np.abs(actual[valid]/np.broadcast_to(denominator,actual.shape)[valid]-prescribed[valid])
        effmax=float(np.max(effective)) if effective.size else 0.0
        worst_time=num2date(bounds[worst[0],0],units,calendar=calendar)
        results[field]={'k_day':kday,'ksec_s-1':float(ksec),'checked_layer_hours':int(diff.size),
            'max_abs_residual_s-1':float(np.max(diff)),'rate_magnitude_s-1':float(np.max(np.abs(actual))),
            'tolerance_s-1':tol,'max_effective_multiplier_residual':effmax,
            'zero_EFC_layer_hours':int(np.sum(prescribed==0)),
            'zero_O_layer_hours':int(np.sum(oxygen==0)),
            'missed_dates':0,'worst':{'date_hour':str(worst_time),'layer':int(worst[1]+1)},
            'accepted':bool(np.max(diff)<=tol and effmax<=EFF_MULT_TOL)}
        if not results[field]['accepted']:raise ValueError(field+' EFC rate reconstruction failed')
    wraps=[]
    if stage=='spinup':
        for cycle in range(1,10):
            day=cycle*1825
            wraps.append({'model_year':start+cycle*5,
                'before_scalar_layer3':float(scalar[day-1,2]),
                'after_scalar_layer3':float(scalar[day,2]),
                'jump_layer3':float(scalar[day,2]-scalar[day-1,2]),
                'before_hour':int(day*24-1),'after_hour':int(day*24)})
    return {'rate_results':results,'physical_hours':int(len(bounds)),
            'depth_m':z.tolist(),'decomp_depth_efolding_m':efold,
            'dtime_seconds':dtime,'forcing_sha256':row[stage+'_sha256'],
            'wraps':wraps,'first_hour':str(num2date(bounds[0,0],units,calendar=calendar)),
            'last_hour_end':str(num2date(bounds[-1,1],units,calendar=calendar))}


def main(output,attempt):
    if output.exists():raise FileExistsError(output)
    cfg=configparser.ConfigParser(interpolation=None)
    config=CAMP/'configs/ABBY_06c4_efc_l3s3_pilot1.cfg';cfg.read(config)
    stem=cfg['simulation']['case_names']+'_'
    final,hist=(stem+'I1850CNPRDCTCBC',stem+'I20TRCNPRDCTCBC')
    years=int(cfg['run_lengths']['nyears_trans']);hstart=int(cfg['run_lengths']['trans_startyear'])
    final_years=int(cfg['run_lengths']['nyears_final']);sstart=201
    jobs=json.loads((attempt/'ABBY/manifest/jobs.json').read_text())
    recovery=json.loads((attempt/'ABBY/manifest/postproc_recovery.json').read_text())
    result={'phase':'06C4','accepted':False,'attempt':str(attempt),'config_sha256':sha(config),
        'olmt_head':subprocess.check_output(['git','-C','/pscratch/sd/t/tianyihu/elm-olmt-efc','rev-parse','HEAD'],text=True).strip(),
        'jobs':{'initial_final':job(jobs['final_job_id']),
                'initial_historical':job(jobs['historical_job_id']),
                'initial_dependency':jobs['dependency'],
                'final_postproc_recovery':job(recovery['recovery_job_id']),
                'historical':job(recovery['historical_recovery_job_id']),
                'historical_dependency':recovery['historical_recovery_dependency'],
                'postproc_recovery':recovery},'members':{},'errors':[]}
    if (result['jobs']['initial_final']['State']!='FAILED' or
        not result['jobs']['initial_historical']['State'].startswith(('CANCELLED','PENDING')) or
        result['jobs']['final_postproc_recovery']['State']!='COMPLETED' or
        result['jobs']['final_postproc_recovery']['ExitCode']!='0:0' or
        result['jobs']['historical']['State']!='COMPLETED' or
        result['jobs']['historical']['ExitCode']!='0:0' or
        jobs['dependency']!=f"afterok:{jobs['final_job_id']}" or
        recovery['historical_recovery_dependency']!=f"afterok:{recovery['recovery_job_id']}"):
        result['errors'].append('Slurm initial failure/recovery/dependency chain does not match recorded evidence')
    else:
        try:
            result['jobs']['final_steps']=model_steps(jobs['final_job_id'])
            result['jobs']['historical_steps']=model_steps(recovery['historical_recovery_job_id'])
        except Exception as error:result['errors'].append(str(error))
    params=[line.split()[:2] for line in (PPE/'params/NEON_ppe2_vertc_parmfile').read_text().splitlines()]
    matrix=np.loadtxt(PPE/'params/sobol18_1024.txt')
    with (Path(cfg['efc']['member_manifest'])).open() as stream:
        import csv
        forcing={r['member_id']:r for r in csv.DictReader(stream)}
    histvars=[x.strip() for x in cfg['postprocessing']['variables'].split(',') if x.strip()]
    if len(histvars)!=37:result['errors'].append('historical product count differs from native 37')
    with (attempt/'cases/ABBY'/final/(final+'.pkl')).open('rb') as f:final_case=pickle.load(f)
    with (attempt/'cases/ABBY'/hist/(hist+'.pkl')).open('rb') as f:hist_case=pickle.load(f)
    exe=attempt/'ABBY'/final/'bld/e3sm.exe';result['executable_sha256']=sha(exe)
    for n in MEMBERS:
        mid=f'g{n:05d}'
        try:
            run_final=attempt/'ABBY/UQ'/final/mid
            run_hist=attempt/'ABBY/UQ'/hist/mid
            for case in (final_case,hist_case):require_completed_member(case,n)
            row=forcing[mid]
            for stage,run in (('spinup',run_final),('historical',run_hist)):
                expected=member_sidecar_text(row[stage+'_efc_lignin_file'])
                if (run/'efc_lignin.nml').read_text()!=expected:
                    raise ValueError(stage+' member sidecar differs from accepted forcing')
                reader=(run/'efc_reader.log').read_text()
                if not all(x in reader for x in ('efc_lignin_init: EFC lignin forcing ENABLED',
                                                  'efc_lignin_init:   records=',
                                                  'efc_check_coverage: EFC coverage OK')):
                    raise ValueError(stage+' missing EFC reader startup/coverage evidence')
                errors=(run/'e3sm_error.txt').read_text(errors='replace')
                if any(token in errors.upper() for token in ('ERROR','FATAL','ABORT')):
                    raise ValueError(stage+' model stderr contains non-PIO failure')
            source=PPE/'ABBY/UQ'/SOURCE/mid
            stamp='0201-01-01-00000'
            original_files=[f'{SOURCE}.{part}.{stamp}.{ext}' for part,ext in
                (('elm.r','nc'),('cpl.r','nc'),('datm.rs1','bin'),('elm.rh0','nc'),('elm.rh1','nc'))]
            source_match={name:sha(source/name)==sha(run_final/name) for name in original_files}
            if not all(source_match.values()):raise ValueError('original component restart staging mismatch')
            parameter_checks={stage:C1.check_parameters(
                run/f'clm_params_{n:05d}.nc',n,params,matrix)
                for stage,run in (('spinup',run_final),('historical',run_hist))}
            if parameter_checks['spinup']['sha256']!=parameter_checks['historical']['sha256']:
                raise ValueError('same-member stage parameter file hashes differ')
            final_restart=run_final/f'{final}.elm.r.{sstart+final_years:04d}-01-01-00000.nc'
            hist_restart=run_hist/f'{hist}.elm.r.{hstart+years:04d}-01-01-00000.nc'
            if str(final_restart) not in nml(run_hist/'lnd_in','finidat'):
                raise ValueError('historical finidat is not same-member final EFC restart')
            pointers={}
            for stage,run,casename,year in (('spinup',run_final,final,sstart+final_years),
                                            ('historical',run_hist,hist,hstart+years)):
                records={p:(run/p).read_text().splitlines() for p in
                         ('rpointer.lnd','rpointer.drv','rpointer.atm')}
                stamp=f'{year:04d}-01-01-00000'
                if (not any(stamp in x for x in records['rpointer.lnd']) or
                    not any(stamp in x for x in records['rpointer.drv']) or
                    not any(stamp in x for x in records['rpointer.atm'])):
                    raise ValueError(stage+' terminal component pointers do not advance to '+stamp)
                pointers[stage]=records
            spin_rate=rate_check(run_final,'spinup',final,row,run_final/f'clm_params_{n:05d}.nc',sstart,sstart+final_years-1)
            hist_rate=rate_check(run_hist,'historical',hist,row,run_hist/f'clm_params_{n:05d}.nc',hstart,hstart+years-1)
            if (spin_rate['physical_hours']!=final_years*365*24 or
                hist_rate['physical_hours']!=years*365*24):
                raise ValueError('incomplete physical hours')
            products={}
            for var in histvars:
                rec,_=C1.audit_product(run_hist/(var+'.nc'),var,hstart,hstart+years-1,
                    full_depth=var in ('TSOI','H2OSOI'),
                    read_values=var in ('TSOI','H2OSOI','GPP','SR'))
                if var in ('GPP','SR') and rec['min']<0:raise ValueError('negative '+var)
                if var=='TSOI' and not (180<=rec['min']<=rec['max']<=350):
                    raise ValueError('TSOI outside broad physical range')
                if var=='H2OSOI' and not (0<=rec['min']<=rec['max']<=1):
                    raise ValueError('H2OSOI outside volumetric fraction range')
                products[var]={'physical_hours':rec['physical_hours'],'shape':rec['variable_shape'],
                               'units':rec['variable_units']}
            original_hist=PPE/'ABBY/UQ'/'ABBY_ppe2_vertc_I20TRCNPRDCTCBC'/mid
            with Dataset(run_hist/'TSOI.nc') as current,Dataset(original_hist/'TSOI.nc') as native:
                if not np.array_equal(current['levgrnd'][:],native['levgrnd'][:]):
                    raise ValueError('historical levgrnd differs from original PPE2 soil geometry')
            result['members'][mid]={'sample_row':n,'parameters':parameter_checks,
                'source_restart_matches':source_match,
                'final_restart':terminal(final_restart),'historical_restart':terminal(hist_restart),
                'annual_h0':annual_h0(run_final,final,sstart,final_years),
                'terminal_cn_reconstruction':terminal_cn_reconstruction(
                    final_restart,sorted(run_final.glob(final+'.elm.h0.*.nc'))[0]),
                'spinup_rate':spin_rate,'historical_rate':hist_rate,
                'historical_products':products,'historical_levgrnd_matches_original':True,
                'terminal_pointers':pointers,
                'storage_bytes':{'spinup':C1.regular_file_bytes(run_final),
                                 'historical':C1.regular_file_bytes(run_hist)},
                'file_count':{'spinup':file_count(run_final),
                              'historical':file_count(run_hist)}}
        except Exception as error:
            result['errors'].append(mid+': '+str(error))
    if 'g00421' in result['members']:
        s=result['members']['g00421']['spinup_rate']['wraps'][0]['jump_layer3']
        if not np.isclose(s,0.6998143796973897,rtol=0,atol=1e-12):
            result['errors'].append('g00421 first five-year wrap differs from accepted scalar jump')
        sf=forcing['g00421'];spin=Path(sf['spinup_efc_lignin_file']);histfile=Path(sf['historical_efc_lignin_file'])
        with Dataset(spin) as a,Dataset(histfile) as b:
            jump=float(b['efc_lignin_scalar'][0,2]-a['efc_lignin_scalar'][-1,2])
        result['g00421_stage_transition_layer3']=jump
        if not np.isclose(jump,0.6998143796973897,rtol=0,atol=1e-12):
            result['errors'].append('g00421 spinup-historical transition differs from accepted scalar jump')
    result['accepted']=not result['errors']
    output.write_text(json.dumps(result,indent=2)+'\n')
    print('accepted',result['accepted'],'errors',result['errors'])
    print(output)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--attempt',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path);args=parser.parse_args()
    main(args.output,args.attempt)
