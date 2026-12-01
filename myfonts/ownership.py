"""Prevent two Windows engine processes from opening one writable project."""
import ctypes
import hashlib
import os


def acquire(path):
    if os.name != 'nt':
        return None
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
    kernel.CreateMutexW.restype = ctypes.c_void_p
    name = hashlib.sha256(str(path).casefold().encode()).hexdigest()
    handle = kernel.CreateMutexW(None, False, 'Local\\MyFontsProject-' + name)
    if not handle:
        raise OSError(ctypes.get_last_error(), '工程锁创建失败。')
    if ctypes.get_last_error() == 183:
        release(handle)
        raise ValueError('工程正在其他引擎中使用，请通过同一配置连接。')
    return handle


def release(handle):
    if handle:
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel.CloseHandle(handle)
