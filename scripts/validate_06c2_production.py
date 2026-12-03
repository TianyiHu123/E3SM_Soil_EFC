"""Bounded per-member audit of one complete native 06C2 site population.

Run only after both site jobs finish. Reads metadata and required physical
drivers one member at a time. Detailed inventory remains in campaign scratch;
the separate summary is small enough to record in the campaign log.
"""
import argparse
import hashlib
import json
import pickle
import re
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from cftime import DatetimeNoLeap
from netCDF4 import Dataset, date2num

ROOT=Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc')
PPE=Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc')
OLMT=Path('/pscratch/sd/t/tianyihu/elm-olmt-efc')
sys.path.insert(0,str(OLMT))
sys.path.insert(0,str(ROOT/'scripts'))
import model_ELM  # noqa: E402
from manage_ensemble import require_completed_member  # noqa: E402
from validate_06c1_abby_pilot import audit_product, check_annual_h0, effective  # noqa: E402


def sha(path):
    with path.open('rb') as handle:
        return hashlib.file_digest(handle,'sha256').hexdigest()


def sacct(job_id):
    cmd=['sacct','-j',str(job_id),'--format=JobID,State,Elapsed,ExitCode,Timelimit,AllocTRES',
         '-P','-n']
    result=subprocess.check_output(cmd,text=True)
    for line in result.splitlines():
        cols=line.split('|')
        if cols[0]==str(job_id):
            return dict(zip(('job_id','state','elapsed','exit_code','time_limit','allocated_tres'),cols))
    raise ValueError('Slurm job accounting missing: '+str(job_id))


def original_reference(site, variables):
    directory=PPE/site/'UQ'/(site+'_ppe2_vertc_I20TRCNPRDCTCBC')/'g00237'
    result={}
    for variable in variables:
        with Dataset(directory/(variable+'.nc')) as nc:
            field=nc[variable]
            result[variable]={'dimensions':field.dimensions,
                'units':getattr(field,'units',None),
                'cell_methods':getattr(field,'cell_methods',None)}
    return result


def expected_restart(site,member,case,kind,year):
    return member/(case+'.'+kind+'.r.'+year+'-01-01-00000.nc')


def check_parameter_file(path, row, entries, matrix):
    with Dataset(path) as nc:
        for j,(name,index) in enumerate(entries):
            values=np.asarray(nc[name][:])
            current=values[int(index)] if int(index)>0 else values
            if not np.all(np.isclose(current,matrix[row-1,j],rtol=1e-5,atol=1e-10)):
                raise ValueError(f'{path}: original Sobol row {row} mismatch for {name}[{index}]')
    return {'path':str(path),'sha256':sha(path),'sample_row':row}


def first_bytes(path,n=160000):
    with path.open('rb') as handle:
        return handle.read(n).decode('utf-8',errors='replace')


def check_completed_log_and_launcher(run, case, end_year):
    """Require a dated CPL exit; allow only identified Slurm launch diagnostics."""
    terminal=run/(case+f'.cpl.r.{end_year}-01-01-00000.nc')
    stamp=f'{end_year}0101'
    completed=False
    for path in run.glob('cpl.log.*'):
        if path.stat().st_mtime_ns < terminal.stat().st_mtime_ns:
            continue
        with path.open('rb') as handle:
            handle.seek(max(0,path.stat().st_size-65536))
            tail=handle.read().decode('utf-8',errors='replace')
        if ('SUCCESSFUL TERMINATION OF CPL7-e3sm' in tail and
                re.search(r'at YMD,TOD\s*=\s*'+stamp+r'\s+0\b',tail)):
            completed=True
            break
    if not completed:
        raise ValueError('no dated successful coupler termination for '+case)
    allowed=(
        re.compile(r"srun: warning: can't run 1 processes on 2 nodes, setting nnodes to 1"),
        re.compile(r'srun: Job \d+ step creation (?:temporarily|still) disabled, retrying \(Requested nodes are busy\)'),
        re.compile(r'srun: Step created for StepId=\d+\.\d+'),
        # Some successful retry members retain this failed step-start message.
        # Their final component state and dated CPL termination are checked above.
        re.compile(r'srun: error: Invalid IO init header signature'),
    )
    for line in (run/'e3sm_error.txt').read_text().splitlines():
        if not any(pattern.fullmatch(line) for pattern in allowed):
            raise ValueError('unexpected compact launcher error: '+line[:200])


