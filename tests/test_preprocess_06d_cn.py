"""06D adapter regression against the accepted 06C4 ABBY reconstruction pathway."""
import unittest
from pathlib import Path

import numpy as np
from scripts.preprocess_06d_cn import CN, process_one
from scripts.validate_06c4_efc_pilot import terminal_cn_reconstruction

PILOT=Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc_efc_l3s3_pilot/attempt1')


class TerminalCN(unittest.TestCase):
    def test_accepted_pilot_member_operator(self):
        case='ABBY_06c4_efc_l3s3_pilot1_I1850CNPRDCTCBC'
        run=PILOT/'ABBY/UQ'/case/'g00001'
        restart=run/(case+'.elm.r.0251-01-01-00000.nc')
        history=sorted(run.glob(case+'.elm.h0.*.nc'))[0]
        prior=terminal_cn_reconstruction(restart,history)
        z=CN.load_zsoi(history);dz,zi=CN.elm_thickness(z)
        depth=CN.load_neon_table(CN.NEON_CSV)['ABBY']['effectiveDepth_m']
        rec={'accepted':True,'site':'ABBY','member_id':'g00001','sample_row':1,
             'final_terminal':{'elm.r':str(restart)},'terminal_cn':prior}
        current=process_one(rec,'ABBY',z,dz,zi,depth)
        self.assertTrue(np.isclose(current['totsomc'],prior['full_C_gC_m2'],rtol=0,atol=1e-8))
        self.assertTrue(np.isclose(current['totsomn'],prior['full_N_gN_m2'],rtol=0,atol=1e-8))
        self.assertTrue(np.isclose(current['totsomc_neondepth'],prior['neon_depth_C_gC_m2'],rtol=0,atol=1e-8))
        self.assertTrue(np.isclose(current['totsomn_neondepth'],prior['neon_depth_N_gN_m2'],rtol=0,atol=1e-8))
        self.assertLessEqual(current['C_relative_difference'],CN.REL_TOL)


if __name__=='__main__':unittest.main()
