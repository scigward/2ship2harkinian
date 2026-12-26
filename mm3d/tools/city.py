"""CityHash64, the name that the 3DS texture packs give to a picture (first size only, raw bytes)"""
import struct
M=(1<<64)-1; k0,k1,k2=0xc3a5c85c97cb3127,0xb492b66fbe98f273,0x9ae16a3b2f90404f
F=lambda b,i:struct.unpack_from('<Q',b,i)[0]; F4=lambda b,i:struct.unpack_from('<I',b,i)[0]
rot=lambda v,s:v if s==0 else ((v>>s)|(v<<(64-s)))&M
sm=lambda v:v^(v>>47); sw=lambda v:int.from_bytes(v.to_bytes(8,'little'),'big')
def h16(u,v,m=0x9ddfea08eb382d69):
    a=((u^v)*m)&M; a^=a>>47; b=((v^a)*m)&M; b^=b>>47; return b*m&M
def weak(b,i,a,c):
    w,x,y,z=struct.unpack_from('<4Q',b,i); a=(a+w)&M; c=rot((c+a+z)&M,21); d=a; a=(a+x+y)&M; c=(c+rot(a,44))&M; return (a+z)&M,(c+d)&M
def city(s):
    n=len(s)
    if n<=64:
        if n<=16:
            if n>=8:
                m=(k2+n*2)&M;a=(F(s,0)+k2)&M;b=F(s,n-8);c=(rot(b,37)*m+a)&M;d=(rot(a,25)+b)*m&M;return h16(c,d,m)
            return None
        if n<=32:
            m=(k2+n*2)&M;a=F(s,0)*k1&M;b=F(s,8);c=F(s,n-8)*m&M;d=F(s,n-16)*k2&M
            return h16((rot((a+b)&M,43)+rot(c,30)+d)&M,(a+rot((b+k2)&M,18)+c)&M,m)
        m=(k2+n*2)&M;a=F(s,0)*k2&M;b=F(s,8);c=F(s,n-24);d=F(s,n-32);e=F(s,16)*k2&M;f=F(s,24)*9&M;g=F(s,n-8);h=F(s,n-16)*m&M
        u=(rot((a+g)&M,43)+(rot(b,30)+c)*9)&M;v=(((a+g)&M^d)+f+1)&M;w=(sw((u+v)*m&M)+h)&M;x=(rot((e+f)&M,42)+c)&M;y=((sw((v+w)*m&M)+g)*m)&M;z=(e+f+c)&M
        a=(sw(((x+z)*m+y)&M)+b)&M;b=sm(((z+a)*m+d+h)&M)*m&M;return (b+x)&M
    x=F(s,n-40);y=(F(s,n-16)+F(s,n-56))&M;z=h16((F(s,n-48)+n)&M,F(s,n-24));v=weak(s,n-64,n,z);w=weak(s,n-32,(y+k1)&M,x);x=(x*k1+F(s,0))&M;i=0;n=(n-1)&~63
    while n:
        x=rot((x+y+v[0]+F(s,i+8))&M,37)*k1&M;y=rot((y+v[1]+F(s,i+48))&M,42)*k1&M;x^=w[1];y=(y+v[0]+F(s,i+40))&M;z=rot((z+w[0])&M,33)*k1&M
        v=weak(s,i,v[1]*k1&M,(x+w[0])&M);w=weak(s,i+32,(z+w[1])&M,(y+F(s,i+16))&M);z,x=x,z;i+=64;n-=64
    return h16((h16(v[0],w[0])+sm(y)*k1+z)&M,(h16(v[1],w[1])+x)&M)
RAW={'RGBA8':4,'RGB8':3,'RGBA5551':2,'RGB565':2,'RGBA4444':2}
def names(raw,w,h,fmt):
    """a picture's number in packs with "use_new_hash", and in older packs, which count the unpacked picture"""
    import numpy as np, cmb
    if fmt in RAW:
        n=RAW[fmt]; a=np.frombuffer(raw,np.uint8,w*h*n).reshape(h//8,w//8,64,n)[:,:,np.argsort(cmb.SWIZ)].reshape(h//8,w//8,8,8,n).transpose(0,2,1,3,4).reshape(h,w,n)[::-1]
    else: a=cmb.decode_tex(raw,w,h,fmt)
    return city(raw),city(np.ascontiguousarray(a).astype(np.uint8).tobytes())
