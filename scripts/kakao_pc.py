# -*- coding: utf-8 -*-
"""kaka-control: 윈도우 PC 카카오톡을 대신 조작합니다 (방 목록, 대화 읽기, 메시지 보내기).

  열린 방 목록 : python kakao_pc.py list
  방 읽기      : python kakao_pc.py read "<방 이름 일부>" [--out 파일.txt] [--rounds 40]
  보내기       : python kakao_pc.py send "<방 이름 전체>" --file 글.txt     (짧은 글은 --file 대신 "<보낼 글>")

조건: 윈도우 + 카카오톡 PC 로그인 + 윈도우용 파이썬 3. 추가로 깔 패키지는 없습니다.
읽기: 안 열린 방은 카톡 검색으로 엽니다. 위로 올려 예전 대화를 불러온 뒤 Ctrl+A, Ctrl+C 로 복사하고 클립보드는 되돌려 놓습니다.
보내기: 이미 열려 있는 방 창 중 이름이 정확히 같은 방 하나에만 보냅니다(안 열린 방은 read 로 먼저 열어 확인).
        방 창을 잠깐 앞으로 띄워 붙여넣기(Ctrl+V) 하고,
        입력칸 글 전체가 보낼 글과 같은지 확인한 뒤 Enter. 보낸 뒤 대화창 끝에 그 글이 있는지 확인합니다.
결과 줄: "보냈습니다:" = 성공 / "보내지 않았습니다" = 안 보냄 / "결과 불명" = 다시 보내지 말고 카톡 창을 직접 확인.
한계: PC 카톡에 남은 대화만 보입니다(초대받기 전 대화는 안 보임). 사진, 파일은 '사진' '파일: 이름' 글자로만 나옵니다."""
import argparse, ctypes, ctypes.wintypes as W, re, sys, time

if sys.platform != "win32":
    sys.exit("윈도우에서만 됩니다.")
sys.stdout.reconfigure(encoding="utf-8")
u, k = ctypes.windll.user32, ctypes.windll.kernel32
LRESULT = ctypes.c_ssize_t
for _f, _res, _args in [
    (u.FindWindowW, W.HWND, [W.LPCWSTR, W.LPCWSTR]),
    (u.FindWindowExW, W.HWND, [W.HWND, W.HWND, W.LPCWSTR, W.LPCWSTR]),
    (u.GetForegroundWindow, W.HWND, []),
    (u.SetFocus, W.HWND, [W.HWND]),
    (u.SendMessageW, LRESULT, [W.HWND, W.UINT, W.WPARAM, W.LPARAM]),
    (u.PostMessageW, W.BOOL, [W.HWND, W.UINT, W.WPARAM, W.LPARAM]),
    (u.GetWindowThreadProcessId, W.DWORD, [W.HWND, ctypes.c_void_p]),
    (u.CreateWindowExW, W.HWND, [W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, ctypes.c_int, ctypes.c_int,
                                 ctypes.c_int, ctypes.c_int, W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID]),
    (u.OpenClipboard, W.BOOL, [W.HWND]),
    (u.DestroyWindow, W.BOOL, [W.HWND]),
    (u.EnumClipboardFormats, W.UINT, [W.UINT]),
    (u.GetClipboardData, W.HANDLE, [W.UINT]),
    (u.SetClipboardData, W.HANDLE, [W.UINT, W.HANDLE]),
    (k.GlobalAlloc, W.HANDLE, [W.UINT, ctypes.c_size_t]),
    (k.GlobalLock, ctypes.c_void_p, [W.HANDLE]),
    (k.GlobalUnlock, W.BOOL, [W.HANDLE]),
    (k.GlobalSize, ctypes.c_size_t, [W.HANDLE]),
    (k.GlobalFree, W.HANDLE, [W.HANDLE]),
]:
    _f.restype, _f.argtypes = _res, _args
