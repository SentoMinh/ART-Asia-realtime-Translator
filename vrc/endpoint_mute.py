"""Read the Windows capture-endpoint mute state without extra dependencies.

Uses the Core Audio COM interfaces through ctypes. The endpoint selected by name is matched
against the WASAPI input device name; an empty device uses Windows' default capture endpoint.
The mute check runs on a small background thread and fails open (never discards audio) when
Windows or the endpoint cannot be queried. Physical headset mute switches are not exposed by
Windows as endpoint mute; this covers Windows/software endpoint mute and virtual devices.
"""
from __future__ import annotations

import logging
import sys
import threading
import uuid

log = logging.getLogger(__name__)

_WIN = sys.platform == "win32"
_POLL_S = 0.25


if _WIN:
    import ctypes
    import ctypes.wintypes as wt

    class _Guid(ctypes.Structure):
        _fields_ = [("data1", wt.DWORD), ("data2", wt.WORD), ("data3", wt.WORD),
                    ("data4", ctypes.c_ubyte * 8)]

        def __init__(self, text: str):
            value = uuid.UUID(text)
            super().__init__(value.time_low, value.time_mid, value.time_hi_version,
                             (ctypes.c_ubyte * 8)(*value.bytes[8:]))

    class _PropertyKey(ctypes.Structure):
        _fields_ = [("fmtid", _Guid), ("pid", wt.DWORD)]

        def __init__(self, text: str, pid: int):
            super().__init__(_Guid(text), pid)

    class _PropVariantUnion(ctypes.Union):
        _fields_ = [("pwsz_val", ctypes.c_wchar_p), ("_pad", ctypes.c_byte * 16)]

    class _PropVariant(ctypes.Structure):
        _anonymous_ = ("value",)
        _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort),
                    ("r2", ctypes.c_ushort), ("r3", ctypes.c_ushort),
                    ("value", _PropVariantUnion)]

    _HRESULT = ctypes.c_long
    _CLSID_MMDEVICE_ENUMERATOR = "bcde0395-e52f-467c-8e3d-c4579291692e"
    _IID_IMMDEVICE_ENUMERATOR = "a95664d2-9614-4f35-a746-de8db63617e6"
    _IID_IAUDIO_ENDPOINT_VOLUME = "5cdf2c82-841e-4546-9722-0cf74078229a"
    _PKEY_DEVICE_FRIENDLY_NAME = "a45c254e-df1c-4efd-8020-67d146a850e0"
    _CLSCTX_ALL = 23
    _E_CAPTURE = 1
    _E_CONSOLE = 0
    _DEVICE_STATE_ACTIVE = 1
    _RPC_E_CHANGED_MODE = 0x80010106

    _ole32 = ctypes.WinDLL("ole32", use_last_error=True)
    _ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    _ole32.CoInitializeEx.restype = _HRESULT
    _ole32.CoUninitialize.argtypes = []
    _ole32.CoUninitialize.restype = None
    _ole32.CoCreateInstance.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong,
                                         ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
    _ole32.CoCreateInstance.restype = _HRESULT
    _ole32.PropVariantClear.argtypes = [ctypes.POINTER(_PropVariant)]
    _ole32.PropVariantClear.restype = _HRESULT

    def _check(hr: int) -> None:
        if hr < 0:
            raise OSError(f"Core Audio HRESULT {hr & 0xffffffff:#x}")

    def _call(obj, index: int, restype, argtypes: tuple, *args):
        """Invoke a COM method by vtable index on a raw interface pointer."""
        address = obj.value if hasattr(obj, "value") else int(obj)
        vtable = ctypes.c_void_p.from_address(address).value
        function = ctypes.c_void_p.from_address(
            vtable + index * ctypes.sizeof(ctypes.c_void_p)).value
        method = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(function)
        return method(address, *args)

    def _release(obj) -> None:
        if obj is None:
            return
        address = obj.value if hasattr(obj, "value") else int(obj)
        if address:
            _call(address, 2, ctypes.c_ulong, ())

    def _release_ptr(pointer: ctypes.c_void_p) -> None:
        if pointer.value:
            _release(pointer)
            pointer.value = None

    class _WinProbe:
        """COM state used only by the thread that created it."""

        def __init__(self):
            self._enumerator = ctypes.c_void_p()
            self._device = ctypes.c_void_p()
            self._device_name = ""
            self._own_com = False
            self._available = False
            hr = _ole32.CoInitializeEx(None, 0)
            if hr >= 0:
                self._own_com = True
            elif hr != _RPC_E_CHANGED_MODE:
                return
            try:
                _check(_ole32.CoCreateInstance(
                    ctypes.byref(_Guid(_CLSID_MMDEVICE_ENUMERATOR)), None, _CLSCTX_ALL,
                    ctypes.byref(_Guid(_IID_IMMDEVICE_ENUMERATOR)),
                    ctypes.byref(self._enumerator)))
                self._available = True
            except OSError as error:
                self.close()
                log.info("capture endpoint mute check unavailable: %s", error)

        @property
        def available(self) -> bool:
            return self._available

        def _forget_device(self) -> None:
            _release_ptr(self._device)
            self._device_name = ""

        def _endpoint_volume(self, device) -> ctypes.c_void_p:
            volume = ctypes.c_void_p()
            _check(_call(device, 3, _HRESULT,
                         (ctypes.c_void_p, wt.DWORD, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)),
                         ctypes.byref(_Guid(_IID_IAUDIO_ENDPOINT_VOLUME)), _CLSCTX_ALL, None,
                         ctypes.byref(volume)))
            return volume

        def _friendly_name(self, device) -> str:
            store = ctypes.c_void_p()
            try:
                _check(_call(device, 4, _HRESULT, (wt.DWORD, ctypes.POINTER(ctypes.c_void_p)),
                         0, ctypes.byref(store)))
                key = _PropertyKey(_PKEY_DEVICE_FRIENDLY_NAME, 14)
                prop = _PropVariant()
                _check(_call(store, 5, _HRESULT,
                             (ctypes.POINTER(_PropertyKey), ctypes.POINTER(_PropVariant)),
                             ctypes.byref(key), ctypes.byref(prop)))
                try:
                    return prop.pwsz_val if prop.vt == 31 and prop.pwsz_val else ""
                finally:
                    _ole32.PropVariantClear(ctypes.byref(prop))
            finally:
                _release_ptr(store)

        def _named_device(self, name: str):
            if self._device.value and self._device_name == name:
                return self._device
            self._forget_device()
            collection = ctypes.c_void_p()
            try:
                _check(_call(self._enumerator, 3, _HRESULT,
                             (ctypes.c_int, wt.DWORD, ctypes.POINTER(ctypes.c_void_p)),
                             _E_CAPTURE, _DEVICE_STATE_ACTIVE, ctypes.byref(collection)))
                count = wt.UINT()
                _check(_call(collection, 3, _HRESULT, (ctypes.POINTER(wt.UINT),),
                             ctypes.byref(count)))
                folded = name.casefold()
                for index in range(count.value):
                    device = ctypes.c_void_p()
                    _check(_call(collection, 4, _HRESULT,
                                 (wt.UINT, ctypes.POINTER(ctypes.c_void_p)),
                                 index, ctypes.byref(device)))
                    try:
                        friendly = self._friendly_name(device)
                    except OSError:
                        friendly = ""
                    if friendly.casefold() == folded:
                        self._device = device
                        self._device_name = name
                        device = None
                        return self._device
                    _release_ptr(device)
            finally:
                _release_ptr(collection)
            return ctypes.c_void_p()

        def query(self, device_name: str) -> bool | None:
            if not self._available:
                return None
            try:
                if device_name:
                    device = self._named_device(device_name)
                    if not device.value:
                        return None
                    volume = self._endpoint_volume(device)
                    try:
                        return self._muted(volume)
                    finally:
                        _release_ptr(volume)
                default = ctypes.c_void_p()
                try:
                    _check(_call(self._enumerator, 4, _HRESULT,
                                 (ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)),
                                 _E_CAPTURE, _E_CONSOLE, ctypes.byref(default)))
                    volume = self._endpoint_volume(default)
                    try:
                        return self._muted(volume)
                    finally:
                        _release_ptr(volume)
                finally:
                    _release_ptr(default)
            except OSError as error:
                log.debug("capture endpoint mute query failed for %r: %s", device_name, error)
                if device_name:
                    self._forget_device()
                return None

        @staticmethod
        def _muted(volume) -> bool:
            muted = wt.BOOL()
            _check(_call(volume, 15, _HRESULT, (ctypes.POINTER(wt.BOOL),),
                         ctypes.byref(muted)))
            return bool(muted.value)

        def close(self) -> None:
            self._forget_device()
            _release_ptr(self._enumerator)
            if self._own_com:
                self._own_com = False
                _ole32.CoUninitialize()
            self._available = False

    _thread_state = threading.local()

    def endpoint_muted(device: str = "") -> bool | None:
        """True/False when Windows reports the capture endpoint mute state, None if unknown."""
        probe = getattr(_thread_state, "probe", None)
        if probe is None:
            probe = _WinProbe()
            _thread_state.probe = probe
        return probe.query(device)

    def _close_thread_probe() -> None:
        probe = getattr(_thread_state, "probe", None)
        if probe is not None:
            probe.close()
            del _thread_state.probe

