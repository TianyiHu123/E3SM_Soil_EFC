#!/usr/bin/env python3
"""Fail-closed, read-only 06C2 inventory audit and 06C3 source handoff writer.

Only the new output directory is written. Native payload validation is inherited
from the accepted 06C2 validator; three separated members/site get header and
selected physical-bound probes. No EFC calculation occurs here.
"""
import argparse
import configparser
import csv
import hashlib
import json
import subprocess
from pathlib import Path

import numpy as np

SITES = ('ABBY', 'JERC', 'OSBS', 'SOAP')
SUMMARY_SHA = 'b04e2dfb57cdeb2f5654aec39409a2d0f57647be59e7dedb9f4b6c79ca4e6a77'
UPSTREAM_REV = '9f3cf388905c12d136365d5afb032060e680cd4a'
MATRIX_SHA = 'fc5524902e98b801f5130147779eb38f44695143b1f30e10555e7a8156905b23'
PARM_SHA = '77faf93901e6cb0d7a8d8f31ed161161d573ac26f12515b36e61f979ecea87bf'
UNITS = {'TSOI': 'K', 'H2OSOI': 'mm3/mm3', 'NPP': 'gC/m^2/s'}
EPOCHS = {'spinup': 'days since 0001-01-01 00:00:00', 'historical': 'days since 2018-01-01 00:00:00'}
HOURS = {'spinup': 87600, 'historical': 61320}
START = {'spinup': '0201-01-01 00:00:00', 'historical': '2018-01-01 00:00:00'}
END = {'spinup': '0211-01-01 00:00:00', 'historical': '2025-01-01 00:00:00'}
YEAR_MAP = [
    {'source_model_year': f'{y:04d}', 'meteorological_year': m, 'predictor_year': p,
     'input_sequence_year': i, 'predicted_sequence_year': i - 1 if i > 1 else None}
    for i, (y, m, p) in enumerate(
        [(205, 2022, 2012), (206, 2018, 2013), (207, 2019, 2014),
         (208, 2020, 2015), (209, 2021, 2016), (210, 2022, 2017)] +
        [(y, y, y) for y in range(2018, 2025)], 1)
]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def same_file(path, expected, label, must_exist=True):
    p = Path(path)
    require(p.is_absolute() and p.resolve() == Path(expected).resolve(), f'{label}: wrong path {p}')
    if must_exist:
        require(p.is_file() and p.stat().st_size > 0, f'{label}: absent/empty {p}')
    return p


def validate_member(row, site, n, meta, geometry=None, check_files=True):
    mid = f'g{n:05d}'
    tag = f'{site}/{mid}'
    require(row['site'] == site and row['member_id'] == mid and row['sample_row'] == n and row['success'] is True,
            f'{tag}: site/member/row/success mismatch')
    final, hist = meta['production_cases']
    require(row['final_case'] == final and row['historical_case'] == hist, f'{tag}: case mismatch')
    orig = Path(meta['original_root']) / site / 'UQ' / meta['original_checkpoint_case'] / mid
    require(row['source_checkpoint_dir'] == str(orig) and row['source_reference_case'] == meta['original_checkpoint_case']
            and row['source_reference_date'] == '0201-01-01', f'{tag}: source identity mismatch')
    if check_files:
        require(orig.is_dir() and orig.resolve() == orig, f'{tag}: missing/aliased original source directory')
    root = Path(meta['production_root']) / site / 'runs' / 'UQ'
    for stage, case, key, date in [('spinup', final, 'spinup_run_dir', '0211-01-01-00000'),
                                   ('historical', hist, 'historical_run_dir', '2025-01-01-00000')]:
        run = root / case / mid
        require(row[key] == str(run), f'{tag}: wrong {stage} run directory')
        if check_files:
            require(run.resolve() == run and run.is_dir(), f'{tag}: missing/aliased run directory {run}')
        restart = run / f'{case}.elm.r.{date}.nc'
        same_file(row[f'{stage}_terminal_land_restart'], restart, f'{tag} {stage} restart', check_files)
        p = row['parameters'][stage]
        require(p['sample_row'] == n and p['sha256'] == row['parameters']['spinup']['sha256'],
                f'{tag}: parameter row/stage mismatch')
        same_file(p['path'], run / f'clm_params_{n:05d}.nc', f'{tag} {stage} parameter', check_files)
        products = row['products'][stage]
        require(all(v in products for v in UNITS), f'{tag}: missing driver metadata')
        for var, unit in UNITS.items():
            product = products[var]
            shape = [HOURS[stage], 15, 1] if var != 'NPP' else [HOURS[stage], 1]
            expected = {'calendar': 'noleap', 'cell_methods': 'time: mean', 'start': START[stage],
                        'end': END[stage], 'time_units': EPOCHS[stage], 'physical_hours': HOURS[stage],
                        'variable_units': unit, 'variable_shape': shape}
            require(all(product.get(k) == v for k, v in expected.items()), f'{tag}: {stage}/{var} metadata mismatch')
            if var != 'NPP':
                require(product['levgrnd'] == 15 and product['levgrnd_m'] == row['levgrnd_m'],
                        f'{tag}: {stage}/{var} depth mismatch')
            same_file(product['path'], run / f'{var}.nc', f'{tag} {stage}/{var}', check_files)
    require(row['spinup_windows'] == {'full': [201, 210, 87600], 'last_six': [205, 210, 52560],
                                     'last_year': [210, 210, 8760]}, f'{tag}: spinup windows mismatch')
    require(row['historical_window'] == [2018, 2024, 61320], f'{tag}: historical window mismatch')
    require(row['spinup_annual_h0'] == {'annual_intervals': 10, 'start': '0201-01-01', 'end': '0211-01-01'},
            f'{tag}: annual h0 mismatch')
    require(row['active_decomposition_layer_indices'] == list(range(10)) and row['active_soil_column'] == 0,
            f'{tag}: active geometry mismatch')
    depths = row['levgrnd_m']
    require(len(depths) == 15 and all(np.isfinite(depths)) and all(b > a for a, b in zip(depths, depths[1:])),
            f'{tag}: invalid soil depths')
    if geometry is not None:
        require(np.allclose(depths, geometry, rtol=0, atol=1e-8), f'{tag}: inconsistent geometry')
    return depths