def check_member(args):
    site,n,variables,entries,matrix,original_meta=args
    mid=f'g{n:05d}'
    root=ROOT/'06c2_native'/site
    source_case=site+'_ppe2_vertc_I1850CNPRDCTCBC'
    final_case=site+'_06c2_native10x7_I1850CNPRDCTCBC'
    hist_case=site+'_06c2_native10x7_I20TRCNPRDCTCBC'
    source=PPE/site/'UQ'/source_case/mid
    final=root/'runs/UQ'/final_case/mid
    historical=root/'runs/UQ'/hist_case/mid
    record={'site':site,'member_id':mid,'sample_row':n,
            'source_checkpoint_dir':str(source),
            'source_reference_case':source_case,'source_reference_date':'0201-01-01',
            'final_case':final_case,'historical_case':hist_case,
            'spinup_run_dir':str(final),'historical_run_dir':str(historical),
            'success':False}
    try:
        for stage,run in (('spinup',final),('historical',historical)):
            if not run.is_dir(): raise FileNotFoundError(str(run))
            if 'use_efc_lignin = .false.' not in (run/'efc_lignin.nml').read_text().lower():
                raise ValueError(stage+' EFC is not explicitly OFF')
        source_names=[f'{source_case}.{suffix}.0201-01-01-00000.{ext}' for suffix,ext in
                      (('elm.r','nc'),('cpl.r','nc'),('datm.rs1','bin'),
                       ('elm.rh0','nc'),('elm.rh1','nc'))]
        for name in source_names:
            a=source/name;b=final/name
            if not a.is_file() or not b.is_file() or a.stat().st_size != b.stat().st_size:
                raise ValueError('original/staged branch file missing or size differs: '+name)
        # ELM updates rpointer files as it writes the terminal checkpoint.
        # The original 0201 input is identified by the staged files, nrevsn,
        # and component logs below; completed-run pointers must name 0211.
        terminal_names=[f'{final_case}.{suffix}.0211-01-01-00000.{ext}'
                        for suffix,ext in (('elm.r','nc'),('cpl.r','nc'),('datm.rs1','bin'))]
        atm_pointer=(final/'rpointer.atm').read_text().splitlines()
        if (final/'rpointer.lnd').read_text().strip()!='./'+terminal_names[0] or \
           (final/'rpointer.drv').read_text().strip()!=terminal_names[1] or \
           len(atm_pointer)!=2 or atm_pointer[1].strip()!=terminal_names[2]:
            raise ValueError('member terminal pointer mapping differs from 0211 checkpoint')
        spin_land=expected_restart(site,final,final_case,'elm','0211')
        hist_land=expected_restart(site,historical,hist_case,'elm','2025')
        for run,case,year in ((final,final_case,'0211'),(historical,hist_case,'2025')):
            for kind,ext in (('elm.r','nc'),('cpl.r','nc'),('datm.rs1','bin')):
                path=run/(case+'.'+kind+'.'+year+'-01-01-00000.'+ext)
                if not path.is_file() or path.stat().st_size==0:
                    raise ValueError('missing/nonempty terminal component state: '+str(path))
        record['spinup_terminal_land_restart']=str(spin_land)
        record['historical_terminal_land_restart']=str(hist_land)
        finidat=effective(historical/'lnd_in','finidat')
        if str(spin_land) not in finidat:
            raise ValueError('historical finidat does not identify this member 0211 state')
        if effective(final/'drv_in','start_type')!='"branch"' or \
           effective(historical/'drv_in','start_type')!='"startup"':
            raise ValueError('incorrect branch/startup transition')
        if effective(final/'lnd_in','nrevsn').strip("'\"")!=source_names[0] or \
           effective(final/'lnd_in','finidat').strip("'\" "):
            raise ValueError('final branch nrevsn/finidat mismatch')
        for run,stage,stop,alignment in ((final,'spinup','10','201 2018 2022'),
                                         (historical,'historical','7','2018 2018 2024')):
            if effective(run/'drv_in','stop_n')!=stop or \
               effective(run/'lnd_in','dtime')!='3600' or \
               effective(run/'lnd_in','spinup_state')!='0' or \
               alignment not in (run/'datm_in').read_text():
                raise ValueError(stage+' clock/forcing/land settings mismatch')
        if effective(final/'lnd_in','hist_dov2xy')!='.true.,.true.':
            raise ValueError('spinup driver h1 is not gridcell level')
        original_hist=PPE/site/'UQ'/(site+'_ppe2_vertc_I20TRCNPRDCTCBC')/mid
        compare_keys=('dtime','spinup_state','use_nofire','use_vertsoilc',
                      'fatmlndfrc','model_year_align_ndep','stream_year_first_ndep',
                      'stream_year_last_ndep','model_year_align_pdep',
                      'stream_year_first_pdep','stream_year_last_pdep',
                      'flanduse_timeseries')
        differing=[key for key in compare_keys if effective(historical/'lnd_in',key)!=
                   effective(original_hist/'lnd_in',key)]
        if differing: raise ValueError('historical input differs from PPE2: '+','.join(differing))
        for run,case,stage,end_year in ((final,final_case,'spinup','0211'),
                                        (historical,hist_case,'historical','2025')):
            logs={kind:first_bytes(next(run.glob(kind+'.log.*'))) for kind in
                  ('cpl','lnd','atm')} if stage=='spinup' else {}
            if stage=='spinup' and (source_names[1] not in logs['cpl'] or
                                    source_names[0] not in logs['lnd'] or
                                    source_names[2] not in logs['atm']):
                raise ValueError('component logs do not identify original branch inputs')
            check_completed_log_and_launcher(run,case,end_year)
        with Dataset(spin_land) as nc:
            required=[f'soil{k}{element}_vr' for k in range(1,5)
                      for element in ('c','n')]+['totsomc']
            if len(nc.dimensions['levgrnd'])!=15 or not all(v in nc.variables for v in required):
                raise ValueError('spinup terminal lacks full C/N restart schema')
            active=np.asarray(nc['cols1d_active'][:]);landunit=np.asarray(nc['cols1d_ityplun'][:])
            chosen=np.flatnonzero((active==1)&(landunit==1))
            if len(chosen)!=1 or not np.isfinite(nc['totsomc'][chosen[0]]) or \
               nc['totsomc'][chosen[0]]<0:
                raise ValueError('no unique valid active vegetated soil column')
            record['active_soil_column']=int(chosen[0])
        parameters={}
        for stage,run in (('spinup',final),('historical',historical)):
            parameters[stage]=check_parameter_file(run/f'clm_params_{n:05d}.nc',n,entries,matrix)
        record['parameters']=parameters
        products={}
        driver_axes={}
        depth_axes={}
        for stage,run,start,end,names in (
            ('spinup',final,201,210,('TSOI','H2OSOI','NPP')),
            ('historical',historical,2018,2024,variables)):
            products[stage]={}
            driver_axes[stage]={}
            depth_axes[stage]={}
            for variable in names:
                entry,bounds=audit_product(run/(variable+'.nc'),variable,start,end,
                    full_depth=variable in ('TSOI','H2OSOI'),
                    read_values=variable in ('TSOI','H2OSOI','NPP','GPP','SR'))
                if variable in ('GPP','SR') and entry['min'] < -1e-10:
                    raise ValueError(stage+' negative '+variable)
                if stage=='historical':
                    with Dataset(run/(variable+'.nc')) as nc:
                        field=nc[variable]
                        reference=original_meta[variable]
                        if (field.dimensions!=reference['dimensions'] or
                            getattr(field,'units',None)!=reference['units'] or
                            getattr(field,'cell_methods',None)!=reference['cell_methods']):
                            raise ValueError('historical PPE2 metadata differs for '+variable)
                if variable in ('TSOI','H2OSOI','NPP'):
                    driver_axes[stage][variable]=bounds
                if variable in ('TSOI','H2OSOI'):
                    depth_axes[stage][variable]=entry['levgrnd_m']
                products[stage][variable]=entry
            axes=driver_axes[stage]
            if not np.array_equal(axes['TSOI'],axes['H2OSOI']) or \
               not np.array_equal(axes['TSOI'],axes['NPP']):
                raise ValueError(stage+' physical driver axes do not agree')
            if depth_axes[stage]['TSOI']!=depth_axes[stage]['H2OSOI']:
                raise ValueError(stage+' driver depth axes do not agree')
        if depth_axes['spinup']['TSOI']!=depth_axes['historical']['TSOI']:
            raise ValueError('spinup and historical soil depth geometry differs')
        bounds=driver_axes['spinup']['TSOI'];units=products['spinup']['TSOI']['time_units']
        six=float(date2num(DatetimeNoLeap(205,1,1),units,calendar='noleap'))
        last=float(date2num(DatetimeNoLeap(210,1,1),units,calendar='noleap'))
        six_count=int(np.sum(bounds[:,0]>=six-1e-6))
        last_count=int(np.sum(bounds[:,0]>=last-1e-6))
        if (six_count,last_count)!=(52560,8760):
            raise ValueError('incomplete 0205–0210 or 0210 source window')
        record['spinup_windows']={'full':[201,210,87600],
                                   'last_six':[205,210,six_count],
                                   'last_year':[210,210,last_count]}
        record['historical_window']=[2018,2024,61320]
        record['spinup_annual_h0']=check_annual_h0(final,final_case)
        record['levgrnd_m']=depth_axes['spinup']['TSOI']
        record['active_decomposition_layer_indices']=list(range(10))
        record['products']=products
        record['success']=True
    except Exception as error:
        record['error']=str(error)
    return record


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('site',choices=('ABBY','JERC','OSBS','SOAP'))
    parser.add_argument('--workers',type=int,default=4)
    args=parser.parse_args()
    if not 1<=args.workers<=4: raise ValueError('workers must be 1..4')
    site=args.site
    root=ROOT/'06c2_native'/site
    submission_path=(root/'retry2_submission.json' if
                     (root/'retry2_submission.json').exists() else root/'submission.json')
    submitted=json.loads(submission_path.read_text())
    jobs={item['stage']:sacct(item['job_id']) for item in submitted['submitted']}
    if any(item['state']!='COMPLETED' or item['exit_code']!='0:0' for item in jobs.values()):
        raise RuntimeError('both site Slurm stages must complete before acceptance validation')
    cfg=json.loads((root/'prepare_identity.json').read_text())
    import configparser
    parser_cfg=configparser.ConfigParser(interpolation=None)
    parser_cfg.read(cfg['config'])
    variables=[v.strip() for v in parser_cfg['postprocessing']['variables'].split(',') if v.strip()]
    if len(variables)!=37: raise ValueError('historical interface lacks 37 variables')
    original_meta=original_reference(site,variables)
    entries=cfg['parameter_entries']
    matrix=np.loadtxt(cfg['sample_matrix'])
    if matrix.shape!=(1024,18): raise ValueError('original sample matrix shape changed')
    for stage,case in (('spinup',site+'_06c2_native10x7_I1850CNPRDCTCBC'),
                       ('historical',site+'_06c2_native10x7_I20TRCNPRDCTCBC')):
        with (OLMT/'pklfiles'/(case+'.pkl')).open('rb') as handle:
            metadata=pickle.load(handle)
        if metadata.output_member_ids != [f'g{n:05d}' for n in range(1,1025)] or \
           metadata.output_sample_rows != list(range(1,1025)) or metadata.output:
            raise ValueError(stage+' per-variable-only pickle labels or aggregate state invalid')
    inventory=root/'manifest/validated_members.jsonl'
    summary_path=root/'manifest/validation_summary.json'
    if inventory.exists() or summary_path.exists():
        raise FileExistsError('refusing to replace previous production validation')
    temporary=inventory.with_suffix('.jsonl.tmp')
    failures=[];success=0;geometry=None
    tasks=((site,n,variables,entries,matrix,original_meta) for n in range(1,1025))
    with temporary.open('x') as handle, ProcessPoolExecutor(max_workers=args.workers) as executor:
        for record in executor.map(check_member,tasks,chunksize=1):
            if record['success']:
                success+=1
                if geometry is None: geometry=record['levgrnd_m']
                elif record['levgrnd_m']!=geometry:
                    record['success']=False
                    record['error']='member soil geometry differs from site population'
                    success-=1
            if not record['success']:
                failures.append({'member_id':record['member_id'],'error':record['error']})
            handle.write(json.dumps(record,sort_keys=True)+'\n')
            if (int(record['sample_row'])%64)==0:
                handle.flush()
                print(site,'validated',record['sample_row'],'success',success,'failures',len(failures),flush=True)
    temporary.replace(inventory)
    summary={'phase':'06C2','site':site,'declared_members':1024,
             'accepted_members':success,'failed_members':len(failures),
             'site_acceptance':success==1024 and not failures,
             'jobs':jobs,'config':cfg['config'],'config_sha256':cfg['config_sha256'],
             'manifest':cfg['manifest'],'manifest_sha256':cfg['manifest_sha256'],
             'sample_matrix_sha256':cfg['sample_matrix_sha256'],
             'parameter_list_sha256':cfg['parameter_list_sha256'],
             'native_executable_sha256':cfg['private_executable_sha256'],
             'inventory':str(inventory),'inventory_sha256':sha(inventory),
             'levgrnd_m':geometry,'active_decomposition_layer_indices':list(range(10)),
             'failures':failures}
    summary_path.write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps({'site':site,'site_acceptance':summary['site_acceptance'],
                      'accepted_members':success,'failed_members':len(failures)},indent=2))
    if not summary['site_acceptance']:
        raise SystemExit(1)


if __name__=='__main__':
    main()
