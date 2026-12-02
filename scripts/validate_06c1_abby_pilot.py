"""Read-only technical acceptance audit of the two-member ABBY 06C1 pilot.

Run with OLMT_pm_TianyiPY311 after both Slurm jobs complete. The output is a
compact JSON record; raw native histories and per-variable products stay in
campaign scratch.
"""
import configparser
import hashlib
import json
import re
import subprocess
from pathlib import Path

import numpy as np
from cftime import DatetimeNoLeap
from netCDF4 import Dataset, date2num, num2date

CAMPAIGN = Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc')
PILOT = CAMPAIGN/'06c1_pilot'
ORIGINAL = Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc')
FINAL = 'ABBY_06c1_nativepilot4_I1850CNPRDCTCBC'
HIST = 'ABBY_06c1_nativepilot4_I20TRCNPRDCTCBC'
SOURCE = 'ABBY_ppe2_vertc_I1850CNPRDCTCBC'
MEMBERS = (1, 237)


def sha(path):
    with open(path, 'rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def sacct(job):
    result = subprocess.run(['sacct','-j',str(job),
                             '--format=JobID,State,Elapsed,ExitCode,Timelimit,AllocTRES',
                             '-P'],capture_output=True,text=True,check=True)
    lines = result.stdout.splitlines()
    for line in lines[1:]:
        cols = line.split('|')
        if cols[0] == str(job):
            return dict(zip(lines[0].split('|'),cols))
    return {'State':'UNKNOWN','job_id':job}


def member_dir(case, n):
    return PILOT/'runs'/'UQ'/case/f'g{n:05d}'


def regular_file_bytes(directory):
    return sum(p.stat().st_size for p in directory.rglob('*')
               if p.is_file() and not p.is_symlink())


def effective(path, key):
    text = path.read_text()
    matches = re.findall(r'^\s*'+re.escape(key)+r'\s*=\s*(.*)$',text,re.M|re.I)
    return matches[-1].strip() if matches else None


def audit_product(path, var, startyear, endyear, full_depth=False, read_values=False):
    expected = (endyear-startyear+1)*365*24
    with Dataset(path) as nc:
        time = nc['time']
        bounds = np.asarray(nc['time_bounds'][:],dtype=float)
        units = time.units
        calendar = time.calendar
        if calendar.lower() not in ('noleap','365_day'):
            raise AssertionError(str(path)+': wrong calendar '+calendar)
        lo = float(date2num(DatetimeNoLeap(startyear,1,1),units,calendar='noleap'))
        hi = float(date2num(DatetimeNoLeap(endyear+1,1,1),units,calendar='noleap'))
        if len(bounds) != expected:
            raise AssertionError(str(path)+f': {len(bounds)} hours, expected {expected}')
        if not np.isclose(bounds[0,0],lo,atol=1e-6) or not np.isclose(bounds[-1,1],hi,atol=1e-6):
            raise AssertionError(str(path)+': wrong physical endpoints')
        if not np.allclose(bounds[:,1]-bounds[:,0],1/24,atol=1e-6):
            raise AssertionError(str(path)+': not hourly physical intervals')
        if not np.allclose(bounds[1:,0],bounds[:-1,1],atol=1e-6):
            raise AssertionError(str(path)+': gap or overlap in time bounds')
        field = nc[var]
        shape = list(field.shape)
        if shape[0] != expected:
            raise AssertionError(str(path)+': wrong variable time dimension')
        if var in ('TSOI','H2OSOI','NPP') and (field.dimensions[-1]!='lndgrid' or
                len(nc.dimensions['lndgrid'])!=1):
            raise AssertionError(str(path)+': EFC driver must use one lndgrid cell')
        levels = len(nc.dimensions['levgrnd']) if 'levgrnd' in nc.dimensions else None
        if full_depth and levels != 15:
            raise AssertionError(str(path)+': full 15-level soil column missing')
        expected_units={'TSOI':'K','H2OSOI':'mm3/mm3','NPP':'gC/m^2/s'}
        if var in expected_units and getattr(field,'units',None)!=expected_units[var]:
            raise AssertionError(str(path)+': native driver units changed')
        if var in expected_units and 'time: mean' not in getattr(field,'cell_methods',''):
            raise AssertionError(str(path)+': expected hourly mean, not a boundary snapshot')
        depths=None
        if full_depth:
            depth=nc['levgrnd']
            depths=np.asarray(depth[:],dtype=float)
            if getattr(depth,'units',None)!='m' or not np.all(np.diff(depths)>0):
                raise AssertionError(str(path)+': invalid levgrnd depth geometry')
        result = {
            'path':str(path), 'physical_hours':len(bounds),
            'start':str(num2date(bounds[0,0],units,calendar=calendar)),
            'end':str(num2date(bounds[-1,1],units,calendar=calendar)),
            'time_units':units, 'calendar':calendar,
            'variable_shape':shape, 'variable_units':getattr(field,'units',None),
            'cell_methods':getattr(field,'cell_methods',None), 'levgrnd':levels,
            'levgrnd_m':depths.tolist() if depths is not None else None,
        }
        if read_values:
            values=np.ma.filled(field[:],np.nan)
            finite=np.isfinite(values)
            if not finite.any() or not finite.all():
                raise AssertionError(str(path)+': nonfinite driver values')
            result['min']=float(np.min(values))
            result['max']=float(np.max(values))
        return result, bounds


def check_parameters(path, row, names, matrix):
    with Dataset(path) as nc:
        differences=[]
        for j,(name,index) in enumerate(names):
            values=np.asarray(nc[name][:])
            actual=values[int(index)] if int(index)>0 else values.flat[0]
            if not np.isclose(actual,matrix[row-1,j],rtol=1e-5,atol=1e-10):
                differences.append(name)
    if differences:
        raise AssertionError(str(path)+': Sobol row mismatch '+str(differences))
    return {'path':str(path),'row':row,'parameter_count':len(names),'sha256':sha(path)}


def check_annual_h0(directory, case):
    files=sorted(directory.glob(case+'.elm.h0.*.nc'))
    intervals=[]
    for path in files:
        with Dataset(path) as nc:
            if not {'TOTSOMC','TOTSOMN'} <= set(nc.variables):
                raise AssertionError(str(path)+': annual C/N stocks missing')
            for var in ('TOTSOMC','TOTSOMN'):
                values=np.ma.filled(nc[var][:],np.nan)
                if not np.isfinite(values).all() or np.min(values)<0:
                    raise AssertionError(str(path)+': nonfinite or negative '+var)
            time=nc['time']; bounds=np.asarray(nc['time_bounds'][:],dtype=float)
            if len(bounds)==0: continue
            for lower,upper in bounds:
                if np.isclose(upper-lower,365,atol=1e-5):
                    intervals.append((float(lower),float(upper),time.units,time.calendar))
    intervals.sort()
    if len(intervals)!=10:
        raise AssertionError(f'expected 10 annual h0 intervals, got {len(intervals)}')
    first=intervals[0];last=intervals[-1]
    if str(num2date(first[0],first[2],calendar=first[3]))[:10]!='0201-01-01' or \
       str(num2date(last[1],last[2],calendar=last[3]))[:10]!='0211-01-01':
        raise AssertionError('annual h0 bounds do not span 0201–0210')
    return {'annual_intervals':len(intervals),'start':'0201-01-01','end':'0211-01-01'}


def main():
    jobs=json.loads((PILOT/'jobs_v4.json').read_text())
    cfg=configparser.ConfigParser()
    cfg.read(CAMPAIGN/'configs/ABBY_native_06c1_pilot.cfg')
    histvars=[x.strip() for x in cfg['postprocessing']['variables'].split(',') if x.strip()]
    names=[line.split()[:2] for line in (ORIGINAL/'params/NEON_ppe2_vertc_parmfile').read_text().splitlines()]
    matrix=np.loadtxt(ORIGINAL/'params/sobol18_1024.txt')
    result={
        'phase':'06C1','source_revision':'c5c57db25b68d8bc87e28f1ff60e6e849939af67',
        'olmt_start_revision':'d25b76ae2610c88fb95118ab1ac8b4dec7ccce5b',
        'config':str(CAMPAIGN/'configs/ABBY_native_06c1_pilot.cfg'),
        'config_sha256':sha(CAMPAIGN/'configs/ABBY_native_06c1_pilot.cfg'),
        'full_sample_shape':list(matrix.shape),
        'selected_original_member_ids':[f'g{n:05d}' for n in MEMBERS],
        'native_executable':str(PILOT/'build/native/e3sm.exe'),
        'native_executable_sha256':sha(PILOT/'build/native/e3sm.exe'),
        'jobs':{'final':sacct(jobs['final_job_id']),
                'historical':sacct(jobs['historical_job_id']),
                'dependency':jobs['dependency'],
                'qos':'shared','job_memory':'32G',
                'member_step_memory':'8G'},
        'members':{},'acceptance':False,
    }
    errors=[]
    if result['jobs']['final'].get('State')!='COMPLETED' or result['jobs']['historical'].get('State')!='COMPLETED':
        errors.append('both Slurm jobs must complete successfully')
    for n in MEMBERS:
        mid=f'g{n:05d}'
        try:
            spin=member_dir(FINAL,n);hist=member_dir(HIST,n)
            src=ORIGINAL/'ABBY/UQ'/SOURCE/mid
            branch_names=[f'{SOURCE}.{kind}.0201-01-01-00000.{ext}' for kind,ext in
                          (('elm.r','nc'),('cpl.r','nc'),('datm.rs1','bin'),
                           ('elm.rh0','nc'),('elm.rh1','nc'))]
            source_restart={name:{'source_sha256':sha(src/name),
                                  'staged_sha256':sha(spin/name)} for name in branch_names}
            if any(x['source_sha256']!=x['staged_sha256'] for x in source_restart.values()):
                raise AssertionError(mid+': original/staged branch restart mismatch')
            final_restart=spin/f'{FINAL}.elm.r.0211-01-01-00000.nc'
            historical_restart=hist/f'{HIST}.elm.r.2025-01-01-00000.nc'
            if not final_restart.is_file() or not historical_restart.is_file():
                raise AssertionError(mid+': terminal land restart missing')
            finidat=effective(hist/'lnd_in','finidat')
            if str(final_restart) not in finidat:
                raise AssertionError(mid+': historical finidat points to wrong member/state')
            if 'use_efc_lignin = .false.' not in (spin/'efc_lignin.nml').read_text() or \
               'use_efc_lignin = .false.' not in (hist/'efc_lignin.nml').read_text():
                raise AssertionError(mid+': EFC not explicitly OFF in both stages')
            if effective(spin/'drv_in','start_type')!='"branch"' or \
               effective(hist/'drv_in','start_type')!='"startup"':
                raise AssertionError(mid+': incorrect branch/startup transition')
            runtime={}
            for stage,directory in (('spinup',spin),('historical',hist)):
                runtime[stage]={
                    'start_type':effective(directory/'drv_in','start_type'),
                    'start_ymd':effective(directory/'drv_in','start_ymd'),
                    'stop_n':effective(directory/'drv_in','stop_n'),
                    'dtime_seconds':effective(directory/'lnd_in','dtime'),
                    'spinup_state':effective(directory/'lnd_in','spinup_state'),
                    'nrevsn':effective(directory/'lnd_in','nrevsn'),
                    'finidat':effective(directory/'lnd_in','finidat'),
                    'hist_nhtfrq':effective(directory/'lnd_in','hist_nhtfrq'),
                    'hist_mfilt':effective(directory/'lnd_in','hist_mfilt'),
                    'hist_dov2xy':effective(directory/'lnd_in','hist_dov2xy'),
                    'datm_stream':effective(directory/'datm_in','streams'),
                }
            if runtime['spinup']['hist_dov2xy']!='.true.,.true.' or \
               runtime['spinup']['stop_n']!='10' or \
               runtime['historical']['stop_n']!='7' or \
               '201 2018 2022' not in runtime['spinup']['datm_stream'] or \
               '2018 2018 2024' not in runtime['historical']['datm_stream']:
                raise AssertionError(mid+': effective history, stop, or meteorology mismatch')
            original_hist=ORIGINAL/'ABBY/UQ'/'ABBY_ppe2_vertc_I20TRCNPRDCTCBC'/mid
            compare_keys=('dtime','spinup_state','use_nofire','use_vertsoilc',
                          'fatmlndfrc','model_year_align_ndep','stream_year_first_ndep',
                          'stream_year_last_ndep','model_year_align_pdep',
                          'stream_year_first_pdep','stream_year_last_pdep',
                          'flanduse_timeseries')
            matched_inputs={key:effective(hist/'lnd_in',key)==
                            effective(original_hist/'lnd_in',key) for key in compare_keys}
            matched_inputs['datm_streams']=all(token in (hist/'datm_in').read_text() and
                                               token in (original_hist/'datm_in').read_text()
                    for token in ('CLM1PT.ELM_USRDAT 2018 2018 2024',
                                  'presaero.trans_1850-2000 1850 1850 2000',
                                  'co2tseries.20tr 1766 1766 2010'))
            matched_inputs['datm_taxmode']=effective(hist/'datm_in','taxmode')==\
                                           effective(original_hist/'datm_in','taxmode')
            original_surface=Path(effective(original_hist/'lnd_in','fsurdat').strip("'\""))
            pilot_surface=Path(effective(hist/'lnd_in','fsurdat').strip("'\""))
            surface_hash={'original_sha256':sha(original_surface),
                          'pilot_sha256':sha(pilot_surface)}
            matched_inputs['surface_sha256']=surface_hash['original_sha256']==surface_hash['pilot_sha256']
            if not all(matched_inputs.values()):
                raise AssertionError(mid+': historical native input differs from PPE2: '+
                                     str([k for k,v in matched_inputs.items() if not v]))
            parameters={stage:check_parameters(directory/f'clm_params_{n:05d}.nc',n,names,matrix)
                        for stage,directory in (('spinup',spin),('historical',hist))}
            with Dataset(final_restart) as nc:
                required=[f'soil{k}{element}_vr' for k in range(1,5) for element in ('c','n')]
                required.append('totsomc')
                schema={'levgrnd':len(nc.dimensions['levgrnd']),
                        'required_pools':{v:v in nc.variables for v in required}}
                if schema['levgrnd']!=15 or not all(schema['required_pools'].values()):
                    raise AssertionError(mid+': terminal C/N preprocessing fields missing')
            products={}
            spinup_windows={}
            for stage,directory,case,start,end,variables in (
                    ('spinup',spin,FINAL,201,210,('TSOI','H2OSOI','NPP')),
                    ('historical',hist,HIST,2018,2024,histvars)):
                audited={}
                axes={}
                for var in variables:
                    entry,bounds=audit_product(directory/(var+'.nc'),var,start,end,
                                               full_depth=var in ('TSOI','H2OSOI'),
                                               read_values=var in ('TSOI','H2OSOI','NPP','GPP','SR'))
                    audited[var]=entry
                    if var in ('GPP','SR') and entry['min'] < 0:
                        raise AssertionError(mid+': negative '+var+' in '+stage)
                    if var in ('TSOI','H2OSOI','NPP'): axes[var]=bounds
                if not np.array_equal(axes['TSOI'],axes['H2OSOI']) or not np.array_equal(axes['TSOI'],axes['NPP']):
                    raise AssertionError(mid+': driver time axes differ in '+stage)
                if audited['TSOI']['levgrnd_m']!=audited['H2OSOI']['levgrnd_m']:
                    raise AssertionError(mid+': TSOI/H2OSOI soil depths differ in '+stage)
                if stage=='spinup':
                    bounds=axes['TSOI'];units=audited['TSOI']['time_units']
                    six=float(date2num(DatetimeNoLeap(205,1,1),units,calendar='noleap'))
                    last=float(date2num(DatetimeNoLeap(210,1,1),units,calendar='noleap'))
                    spinup_windows={'last_six_year_hours':int(np.sum(bounds[:,0]>=six-1e-6)),
                                    'last_year_hours':int(np.sum(bounds[:,0]>=last-1e-6))}
                    if spinup_windows!={'last_six_year_hours':52560,'last_year_hours':8760}:
                        raise AssertionError(mid+': incomplete final six/last-year driver windows')
                products[stage]=audited
            result['members'][mid]={
                'source_restart':source_restart,
                'parameters':parameters,
                'spinup_rundir':str(spin),'historical_rundir':str(hist),
                'run_storage_bytes':{'spinup':regular_file_bytes(spin),
                                     'historical':regular_file_bytes(hist)},
                'final_land_restart':str(final_restart),
                'historical_land_restart':str(historical_restart),
                'historical_finidat':finidat,
                'effective_runtime':runtime,
                'historical_inputs_matched_original':matched_inputs,
                'historical_surface':surface_hash,
                'terminal_schema':schema,
                'spinup_annual_h0':check_annual_h0(spin,FINAL),
                'spinup_windows':spinup_windows,
                'products':products,
            }
        except Exception as error:
            errors.append(mid+': '+str(error))
    result['errors']=errors
    result['acceptance']=not errors
    output=CAMPAIGN/'log/06c1_pilot_validation.json'
    output.write_text(json.dumps(result,indent=2)+'\n')
    print('acceptance',result['acceptance'],'errors',errors)
    print(output)


if __name__ == '__main__':
    main()
