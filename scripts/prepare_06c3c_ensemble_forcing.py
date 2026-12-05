#!/usr/bin/env python3
"""06C3-C: verify accepted combined normalization; split, repeat, export and audit.

The generic single-period exporter remains unchanged by this command. This
campaign adapter accepts complete historical model years from a verified site
contract. It never predicts or normalizes, and never writes accepted sources.
"""
from __future__ import annotations

import argparse
import configparser
import csv
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import uuid

import cftime
from netCDF4 import Dataset
import numpy as np

from export_efc_lignin_forcing import write_output, SCRIPT_VERSION as EXPORT_VERSION

SITES = ('ABBY', 'JERC', 'OSBS', 'SOAP')
CAMP = Path(__file__).resolve().parents[1]
UP = Path('/pscratch/sd/t/tianyihu/efc-model-refactor')
UP_SUMMARY = UP / 'log/06C3B_JOINT_NORMALIZATION_SUMMARY.json'
HANDOFF_SUMMARY = CAMP / 'log/06c3a_handoff_summary.json'
NATIVE_SUMMARY = CAMP / 'log/06c2_completion_summary.json'
RAW_SUMMARY = UP / 'log/06C3B_RAW_SUMMARY.json'
SHA = {
    'up': '943576ada874fa5b3434fa0ac6412ce803f18e8e6a1bc25bad86f7a126f85030',
    'handoff': '6bc84263e539284af605f363ab1b184bae80acbbff5346113c1f296c5bb84c8f',
    'native': 'b04e2dfb57cdeb2f5654aec39409a2d0f57647be59e7dedb9f4b6c79ca4e6a77',
    'raw': 'c4c6a12e25e8f1bed435489ea06ae27ea6b12ad28477202627bb285b3f70fdad',
}
REFERENCE_SHAS = {
    'ABBY': '3916b45e0957d908a3549e5770f0c42c50bfeb4156a17924045409ff7c39292c',
    'JERC': '82d4bcf92e4af2774e09b6701ea66aad05521e0b574808e482d9922307074b6d',
    'OSBS': '2d91304987be4b5b6d0a0c9620a939ac8d6c6986d3d7519c20f15bdb5b37447a',
    'SOAP': '8d37a19e7031bd702830d11cae9a0ca80c80f3cfc1c57bb3bc5c1da5a0ccf2cc',
}
INDEX_SHAS = {
    'ABBY': '04bd241b10afdd18508435f1488695b3f26f591f961df304b2c2190db50e952f',
    'JERC': 'ef415c42dc6f617b034d7ac733b23d0156b1fa3b9aafba616e08be3ee1b96233',
    'OSBS': 'e492a53dbd71306294a478fa981420e4c7d40b8c874c42cabb900366c63208de',
    'SOAP': '92b3173d942192a603a8db2dba43b9b720396471910a0768607f20b0a871fed3',
}
LAYER_COUNT = 10
CYCLE_DAYS = 5 * 365
REPEATS = 10
SPIN_DAYS = CYCLE_DAYS * REPEATS
SPIN_START = cftime.DatetimeNoLeap(201, 1, 1)
SPIN_END_EXCLUSIVE = cftime.DatetimeNoLeap(251, 1, 1)


