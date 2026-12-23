import os, copy, sys
sys.path.insert(0, os.path.dirname(__file__))
from sexp import *
LIBDIRS={'_std':'/usr/share/kicad/symbols'}
CUSTOM={}
_cache={}
def load_lib(lib):
    if lib in _cache: return _cache[lib]
    path = CUSTOM.get(lib) or os.path.join(LIBDIRS['_std'], lib+'.kicad_sym')
    tree=parse(open(path).read())
    syms={x[1]:x for x in find(tree,'symbol')}
    _cache[lib]=syms; return syms
def get_symbol(libid):
    """Return flattened symbol s-expr named libid (lib:name)."""
    lib,name=libid.split(':')
    syms=load_lib(lib)
    s=copy.deepcopy(syms[name])
    ext=find1(s,'extends')
    if ext:
        parent=get_symbol(lib+':'+ext[1])
        pname=ext[1]
        # start from parent, override properties from child
        p=copy.deepcopy(parent)
        childprops={pr[1]:pr for pr in find(s,'property')}
        newp=[]
        for x in p:
            if isinstance(x,list) and x and x[0]=='property' and x[1] in childprops:
                newp.append(childprops.pop(x[1]))
            elif isinstance(x,list) and x and x[0]=='symbol':
                y=copy.deepcopy(x); y[1]=y[1].replace(pname.split(':')[-1]+'_', name+'_',1); newp.append(y)
            else:
                newp.append(x)
        # insert remaining child props after last property
        idx=max(i for i,x in enumerate(newp) if isinstance(x,list) and x and x[0]=='property')
        for pr in childprops.values():
            idx+=1; newp.insert(idx,pr)
        s=newp
    s[1]=libid
    return s
def pins(sym):
    """list of dict(unit, num, name, x, y, ang, len, etype) ; unit 0 = all units"""
    out=[]
    base=sym[1].split(':')[-1]
    for sub in find(sym,'symbol'):
        nm=sub[1]
        unit,style=nm.rsplit('_',2)[-2:]
        unit=int(unit); style=int(style)
        if style not in (0,1): continue
        for p in find(sub,'pin'):
            at=find1(p,'at'); ln=find1(p,'length')
            out.append(dict(unit=unit,num=find1(p,'number')[1],name=find1(p,'name')[1],
                x=float(at[1]),y=float(at[2]),ang=float(at[3]) if len(at)>3 else 0.0,
                len=float(ln[1]),etype=str(p[1]),hidden=('hide' in [str(z) for z in p] or any(isinstance(z,list) and z and z[0]=='hide' for z in p))))
    return out
def units(sym):
    us=set()
    for sub in find(sym,'symbol'):
        u=int(sub[1].rsplit('_',2)[-2]); 
        if u: us.add(u)
    return sorted(us) or [1]
if __name__=='__main__':
    for lid in sys.argv[1:]:
        s=get_symbol(lid)
        print('==',lid,'units',units(s))
        for p in sorted(pins(s),key=lambda p:(p['unit'],int(p['num']) if p['num'].isdigit() else 999)):
            print('  u%d %3s %-12s %-14s (%6.2f,%6.2f) a%3d L%.2f%s'%(p['unit'],p['num'],p['name'],p['etype'],p['x'],p['y'],p['ang'],p['len'],' H' if p['hidden'] else ''))