else:
    def endpoint_muted(device: str = "") -> bool | None:
        return None

    def _close_thread_probe() -> None:
        return None


class EndpointMuteMonitor:
    """Poll one capture endpoint's mute state on a small daemon thread.

    `probe` can be replaced in tests; by default it calls `endpoint_muted` on this thread,
    which keeps its own Core Audio COM apartment. Unknown/failed reads fail open.
    """

    def __init__(self, device: str = "", interval_s: float = _POLL_S, probe=None):
        self.device = device
        self.interval_s = interval_s
        self._probe = probe
        self._muted = False
        self._last_error = ""
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def muted(self) -> bool:
        return self._muted

    @property
    def last_error(self) -> str:
        return self._last_error

    def refresh(self) -> bool:
        try:
            value = (self._probe or endpoint_muted)(self.device)
            self._last_error = ""
            self._muted = bool(value) if value is not None else False
        except Exception as error:
            self._last_error = str(error) or type(error).__name__
            self._muted = False
        return self._muted

    def start(self) -> None:
        if not _WIN and self._probe is None:
            return
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="endpoint-mute", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        try:
            self.refresh()
            while not self._stop.wait(self.interval_s):
                self.refresh()
        finally:
            if self._probe is None:
                _close_thread_probe()

    def stop(self) -> None:
        self._stop.set()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=1.0)
        self._thread = None
        self._muted = False
