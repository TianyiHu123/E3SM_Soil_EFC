"""Capture/compare source restart metadata without reading bulk PPE2 payloads."""
import argparse
import csv
import hashlib
from pathlib import Path

ROOT=Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc')
PPE=Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc')
SITES=('ABBY','JERC','OSBS','SOAP')


def rows(site):
    case=site+'_ppe2_vertc_I1850CNPRDCTCBC'
    stamp='0201-01-01-00000'
    names=[f'{case}.{suffix}.{stamp}.{ext}' for suffix,ext in
           (('elm.r','nc'),('cpl.r','nc'),('datm.rs1','bin'),
            ('elm.rh0','nc'),('elm.rh1','nc'))]
    names+=['rpointer.lnd','rpointer.drv','rpointer.atm']
    for n in range(1,1025):
        mid=f'g{n:05d}'
        directory=PPE/site/'UQ'/case/mid
        for name in names:
            path=directory/name
            stat=path.stat()
            digest=hashlib.sha256(path.read_bytes()).hexdigest() if name.startswith('rpointer.') else ''
            yield {'site':site,'member_id':mid,'filename':name,
                   'size':str(stat.st_size),'mtime_ns':str(stat.st_mtime_ns),
                   'inode':str(stat.st_ino),'pointer_sha256':digest}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=('before','after'))
    parser.add_argument('--sites',nargs='+',choices=SITES,default=list(SITES))
    args=parser.parse_args()
    for site in args.sites:
        path=ROOT/'06c2_native'/site/'manifest/source_checkpoint_stat_before.csv'
        actual=list(rows(site))
        if len(actual)!=8192: raise ValueError(site+' expected 8 files x 1024 members')
        if args.mode=='before':
            with path.open('x',newline='') as handle:
                writer=csv.DictWriter(handle,fieldnames=list(actual[0]))
                writer.writeheader();writer.writerows(actual)
        else:
            with path.open(newline='') as handle:
                original=list(csv.DictReader(handle))
            if actual!=original:
                differences=[row['member_id']+'/'+row['filename'] for row,prior in zip(actual,original)
                             if row!=prior]
                raise ValueError(site+' source checkpoint metadata changed: '+str(differences[:20]))
        print(site,args.mode,'8192 source file records',path)


if __name__=='__main__':
    main()
