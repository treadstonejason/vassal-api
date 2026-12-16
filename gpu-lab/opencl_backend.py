"""Small OpenCL 1.2 binding for the AVA benchmarks (64-bit Windows)."""
import ctypes as c
from pathlib import Path
import numpy as np

P, U, Z, I = c.c_void_p, c.c_uint, c.c_size_t, c.c_int
L = c.c_ulonglong
dll = c.WinDLL("OpenCL.dll")

def api(name, result, *args):
    f = getattr(dll, "cl" + name)
    f.argtypes, f.restype = args, result
    return f

def check(rc, name):
    if rc:
        raise RuntimeError(f"OpenCL {name}: {rc}")

def call(name, types, *args):
    check(api(name, I, *types)(*args), name)

def create(name, types, *args):
    rc = I()
    obj = api("Create"+name, P, *types, P)(*args, c.byref(rc))
    check(rc.value, name)
    return obj

def gpu():
    count = U()
    call("GetPlatformIDs", [U,P,P], 0, None, c.byref(count))
    platforms = (P * count.value)()
    call("GetPlatformIDs", [U,P,P], len(platforms), platforms, None)
    for plat in platforms:
        devs = (P * 16)()
        rc = api("GetDeviceIDs", I, P,L,U,P,P)(plat, 4, len(devs), devs, None)
        if rc == -1:
            continue
        check(rc, "GetDeviceIDs")
        for dev in filter(None, devs):
            def info(key):
                buf = c.create_string_buffer(512)
                call("GetDeviceInfo", [P,U,Z,P,P], dev,key,len(buf),buf,None)
                return buf.value.decode()
            name = info(0x102B)
            print("GPU:", name, "| driver", info(0x102D), "|", info(0x102F))
            if "6800 XT" in name or "gfx1030" in name:
                return dev
    raise RuntimeError("RX 6800 XT not found. No CPU fallback.")

class Runner:
    def __init__(self, n, edges, boards, tasks, output, source="movement.cl"):
        self.objects = []
        def keep(kind, ptr):
            self.objects.append((kind,ptr))
            return ptr
        dev = gpu()
        ref = c.byref(P(dev))
        ctx = keep("Context", create("Context",[P,U,P,P,P],None,1,ref,None,None))
        self.q = keep("CommandQueue", create("CommandQueue",[P,P,L],ctx,dev,0))
        src = Path(__file__).with_name(source).read_bytes()
        if source == "evaluate.cl":
            src += b"\n" + Path(__file__).with_name("supply.cl").read_bytes()
        prog = keep("Program",create("ProgramWithSource",[P,U,P,P],ctx,1,c.byref(c.c_char_p(src)),None))
        opts = f"-cl-std=CL1.2 -D N={n}".encode()
        rc = api("BuildProgram",I,P,U,P,c.c_char_p,P,P)(prog,1,ref,opts,None,None)
        if rc:
            log = c.create_string_buffer(65536)
            call("GetProgramBuildInfo",[P,P,U,Z,P,P],prog,dev,0x1183,len(log),log,None)
            raise RuntimeError(log.value.decode())
        self.k = keep("Kernel",create("Kernel",[P,c.c_char_p],prog,b"reach"))
        self.mem = []
        for i, a in enumerate((edges,boards,tasks,output)):
            assert a.flags.c_contiguous
            b = keep("MemObject",create("Buffer",[P,L,Z,P],ctx,4 if i<3 else 2,a.nbytes,None))
            self.mem.append(b)
            call("SetKernelArg",[P,U,Z,P],self.k,i,c.sizeof(P),c.byref(P(b)))
        self.transfer(0,edges)
        self.size = len(tasks)*64
        self.arrays = boards,tasks,output

    def transfer(self,i,a,read=False):
        call("Enqueue"+("Read" if read else "Write")+"Buffer",
             [P,P,U,Z,Z,P,U,P,P],self.q,self.mem[i],int(read or i==0),0,a.nbytes,a.ctypes.data,0,None,None)

    def run(self, repeat=1, transfer=True):
        boards,tasks,out = self.arrays
        if transfer:
            # In-order queue. Both NumPy inputs live through the blocking read.
            self.transfer(1,boards)
            self.transfer(2,tasks)
        for _ in range(repeat):
            call("EnqueueNDRangeKernel",[P,P,U,P,P,P,U,P,P],self.q,self.k,1,None,
                 c.byref(Z(self.size)),c.byref(Z(64)),0,None,None)
        if transfer:
            self.transfer(3,out,True)
        else:
            call("Finish",[P],self.q)

    def close(self):
        while self.objects:
            name,ptr = self.objects.pop()
            call("Release"+name,[P],ptr)

if __name__ == "__main__":
    gpu()
