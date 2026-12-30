"""Measure tifxyz surfaces of PHerc. Paris 4 (XYZ in voxels of 9.6 um) against the public scan and the public m7 surface prediction.

  python measure.py sample/with_links_seed101 [--slices 8750 | --slices all]

For every winding folder: the share of its line in the XY slices that lies on papyrus (a predicted sheet at most 4 and at most 2 voxels away along the normal;
scan value above 82), and the steps across sheets per metre (rule in RULE.txt). Reads single slices and blocks of the public bucket: about 0.1 GB for one slice
and the 11 sample windings. Needs numpy, numba, numcodecs and tifffile. Nothing is written to disk."""
import argparse, http.client, json, queue, threading, time
from pathlib import Path
import numba as nb, numcodecs, numpy as np, tifffile

HOST = "vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com"
CT = "/PHercParis4/volumes/20260411134726-2.400um-0.2m-78keV-masked.zarr/2"
M7 = "/PHercParis4/representations/predictions/surfaces/20260411134726-surface-20260413222639-surface-m7-L2-th0.2.zarr/0"
ALL, Y0, X0, NY, NX, UM, OTSU = list(range(8510, 9000, 20)), 1024, 1664, 5504, 6016, 9.6, 82


def get(jobs, use, threads=24):
    """jobs: (path, range header or None, key); use(key, bytes or None)"""
    q, bad = queue.Queue(), []
    for j in jobs: q.put(j)
    def work():
        c = http.client.HTTPSConnection(HOST, timeout=60)
        while True:
            try: path, part, key = q.get_nowait()
            except queue.Empty: return
            for a in range(6):
                try:
                    c.request("GET", path, headers={"Range": part} if part else {}); r = c.getresponse(); b = r.read()
                    if r.status in (403, 404): use(key, None); break
                    if r.status not in (200, 206): raise OSError(r.status)
                    use(key, b); break
                except Exception:
                    c.close(); c = http.client.HTTPSConnection(HOST, timeout=60); time.sleep(0.5 * 2 ** a)
                    if a == 5: bad.append(path)
    t = [threading.Thread(target=work) for _ in range(threads)]
    for x in t: x.start()
    for x in t: x.join()
    if bad: raise SystemExit(f"{len(bad)} blocks could not be read, first {bad[0]}")


def slices(z, points):
    """scan and sheet mask of slice z, only the blocks near the given (y, x) points"""
    out = []
    for path, size in ((CT, 128), (M7, 192)):
        im = np.zeros((NY, NX), np.uint8); near = np.unique(np.concatenate([np.floor((points + d) / size) for d in np.array(np.meshgrid((-40, 0, 40), (-40, 0, 40))).T.reshape(-1, 2)]).astype(int), axis=0)
        def use(key, b):
            if b is None: return
            a = np.frombuffer(b, np.uint8).reshape(size, size) if size == 128 else np.frombuffer(numcodecs.Blosc().decode(b), np.uint8).reshape(size, size, size)[z % size]
            y, x = key[0] * size - Y0, key[1] * size - X0; ys, xs, ye, xe = max(0, -y), max(0, -x), min(size, NY - y), min(size, NX - x)
            if ye > ys and xe > xs: im[y + ys:y + ye, x + xs:x + xe] = a[ys:ye, xs:xe]
        o = (z % 128) * 16384
        get([(f"{path}/{z // size}/{a}/{b}", f"bytes={o}-{o + 16383}" if size == 128 else None, (a, b)) for a, b in near.tolist()], use); out.append(im)
    return out[0], ((out[1] > 0) & (out[0] > 0)).astype(np.uint8)


def load_grid(d):
    """tifxyz folder -> [row, column, zyx] in spiral order (columns by growing angle), nan where not valid."""
    d=Path(d); meta=json.loads((d/'meta.json').read_text()); g=np.stack([tifffile.imread(d/(c+'.tif')) for c in 'zyx'],-1).astype(np.float32)
    g[(g==-1).all(-1)]=np.nan
    if meta.get('grid_orientation') is not None: g=g[:,::-1]
    return g,meta
def cut(g,z):
    """first crossing of every column with the slice: y,x (nan where there is none) and the fractional row"""
    a=g[:-1,:,0]; b=g[1:,:,0]
    with np.errstate(invalid='ignore'): h=((a<=z)&(b>z))|((a>z)&(b<=z))
    i=h.argmax(0); ok=h.any(0); j=np.arange(g.shape[1]); f=(z-a[i,j])/(b[i,j]-a[i,j]); p=g[i,j,1:]*(1-f)[:,None]+g[i+1,j,1:]*f[:,None]; p[~ok]=np.nan
    return p.astype(float),np.where(ok,i+f,np.nan)
def runs(p):
    ok=np.isfinite(p).all(1); e=np.flatnonzero(np.diff(np.r_[0,ok.astype(int),0])); return list(zip(e[::2],e[1::2]))
def walk(p,step=1.,cols=None):
    """resample a polyline at a fixed arc step; returns points and the fractional index into p"""
    d=np.r_[0,np.cumsum(np.hypot(*np.diff(p,axis=0).T))]
    if d[-1]<step*4: return np.empty((0,2)),np.empty(0)
    k=np.r_[True,np.diff(d)>1e-9]; s=np.arange(0,d[-1],step); idx=np.arange(len(p))
    return np.stack([np.interp(s,d[k],p[k,0]),np.interp(s,d[k],p[k,1])],1),np.interp(s,d[k],idx[k])
def normals(p,h=10):
    n=len(p); i=np.arange(n); t=p[np.minimum(i+h,n-1)]-p[np.maximum(i-h,0)]; t/=np.maximum(np.hypot(*t.T),1e-9)[:,None]; return np.stack([t[:,1],-t[:,0]],1)
