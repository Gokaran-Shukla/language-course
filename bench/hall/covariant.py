#!/usr/bin/env python3
"""The covariant orbital moment and its Hall response in NumPy: the reference for ember/bloch/modern.bloch, and its tests.
Lee et al., PRB 113, 214449 (2026), Eqs. (44)-(48); Sastges et al., arXiv:2604.08280, Eq. (15) and Supplement (11)-(14), (35)-(38).

    python3 bench/hall/covariant.py assets/samples/Fe_orb.dat 12.6279

Arrays: [k, n, m]; C[a,b] = <d_a u|H|d_b u>, F[a,b] = <d_a u|d_b u>; only their antisymmetric parts are needed and stored."""
import sys, numpy as np
MH = 1 / (2 * 0.03809982116)                                               # m_e/hbar^2 in 1/(eV nm^2)

def load(f):
    L=open(f); L.readline(); cell=np.array([L.readline().split() for _ in range(3)],float); n=int(L.readline()); nr=int(L.readline()); t=np.fromstring(L.read(),sep=' ').reshape(nr,-1); R=t[:,:3]; t=t[:,3:].reshape(nr,n,n,13,2); t=(t[...,0]+1j*t[...,1]).transpose(3,0,1,2)
    z=np.zeros((3,3)+t[0].shape,complex); C=z.copy(); F=z.copy()
    for c in range(3): a,b=(c+1)%3,(c+2)%3; C[a,b]=-1j*t[7+c]/2; C[b,a]=1j*t[7+c]/2; F[a,b]=-1j*t[10+c]/2; F[b,a]=1j*t[10+c]/2
    return dict(cell=cell,R=R,X=R@cell,h=t[0],A=np.array(t[1:4]),B=np.array(t[4:7]),C=C,F=F)
def kspace(m,K):
    ph=np.exp(2j*np.pi*K@m['R'].T); T=lambda M: np.einsum('kr,rab->kab',ph,M,optimize=True); D=lambda M,d: np.einsum('kr,rab->kab',ph*1j*m['X'][:,d],M,optimize=True); s=lambda M:(M+M.conj().transpose(0,2,1))/2
    H=s(T(m['h']))
    q=dict(H=H,dH=[s(D(m['h'],d)) for d in range(3)],A=[s(T(m['A'][d])) for d in range(3)],B=[T(m['B'][d]) for d in range(3)])
    q['ph']=ph; q['T']=T; q['D']=D; q['s']=s; return q
dag=lambda M: M.conj().transpose(0,2,1)
def operator(m,q,mu,a,b,kT=0,eta=0,cut=1e-4):
    """Occupation-weighted covariant derivative: X = f A g + g A f. Returns e,u,f and L[part][order] with part 0 = LC, 1 = IC and order = power of J (units of hbar)"""
    e,u=np.linalg.eigh(q['H']); U=lambda M: dag(u)@M@u; dE=e[:,None,:]-e[:,:,None]                                                 # dE[n,m]=E_m-E_n
    f=(e<=mu).astype(float) if kT==0 else 1/(np.exp(np.clip((e-mu)/kT,-500,500))+1); g=1-f; mix=f[:,:,None]*g[:,None,:]+g[:,:,None]*f[:,None,:]
    ab=(a,b); A=[U(q['A'][d]) for d in ab]; B=[U(q['B'][d]) for d in ab]; J=[]
    for d in ab: x=1j*U(q['dH'][d]); bad=abs(dE)<cut; J.append(np.where(bad,0,x/np.where(bad,1,dE+1j*eta)))
    Bt=[B[i]-e[:,:,None]*A[i] for i in (0,1)]; W=lambda M: U(q['T'](M)); P0=[mix*x for x in A]; P1=[mix*x for x in J]; Pl=[P0,[dag(x) for x in P1]]; Pr=[P0,P1]
    C=W(m['C'][a,b]); Cs=C-A[0]@B[1]-dag(B[0])@A[1]+A[0]@(e[:,:,None]*A[1])
    F=W(m['F'][a,b])-A[0]@A[1]; Om=1j*(F-dag(F))
    x=lambda P,Q: P[0]@Q[1]-P[1]@Q[0]; w=lambda P: [e[:,:,None]*y for y in P]; Bd=[dag(y) for y in Bt]
    G=[1j*(Cs-dag(Cs))+1j*(x(P0,w(P0))+x(P0,Bt)+x(Bd,P0)), 1j*(x(Pl[1],w(P0))+x(P0,w(P1))+x(Pl[1],Bt)+x(Bd,P1)), 1j*x(Pl[1],w(P1))]
    F=[Om+1j*x(P0,P0), 1j*(x(Pl[1],P0)+x(P0,P1)), 1j*x(Pl[1],P1)]; s=e[:,:,None]+e[:,None,:]
    return e,u,f,[[MH*(G[o]-mu*F[o]) for o in range(3)],[MH*(s/2-mu)*F[o] for o in range(3)]],dict(A=A,B=B,J=J,Bt=Bt,dE=dE,P0=P0,P1=P1)