EnumProc = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
CF_UNICODETEXT = 13
HINT = "메시지 입력"  # 빈 입력칸에 깔린 안내 글자. 빈칸을 읽으면 이 글자가 나옵니다(이 글자 그대로 쓰다 만 글은 빈칸으로 봄)
CF_ENHMETAFILE = 14
SKIP = {2, 3, 9, 0x80, 0x82, 0x83, 0x8E}  # 비트맵·팔레트·옛 메타파일은 DIB·EMF 에서 윈도우가 다시 만들어 줌, 0x8x 는 화면 표시용
gdi = ctypes.windll.gdi32
gdi.GetEnhMetaFileBits.restype, gdi.GetEnhMetaFileBits.argtypes = W.UINT, [W.HANDLE, W.UINT, ctypes.c_void_p]
gdi.SetEnhMetaFileBits.restype, gdi.SetEnhMetaFileBits.argtypes = W.HANDLE, [W.UINT, ctypes.c_char_p]
gdi.DeleteEnhMetaFile.argtypes = [W.HANDLE]
u.GetClipboardOwner.restype = W.HWND


def title(h):
    n = u.GetWindowTextLengthW(h); b = ctypes.create_unicode_buffer(n + 1); u.GetWindowTextW(h, b, n + 1); return b.value


def cls(h):
    b = ctypes.create_unicode_buffer(64); u.GetClassNameW(h, b, 64); return b.value


def child(h, name):
    kids = []
    u.EnumChildWindows(h, EnumProc(lambda x, l: kids.append(x) or True), 0)
    return next((x for x in kids if cls(x) == name), None)


def settext(h, s):
    b = ctypes.create_unicode_buffer(s); u.SendMessageW(h, 0x000C, 0, ctypes.addressof(b))  # WM_SETTEXT


def norm(s):
    return s.replace(" ", "").lower()


def rooms():
    """{창 핸들: 방 이름} - 카톡 채팅방 창(대화 목록 칸이 있는 창)만"""
    hs = []
    u.EnumWindows(EnumProc(lambda h, l: hs.append(h) or True), 0)
    return {h: title(h) for h in hs if u.IsWindowVisible(h) and title(h) and title(h) != "카카오톡"
            and u.FindWindowExW(h, None, "EVA_VH_ListControl_Dblclk", None)}


def find(name, exact=False):
    """열린 방 중 이름이 맞는 방 하나. 정확히 같은 이름을 먼저 보고, 맞는 방이 둘 이상이면 멈춥니다"""
    n, rs = norm(name), rooms()
    hs = [h for h, t in rs.items() if norm(t) == n]
    if not hs and not exact:
        hs = [h for h, t in rs.items() if n in norm(t)]
    if len(hs) > 1:
        sys.exit("'%s' 에 맞는 방이 %d개라 멈춥니다: %s. 방 이름을 더 정확히 말해 주세요."
                 % (name, len(hs), ", ".join(rs[h] for h in hs)))
    return hs[0] if hs else None


# ---- 클립보드: 쓰기 전에 통째로(글·그림·파일 복사) 보관했다가, 사용자가 그 사이 새로 복사하지 않았으면 되돌립니다
_SEQ, _CHANGED = None, False  # _SEQ: 마지막으로 우리가 바꾼 뒤의 클립보드 번호, _CHANGED: 한 번이라도 바꿨는지


def _open(owner=None):
    for _ in range(40):
        if u.OpenClipboard(owner):
            return
        time.sleep(0.05)
    raise RuntimeError("클립보드를 열 수 없습니다(다른 프로그램이 쓰는 중)")