@nb.njit(parallel=True)
def profile(m,p,n,y0,x0,T):
    out=np.zeros((len(p),2*T+1),np.uint8); H,Wd=m.shape
    for s in nb.prange(len(p)):
        for t in range(-T,T+1):
            y=int(np.floor(p[s,0]+n[s,0]*t-y0+.5)); x=int(np.floor(p[s,1]+n[s,1]*t-x0+.5))
            if 0<=y<H and 0<=x<Wd: out[s,t+T]=m[y,x]
    return out
@nb.njit
def follow(B,on,move,cap,gap,far,near,hold,thick,rest):
    """All sheets on the normals are followed side by side (up to 24). Returns followed (0/1 per place), step (0, +1 outward, -1 inward),
    undecided step (1) and the followed sheet's place. A step needs the other sheets to move along: median move of the others at least
    rest times the move of the followed sheet, since the line was last on it, same direction."""
    n,w=B.shape; T=(w-1)//2; K=24; fol=np.zeros(n,np.uint8); st=np.zeros(n,np.int8); und=np.zeros(n,np.uint8); pos=np.full(n,np.nan); C=np.zeros(w)
    H=np.full((K,n),np.nan,np.float32); live=np.zeros(K,np.bool_); c=np.zeros(K); miss=np.zeros(K,np.int64); main=-1; s0=0; pend=0; D=np.zeros(K); used=np.zeros(w,np.bool_)
    for s in range(n):
        k=0; t=0
        while t<w:
            if B[s,t]:
                a=t
                while t<w and B[s,t]: t+=1
                if t-a<=thick: C[k]=(a+t-1)/2-T; used[k]=False; k+=1
            else: t+=1
        # nearest pairs first
        hit=np.zeros(K,np.bool_)
        while True:
            bd=1e9; bi=-1; bj=-1
            for i in range(K):
                if live[i] and not hit[i]:
                    lim=min(cap,move*(miss[i]+1))
                    for j in range(k):
                        if not used[j]:
                            d=abs(C[j]-c[i])
                            if d<=lim and d<bd: bd=d; bi=i; bj=j
            if bi<0: break
            c[bi]=C[bj]; hit[bi]=True; used[bj]=True; miss[bi]=0; H[bi,s]=c[bi]
        for i in range(K):
            if live[i] and not hit[i]:
                miss[i]+=1
                if miss[i]>gap or abs(c[i])>=T:
                    live[i]=False; H[i,:]=np.nan
                    if main==i: main=-1; pend=0
                else: H[i,s]=c[i]
        for j in range(k):
            if not used[j]:
                for i in range(K):
                    if not live[i]: live[i]=True; c[i]=C[j]; miss[i]=0; H[i,:]=np.nan; H[i,s]=c[i]; break
        if main<0:
            b=-1
            for i in range(K):
                if live[i] and miss[i]==0 and abs(c[i])<=on and (b<0 or abs(c[i])<abs(c[b])): b=i
            if b>=0: main=b; s0=s; pend=0; fol[s]=1; pos[s]=c[b]
            continue
        fol[s]=1; pos[s]=c[main]
        if abs(c[main])<=on: s0=s
        q=-1
        for i in range(K):
            if live[i] and i!=main and miss[i]==0 and (q<0 or abs(c[i])<abs(c[q])): q=i
        if abs(c[main])>=far and q>=0 and abs(c[q])<=near:
            pend+=1
            if pend>=hold:
                mv=c[main]-H[main,s0]; m=0
                for i in range(K):
                    if i!=main and live[i] and not np.isnan(H[i,s0]): D[m]=c[i]-H[i,s0]; m+=1
                if m==0: und[s]=1
                elif np.median(D[:m])/mv>=rest: st[s]=1 if mv<0 else -1
                main=q; s0=s; pend=0
        else: pend=0
    return fol,st,und,pos


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument("folder", type=Path); a.add_argument("--slices", default="8750"); a = a.parse_args()
    Z = ALL if a.slices == "all" else [int(z) for z in a.slices.split(",")]; G = {d.name: load_grid(d)[0] for d in sorted(a.folder.iterdir()) if (d / "meta.json").is_file()}; S = {n: np.zeros(8) for n in G}
    for z in Z:
        L = {n: [walk(p[i:j])[0] for p in [cut(g, z)[0]] for i, j in runs(p) if j - i > 3] for n, g in G.items()}; ct, m = slices(z, np.concatenate([p[::20] for v in L.values() for p in v]))
        for n, v in L.items():
            for p in v:
                if len(p) < 25: continue
                B = profile(m, p, normals(p), Y0, X0, 30); par = (3., 1.5, 4., 30, 6., 3., 20, 9, .7); f, s, _, _ = follow(B, *par); f2, s2, _, _ = follow(B[::-1].copy(), *par)
                val = ct[np.floor(p[:, 0] - Y0 + .5).astype(int), np.floor(p[:, 1] - X0 + .5).astype(int)]
                S[n] += [len(p), B[:, 26:35].any(1).sum(), B[:, 28:33].any(1).sum(), (val > OTSU).sum(), f.sum(), (s != 0).sum(), f2.sum(), (s2 != 0).sum()]
    print("winding  metres  on papyrus within 4 and 2 voxels  scan above 82  steps per metre followed")
    for n, s in [*S.items(), ("all", sum(S.values()))]: print(f"{n:8s}{s[0] * UM * 1e-6:7.4f}{s[1] / s[0] * 100:15.2f} %{s[2] / s[0] * 100:15.2f} %{s[3] / s[0] * 100:13.2f} %{(s[5] + s[7]) / max((s[4] + s[6]) * UM * 1e-6, 1e-9):15.2f}")


if __name__ == "__main__": main()
