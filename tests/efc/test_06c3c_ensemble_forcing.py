"""Scheduler-free campaign forcing mapping tests, including variable historical windows."""
import configparser
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

import cftime
from netCDF4 import Dataset
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
import prepare_06c3c_ensemble_forcing as m
from export_efc_lignin_forcing import write_output


def fixture(start, years):
    cfg=configparser.ConfigParser()
    cfg['run_lengths']={'trans_startyear':str(start),'nyears_trans':str(years)}
    hdays=years*365; hend=start+years
    native={'stage_schedule':{'historical_start':f'{start:04d}-01-01',
        'historical_end':f'{hend:04d}-01-01','historical_DATM':[2015,2015,2025]}}
    ymap=[]
    for i in range(6+years):
        ymap.append({'source_model_year':f'{205+i:04d}' if i<6 else f'{start+i-6:04d}',
                     'meteorological_year':2018+((i-1)%5) if i<6 else start+i-6,
                     'predictor_year':start-6+i if i<6 else start+i-6,
                     'input_sequence_year':i+1,'predicted_sequence_year':i or None})
    window=[f'{start:04d}-01-01',f'{hend:04d}-01-01',hdays*24]
    pred_days=1825+hdays
    phases={'spinup':[0,1825],'historical':[1825,pred_days]}
    handoff={'source_windows':{'historical':window},'prediction_days':pred_days,
             'prediction_calendar':[f'{start-5:04d}-01-01',f'{hend-1:04d}-12-31'],
             'prediction_slices_zero_based_half_open':phases,
             'model_meteorology_synthetic_year_map':ymap}
    ref={'physical_windows':{'historical':window},'phase_slices':phases,
         'prediction_days':pred_days,'start':f'{start-5:04d}-01-01',
         'end':f'{hend-1:04d}-12-31',
         'normalization_period':f'{start-5:04d}-01-01/{hend-1:04d}-12-31',
         'year_map':ymap,'soil_layer':list(range(1,11)),
         'soil_node_depth_cm':[float(x) for x in range(1,11)],
         'depth_units':'cm','calendar':'noleap','lower':[0.0]*10,'upper':[1.0]*10}
    return cfg,native,handoff,ref