def response(m,q,mu,kT,eta,al,be,c,cut=1e-4,occ=False,shift=None):
    """sigma^{L_c}_{al be} per k-point: Kubo and non-Kubo of the preprint's Eq. (15); [part LC/IC][order in J]; plus the fully covariant version of the non-Kubo part.
    the sum over states still needs the factor 2434.1348/(V Nk)"""
    a,b=(c+1)%3,(c+2)%3; e,u,f,L,o=operator(m,q,mu,a,b,kT,eta,cut); U=lambda M: dag(u)@M@u; dE=o['dE']; far=abs(dE)>=cut; inv=np.where(far,1/np.where(far,dE,1),0)
    R=m['R']; X=m['X']; T=q['T']; D=q['D']; s=q['s']; g=1-f; mix=f[:,:,None]*g[:,None,:]+g[:,:,None]*f[:,None,:]
    dH=[U(q['dH'][d]) for d in range(3)]; Ah=[U(q['A'][d]) for d in range(3)]; J=[1j*dH[d]*inv for d in range(3)]                    # J_nm = i <n|dH|m>/(E_m-E_n)
    A=[Ah[d]+J[d] for d in range(3)]; v=[dH[d]-1j*dE*Ah[d] for d in range(3)]                                                       # hbar v = dH + i(E_n-E_m) A
    lor=1/(dE**2+eta**2); I=np.eye(dE.shape[1],dtype=bool); dV=1j*v[be]*lor; dV[:,I]=0
    def Jt(d):                                                                                                                      # i d(dV)/dk_d, Eqs. (36)-(38)
        de=np.einsum('kii->ki',dH[d]).real; dde=de[:,None,:]-de[:,:,None]                                                           # d(E_m-E_n)
        hh=s(np.einsum('kr,rab->kab',np.exp(0j)*q['ph']*(-X[:,d]*X[:,be]),m['h'],optimize=True)); com=lambda M: 1j*(J[d]@M-M@J[d])    # d(U+ M U) = U+ dM U + i[J,M]  (U+dU=-iJ)
        dv=U(hh)+com(dH[be])                                                                                                        # d of U+ dH_be U
        dAb=U(D(m['A'][be],d)); dAb=(dAb+dag(dAb))/2+com(Ah[be])
        dvv=dv-1j*(dde*Ah[be]+dE*dAb); W=1j*(dvv*lor-v[be]*lor**2*2*dE*dde); W[:,I]=0
        return 1j*W
    Jn=[Jt(a),Jt(b)]; z=np.zeros_like
    def lin(dX):                                                                                                                    # first-order change of L when X changes by dX (rest fixed); LC and IC
        x=lambda P,Q: P[0]@Q[1]-P[1]@Q[0]; w=lambda P: [e[:,:,None]*y for y in P]; Bd=[dag(y) for y in o['Bt']]; dXd=[dag(y) for y in dX]
        out=[[0,0,0],[0,0,0]]; s2=e[:,:,None]+e[:,None,:]
        for k,P in ((1,o['P0']),(2,o['P1'])):
            Pd=[dag(y) for y in P]; G=1j*(x(dXd,w(P))+x(Pd,w(dX))); F=1j*(x(dXd,P)+x(Pd,dX))
            if k==1: G=G+1j*(x(dXd,o['Bt'])+x(Bd,dX))
            out[0][k]=MH*(G-mu*F); out[1][k]=MH*(s2/2-mu)*F
        return out
    va=v[al]; tr=lambda M: np.einsum('kii,ki->k',M,f)
    def kubo(O): j=(va@O+O@va)/2; return 2*tr(j@dV).real
    def nonk(O): return tr(va@O+O@va).real/2
    Lt=lin([mix*y for y in Jn]); r=dict(K=np.array([[kubo(L[p][k]) for k in range(3)] for p in (0,1)]),N=np.array([[nonk(Lt[p][k]+z(va)) for k in range(3)] for p in (0,1)]),e=e,u=u,f=f,v=v,dV=dV)
    P=[o['P0'][i]+o['P1'][i] for i in (0,1)]; r['X']=P; Af=[A[a],A[b]]                                                                         # complete covariant change of X
    dX=[mix*(Jn[i]+Af[i]@dV-dV@Af[i])-(P[i]@dV-dV@P[i]) for i in (0,1)]; r['dX']=dX; Lf=lin(dX); r['C']=np.array([[nonk(Lf[p][k]+z(va)) for k in range(3)] for p in (0,1)])
    return r