def validate_inventory(path, digest, site, meta, count=1024, check_files=True):
    require(sha(path) == digest, f'{site}: inventory SHA-256 mismatch')
    rows = []
    with Path(path).open() as stream:
        for line in stream:
            rows.append(json.loads(line))
    require(len(rows) == count, f'{site}: inventory count {len(rows)} != {count}')
    geom = None
    for n, row in enumerate(rows, 1):
        geom = validate_member(row, site, n, meta, geom, check_files)
    return rows, geom


def probe_product(path, stage, var, depths):
    import cftime
    import netCDF4
    with netCDF4.Dataset(path) as ds:
        t = ds.variables['time']
        b = ds.variables[t.bounds]
        v = ds.variables[var]
        require(t.calendar == 'noleap' and t.units == EPOCHS[stage] and b.shape == (HOURS[stage], 2),
                f'{path}: time header mismatch')
        require(v.units == UNITS[var] and v.cell_methods == 'time: mean' and list(v.shape) ==
                ([HOURS[stage], 15, 1] if var != 'NPP' else [HOURS[stage], 1]), f'{path}: variable header mismatch')
        if var != 'NPP':
            require(np.allclose(ds.variables['levgrnd'][:], depths, rtol=0, atol=1e-8), f'{path}: depth header mismatch')
        origin = cftime.DatetimeNoLeap(201, 1, 1) if stage == 'spinup' else cftime.DatetimeNoLeap(2018, 1, 1)
        indices = [0, HOURS[stage] // 2, HOURS[stage] - 1]
        if stage == 'spinup':
            indices += [35040, 78840]
        for idx in indices:
            expected_start = float(cftime.date2num(origin, t.units, 'noleap')) + idx / 24
            bound = np.asarray(b[idx, :], dtype=float)
            require(np.all(np.isfinite(bound)) and np.allclose(bound, [expected_start, expected_start + 1/24],
                    rtol=0, atol=1e-6), f'{path}: physical interval {idx} mismatch')
            require(t.dtype == np.dtype('float32') and float(t[idx]) == float(np.float32(bound[1])),
                    f'{path}: native rounded end timestamp {idx} mismatch')


def prepare(summary_path, output_dir, neon_root, upstream_root):
    import sys
    summary_path = Path(summary_path).resolve()
    summary_sha = sha(summary_path)
    require(summary_sha == SUMMARY_SHA, 'accepted 06C2 completion summary SHA-256 mismatch')
    summary = json.loads(summary_path.read_text())
    production_root = Path(summary['production_root']).resolve()
    output_dir = Path(output_dir).resolve()
    require(output_dir.parent == production_root.parent and output_dir.name.startswith('06c3_handoff'),
            'output must be a fresh 06c3_handoff* sibling of 06c2_native')
    require(not output_dir.exists(), f'output exists: {output_dir}')
    require(summary['all_sites_accepted'] is True and summary['accepted_member_count'] == 4096 and
            summary['campaign_plan_revision'] == '1524e9c5fe14b10b709bbee367778d8f1f26c632',
            'unaccepted summary/plan')
    require([s['site'] for s in summary['sites']] == list(SITES), 'site order mismatch')
    require(Path(upstream_root).resolve().is_dir(), 'upstream root missing')
    upstream_rev = subprocess.check_output(['git', '-C', str(upstream_root), 'rev-parse', 'HEAD'], text=True).strip()
    require(upstream_rev == UPSTREAM_REV, 'reviewed upstream revision mismatch')
    sys.path.insert(0, str(Path(upstream_root).resolve()))
    from elm.config import load_case_config
    from elm.surface import load_soil_properties
    prepared = []
    for s in summary['sites']:
        site = s['site']
        v = s['production_validation']
        require(v['site_acceptance'] is True and v['accepted_members'] == s['members'] == 1024 and v['failed_members'] == 0,
                f'{site}: incomplete production acceptance')
        require(s['sample_matrix_sha256'] == MATRIX_SHA and s['parameter_list_sha256'] == PARM_SHA,
                f'{site}: parameter design identity mismatch')
        require(s['stage_schedule'] == {'spinup_start': '0201-01-01', 'spinup_end': '0211-01-01',
                'historical_start': '2018-01-01', 'historical_end': '2025-01-01',
                'spinup_DATM': [201, 2018, 2022], 'historical_DATM': [2018, 2018, 2024], 'EFC': 'OFF'},
                f'{site}: stage schedule mismatch')
        for stage in ('final_spinup', 'historical'):
            j = s['stage_jobs'][stage]
            require(j['scheduler']['state'] == 'COMPLETED' and j['scheduler']['exit_code'] == '0:0',
                    f'{site}: retry stage {stage} not successful')
        require(s['stage_jobs']['historical']['dependency'] == f"afterok:{s['stage_jobs']['final_spinup']['job_id']}",
                f'{site}: historical dependency mismatch')
        j = s['validation_job']
        require(j['qos'] == 'shared' and j['scheduler']['state'] == 'COMPLETED' and j['scheduler']['exit_code'] == '0:0'
                and j['validator_sha256'] == sha(Path(summary_path.parent.parent) / 'scripts/validate_06c2_production.py'),
                f'{site}: corrected validation job mismatch')
        for path_key, hash_key in [('config', 'config_sha256'), ('manifest', 'manifest_sha256'),
                                   ('source_stat_snapshot', 'source_stat_snapshot_sha256')]:
            require(sha(s[path_key]) == s[hash_key], f'{site}: {path_key} digest mismatch')
        cfg = configparser.ConfigParser()
        cfg.read(s['config'])
        prefix = cfg['simulation']['case_names']
        require(s['production_cases'] == [prefix + '_I1850CNPRDCTCBC', prefix + '_I20TRCNPRDCTCBC'],
                f'{site}: config case identity mismatch')
        require(cfg['ensemble']['nsamples'] == '1024' and cfg['ensemble']['ensemble_file'] ==
                str(Path(summary['original_root']) / 'params/sobol18_1024.txt') and cfg['ensemble']['parm_list'] ==
                str(Path(summary['original_root']) / 'params/NEON_ppe2_vertc_parmfile'),
                f'{site}: config original design mismatch')
        require(sha(cfg['ensemble']['ensemble_file']) == MATRIX_SHA and sha(cfg['ensemble']['parm_list']) == PARM_SHA,
                f'{site}: original design file mismatch')
        require(cfg['case_options']['paramfile'] == s['original_baseline_parameter_file'] and
                Path(s['original_baseline_parameter_file']).is_file(), f'{site}: baseline parameter file mismatch')
        require(s['native_executable_sha256'] == sha(production_root / site / 'build/native/e3sm.exe'),
                f'{site}: native executable mismatch')
        expected_inventory = production_root / site / 'manifest/validated_members.jsonl'
        same_file(v['inventory'], expected_inventory, f'{site} inventory')
        meta = {**summary, **s}
        rows, geom = validate_inventory(v['inventory'], v['inventory_sha256'], site, meta)
        surf = Path(cfg['case_options']['surffile'])
        neon = Path(neon_root) / f'{site}_surfaceData.csv'
        require(surf.is_file() and neon.is_file(), f'{site}: surface or NEON CSV missing')
        upstream_cfg = load_case_config(s['config'])
        require(upstream_cfg.case_name == prefix, f'{site}: upstream control-case mismatch')
        props = load_soil_properties(str(surf), str(neon), site, np.array(geom) * 100)
        require(props is not None, f'{site}: upstream static input load failed')
        for n in (1, 513, 1024):
            row = rows[n-1]
            for stage in ('spinup', 'historical'):
                for var in UNITS:
                    probe_product(row['products'][stage][var]['path'], stage, var, geom)
        prepared.append((site, s, rows, geom, prefix, surf, neon))
    output_dir.mkdir()
    site_summaries = []
    for site, s, rows, geom, prefix, surf, neon in prepared:
        site_dir = output_dir / site
        site_dir.mkdir()
        csv_path = site_dir / 'members.csv'
        with csv_path.open('w', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=['site', 'member_id', 'sample_row', 'spinup_run_dir', 'historical_run_dir'])
            writer.writeheader()
            for row in rows:
                writer.writerow({k: row[k] for k in writer.fieldnames})
        record = {
            'contract_version': '06c3a-v1', 'site': site, 'count': 1024, 'member_order': 'g00001..g01024',
            'accepted_inventory': s['production_validation']['inventory'],
            'accepted_inventory_sha256': s['production_validation']['inventory_sha256'],
            'members_csv': str(csv_path), 'members_csv_sha256': sha(csv_path),
            'source_config': s['config'], 'source_config_sha256': s['config_sha256'],
            'control_case': prefix, 'final_case': s['production_cases'][0], 'historical_case': s['production_cases'][1],
            'original_reference_case': s['original_checkpoint_case'], 'original_reference_date': '0201-01-01',
            'sample_matrix_sha256': MATRIX_SHA, 'parameter_list_sha256': PARM_SHA,
            'native_executable_sha256': s['native_executable_sha256'],
            'baseline_parameter_file': s['original_baseline_parameter_file'],
            'surface_file': str(surf), 'surface_sha256': sha(surf),
            'neon_csv': str(neon), 'neon_csv_sha256': sha(neon),
            'driver_file_names': ['TSOI.nc', 'H2OSOI.nc', 'NPP.nc'],
            'driver_units': UNITS, 'calendar': 'noleap', 'hourly_cell_methods': 'time: mean',
            'source_epochs': EPOCHS, 'source_windows': {
                'spinup_full': ['0201-01-01', '0211-01-01', 87600],
                'spinup_predictor_slice': ['0205-01-01', '0211-01-01', 52560],
                'spinup_antecedent': ['0205-01-01', '0206-01-01', 8760],
                'spinup_final_year': ['0210-01-01', '0211-01-01', 8760],
                'historical': ['2018-01-01', '2025-01-01', 61320]},
            'model_meteorology_synthetic_year_map': YEAR_MAP,
            'daily_input_days': 4745, 'warmup_days': 365, 'prediction_days': 4380,
            'prediction_calendar': ['2013-01-01', '2024-12-31'],
            'prediction_slices_zero_based_half_open': {'spinup': [0, 1825], 'historical': [1825, 4380]},
            'joint_reference_id': f'{site}-lignin-joint-06c3-v1',
            'levgrnd_m': geom, 'active_decomposition_layer_indices_zero_based': list(range(10)),
            'representative_header_and_bounds_members': ['g00001', 'g00513', 'g01024'],
            'audit_scope': 'all-member identity, metadata and driver availability; representative NetCDF header/selected bounds; native payload acceptance inherited from 06C2',
            'current_upstream_loader_compatible': False,
        }
        record_path = site_dir / 'site_handoff.json'
        record_path.write_text(json.dumps(record, indent=2) + '\n')
        site_summaries.append({'site': site, 'members': 1024, 'members_csv': str(csv_path),
                               'members_csv_sha256': sha(csv_path), 'site_handoff': str(record_path),
                               'site_handoff_sha256': sha(record_path), 'accepted_inventory_sha256': s['production_validation']['inventory_sha256'],
                               'surface_sha256': sha(surf), 'neon_csv_sha256': sha(neon)})
    output = {'phase': '06C3-A', 'contract_version': '06c3a-v1', 'source_summary': str(summary_path),
              'source_summary_sha256': summary_sha, 'upstream_baseline': UPSTREAM_REV,
              'site_order': list(SITES), 'accepted_members': 4096, 'new_model_jobs': 0, 'new_prediction_jobs': 0,
              'sites': site_summaries}
    index = output_dir / 'handoff_summary.json'
    index.write_text(json.dumps(output, indent=2) + '\n')
    return index


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--summary', required=True)
    ap.add_argument('--output-dir', required=True)
    ap.add_argument('--neon-csv-root', default='/pscratch/sd/t/tianyihu/CTSM_Hu/neon_surffiles')
    ap.add_argument('--upstream-root', default='/pscratch/sd/t/tianyihu/efc-model-refactor')
    args = ap.parse_args()
    print(prepare(args.summary, args.output_dir, args.neon_csv_root, args.upstream_root))


if __name__ == '__main__':
    main()