def need(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def checked_json(path, expected):
    need(digest(path) == expected, f'SHA-256 mismatch: {path}')
    return json.loads(Path(path).read_text())


def check_path(path, root, label, file=True):
    p, r = Path(path), Path(root)
    need(p.is_absolute() and p.resolve().is_relative_to(r.resolve()), f'{label}: path outside {r}: {p}')
    need((p.is_file() and p.stat().st_size > 0) if file else p.is_dir(), f'{label}: absent/empty {p}')
    return p


def norm_date(d):
    return f'{d.year:04d}-{d.month:02d}-{d.day:02d}'


def noleap_dates(start, n):
    units = f'days since {norm_date(start)} 00:00:00'
    return cftime.num2date(np.arange(n, dtype=np.int32), units, calendar='noleap')


def history_schedule(cfg, native_site, handoff, ref):
    """Derive full-year historical coverage independently, then cross-check.

    No historical duration or start year is hardcoded here. Five spinup
    prediction years and ten repeats belong to this approved experiment.
    """
    hstart = int(cfg['run_lengths']['trans_startyear'])
    hyears = int(cfg['run_lengths']['nyears_trans'])
    need(1 <= hstart <= 9998 and hyears > 0 and hstart + hyears <= 9999,
         'invalid historical start/duration')
    hend = hstart + hyears
    hdays = 365 * hyears
    sched = native_site['stage_schedule']
    datm_align, datm_first, datm_last = sched['historical_DATM']
    need(sched['historical_start'] == f'{hstart:04d}-01-01' and
         sched['historical_end'] == f'{hend:04d}-01-01' and
         datm_align == datm_first and datm_first <= hstart and datm_last >= hend - 1 and
         all(datm_first + ((y - datm_align) % (datm_last - datm_first + 1)) == y
             for y in range(hstart, hend)),
         'native historical schedule/DATM conflicts with config')
    need(handoff['source_windows']['historical'] == [f'{hstart:04d}-01-01', f'{hend:04d}-01-01', hdays * 24],
         'handoff historical physical window conflicts with config')
    need(ref['physical_windows']['historical'] == handoff['source_windows']['historical'],
         'reference historical physical window conflicts with handoff')
    spin = ref['phase_slices']['spinup']; hist = ref['phase_slices']['historical']
    need(spin == [0, CYCLE_DAYS] and hist == [CYCLE_DAYS, CYCLE_DAYS + hdays] and
         ref['prediction_days'] == CYCLE_DAYS + hdays, 'phase slices/duration conflict')
    need(ref['start'] == f'{hstart-5:04d}-01-01' and ref['end'] == f'{hend-1:04d}-12-31',
         'predictor dates conflict with site-specific historical schedule')
    need(ref['normalization_period'] == f"{ref['start']}/{ref['end']}",
         'joint normalization period conflict')
    need(handoff['prediction_days'] == ref['prediction_days'] and
         handoff['prediction_calendar'] == [ref['start'], ref['end']] and
         handoff['prediction_slices_zero_based_half_open'] == ref['phase_slices'],
         'handoff predictor axis/slices conflict')
    year_map = ref['year_map']
    need(len(year_map) == 6 + hyears and year_map == handoff['model_meteorology_synthetic_year_map'],
         'year map conflicts with handoff')
    for i, item in enumerate(year_map):
        if i < 6:
            need(int(item['source_model_year']) == 205 + i and
                 item['meteorological_year'] == 2018 + ((i - 1) % 5) and
                 item['predictor_year'] == hstart - 6 + i and
                 item['predicted_sequence_year'] == (i or None), 'spinup year map conflict')
        else:
            y = hstart + i - 6
            need(int(item['source_model_year']) == y and
                 item['meteorological_year'] == y and item['predictor_year'] == y and
                 item['predicted_sequence_year'] == i, 'historical year map conflict')
    need(ref['soil_layer'] == list(range(1, LAYER_COUNT+1)) and
         len(ref['soil_node_depth_cm']) == LAYER_COUNT and
         ref['depth_units'] == 'cm' and ref['calendar'] == 'noleap', 'reference geometry/calendar conflict')
    need(len(ref['lower']) == len(ref['upper']) == LAYER_COUNT and
         all(np.isfinite(ref['lower'])) and all(np.isfinite(ref['upper'])) and
         all(b > a for a,b in zip(ref['lower'],ref['upper'])), 'invalid joint reference bounds')
    return {'historical_start': f'{hstart:04d}-01-01', 'historical_end': f'{hend-1:04d}-12-31',
            'historical_end_exclusive': f'{hend:04d}-01-01', 'historical_days': hdays,
            'historical_years': hyears, 'historical_filename': f'efc_lignin_historical_{hstart:04d}_{hend-1:04d}.nc',
            'spinup_start': '0201-01-01', 'spinup_end': '0250-12-31',
            'spinup_end_exclusive': '0251-01-01', 'spinup_days': SPIN_DAYS,
            'phase_slices': ref['phase_slices'], 'prediction_days': ref['prediction_days'],
            'normalization_period': ref['normalization_period'],
            'model_to_meteorology_predictor_year_map': year_map}


def read_csv_members(path, site):
    with Path(path).open(newline='') as f:
        rows = list(csv.DictReader(f))
    need(len(rows) == 1024, f'{site}: handoff population incomplete')
    for n,row in enumerate(rows,1):
        need(row['site'] == site and row['member_id'] == f'g{n:05d}' and int(row['sample_row']) == n,
             f'{site}: handoff member/order/row mismatch at {n}')
    return rows


def load_site(site):
    need(site in SITES, f'unsupported site {site}')
    us = checked_json(UP_SUMMARY, SHA['up'])
    hs = checked_json(HANDOFF_SUMMARY, SHA['handoff'])
    ns = checked_json(NATIVE_SUMMARY, SHA['native'])
    rs = checked_json(RAW_SUMMARY, SHA['raw'])
    need(us['members_normalized_total'] == 4096 and us['members_failed_total'] == 0 and
         us['references_frozen'] == 4 and us['raw_producer_revision'] == 'e05aca349428582e3016a314726a9c0dc882a5a3',
         'upstream summary not accepted')
    need(us['accepted_06c2_completion_summary_sha256'] == SHA['native'] and
         us['accepted_06c3a_handoff_summary_sha256'] == SHA['handoff'] and
         us['accepted_raw_summary_sha256'] == SHA['raw'], 'upstream source summary identity mismatch')
    need([x['site'] for x in us['sites']] == list(SITES) and [x['site'] for x in hs['sites']] == list(SITES) and
         [x['site'] for x in ns['sites']] == list(SITES) and [x['site'] for x in rs['sites']] == list(SITES),
         'site order mismatch')
    u,h,n,r = (next(x for x in summary['sites'] if x['site'] == site) for summary in (us,hs,ns,rs))
    need(u['members_normalized'] == u['members_expected'] == 1024 and u['members_failed'] == 0 and
         u['production_job']['state'] == 'COMPLETED' and u['production_job']['exit_code'] == '0:0' and
         u['reference_sha256'] == REFERENCE_SHAS[site] and u['normalized_index_sha256'] == INDEX_SHAS[site],
         f'{site}: upstream production incomplete/identity mismatch')
    for path, expected in [(u['reference_path'],u['reference_sha256']),
                           (u['normalized_index_path'],u['normalized_index_sha256']),
                           (u['normalization_summary_path'],u['normalization_summary_sha256']),
                           (u['accepted_raw_index_path'],u['accepted_raw_index_sha256']),
                           (u['accepted_raw_site_summary_path'],u['accepted_raw_site_summary_sha256']),
                           (h['site_handoff'],h['site_handoff_sha256']),
                           (h['members_csv'],h['members_csv_sha256']),
                           (n['config'],n['config_sha256'])]:
        need(digest(path) == expected, f'{site}: source digest mismatch {path}')
    need(r['raw_index_sha256'] == u['accepted_raw_index_sha256'] and
         r['raw_summary_sha256'] == u['accepted_raw_site_summary_sha256'] and
         h['accepted_inventory_sha256'] == u['source_accepted_inventory_sha256'] ==
         n['production_validation']['inventory_sha256'] and
         h['site_handoff_sha256'] == u['source_site_handoff_sha256'] and
         n['config_sha256'] == u['source_config_sha256'], f'{site}: upstream/raw/native join mismatch')
    ref = json.loads(Path(u['reference_path']).read_text())
    handoff = json.loads(Path(h['site_handoff']).read_text())
    cfg = configparser.ConfigParser(); need(cfg.read(n['config']), f'{site}: missing config')
    need(cfg['simulation']['case_names'] == u['control_case'] == handoff['control_case'] == ref['control_case'],
         f'{site}: native control-case mismatch')
    need(ref['reference_id'] == u['reference_id'] == handoff['joint_reference_id'] and
         ref['site'] == site and ref['accepted_raw_index_sha256'] == u['accepted_raw_index_sha256'] and
         ref['source_config_sha256'] == n['config_sha256'] and ref['site_handoff_sha256'] == h['site_handoff_sha256'] and
         ref['surface_sha256'] == h['surface_sha256'] and ref['neon_csv_sha256'] == h['neon_csv_sha256'] and
         ref['raw_producer_revision'] == us['raw_producer_revision'], f'{site}: reference/source mismatch')
    need(digest(ref['surface_file']) == ref['surface_sha256'] and
         digest(ref['neon_csv']) == ref['neon_csv_sha256'], f'{site}: static source changed')
    schedule = history_schedule(cfg,n,handoff,ref)
    index = json.loads(Path(u['normalized_index_path']).read_text())
    raw_index = json.loads(Path(u['accepted_raw_index_path']).read_text())
    members = read_csv_members(h['members_csv'],site)
    need(len(index) == len(raw_index) == len(ref['members']) == len(ref['raw_sha256']) == 1024,
         f'{site}: index/reference population incomplete')
    normroot = Path(u['attempt']).resolve(); rawroot = Path(u['accepted_raw_attempt']).resolve()
    for i,(e,a,m,rm) in enumerate(zip(index,raw_index,members,ref['members']),1):
        mid=f'g{i:05d}'
        need(e['site']==a['site']==m['site']==site and e['member_id']==a['member_id']==m['member_id']==rm['member_id']==mid
             and e['sample_row']==a['sample_row']==int(m['sample_row'])==rm['sample_row']==i and e['state']==a['state']=='completed',
             f'{site}/{mid}: index/member mismatch')
        need(e['reference_sha256']==u['reference_sha256'] and e['raw_sha256']==a['sha256']==ref['raw_sha256'][mid] and
             e['normalized'].startswith(str(normroot)) and e['raw']==a['raw'] and
             e['days']==schedule['prediction_days'] and e['layers']==LAYER_COUNT and
             e['start']==ref['start'] and e['end']==ref['end'], f'{site}/{mid}: product identity mismatch')
        need(Path(e['normalized']).resolve()==normroot/'normalized'/mid/'lignin.nc' and
             Path(e['raw']).resolve()==rawroot/'raw'/mid/'lignin.nc', f'{site}/{mid}: aliased source path')
        for stage in ('spinup','historical'):
            need(Path(m[f'{stage}_run_dir']).resolve()==Path(n['production_runs_root'])/n['production_cases'][0 if stage=='spinup' else 1]/mid,
                 f'{site}/{mid}: native member run mismatch')
    summary = json.loads(Path(u['normalization_summary_path']).read_text())
    need(summary['members_completed']==1024 and summary['members_failed']==0 and
         summary['index_sha256']==u['normalized_index_sha256'] and
         summary['reference_sha256']==u['reference_sha256'] and
         summary['accepted_raw_index_sha256']==u['accepted_raw_index_sha256'], f'{site}: normalization summary mismatch')
    return {'site':site,'up':u,'handoff':h,'native':n,'raw':r,'reference':ref,'schedule':schedule,
            'index':index,'raw_index':raw_index,'members':members,'consumer':ref['normalization_consumer']}


def read_normalized(ctx, i):
    site=ctx['site']; e=ctx['index'][i-1]; mid=f'g{i:05d}'
    p=Path(e['normalized']); check_path(p,ctx['up']['attempt'],f'{site}/{mid} normalized')
    need(digest(p)==e['normalized_sha256'],f'{site}/{mid}: normalized SHA mismatch')
    completion=checked_json(p.with_suffix('.json'),digest(p.with_suffix('.json')))
    ident=completion['identity']; out=completion['output']; ref=ctx['reference']
    need(completion['state']=='completed' and ident['site']==site and ident['member_id']==mid and
         ident['sample_row']==i and ident['raw_sha256']==e['raw_sha256'] and
         ident['accepted_raw_index_sha256']==ctx['up']['accepted_raw_index_sha256'] and
         ident['reference_sha256']==ctx['up']['reference_sha256'] and ident['reference']==ctx['up']['reference_path'] and
         ident['attempt']==ctx['up']['attempt'] and ident['consumer']==ctx['consumer'] and
         out['sha256']==e['normalized_sha256'] and out['days']==ctx['schedule']['prediction_days'],
         f'{site}/{mid}: normalized completion mismatch')
    with Dataset(p) as ds:
        v=ds.variables['lignin_mean_minmax']; t=ds.variables['time']; depth=ds.variables['soil_node_depth_cm']
        need(v.dimensions==('time','soil_layer') and v.dtype==np.dtype('float64') and
             v.shape==(ctx['schedule']['prediction_days'],LAYER_COUNT) and v.units=='1' and
             t.calendar=='noleap' and ds.variables['soil_layer'][:].tolist()==list(range(1,LAYER_COUNT+1)) and
             depth.units=='cm' and np.array_equal(depth[:],ref['soil_node_depth_cm']),
             f'{site}/{mid}: normalized schema/geometry mismatch')
        dates=cftime.num2date(t[:],t.units,calendar=t.calendar)
        expected=noleap_dates(cftime.DatetimeNoLeap(int(ref['start'][:4]),1,1),len(dates))
        need(all(a==b for a,b in zip(dates,expected)) and len(dates)==len(expected) and
             norm_date(dates[-1])==ref['end'] and
             norm_date(dates[ctx['schedule']['phase_slices']['historical'][0]])==ctx['schedule']['historical_start'],
             f'{site}/{mid}: normalized decoded calendar mismatch')
        attrs={'site':site,'member_id':mid,'sample_row':i,'control_case':ref['control_case'],
               'reference_id':ref['reference_id'],'reference_sha256':ctx['up']['reference_sha256'],
               'raw_sha256':e['raw_sha256'],'normalization_period':ref['normalization_period'],
               'source_config_sha256':ref['source_config_sha256'],'surface_sha256':ref['surface_sha256'],
               'neon_csv_sha256':ref['neon_csv_sha256']}
        need(all(str(getattr(ds,k,None))==str(val) for k,val in attrs.items()),
             f'{site}/{mid}: normalized metadata identity mismatch')
        need(ds.input_mode=='two_segment' and ds.normalization==ref['normalization'] and
             ds.normalization_version==ref['version'] and
             ds.raw_producer_revision==ref['raw_producer_revision'] and
             json.loads(ds.raw_producer_implementation_sha256_json)==ref['raw_producer_implementation_sha256'] and
             json.loads(ds.phase_slices_json)==ref['phase_slices'] and
             json.loads(ds.year_map_json)==ref['year_map'] and
             json.loads(ds.physical_windows_json)==ref['physical_windows'] and
             json.loads(ds.normalization_consumer_json)==ctx['consumer'],
             f'{site}/{mid}: normalized phase/producer mismatch')
        masked=v[:]
        need(not np.ma.isMaskedArray(masked) or not np.ma.getmaskarray(masked).any(),
             f'{site}/{mid}: masked normalized data')
        values=np.asarray(masked,dtype=np.float64)
        need(np.all(np.isfinite(values)) and np.all((values>=0)&(values<=1)),
             f'{site}/{mid}: invalid normalized values')
    return values


def stage_values(values,schedule):
    a,b=schedule['phase_slices']['spinup']; c,d=schedule['phase_slices']['historical']
    need(a==0 and b==c and b-a==CYCLE_DAYS and d==values.shape[0] and d-c==schedule['historical_days'],
         'source phase slices/shape mismatch')
    return np.tile(values[a:b,:],(REPEATS,1)), values[c:d,:]


def metadata(ctx,i,stage,e):
    ref=ctx['reference']; sch=ctx['schedule']; mid=f'g{i:05d}'
    return {
        'member_id':mid,'sample_row':np.int32(i),'stage':stage,'profile_applicability':'LITR3+SOIL3',
        'reference_id':ref['reference_id'],'reference_sha256':ctx['up']['reference_sha256'],
        'reference_path':ctx['up']['reference_path'],'raw_sha256':e['raw_sha256'],
        'accepted_raw_index_sha256':ctx['up']['accepted_raw_index_sha256'],
        'normalization_version':ref['version'],'normalization_period':ref['normalization_period'],
        'normalization_reference_population':'all 1024 original site members; both prediction phases',
        'joint_lower':np.asarray(ref['lower'],dtype=np.float64),
        'joint_upper':np.asarray(ref['upper'],dtype=np.float64),
        'phase_slices_json':json.dumps(sch['phase_slices'],sort_keys=True),
        'source_windows_json':json.dumps(ref['physical_windows'],sort_keys=True),
        'year_map_json':json.dumps(ref['year_map'],sort_keys=True),
        'normalization_consumer_json':json.dumps(ref['normalization_consumer'],sort_keys=True),
        'raw_producer_revision':ref['raw_producer_revision'],
        'raw_producer_implementation_sha256_json':json.dumps(ref['raw_producer_implementation_sha256'],sort_keys=True),
        'source_config':ref['source_config'],'source_config_sha256':ref['source_config_sha256'],
        'surface_sha256':ref['surface_sha256'],'neon_csv_sha256':ref['neon_csv_sha256'],
        'native_spinup_run_dir':ctx['members'][i-1]['spinup_run_dir'],
        'native_historical_run_dir':ctx['members'][i-1]['historical_run_dir'],
        'source_prediction_start':ref['start'],'source_prediction_end':ref['end'],
        'selected_source_indices_json':json.dumps(sch['phase_slices'][stage]),
        'execution_start':sch['spinup_start'] if stage=='spinup' else sch['historical_start'],
        'execution_end':sch['spinup_end'] if stage=='spinup' else sch['historical_end'],
        'execution_end_exclusive':sch['spinup_end_exclusive'] if stage=='spinup' else sch['historical_end_exclusive'],
        'cycle_count':np.int32(REPEATS if stage=='spinup' else 1),
        'meteorology_note':('five-year 2018-2022 cycle repeated ten times; model year 0201 maps to 2018'
                            if stage=='spinup' else 'historical model and DATM years coincide'),
    }


def output_paths(root,site,mid,sch):
    base=root/site/'members'/mid
    return {'spinup':base/'efc_lignin_spinup_0201_0250.nc',
            'historical':base/sch['historical_filename']}


def audit_file(path, expected, ctx, i, stage, e):
    """Independent reopened-value and clock check; exact equality throughout."""
    ref=ctx['reference']; sch=ctx['schedule']; mid=f'g{i:05d}'
    days=sch['spinup_days'] if stage=='spinup' else sch['historical_days']
    start=SPIN_START if stage=='spinup' else cftime.DatetimeNoLeap(int(sch['historical_start'][:4]),1,1)
    need(Path(path).is_file() and Path(path).resolve()==Path(path),
         f'unsafe or missing forcing path: {path}')
    with Dataset(path) as ds:
        v=ds.variables['efc_lignin_scalar']; t=ds.variables['time']; dep=ds.variables['soil_node_depth_cm']
        need(ds.data_model=='NETCDF4' and v.dimensions==('time','levdcmp') and
             v.dtype==np.dtype('float64') and v.shape==(days,LAYER_COUNT) and v.units=='1' and
             t.dtype==np.dtype('int32') and t.calendar=='noleap' and
             t.units==f'days since {norm_date(start)} 00:00:00' and
             np.array_equal(t[:],np.arange(days,dtype=np.int32)) and
             np.array_equal(ds.variables['levdcmp'][:],np.arange(1,LAYER_COUNT+1)) and
             dep.units=='cm' and np.array_equal(dep[:],ref['soil_node_depth_cm']),
             f'{ctx["site"]}/{mid}/{stage}: output schema/clock/depth mismatch')
        dates=cftime.num2date(t[:],t.units,t.calendar)
        need(len(dates)==days and norm_date(dates[0])==norm_date(start) and
             norm_date(dates[-1])==(sch['spinup_end'] if stage=='spinup' else sch['historical_end']) and
             all(d.month!=2 or d.day!=29 for d in dates), f'{ctx["site"]}/{mid}/{stage}: date coverage mismatch')
        source=e['normalized']; sha=e['normalized_sha256']
        need(ds.source_file==source and ds.source_sha256==sha and ds.reference_sha256==ctx['up']['reference_sha256'] and
             ds.reference_id==ref['reference_id'] and ds.raw_sha256==e['raw_sha256'] and
             ds.site==ctx['site'] and ds.member_id==mid and int(ds.sample_row)==i and
             ds.control_case==ref['control_case'] and ds.stage==stage and
             ds.profile_applicability=='LITR3+SOIL3' and
             ds.normalization_period==ref['normalization_period'] and
             np.array_equal(ds.joint_lower,ref['lower']) and np.array_equal(ds.joint_upper,ref['upper']) and
             json.loads(ds.phase_slices_json)==ref['phase_slices'] and
             json.loads(ds.year_map_json)==ref['year_map'] and
             'LITR3+SOIL3' in v.comment and 'i_litr3 and i_soil3' in v.comment,
             f'{ctx["site"]}/{mid}/{stage}: output provenance mismatch')
        masked=v[:]
        need(not np.ma.isMaskedArray(masked) or not np.ma.getmaskarray(masked).any(),
             f'{ctx["site"]}/{mid}/{stage}: masked output')
        actual=np.asarray(masked)
        need(np.all(np.isfinite(actual)) and np.all((actual>=0)&(actual<=1)) and
             np.array_equal(actual,expected),f'{ctx["site"]}/{mid}/{stage}: scalar copy mismatch')
    return {'sha256':digest(path),'bytes':Path(path).stat().st_size,'days':days,
            'max_abs_discrepancy':0.0,'start':norm_date(start),
            'end':sch['spinup_end'] if stage=='spinup' else sch['historical_end']}


def assert_boundaries(values,spin,hist,sch):
    cycle=values[:CYCLE_DAYS,:]
    need(np.array_equal(spin,np.tile(cycle,(REPEATS,1))) and
         np.array_equal(hist,values[CYCLE_DAYS:,:]),'stage values do not match source')
    jump=cycle[0]-cycle[-1]
    for k in range(1,REPEATS):
        need(np.array_equal(spin[k*CYCLE_DAYS]-spin[k*CYCLE_DAYS-1],jump),
             f'cycle wrap {k} altered')
    need(np.array_equal(hist[0]-spin[-1],values[CYCLE_DAYS]-values[CYCLE_DAYS-1]),
         'historical transition altered')
    return float(np.max(np.abs(jump))),float(np.max(np.abs(hist[0]-spin[-1])))


def select_members(arg):
    if not arg: return list(range(1,1025))
    values=[int(x.removeprefix('g')) for x in arg.split(',')]
    need(values==sorted(set(values)) and all(1<=i<=1024 for i in values),'member selector must be ordered unique original IDs')
    return values


def check_attempt(root,kind,require_exists):
    root=Path(root).absolute()
    base=CAMP/'efc-prediction/ensemble/06c3c_joint_v1'/kind
    need(kind in ('test','operational') and root.parent==base and root.name.startswith('attempt') and
         root.name[7:].isdigit() and root.resolve().is_relative_to(CAMP.resolve()),
         f'unsafe attempt path {root}')
    need(root.is_dir() if require_exists else not root.exists(),f'attempt existence mismatch: {root}')
    if require_exists: need(root.resolve()==root, f'aliased attempt root: {root}')
    return root


def init_attempt(root,kind):
    root=check_attempt(root,kind,False)
    # Avoid opening any existing root through a symlink or alias. Only fresh
    # campaign-owned paths are created; no other tree is ever cleaned.
    root.mkdir(parents=True,exist_ok=False)
    (root/'attempt_identity.json').write_text(json.dumps({
        'kind':kind,'phase':'06C3-C','upstream_summary_sha256':SHA['up'],
        'handoff_summary_sha256':SHA['handoff'],'native_summary_sha256':SHA['native'],
        'script_sha256':digest(__file__),
        'exporter_sha256':digest(CAMP/'scripts/export_efc_lignin_forcing.py'),
        'created_utc':dt.datetime.now(dt.timezone.utc).isoformat()},indent=2)+'\n')
    return root


def verify_attempt(root,kind):
    root=check_attempt(root,kind,True)
    identity=json.loads((root/'attempt_identity.json').read_text())
    need(identity['kind']==kind and identity['upstream_summary_sha256']==SHA['up'] and
         identity['handoff_summary_sha256']==SHA['handoff'] and
         identity['script_sha256']==digest(__file__) and
         identity['exporter_sha256']==digest(CAMP/'scripts/export_efc_lignin_forcing.py'),
         'attempt source/code identity mismatch')
    return root


def export_member(ctx,root,i):
    e=ctx['index'][i-1]; mid=f'g{i:05d}'; sch=ctx['schedule']; ref=ctx['reference']
    vals=read_normalized(ctx,i)
    spin,hist=stage_values(vals,sch)
    wrap,transition=assert_boundaries(vals,spin,hist,sch)
    paths=output_paths(root,ctx['site'],mid,sch)
    for stage,arr in [('spinup',spin),('historical',hist)]:
        path=paths[stage]
        need(path.parent.resolve()==path.parent and path.resolve()==path,
             f'{ctx["site"]}/{mid}/{stage}: aliased output path')
        if path.exists():
            audit_file(path,arr,ctx,i,stage,e)  # strict same-input reuse only
            continue
        path.parent.mkdir(parents=True,exist_ok=True)
        temp=path.with_name('.'+path.name+'.tmp-'+uuid.uuid4().hex)
        start=SPIN_START if stage=='spinup' else cftime.DatetimeNoLeap(int(sch['historical_start'][:4]),1,1)
        try:
            srcmeta={'src_units':f'days since {ref["start"]}', 'src_calendar':'noleap','depth_units':'cm'}
            write_output(str(temp),arr,np.asarray(ref['soil_node_depth_cm'],dtype=np.float64),
                         np.arange(len(arr),dtype=np.int32),f'days since {norm_date(start)} 00:00:00',
                         e['normalized'],e['normalized_sha256'],srcmeta,ctx['site'],ref['control_case'],
                         ref['normalization'],ref['normalization_period'],metadata(ctx,i,stage,e))
            audit_file(temp,arr,ctx,i,stage,e)
            os.link(temp,path)  # atomic publish without overwriting a concurrent writer
        finally:
            temp.unlink(missing_ok=True)
    return {'site':ctx['site'],'member_id':mid,'sample_row':i,
            'cycle_wrap_abs_max':wrap,'historical_transition_abs_max':transition}


def export_site(ctx,root,ids):
    site=ctx['site']; sdir=root/site
    need(not (sdir/'manifest/validation_summary.json').exists(),f'{site}: accepted site already published')
    sdir.mkdir(exist_ok=True)
    (sdir/'logs').mkdir(exist_ok=True)
    refcopy=sdir/'manifest/shared_reference.json'
    need(refcopy.parent.resolve()==refcopy.parent and refcopy.resolve()==refcopy,
         f'{site}: aliased reference-copy path')
    refcopy.parent.mkdir(exist_ok=True)
    if refcopy.exists():
        need(digest(refcopy)==ctx['up']['reference_sha256'],f'{site}: reference copy differs')
    else:
        temp=refcopy.with_name('.shared_reference.tmp-'+uuid.uuid4().hex)
        shutil.copyfile(ctx['up']['reference_path'],temp)
        need(digest(temp)==ctx['up']['reference_sha256'],f'{site}: reference copy failed')
        try: os.link(temp,refcopy)
        finally: temp.unlink(missing_ok=True)
    diagnostics=[]
    for j,i in enumerate(ids,1):
        diagnostics.append(export_member(ctx,root,i))
        if j%128==0: print(site,'exported',j,'of',len(ids),flush=True)
    # Attempt-local progress only. Published member index is independent audit.
    (sdir/'logs/export_progress.json').write_text(json.dumps({'members':len(ids),'diagnostics':diagnostics},indent=2)+'\n')
    print(site,'export complete',len(ids),flush=True)


def validate_site(ctx,root,ids,kind):
    site=ctx['site']; sch=ctx['schedule']; sdir=root/site
    need(digest(sdir/'manifest/shared_reference.json')==ctx['up']['reference_sha256'],f'{site}: reference copy changed')
    full=ids==list(range(1,1025))
    if kind=='operational': need(full,f'{site}: operational selection incomplete')
    rows=[]; maxwrap=0.0; maxtransition=0.0; bytes_total=0
    for j,i in enumerate(ids,1):
        mid=f'g{i:05d}'; e=ctx['index'][i-1]
        vals=read_normalized(ctx,i)
        spin,hist=stage_values(vals,sch)
        wrap,transition=assert_boundaries(vals,spin,hist,sch)
        maxwrap=max(maxwrap,wrap);maxtransition=max(maxtransition,transition)
        paths=output_paths(root,site,mid,sch)
        results={stage:audit_file(paths[stage],arr,ctx,i,stage,e)
                 for stage,arr in [('spinup',spin),('historical',hist)]}
        bytes_total+=sum(x['bytes'] for x in results.values())
        rows.append({'site':site,'member_id':mid,'sample_row':i,
                     'normalized_source':e['normalized'],'normalized_sha256':e['normalized_sha256'],
                     'raw_sha256':e['raw_sha256'],'reference_id':ctx['reference']['reference_id'],
                     'reference_sha256':ctx['up']['reference_sha256'],
                     'spinup_efc_lignin_file':str(paths['spinup']),'historical_efc_lignin_file':str(paths['historical']),
                     'spinup_sha256':results['spinup']['sha256'],'historical_sha256':results['historical']['sha256'],
                     'spinup_start':sch['spinup_start'],'spinup_end':sch['spinup_end'],'spinup_days':sch['spinup_days'],
                     'historical_start':sch['historical_start'],'historical_end':sch['historical_end'],
                     'historical_end_exclusive':sch['historical_end_exclusive'],
                     'historical_days':sch['historical_days'],'historical_years':sch['historical_years'],
                     'spinup_bytes':results['spinup']['bytes'],'historical_bytes':results['historical']['bytes'],
                     'cycle_wrap_abs_max':wrap,'historical_transition_abs_max':transition,
                     'spinup_shape':[sch['spinup_days'],LAYER_COUNT],
                     'historical_shape':[sch['historical_days'],LAYER_COUNT],
                     'soil_layer':ctx['reference']['soil_layer'],
                     'soil_node_depth_cm':ctx['reference']['soil_node_depth_cm'],
                     'reference_lower':ctx['reference']['lower'],
                     'reference_upper':ctx['reference']['upper'],
                     'normalization_period':ctx['reference']['normalization_period'],
                     'phase_slices':sch['phase_slices'],
                     'source_windows':ctx['reference']['physical_windows'],
                     'spinup_layer_min':spin.min(axis=0).tolist(),
                     'spinup_layer_max':spin.max(axis=0).tolist(),
                     'historical_layer_min':hist.min(axis=0).tolist(),
                     'historical_layer_max':hist.max(axis=0).tolist(),
                     'cycle_wrap_by_layer':(spin[CYCLE_DAYS]-spin[CYCLE_DAYS-1]).tolist(),
                     'historical_transition_by_layer':(hist[0]-spin[-1]).tolist(),
                     'max_abs_discrepancy':0.0})
        if j%128==0: print(site,'validated',j,'of',len(ids),flush=True)
    member_root=sdir/'members'
    need(member_root.is_dir() and
         sorted(p.name for p in member_root.iterdir())==[f'g{i:05d}' for i in ids],
         f'{site}: unexpected/missing member output directory')
    for i in ids:
        mid=f'g{i:05d}'; expected=set(output_paths(root,site,mid,sch).values())
        need(set((member_root/mid).iterdir())==expected,
             f'{site}/{mid}: unexpected/missing forcing file')
    suffix='' if full else '_pilot'
    mdir=sdir/'manifest'; mdir.mkdir(exist_ok=True)
    csvpath=mdir/f'forcing_members{suffix}.csv'; indexpath=mdir/f'forcing_index{suffix}.jsonl'; summarypath=mdir/f'validation_summary{suffix}.json'
    for p in (csvpath,indexpath,summarypath): need(not p.exists(),f'{site}: manifest exists {p}')
    with csvpath.open('x',newline='') as f:
        fields=['site','member_id','sample_row','spinup_efc_lignin_file','historical_efc_lignin_file',
                'spinup_sha256','historical_sha256','reference_id','reference_sha256','normalized_sha256',
                'historical_start','historical_end','historical_end_exclusive','historical_days','historical_years',
                'spinup_start','spinup_end','spinup_days']
        writer=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');writer.writeheader();writer.writerows(rows)
    with indexpath.open('x') as f:
        for row in rows: f.write(json.dumps(row,sort_keys=True)+'\n')
    # Read back after publication of data, before site acceptance.
    with csvpath.open(newline='') as f: checkrows=list(csv.DictReader(f))
    need(len(checkrows)==len(ids) and [r['member_id'] for r in checkrows]==[f'g{i:05d}' for i in ids] and
         len({r['spinup_efc_lignin_file'] for r in checkrows})==len(ids) and
         len({r['historical_efc_lignin_file'] for r in checkrows})==len(ids),f'{site}: manifest readback failed')
    record={'site':site,'accepted':True,'members':len(ids),'files':2*len(ids),
            'schedule':sch,'reference_copy':str(mdir/'shared_reference.json'),
            'reference_sha256':ctx['up']['reference_sha256'],
            'forcing_members_csv':str(csvpath),'forcing_members_csv_sha256':digest(csvpath),
            'forcing_index':str(indexpath),'forcing_index_sha256':digest(indexpath),
            'normalized_index_sha256':ctx['up']['normalized_index_sha256'],
            'accepted_raw_index_sha256':ctx['up']['accepted_raw_index_sha256'],
            'source_handoff_sha256':ctx['handoff']['site_handoff_sha256'],
            'storage_bytes':bytes_total,'scalar_layer_days':len(ids)*LAYER_COUNT*(sch['spinup_days']+sch['historical_days']),
            'max_abs_discrepancy':0.0,'max_cycle_wrap_abs':maxwrap,'max_historical_transition_abs':maxtransition,
            'validation':'independent full NetCDF reopen; exact source/stage comparison; decoded noleap date and provenance checks'}
    summarypath.write_text(json.dumps(record,indent=2)+'\n')
    print(site,'accepted',len(ids), 'members',flush=True)


def expected_finalization_counts(site_records):
    """Check reported coverage against each independently verified site contract.

    Each tuple is (site validation record, verified schedule, declared population,
    validated layer count). The expected totals never use reported coverage.
    """
    expected_members = expected_files = expected_layerdays = expected_historical_memberdays = 0
    for record, schedule, population, layers in site_records:
        need(population == 1024 and layers == LAYER_COUNT,
             f"{record['site']}: declared population/layers mismatch")
        need(record['schedule'] == schedule, f"{record['site']}: schedule mismatch")
        memberdays = population * (schedule['spinup_days'] + schedule['historical_days'])
        layerdays = memberdays * layers
        need(record['members'] == population and record['files'] == 2 * population and
             record['scalar_layer_days'] == layerdays,
             f"{record['site']}: reported site coverage mismatch")
        expected_members += population
        expected_files += 2 * population
        expected_layerdays += layerdays
        expected_historical_memberdays += population * schedule['historical_days']
    need(len(site_records) == len(SITES) and expected_members == 4096 and expected_files == 8192,
         'approved four-site population mismatch')
    return expected_members, expected_files, expected_layerdays, expected_historical_memberdays


def finalize(root):
    jobs_path=root/'job_records.json'
    need(jobs_path.is_file(), 'missing recorded site job evidence')
    jobs=json.loads(jobs_path.read_text())
    need([j['site'] for j in jobs]==list(SITES) and all(
         j['state']=='COMPLETED' and j['exit_code']=='0:0' and
         j['qos']=='shared' and j['account']=='m4803' and
         digest(j['script'])==j['script_sha256'] and
         Path(j['script']).resolve().is_relative_to(root.resolve())
         for j in jobs), 'site scheduler evidence incomplete/mismatched')
    sites=[]; site_contracts=[]; members=files=bytes_total=layerdays=0
    for site in SITES:
        ctx=load_site(site)
        p=root/site/'manifest/validation_summary.json'
        need(p.is_file(),f'{site}: missing accepted validation summary')
        x=json.loads(p.read_text());sch=ctx['schedule']
        need(x['accepted'] is True and
             x['reference_sha256']==ctx['up']['reference_sha256'],f'{site}: incomplete site acceptance')
        for field,hashfield in [('forcing_members_csv','forcing_members_csv_sha256'),('forcing_index','forcing_index_sha256')]:
            need(digest(x[field])==x[hashfield],f'{site}: manifest changed')
        sites.append({'site':site,'validation_summary':str(p),'validation_summary_sha256':digest(p),**x})
        site_contracts.append((x, sch, len(ctx['members']), len(ctx['reference']['soil_layer'])))
        members+=x['members'];files+=x['files'];bytes_total+=x['storage_bytes'];layerdays+=x['scalar_layer_days']
    expected_members, expected_files, expected_layerdays, expected_historical_memberdays = (
        expected_finalization_counts(site_contracts))
    need((members, files, layerdays) == (expected_members, expected_files, expected_layerdays) and
         sum(x['members'] * x['schedule']['historical_days'] for x in sites) == expected_historical_memberdays,
         'four-site aggregate coverage mismatch')
    out=root/'forcing_summary.json';need(not out.exists(),'root summary already exists')
    record={'phase':'06C3-C','accepted':True,'members':members,'files':files,'scalar_layer_days':layerdays,
            'scalar_bytes_expected':layerdays*8,'storage_bytes_actual':bytes_total,
            'upstream_summary_sha256':SHA['up'],'handoff_summary_sha256':SHA['handoff'],
            'native_summary_sha256':SHA['native'],'raw_summary_sha256':SHA['raw'],
            'attempt_identity_sha256':digest(root/'attempt_identity.json'),
            'site_jobs':jobs,'job_records_sha256':digest(jobs_path),
            'runtime_campaign_head':subprocess.check_output(['git','-C',str(CAMP),'rev-parse','HEAD'],text=True).strip(),
            'implementation_sha256':{'prepare_06c3c_ensemble_forcing.py':digest(__file__),
                 'export_efc_lignin_forcing.py':digest(CAMP/'scripts/export_efc_lignin_forcing.py')},
            'sites':sites}
    out.write_text(json.dumps(record,indent=2)+'\n')
    print(out,flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=('preflight','init','export-site','validate-site','finalize'))
    p.add_argument('--site',choices=SITES)
    p.add_argument('--members',help='ordered comma-separated original IDs for test pilot only')
    p.add_argument('--attempt-root',type=Path)
    p.add_argument('--kind',choices=('test','operational'),default='test')
    a=p.parse_args()
    if a.mode=='preflight':
        for site in ([a.site] if a.site else SITES):
            c=load_site(site);print(site,c['schedule']['historical_start'],c['schedule']['historical_end'],
                                    c['schedule']['historical_days'],len(c['index']),flush=True)
        return
    need(a.attempt_root is not None,'--attempt-root required')
    if a.mode=='init': init_attempt(a.attempt_root,a.kind);return
    root=verify_attempt(a.attempt_root,a.kind)
    if a.mode=='finalize':
        need(a.kind=='operational','finalize requires operational attempt')
        finalize(root);return
    need(a.site,'--site required')
    ids=select_members(a.members)
    if a.kind=='operational': need(len(ids)==1024,'operational requires all original members')
    c=load_site(a.site)
    if a.mode=='export-site': export_site(c,root,ids)
    elif a.mode=='validate-site': validate_site(c,root,ids,a.kind)


if __name__=='__main__':
    try: main()
    except (ValueError,KeyError,FileNotFoundError,OSError) as exc:
        print(f'ERROR [06C3-C]: {exc}',file=sys.stderr)
        raise SystemExit(2)