def move(m,t):
    """the same crystal with Wannier orbital n moved by the lattice vector t[n] (integers)"""
    t=np.array(t); n=len(t); R=m['R'].astype(int); mx=abs(R).max()+2*abs(t).max(); S=2*mx+1; tc=t@m['cell']
    def full(M): Z=np.zeros((S,S,S,n,n),complex); Z[R[:,0],R[:,1],R[:,2]]=M; return Z          # negative index = wrap around
    def sh(M):
        Z=full(M); O=np.zeros_like(Z)
        for i in range(n):
            for j in range(n): O[...,i,j]=np.roll(Z[...,i,j],tuple(-(t[j]-t[i])),axis=(0,1,2))
        return O
    g=np.array(np.meshgrid(*[np.arange(-mx,mx+1)]*3,indexing='ij')).reshape(3,-1).T; pick=lambda Z: Z[g[:,0],g[:,1],g[:,2]]
    neg=lambda M: M[::-1].conj().transpose(0,2,1)                                                  # g is symmetric about the middle: R -> -R
    H=pick(sh(m['h'])); A=[pick(sh(m['A'][d])) for d in range(3)]; B=[pick(sh(m['B'][d])) for d in range(3)]; z=len(g)//2; I=np.eye(n)
    C=np.array([[pick(sh(m['C'][a,b]))+tc[:,a][None,:,None]*B[b]+neg(B[a])*tc[:,b][None,None,:]+tc[:,a][None,:,None]*H*tc[:,b][None,None,:] for b in range(3)] for a in range(3)])
    F=np.array([[pick(sh(m['F'][a,b]))+tc[:,a][None,:,None]*A[b]+neg(A[a])*tc[:,b][None,None,:] for b in range(3)] for a in range(3)])
    for a in range(3):
        for b in range(3): F[a,b][z]+=np.diag(tc[:,a]*tc[:,b])
    Bn=np.array([B[b]+H*tc[:,b][None,None,:] for b in range(3)]); An=np.array(A)
    for a in range(3): An[a][z]+=np.diag(tc[:,a])
    return dict(m,R=g.astype(float),X=g@m['cell'],h=H,A=An,B=Bn,C=C,F=F)

if __name__=='__main__':
    m=load(sys.argv[1]); mu=float(sys.argv[2]); np.set_printoptions(precision=5,linewidth=150,suppress=True); N=10; g=np.arange(N)/N; tot=np.zeros((2,3))
    for x in g:
        q=kspace(m,np.array([[x,y,z] for y in g for z in g])); e,u,f,L,_=operator(m,q,mu,0,1)
        for p in (0,1):
            for o in range(3): tot[p,o]-=(np.einsum('kii->ki',L[p][o]).real*f).sum()/N**3
    print('orbital magnetisation, mesh 10^3: LC %.7f  IC %.7f  total %.7f'%(tot[0].sum(),tot[1].sum(),tot.sum()))
    K=np.random.default_rng(1).random((5,3)); n=m['h'].shape[1]; t=np.zeros((n,3),int); t[0]=[1,0,0]; t[7]=[0,-1,1]
    print('\ntwo orbitals moved by lattice vectors: nothing may change (5 random k-points, eta -> 0)')
    for what,M in (('before',m),('after ',move(m,t))):
        r=response(M,kspace(M,K),mu,0,1e-7,2,0,1,cut=1e-9); print(what,'Kubo',r['K'].sum((0,1)),' non-Kubo as printed',r['N'].sum((0,1)),' complete',r['C'].sum((0,1)))
    print('\nthe change of the operator in the field against finite differences of the occupied states'); com=lambda a,b:a@b-b@a; h=2e-5
    def at(K): q=kspace(m,K); r=response(m,q,mu,0,1e-7,2,0,1,cut=1e-9); w=lambda M:r['u']@M@dag(r['u']); F=np.einsum('ki,ij->kij',r['f'],np.eye(n))+0j; return q,r,w,(w(F),w(com(r['dV'],F)))
    q,r,w,(P,P1)=at(K)
    for i,d in ((0,2),(1,0)):
        dK=m['cell']@np.eye(3)[d]*h/(2*np.pi); a,b=at(K+dK)[3],at(K-dK)[3]; D=[(a[j]-b[j])/(2*h)-1j*com(q['A'][d],(P,P1)[j]) for j in (0,1)]
        print('direction','xyz'[d],': largest element %.4f, largest error %.1e'%(abs(r['dX'][i]).max(),abs(1j*com(D[1],P)+1j*com(D[0],P1)-w(r['dX'][i])).max()))
