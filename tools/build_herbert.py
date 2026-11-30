#!/usr/bin/env python3
"""Build the exact Mikro-Gen 48K Herbert release; source graphics come from the user's snapshot."""
from pathlib import Path
import argparse,hashlib,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from nexclash.herbert import build

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('snapshot');p.add_argument('-o','--out',required=True);p.add_argument('--work',required=True);p.add_argument('--screen',help='6912-byte original ULA loading screen');p.add_argument('--enhanced',action='store_true');a=p.parse_args()
 out=Path(a.out);out.parent.mkdir(parents=True,exist_ok=True);work=Path(a.work);work.mkdir(parents=True,exist_ok=True)
 screen=Path(a.screen).read_bytes() if a.screen else None
 if screen is not None and len(screen)!=6912:p.error('--screen must be 6912 bytes')
 try:_,errors,_=build(a.snapshot,out,work,screen,a.enhanced)
 except ValueError as e:p.error(str(e))
 if errors:raise RuntimeError(errors)
 print('Boot and NEXLOAD printer-buffer check: PASS; screen-aware bank comparison: IDENTICAL')
 print('SHA256',hashlib.sha256(out.read_bytes()).hexdigest(),out)
if __name__=='__main__':main()