def clip_save():
    """클립보드 전체(글·그림·파일 복사)를 바이트로 보관. 하나라도 못 읽으면 아무것도 안 바꾸고 멈춥니다"""
    global _SEQ, _CHANGED
    _open()
    try:
        out, f = [], 0
        while True:
            f = u.EnumClipboardFormats(f)
            if not f:
                break
            if f in SKIP:
                continue
            h = u.GetClipboardData(f)
            if f == CF_ENHMETAFILE and h:
                n = gdi.GetEnhMetaFileBits(h, 0, None); b = ctypes.create_string_buffer(n)
                if n and gdi.GetEnhMetaFileBits(h, n, b) == n:
                    out.append((f, b.raw)); continue
                h = None
            p = k.GlobalLock(h) if h else None
            if not p:
                raise RuntimeError("지금 클립보드 내용(형식 %d)을 보관하지 못했습니다. 아무 글이나 한 번 복사해 두고 다시 해 보세요" % f)
            try:
                out.append((f, ctypes.string_at(p, k.GlobalSize(h))))
            finally:
                k.GlobalUnlock(h)
        _SEQ, _CHANGED = u.GetClipboardSequenceNumber(), False  # 다 읽은 뒤: 읽기가 지연 렌더링을 불러 번호가 오를 수 있음
        return out
    finally:
        u.CloseClipboard()


def _own_seq(owner):
    """닫을 때도 번호가 오르므로 다시 열어, 주인이 아직 우리 창일 때만 그 번호를 우리 것으로. 아니면 -1(이후 쓰기·되돌리기 막음)"""
    try:
        _open()
    except RuntimeError:
        return -1
    try:
        return u.GetClipboardSequenceNumber() if owner and u.GetClipboardOwner() == owner else -1
    finally:
        u.CloseClipboard()


def _put(items, expect_seq=None):
    """클립보드를 items 로 바꿉니다. expect_seq 를 주면, 연 상태에서 번호가 다를 때(누가 새로 복사함) 손대지 않고 False"""
    global _SEQ, _CHANGED
    hs = []  # 비우기 전에 메모리부터 모두 마련
    try:
        for f, data in items:
            if f == CF_ENHMETAFILE:
                h = gdi.SetEnhMetaFileBits(len(data), data)
            else:
                h = k.GlobalAlloc(0x2, max(len(data), 1)); p = k.GlobalLock(h) if h else None
                if p:
                    ctypes.memmove(p, data, len(data)); k.GlobalUnlock(h)
                elif h:
                    k.GlobalFree(h); h = None
            if not h:
                raise RuntimeError("클립보드 메모리를 잡지 못했습니다")
            hs.append((f, h))
        # 넣을 때만 주인 창을 만들고 바로 없앱니다. 주인 없이 비우면 SetClipboardData 가 실패할 수 있고,
        # 주인 창을 남겨 두면 다른 프로그램이 복사할 때 이 창의 응답을 기다리며 멈춥니다
        owner = u.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, None, None, None, None)
        try:
            _open(owner)
            emptied = False
            try:
                if expect_seq is not None and u.GetClipboardSequenceNumber() != expect_seq:
                    return False
                if not u.EmptyClipboard():
                    raise RuntimeError("클립보드를 비우지 못했습니다")
                emptied = _CHANGED = True
                while hs:
                    if not u.SetClipboardData(*hs[0]):
                        raise RuntimeError("클립보드에 넣지 못했습니다")
                    hs.pop(0)  # 이제 윈도우가 가진 메모리
            finally:
                u.CloseClipboard()
                if emptied:  # 넣다가 실패·중단돼도 우리가 바꾼 번호를 남겨야 원래대로 되돌릴 수 있음
                    _SEQ = u.GetClipboardSequenceNumber()  # 먼저 닫은 직후 번호를 둠: 아래 확인을 기다리다 중단돼도 되돌리기가 됨
                    _SEQ = _own_seq(owner)
        finally:
            if owner:
                u.DestroyWindow(owner)
        return True
    finally:
        for f, h in hs:
            gdi.DeleteEnhMetaFile(h) if f == CF_ENHMETAFILE else k.GlobalFree(h)


def clip_set(s):
    if not _put([(CF_UNICODETEXT, (s + "\0").encode("utf-16-le"))], expect_seq=_SEQ):
        raise RuntimeError("작업 중에 다른 곳에서 복사가 일어나 멈춥니다(그 복사 내용은 그대로 둠)")