class Mapping(unittest.TestCase):
    def test_finalization_counts_from_mixed_verified_schedules(self):
        contracts=[]
        for site,(start,years) in zip(m.SITES,[(2018,7),(2019,4),(2016,9),(2020,3)]):
            schedule=m.history_schedule(*fixture(start,years))
            record={'site':site,'schedule':schedule,'members':1024,'files':2048,
                    'scalar_layer_days':1024*10*(schedule['spinup_days']+schedule['historical_days'])}
            contracts.append((record,schedule,1024,10))
        expected_historical=1024*365*(7+4+9+3)
        expected_layers=1024*10*(4*18250+365*(7+4+9+3))
        self.assertEqual(m.expected_finalization_counts(contracts),
                         (4096,8192,expected_layers,expected_historical))
        current=[]
        for site in m.SITES:
            schedule=m.history_schedule(*fixture(2018,7))
            current.append(({'site':site,'schedule':schedule,'members':1024,'files':2048,
                             'scalar_layer_days':1024*10*(18250+2555)},schedule,1024,10))
        self.assertEqual(m.expected_finalization_counts(current),
                         (4096,8192,852172800,10465280))
        for defect in ('site_total','population','schedule'):
            broken=copy.deepcopy(contracts)
            if defect=='site_total':broken[1][0]['scalar_layer_days']-=10
            elif defect=='population':broken[1]=(broken[1][0],broken[1][1],1023,10)
            else:broken[1][0]['schedule']['historical_days']-=365
            with self.subTest(defect=defect),self.assertRaises(ValueError):
                m.expected_finalization_counts(broken)

    def test_three_site_specific_historical_windows(self):
        for start,years in [(2018,7),(2019,4),(2016,9)]:
            with self.subTest(start=start,years=years):
                s=m.history_schedule(*fixture(start,years))
                self.assertEqual(s['historical_days'],365*years)
                self.assertEqual(s['historical_start'],f'{start:04d}-01-01')
                self.assertEqual(s['historical_end'],f'{start+years-1:04d}-12-31')
                self.assertEqual(s['historical_filename'],f'efc_lignin_historical_{start}_{start+years-1}.nc')
                self.assertEqual(s['phase_slices']['historical'],[1825,1825+365*years])
                dates=m.noleap_dates(cftime.DatetimeNoLeap(start,1,1),s['historical_days'])
                self.assertEqual(m.norm_date(dates[-1]),s['historical_end'])
                self.assertFalse(any(d.month==2 and d.day==29 for d in dates))

    def test_bad_duration_slice_and_missing_endpoint(self):
        for change in ('duration','slice','endpoint','map'):
            cfg,n,h,r=fixture(2018,7)
            if change=='duration': cfg['run_lengths']['nyears_trans']='6'
            elif change=='slice': r['phase_slices']['historical']=[1826,4380]
            elif change=='endpoint': r['end']='2024-12-30'
            else: r['year_map'][-1]['meteorological_year']=2023
            with self.subTest(change=change),self.assertRaises(ValueError):
                m.history_schedule(cfg,n,h,r)

    def test_all_ten_cycles_and_transition_exact(self):
        sch=m.history_schedule(*fixture(2018,7))
        days=sch['prediction_days']
        # Nonconstant sentinels at both sides of every critical phase boundary.
        v=(np.arange(days*10,dtype=np.float64).reshape(days,10)+1)/(days*10+10)
        spin,hist=m.stage_values(v,sch)
        self.assertEqual(spin.shape,(18250,10))
        self.assertEqual(hist.shape,(2555,10))
        for k in range(10):
            self.assertTrue(np.array_equal(spin[k*1825:(k+1)*1825],v[:1825]))
        self.assertTrue(np.array_equal(hist,v[1825:4380]))
        self.assertTrue(np.array_equal(spin[0],v[0]))
        self.assertTrue(np.array_equal(spin[1824],v[1824]))
        self.assertTrue(np.array_equal(hist[0],v[1825]))
        self.assertTrue(np.array_equal(hist[-1],v[4379]))
        self.assertEqual(m.assert_boundaries(v,spin,hist,sch)[0],float(np.max(abs(v[0]-v[1824]))))
        dates=m.noleap_dates(m.SPIN_START,18250)
        self.assertEqual((m.norm_date(dates[0]),m.norm_date(dates[-1])),('0201-01-01','0250-12-31'))
        self.assertEqual(m.norm_date(m.SPIN_END_EXCLUSIVE),'0251-01-01')
        for y in range(201,251):
            self.assertEqual(2018+(y-201)%5,2018+((y-201)%5))

    def test_variable_historical_export_and_reopened_audit(self):
        cfg,n,h,ref=fixture(2019,4)
        sch=m.history_schedule(cfg,n,h,ref)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'normalized.nc';source.write_bytes(b'synthetic normalized input')
            ref.update({'site':'ABBY','control_case':'ABBY_native','reference_id':'synthetic-ref',
                'normalization':'shared-reference-minmax','version':'shared-minmax-v1',
                'raw_producer_revision':'synthetic-raw','raw_producer_implementation_sha256':{'code':'sha'},
                'source_config':'/synthetic/config','source_config_sha256':'cfg',
                'surface_sha256':'surface','neon_csv_sha256':'neon',
                'normalization_consumer':{'code':'consumer'}})
            ctx={'site':'ABBY','schedule':sch,'reference':ref,
                 'up':{'reference_sha256':'refsha','reference_path':'/synthetic/reference.json',
                       'accepted_raw_index_sha256':'rawindex'},
                 'members':[{'spinup_run_dir':'/synthetic/spin/g00001',
                             'historical_run_dir':'/synthetic/hist/g00001'}]}
            e={'normalized':str(source),'normalized_sha256':m.digest(source),'raw_sha256':'rawsha'}
            srcmeta={'src_units':'days since 2014-01-01','src_calendar':'noleap','depth_units':'cm'}
            vals=((np.arange(sch['prediction_days']*10,dtype=np.float64).reshape(-1,10)+1) /
                  (sch['prediction_days']*10+1))
            spin,hist=m.stage_values(vals,sch)
            for stage,arr,start in [('spinup',spin,'0201-01-01'),('historical',hist,'2019-01-01')]:
                path=root/f'{stage}.nc'
                write_output(str(path),arr,np.asarray(ref['soil_node_depth_cm']),
                    np.arange(len(arr),dtype=np.int32),f'days since {start} 00:00:00',
                    str(source),e['normalized_sha256'],srcmeta,'ABBY',ref['control_case'],
                    ref['normalization'],ref['normalization_period'],m.metadata(ctx,1,stage,e))
                result=m.audit_file(path,arr,ctx,1,stage,e)
                self.assertEqual(result['days'],18250 if stage=='spinup' else 1460)
                self.assertEqual(result['end'],'0250-12-31' if stage=='spinup' else '2022-12-31')
                self.assertEqual(result['max_abs_discrepancy'],0.0)

    def test_constant_stage_and_reject_short_or_nonfinite(self):
        sch=m.history_schedule(*fixture(2019,4))
        vals=np.full((sch['prediction_days'],10),0.5)
        spin,hist=m.stage_values(vals,sch)
        self.assertTrue(np.array_equal(spin,np.full_like(spin,0.5)))
        self.assertTrue(np.array_equal(hist,np.full_like(hist,0.5)))
        with self.assertRaises(ValueError): m.stage_values(vals[:-1],sch)
        with self.assertRaises(ValueError): m.stage_values(vals[:-1],{**sch,'historical_days':sch['historical_days']-1})

    def test_ensemble_writer_metadata_and_exact_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);values=np.full((3,10),0.5,dtype=np.float64)
            src=root/'source.nc';src.write_bytes(b'synthetic')
            out=root/'forcing.nc'
            write_output(str(out),values,np.arange(1,11,dtype=np.float64),
                         np.arange(3,dtype=np.int32),'days since 0201-01-01 00:00:00',
                         str(src),m.digest(src),{'src_units':'days since 2013-01-01',
                         'src_calendar':'noleap','depth_units':'cm'},'ABBY','ABBY_native',
                         'shared-reference-minmax','2013-01-01/2024-12-31',
                         {'member_id':'g00001','stage':'spinup','profile_applicability':'LITR3+SOIL3',
                          'joint_lower':np.zeros(10),'joint_upper':np.ones(10)})
            with Dataset(out) as ds:
                self.assertTrue(np.array_equal(ds['efc_lignin_scalar'][:],values))
                self.assertEqual(ds['efc_lignin_scalar'].dtype,np.dtype('float64'))
                self.assertEqual(ds['efc_lignin_scalar'].units,'1')
                self.assertIn('LITR3+SOIL3',ds['efc_lignin_scalar'].comment)
                self.assertEqual(ds.normalization_period,'2013-01-01/2024-12-31')
                self.assertTrue(np.array_equal(ds.joint_lower,np.zeros(10)))
                self.assertEqual(ds['time'].calendar,'noleap')
                self.assertTrue(np.array_equal(ds['time'][:],[0,1,2]))


