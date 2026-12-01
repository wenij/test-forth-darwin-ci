"""Independent event-by-event Forth-value oracle for the linker-bound AArch64 loops."""
BUBBLE_XT=0x1000020e000
SIEVE_XT=0x10000302000
N=8190
MASK=(1<<64)-1
BIAS=1<<63

def oracle_bubble(fixture,ctx,array):
    vals={"ordered":list(range(1,12)),"equal":[7]*11,"mixed":[(i*17+7)%9 for i in range(11)]}.get(fixture,list(range(11,0,-1)))
    mutate=fixture=="changed"
    d,r=ctx+128,ctx+256
    def data(pc,i,val):return pc,d-8*i,val,0
    def external(pc,i,val):return pc,array+i*8,val,0
    for n in range(10,0,-1):
        for i in range(n):
            a,b=array+i*8,array+(i+1)*8
            yield (0x2f4,r-32,BUBBLE_XT+0xa4,ctx+288)
            yield (0x2f8,r-16,0x55,0)
            yield data(0x2fc,1,ctx+384)
            yield data(0x300,1,array)
            yield 0x304,r-8,0,0
            yield data(0x310,2,i*8)
            yield data(0x318,1,a)
            yield data(0x324,2,b)
            yield data(0x328,3,a)
            p=vals[i]
            yield external(0x32c,i,p)
            yield data(0x330,3,p)
            yield data(0x334,4,b)
            q=vals[i+1]
            yield external(0x338,i+1,q)
            yield data(0x33c,4,q)
            yield data(0x348,3,MASK if p>q else 0)
            if p>q:
                yield 0x354,r-32,BUBBLE_XT+0x1dc,ctx+288
                yield 0x358,r-16,0x55,0
                yield data(0x360,4,b)
                yield data(0x364,3,a)
                if mutate: vals[i],vals[i+1]=41,73; mutate=False
                right=vals[i+1]
                yield external(0x368,i+1,right)
                yield data(0x36c,4,right)
                yield data(0x370,4,a)
                yield data(0x374,3,right)
                left=vals[i]
                yield external(0x378,i,left)
                yield data(0x37c,4,left)
                yield data(0x380,4,b)
                yield data(0x384,3,left)
                yield data(0x388,2,right)
                vals[i+1]=left
                yield external(0x38c,i+1,left)
                yield data(0x390,2,a)
                yield data(0x394,1,right)
                vals[i]=right
                yield external(0x398,i,right)
            yield 0x3ac,ctx+320,i+1,BIAS-n+i+1
            if i+1==n:
                yield data(0x3cc,1,0)
                yield data(0x3d4,1,MASK)
            else:
                yield data(0x3b8,1,MASK)
                yield data(0x3bc,1,0)

def oracle_sieve(ctx,array):
    flags=bytearray([1])*N
    top,r=ctx+128,ctx+256
    def frame(pc,cont):
        return [(pc,r-32,SIEVE_XT+cont,ctx+288),(pc+4,r-16,0x55,0)]
    count=0
    for i in range(N):
        d=top
        def put(pc,offset,val):return pc,d+offset,val,0
        def external(pc,idx,val):return pc,array+idx,val,0
        yield from frame(0x3a8,0x54)
        yield put(0x3b0,-8,array)
        yield put(0x3b4,-16,i)
        yield put(0x3bc,-8,array+i)
        yield external(0x3c0,i,flags[i])
        yield put(0x3c4,-8,flags[i])
        if flags[i]:
            step=2*i+3
            yield put(0x3cc,-8,i)
            yield put(0x3d0,-16,i)
            yield put(0x3d8,-8,2*i)
            yield put(0x3e0,-16,3)
            yield put(0x3e8,-8,step)
            d-=8
            cursor=step
            while True:
                yield put(0x3f4,-8,cursor)
                yield from frame(0x3fc,0x188)
                yield put(0x408,-16,N)
                yield put(0x418,-8,MASK if cursor<N else 0)
                if cursor>=N: break
                yield put(0x420,-8,0)
                yield put(0x424,-16,cursor)
                yield from frame(0x42c,0x204)
                yield put(0x434,-24,array)
                yield put(0x43c,-16,array+cursor)
                flags[cursor]=0
                yield external(0x44c,cursor,0)
                yield put(0x450,-8,i)
                yield put(0x454,-16,i)
                yield put(0x45c,-8,2*i)
                yield put(0x464,-16,3)
                yield put(0x46c,-8,step)
                cursor+=step
                yield put(0x474,0,cursor)
            count+=1
            yield put(0x488,8,count)
            d+=8
        yield 0x498,ctx+320,i+1,BIAS-N+i+1
        if i+1==N:
            yield put(0x4b8,-8,0)
            yield put(0x4c0,-8,MASK)
        else:
            yield put(0x4a4,-8,MASK)
            yield put(0x4a8,-8,0)
    assert count==1839
