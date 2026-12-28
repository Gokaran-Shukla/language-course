"""The same without positions in 25 lines of NumPy, L typed in by hand: python3 check_numpy.py NAME_hr.dat (fcc platinum)"""
import sys, numpy as np
L=open(sys.argv[1]).read().split('\n'); n=int(L[1]); nr=int(L[2]); w=[]; i=3
while len(w)<nr: w+=map(int,L[i].split()); i+=1
D=np.array(' '.join(L[i:]).split(),float).reshape(-1,7); R=D[::n*n,:3].astype(int); H=(D[:,5]+1j*D[:,6]).reshape(nr,n,n).transpose(0,2,1)/np.array(w)[:,None,None]
cell=np.array([[-1.96,0,1.96],[0,1.96,1.96],[-1.96,1.96,0]]); X=R@cell; V=abs(np.linalg.det(cell))
# L_z by hand. p: pz px py ; d: z2 xz yz x2-y2 xy.  Lz|px>=i|py>, |xz>->i|yz>, |x2-y2>->2i|xy>
l=np.zeros((9,9),complex)
for a,b,m in ((2,3,1),(5,6,1),(7,8,2)): l[b,a]=1j*m; l[a,b]=-1j*m
S=np.kron(np.eye(9),np.diag([.5,-.5])); Lz=np.kron(l,np.eye(2)); N=20; es=[15.,17.5,18.,19.]; out=np.zeros((2,4))
fr=np.arange(N)/N
for kx in fr:
    K=np.array([[kx,y,z] for y in fr for z in fr]); ph=np.exp(2j*np.pi*K@R.T); Hk=np.einsum('kr,rab->kab',ph,H); vx=np.einsum('kr,rab->kab',ph*1j*X[:,0],H); vy=np.einsum('kr,rab->kab',ph*1j*X[:,1],H)
    e,u=np.linalg.eigh(Hk); ud=u.conj().transpose(0,2,1); d=e[:,:,None]-e[:,None,:]; vy=ud@vy@u
    for c,O in enumerate((S,Lz)):
        j=ud@((O@vx+vx@O)/2)@u; om=2*np.imag(j*vy.transpose(0,2,1))/(d**2+.0025); om[:,range(n),range(n)]=0; om=om.sum(2)
        for q,E in enumerate(es): out[c,q]+=(om*(e<=E)).sum()
print(-out*1e8*1.602176634e-19**2/1.054571817e-34/V/N**3)
