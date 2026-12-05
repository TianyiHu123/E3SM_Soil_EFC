#!/usr/bin/env python3
"""Compare accepted PPE2 and ABBY 06C4 historical product schemas, read-only."""
import argparse
import configparser
import json
from pathlib import Path

import numpy as np
from netCDF4 import Dataset

CAMP=Path(__file__).resolve().parents[1]
PPE=Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--attempt',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists():raise FileExistsError(args.output)
    cfg=configparser.ConfigParser(interpolation=None)
    cfg.read(CAMP/'configs/ABBY_06c4_efc_l3s3_pilot1.cfg')
    variables=[v.strip() for v in cfg['postprocessing']['variables'].split(',') if v.strip()]
    if len(variables)!=37:raise ValueError('accepted historical variable count changed')
    rows={}
    for member in ('g00001','g00421'):
        pilot=args.attempt/'ABBY/UQ/ABBY_06c4_efc_l3s3_pilot1_I20TRCNPRDCTCBC'/member
        native=PPE/'ABBY/UQ/ABBY_ppe2_vertc_I20TRCNPRDCTCBC'/member
        details={}
        for variable in variables:
            with Dataset(pilot/(variable+'.nc')) as current,Dataset(native/(variable+'.nc')) as original:
                a,b=current[variable],original[variable]
                if (a.dimensions!=b.dimensions or a.dtype!=b.dtype or
                    getattr(a,'units',None)!=getattr(b,'units',None) or
                    getattr(a,'cell_methods',None)!=getattr(b,'cell_methods',None)):
                    raise ValueError(member+' '+variable+' differs from native dimensions, dtype, units or averaging')
                coordinates={}
                for axis in ('levgrnd','levdcmp'):
                    if axis in a.dimensions:
                        if axis not in current.variables or axis not in original.variables or not np.array_equal(current[axis][:],original[axis][:]):
                            raise ValueError(member+' '+variable+' differs from native '+axis+' geometry')
                        coordinates[axis]=len(current.dimensions[axis])
                details[variable]={'dimensions':a.dimensions,'dtype':str(a.dtype),
                                   'units':getattr(a,'units',None),'coordinates':coordinates}
        rows[member]=details
    result={'accepted':True,'member_count':len(rows),'variables_per_member':len(variables),
            'pilot_native_schema':rows}
    args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(args.output)


if __name__=='__main__':main()