def clip_text(pid):
    """(클립보드 글, 넣은 것이 확실히 pid 프로세스인가, 그때 번호) - 한 번 연 구간에서 같이 읽음"""
    _open()
    try:
        own, op, seq = u.GetClipboardOwner(), W.DWORD(), u.GetClipboardSequenceNumber()
        if own:
            u.GetWindowThreadProcessId(own, ctypes.byref(op))
        ok = bool(own) and op.value == pid  # 카톡은 복사할 때 주인 창을 남김(12-13 실측). 주인 없음은 확인 실패
        h = u.GetClipboardData(CF_UNICODETEXT)
        p = k.GlobalLock(h) if h else None
        if not p:
            return "", ok, seq
        try:
            return ctypes.wstring_at(p), ok, seq
        finally:
            k.GlobalUnlock(h)
    finally:
        u.CloseClipboard()


def clip_restore(saved):
    """작업 전 클립보드로 되돌림. 그 사이 사용자가 새로 복사했으면 손대지 않고 False"""
    return _put(saved, expect_seq=_SEQ) if _CHANGED else True


def ctrl(hwnd, key):
    """창을 앞으로 띄우지 않고 Ctrl+키 를 보냅니다(키보드 상태를 잠깐 빌려 씀)"""
    tid, me = u.GetWindowThreadProcessId(hwnd, None), k.GetCurrentThreadId()
    u.AttachThreadInput(me, tid, True)
    old = (ctypes.c_ubyte * 256)(); u.GetKeyboardState(old)
    try:
        new = (ctypes.c_ubyte * 256)(*old); new[0x11] |= 0x80; u.SetKeyboardState(new)
        lp = 1 | (u.MapVirtualKeyW(key, 0) << 16)
        time.sleep(0.02); u.PostMessageW(hwnd, 0x100, key, lp); time.sleep(0.02)
        u.PostMessageW(hwnd, 0x101, key, lp | 0xC0000000); time.sleep(0.05)
    finally:
        u.SetKeyboardState(old); u.AttachThreadInput(me, tid, False)


def copy_all(lst):
    global _SEQ
    pid = W.DWORD(); u.GetWindowThreadProcessId(lst, ctypes.byref(pid))
    clip_set(""); mine = _SEQ
    try:
        ctrl(lst, ord("A")); time.sleep(0.2); ctrl(lst, ord("C"))
        for _ in range(40):
            time.sleep(0.1)
            if u.GetClipboardSequenceNumber() == mine:
                continue
            t, ok, seq = clip_text(pid.value)
            if not ok:  # 카톡이 아닌 곳에서 복사함 = 사용자가 새로 복사함. _SEQ 를 그대로 두어 되돌리기도 안 함
                raise RuntimeError("작업 중에 다른 곳에서 복사가 일어나 멈춥니다(그 복사 내용은 그대로 둠)")
            if t:
                time.sleep(0.15)
                if u.GetClipboardSequenceNumber() == seq:  # 카톡이 다 넣고 끝났을 때만. 이 복사본도 우리가 만든 것
                    _SEQ = seq
                    return t
        return ""
    except KeyboardInterrupt:  # 중단돼도 카톡이 이미 넣은 복사본은 우리 것으로 보아 원래 클립보드로 되돌리게
        try:
            t, ok, seq = clip_text(pid.value)
            if ok and seq != mine:
                _SEQ = seq
        except RuntimeError:
            pass
        raise


class _KI(ctypes.Structure): _fields_ = [("vk", W.WORD), ("sc", W.WORD), ("fl", W.DWORD), ("t", W.DWORD), ("ex", ctypes.c_size_t)]
class _MI(ctypes.Structure): _fields_ = [("dx", W.LONG), ("dy", W.LONG), ("d", W.DWORD), ("fl", W.DWORD), ("t", W.DWORD), ("ex", ctypes.c_size_t)]
class _U(ctypes.Union): _fields_ = [("k", _KI), ("m", _MI)]
class _IN(ctypes.Structure): _fields_ = [("type", W.DWORD), ("u", _U)]
class _GTI(ctypes.Structure): _fields_ = [("cb", W.DWORD), ("fl", W.DWORD), ("act", W.HWND), ("foc", W.HWND), ("cap", W.HWND),
                                          ("menu", W.HWND), ("move", W.HWND), ("caret", W.HWND), ("rc", W.RECT)]