class NormalizedInputRejection(unittest.TestCase):
    """Small synthetic accepted-product stand-in; never mutates upstream data."""
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        cfg,n,h,ref=fixture(2018,7)
        ref.update({'site':'ABBY','control_case':'ABBY_06c2_native10x7',
            'reference_id':'synthetic-reference','normalization':'shared-reference-minmax',
            'version':'shared-minmax-v1','raw_producer_revision':'synthetic-raw',
            'raw_producer_implementation_sha256':{'code.py':'abc'},
            'source_config_sha256':'config','surface_sha256':'surface','neon_csv_sha256':'neon',
            'normalization_consumer':{'implementation_sha256':{'normal.py':'def'}}})
        schedule=m.history_schedule(cfg,n,h,ref)
        p=self.root/'normalized/g00001/lignin.nc';p.parent.mkdir(parents=True)
        with Dataset(p,'w',format='NETCDF4') as ds:
            ds.createDimension('time',schedule['prediction_days']);ds.createDimension('soil_layer',10)
            v=ds.createVariable('lignin_mean_minmax','f8',('time','soil_layer'),fill_value=np.nan)
            v[:]=0.5;v.units='1'
            t=ds.createVariable('time','i8',('time',));t[:]=np.arange(schedule['prediction_days'])
            t.units='days since 2013-01-01';t.calendar='noleap'
            layer=ds.createVariable('soil_layer','i8',('soil_layer',));layer[:]=np.arange(1,11)
            dep=ds.createVariable('soil_node_depth_cm','f8',('soil_layer',));dep[:]=ref['soil_node_depth_cm'];dep.units='cm'
            attrs={'input_mode':'two_segment','site':'ABBY','control_case':ref['control_case'],
                'member_id':'g00001','sample_row':1,'reference_id':ref['reference_id'],
                'reference_sha256':'refsha','raw_sha256':'rawsha',
                'normalization':ref['normalization'],'normalization_version':ref['version'],
                'normalization_period':ref['normalization_period'],'source_config_sha256':'config',
                'surface_sha256':'surface','neon_csv_sha256':'neon',
                'raw_producer_revision':'synthetic-raw',
                'raw_producer_implementation_sha256_json':json.dumps(ref['raw_producer_implementation_sha256']),
                'phase_slices_json':json.dumps(ref['phase_slices']),
                'year_map_json':json.dumps(ref['year_map']),
                'physical_windows_json':json.dumps(ref['physical_windows']),
                'normalization_consumer_json':json.dumps(ref['normalization_consumer'])}
            ds.setncatts(attrs)
        e={'normalized':str(p),'normalized_sha256':m.digest(p),'raw_sha256':'rawsha'}
        completion={'state':'completed','identity':{'site':'ABBY','member_id':'g00001','sample_row':1,
            'raw_sha256':'rawsha','accepted_raw_index_sha256':'rawindex','reference_sha256':'refsha',
            'reference':'/synthetic/ref.json','attempt':str(self.root),
            'consumer':ref['normalization_consumer']},
            'output':{'sha256':e['normalized_sha256'],'days':schedule['prediction_days']}}
        p.with_suffix('.json').write_text(json.dumps(completion))
        self.path=p;self.ctx={'site':'ABBY','up':{'attempt':str(self.root),
            'reference_sha256':'refsha','accepted_raw_index_sha256':'rawindex',
            'reference_path':'/synthetic/ref.json'},'reference':ref,
            'schedule':schedule,'index':[e], 'consumer':ref['normalization_consumer']}

    def refresh_hash(self):
        sha=m.digest(self.path);self.ctx['index'][0]['normalized_sha256']=sha
        completion=json.loads(self.path.with_suffix('.json').read_text())
        completion['output']['sha256']=sha
        self.path.with_suffix('.json').write_text(json.dumps(completion))

    def test_valid_and_hash_corruption(self):
        self.assertEqual(m.read_normalized(self.ctx,1).shape,(4380,10))
        with Dataset(self.path,'a') as ds: ds['lignin_mean_minmax'][0,0]=0.4
        with self.assertRaisesRegex(ValueError,'SHA'): m.read_normalized(self.ctx,1)

    def test_reject_nonfinite_mask_calendar_depth_and_metadata(self):
        for kind in ('nonfinite','mask','calendar','depth','member','row','reference','phase'):
            with self.subTest(kind=kind):
                # Each subcase starts from a fresh synthetic file.
                if kind in ('nonfinite','mask','calendar','depth','member','row','reference','phase'):
                    with Dataset(self.path,'a') as ds:
                        if kind=='nonfinite':ds['lignin_mean_minmax'][0,0]=np.inf
                        elif kind=='mask':ds['lignin_mean_minmax'][0,0]=np.nan
                        elif kind=='calendar':ds['time'].calendar='gregorian'
                        elif kind=='depth':ds['soil_node_depth_cm'][0]=99.0
                        elif kind=='member':ds.member_id='g00002'
                        elif kind=='row':ds.sample_row=2
                        elif kind=='reference':ds.reference_sha256='wrong'
                        else:ds.phase_slices_json=json.dumps({'spinup':[0,1824],'historical':[1824,4380]})
                    self.refresh_hash()
                    with self.assertRaises(ValueError):m.read_normalized(self.ctx,1)
                    # Restore by rebuilding this fixture for the next subcase.
                    self.path.unlink();self.path.with_suffix('.json').unlink()
                    self.setUp()

    def test_reject_aliased_source_and_completion(self):
        self.ctx['index'][0]['normalized']='/tmp/not-the-accepted-attempt/lignin.nc'
        with self.assertRaises(ValueError):m.read_normalized(self.ctx,1)
        self.ctx['index'][0]['normalized']=str(self.path)
        record=json.loads(self.path.with_suffix('.json').read_text())
        record['identity']['sample_row']=2
        self.path.with_suffix('.json').write_text(json.dumps(record))
        with self.assertRaisesRegex(ValueError,'completion'):m.read_normalized(self.ctx,1)


if __name__=='__main__': unittest.main()
