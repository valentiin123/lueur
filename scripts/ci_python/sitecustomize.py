"""CI only (PYTHONPATH): meshoptimizer 0.2.30a0 declares no argtypes for
simplifyWithAttributes, so ctypes passes its size_t arguments as int. On x86_64
those that go on the stack keep garbage in their upper half: segmentation fault
in art/village/simplify.py."""
import ctypes

try:
    from meshoptimizer._loader import lib
except ImportError:
    pass
else:
    u = ctypes.POINTER(ctypes.c_uint)
    f = ctypes.POINTER(ctypes.c_float)
    n = ctypes.c_size_t
    lib.meshopt_simplifyWithAttributes.argtypes = [
        u, u, n, f, n, n, f, n, f, n, ctypes.POINTER(ctypes.c_ubyte), n, ctypes.c_float, ctypes.c_uint, f]
    lib.meshopt_simplifyWithAttributes.restype = n