def keys(*seq):
    """진짜 키보드 입력(SendInput). seq = (가상키, 뗌여부). 카톡 전송 단추는 진짜 Ctrl+V 로만 켜집니다. 보낸 개수를 돌려줌"""
    arr = (_IN * len(seq))(*[_IN(1, _U(k=_KI(vk, 0, 2 if up else 0, 0, 0))) for vk, up in seq])
    return u.SendInput(len(seq), arr, ctypes.sizeof(_IN))


def held():
    return any(u.GetAsyncKeyState(vk) & 0x8000 for vk in (0x10, 0x11, 0x12, 0x5B, 0x5C))  # Shift Ctrl Alt Win


def focused(top, ed):
    g = _GTI(); g.cb = ctypes.sizeof(_GTI)
    return (u.GetForegroundWindow() == top and u.GetGUIThreadInfo(u.GetWindowThreadProcessId(top, None), ctypes.byref(g))
            and g.foc == ed)


def box_text(ed):
    """입력칸 글 전체. 화면 폭에서 접힌 줄까지 한 줄씩 읽어 잇습니다(EM_GETLINECOUNT + EM_GETLINE)"""
    out = []
    for i in range(max(u.SendMessageW(ed, 0xBA, 0, 0), 1)):
        b = ctypes.create_unicode_buffer(8192); ctypes.cast(b, ctypes.POINTER(ctypes.c_ushort))[0] = 8191
        n = u.SendMessageW(ed, 0xC4, i, ctypes.addressof(b))
        out.append(b[:n])
    return "".join(out)


def nl(s):
    return s.replace("\r\n", "\n").replace("\r", "\n").strip()


def squash(s):
    return "".join(s.split())


def open_room(name, exact=False):
    """카톡 메인 창 '채팅' 검색칸에 이름을 넣고 Enter → 첫 검색 결과 방이 열립니다(그 방은 읽음 처리됨)"""
    main = u.FindWindowW("EVA_Window_Dblclk", "카카오톡") or u.FindWindowW(None, "카카오톡")
    if not main:
        return None
    hidden = not u.IsWindowVisible(main)
    if hidden:
        u.ShowWindow(main, 8); time.sleep(0.8)  # 트레이에 숨어 있으면 검색이 안 돼서 띄웁니다(SW_SHOWNA: 포커스는 안 뺏음)
    try:
        ch = u.FindWindowExW(main, None, "EVA_ChildWindow", None)
        w1 = u.FindWindowExW(ch, None, "EVA_Window", None)
        ed = u.FindWindowExW(u.FindWindowExW(ch, w1, "EVA_Window", None), None, "Edit", None)
        if not ed:
            return None
        settext(ed, name); time.sleep(1.2)
        u.PostMessageW(ed, 0x100, 0x0D, 0); time.sleep(0.05); u.PostMessageW(ed, 0x101, 0x0D, 0); time.sleep(2)
        settext(ed, "")
        return find(name, exact)
    finally:
        if hidden:
            u.ShowWindow(main, 0)  # 원래처럼 트레이로(열린 방 창은 그대로 남음)


def read(name, rounds=40):
    top = find(name) or open_room(name)
    if not top:
        sys.exit("방을 못 찾았습니다: %s (카톡 PC 가 켜져 있고 로그인돼 있는지, 잠금 상태가 아닌지 보세요)" % name)
    lst = u.FindWindowExW(top, None, "EVA_VH_ListControl_Dblclk", None)
    r = W.RECT(); u.GetWindowRect(lst, ctypes.byref(r))
    lp = (((r.top + r.bottom) // 2) & 0xFFFF) << 16 | (((r.left + r.right) // 2) & 0xFFFF)
    saved, last, same, txt = clip_save(), -1, 0, ""
    try:
        for i in range(rounds):  # 위로 올려 예전 대화를 불러옵니다. 5번마다 길이를 재서 두 번 연속 안 늘면 멈춤
            for _ in range(15):
                u.PostMessageW(lst, 0x020A, 120 << 16, lp); time.sleep(0.03)
            time.sleep(0.6)
            if i % 5 == 4 or i == rounds - 1:
                txt = copy_all(lst)
                same = same + 1 if len(txt) == last else 0
                if same >= 2:
                    break
                last = len(txt)
    finally:
        if not clip_restore(saved):
            print("알림: 작업 중 새로 복사한 내용이 있어 클립보드는 그대로 두었습니다.", file=sys.stderr)
    first = re.search(r"^\d{4}년 \d+월 \d+일", txt, re.M)
    return title(top), (first.group(0) if first else "?"), txt


def _send(top, ed, lst, text, st):
    """보내기 본체. 결과 문장을 돌려줌. st["enter"] = Enter 를 눌렀는지(그 뒤 오류는 결과 불명)"""
    if u.IsIconic(top):
        u.ShowWindow(top, 9)
    u.SetForegroundWindow(top); u.BringWindowToTop(top); u.SetFocus(ed); time.sleep(0.4)
    if not focused(top, ed) or held():
        return "방 창을 앞으로 못 띄웠거나 키가 눌려 있습니다. 보내지 않았습니다. 다시 해 보세요."
    clip_set(text); time.sleep(0.1)
    if keys((0x11, 0), (0x56, 0), (0x56, 1), (0x11, 1)) != 4:          # Ctrl+V
        return "붙여넣기 키를 못 보냈습니다. 보내지 않았습니다. 그 방 입력칸을 확인해 주세요."
    time.sleep(0.6)
    got = nl(box_text(ed))
    if got != nl(text):  # 지우지 않음: 사용자가 친 글일 수도 있어서 그대로 두고 알립니다
        return "입력칸 글이 보낼 글과 달라 멈춥니다. 보내지 않았습니다. 그 방 입력칸을 확인하고 직접 지워 주세요: %s" % got[:60]
    if not focused(top, ed) or held():
        return "그 사이 다른 창으로 바뀌었거나 키가 눌려 있어 멈춥니다. 보내지 않았습니다. 그 방 입력칸에 붙여넣은 글이 남아 있습니다."
    st["enter"] = True
    if keys((0x0D, 0), (0x0D, 1)) == 0:                                  # Enter
        st["enter"] = False
        return "Enter 를 못 보냈습니다. 보내지 않았습니다. 그 방 입력칸에 글이 남아 있습니다."
    for _ in range(10):  # 카톡은 보내면 입력칸을 비움(안내 글자와 같은 글은 처음부터 거절). 최대 3초 기다림
        time.sleep(0.3)
        left = nl(box_text(ed))
        if left != nl(text):
            break
    if left == nl(text):  # Enter 가 늦게 처리될 수도 있어 '안 보냄'으로 단정하지 않음(다시 보내면 두 번 갈 수 있음)
        return ("결과 불명: Enter 뒤에도 입력칸에 글이 그대로 있습니다. 다시 보내지 말고 카톡 창을 직접 확인하세요"
                "(안 나갔으면 그 방 입력칸에서 Enter 만 누르면 됩니다).")
    if left not in ("", HINT) or not squash(copy_all(lst)).endswith(squash(text)):
        return "결과 불명: 대화창 끝에서 보낸 글을 확인하지 못했습니다. 다시 보내지 말고 카톡 창을 직접 확인하세요."
    return "보냈습니다: [%s] %s" % (title(top), text)


def send(name, text):
    """이미 열려 있는 방 창 중 이름이 정확히 같은 방 하나에만 보냅니다(닫힌 방을 검색으로 열지 않음:
    같은 이름 방을 검색 결과에서 구분할 수 없어서). 안 열린 방은 read 로 먼저 열어 맞는 방인지 확인합니다"""
    if not name.strip() or not text.strip():
        sys.exit("방 이름과 보낼 글이 있어야 합니다. 보내지 않았습니다.")
    if nl(text) == HINT:
        sys.exit("'%s' 는 빈 입력칸 안내 글자와 같아서 보낼 수 없습니다. 보내지 않았습니다." % HINT)
    top = find(name, True)
    if not top:
        sys.exit("이름이 정확히 '%s' 인 방 창이 열려 있지 않습니다. 보내지 않았습니다. (read 로 그 방을 먼저 열어 맞는 방인지 확인한 뒤 다시)" % name)
    ed = child(top, "RICHEDIT50W")
    lst = u.FindWindowExW(top, None, "EVA_VH_ListControl_Dblclk", None)
    if not ed or not lst:
        sys.exit("입력칸을 못 찾았습니다. 보내지 않았습니다.")
    if nl(box_text(ed)) not in ("", HINT):
        sys.exit("입력칸에 쓰던 글이 있어 멈춥니다. 보내지 않았습니다: %s" % nl(box_text(ed))[:60])
    fg, me, attached, st, warn = u.GetForegroundWindow(), k.GetCurrentThreadId(), [], {"enter": False}, []
    try:
        for t in {u.GetWindowThreadProcessId(fg, None) if fg else 0, u.GetWindowThreadProcessId(top, None)} - {0, me}:
            if u.AttachThreadInput(me, t, True):
                attached.append(t)
        saved = clip_save()
        try:
            msg = _send(top, ed, lst, text, st)
        except (Exception, KeyboardInterrupt) as e:
            why = "중단됨" if isinstance(e, KeyboardInterrupt) else str(e)
            msg = ("결과 불명(%s). 다시 보내지 말고 카톡 창을 직접 확인하세요." if st["enter"] else "멈춤(%s). 보내지 않았습니다. 그 방 입력칸에 붙여넣은 글이 남아 있으면 직접 지워 주세요.") % why
        finally:
            try:
                if not clip_restore(saved):
                    warn.append("작업 중 새로 복사한 내용이 있어 클립보드는 그대로 두었습니다.")
            except Exception as e:
                warn.append("클립보드를 되돌리지 못했습니다(%s)." % e)
    except Exception as e:  # 클립보드 보관 실패 등, 아직 아무것도 안 함
        msg = "오류로 멈춤(%s). 보내지 않았습니다." % e
    finally:
        try:
            if fg and fg != top and u.GetForegroundWindow() == top:  # 사용자가 다른 창으로 옮겼으면 뺏지 않음
                u.SetForegroundWindow(fg)
        except Exception:
            pass
        for t in attached:
            u.AttachThreadInput(me, t, False)
    print("\n".join([msg] + ["알림: " + w for w in warn]))
    if not msg.startswith("보냈습니다"):
        sys.exit(1)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="PC 카카오톡 조작 (kaka-control)")
    sp = p.add_subparsers(dest="cmd", required=True)
    sp.add_parser("list", help="열린 방 목록")
    r = sp.add_parser("read", help="방 대화 읽기")
    r.add_argument("room"); r.add_argument("--out"); r.add_argument("--rounds", type=int, default=40)
    s = sp.add_parser("send", help="메시지 보내기")
    s.add_argument("room"); g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("text", nargs="?"); g.add_argument("--file", help="보낼 글이 든 UTF-8 파일")
    a = p.parse_args()
    if a.cmd == "list":
        for t in rooms().values():
            print(t)
    elif a.cmd == "read":
        if not a.room.strip() or a.rounds < 1:
            p.error("방 이름과 1 이상인 --rounds 가 필요합니다")
        try:
            room, since, txt = read(a.room, a.rounds)
        except RuntimeError as e:  # 클립보드 문제 등
            sys.exit("오류로 멈춤(%s)." % e)
        if a.out:
            open(a.out, "w", encoding="utf-8").write(txt)
            print("%s · %s 부터 · %d줄 → %s" % (room, since, txt.count("\n") + 1, a.out))
        else:
            print("%s · %s 부터\n%s" % (room, since, txt))
    else:
        try:
            msg = open(a.file, encoding="utf-8-sig").read() if a.file else a.text
        except OSError as e:
            sys.exit("보낼 글 파일을 못 읽었습니다(%s). 보내지 않았습니다." % e)
        send(a.room, msg)
