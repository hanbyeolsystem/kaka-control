# -*- coding: utf-8 -*-
"""kaka-control: 윈도우 PC 카카오톡을 대신 조작합니다 (방 목록, 대화 읽기, 메시지 보내기).

  열린 방 목록 : python kakao_pc.py list
  방 읽기      : python kakao_pc.py read "<방 이름 일부>" [--out 파일.txt] [--rounds 40]
  보내기       : python kakao_pc.py send "<방 이름 전체>" --file 글.txt     (짧은 글은 --file 대신 "<보낼 글>")

조건: 윈도우 + 카카오톡 PC 로그인 + 윈도우용 파이썬 3. 추가로 깔 패키지는 없습니다.
읽기: 안 열린 방은 카톡 검색으로 엽니다. 위로 올려 예전 대화를 불러온 뒤 Ctrl+A, Ctrl+C 로 복사하고 클립보드는 되돌려 놓습니다.
보내기: 방 이름이 정확히 같은 방이 하나일 때만 보냅니다. 방 창을 잠깐 앞으로 띄워 붙여넣기(Ctrl+V) 하고,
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
NOT_HGLOBAL = {2, 3, 9, 14, 0x80, 0x82, 0x83, 0x8E}  # 비트맵·메타파일 핸들 형식. 같은 그림은 DIB 형식으로 함께 보관됩니다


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
_SEQ = None


def _open(owner=None):
    for _ in range(40):
        if u.OpenClipboard(owner):
            return
        time.sleep(0.05)
    raise RuntimeError("클립보드를 열 수 없습니다(다른 프로그램이 쓰는 중)")


def clip_save():
    _open()
    try:
        out, f = [], 0
        while True:
            f = u.EnumClipboardFormats(f)
            if not f:
                break
            h = None if f in NOT_HGLOBAL else u.GetClipboardData(f)
            p = k.GlobalLock(h) if h else None
            if p:
                try:
                    out.append((f, ctypes.string_at(p, k.GlobalSize(h))))
                finally:
                    k.GlobalUnlock(h)
        return out
    finally:
        u.CloseClipboard()


def _put(items):
    global _SEQ
    # 넣을 때만 주인 창을 만들고 바로 없앱니다. 주인 없이 비우면 SetClipboardData 가 실패할 수 있고,
    # 주인 창을 남겨 두면 다른 프로그램이 복사할 때 이 창의 응답을 기다리며 멈춥니다
    owner = u.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, None, None, None, None)
    try:
        _open(owner)
    except Exception:
        u.DestroyWindow(owner); raise
    try:
        if not u.EmptyClipboard():
            raise RuntimeError("클립보드를 비우지 못했습니다")
        for f, data in items:
            h = k.GlobalAlloc(0x2, max(len(data), 1))
            p = k.GlobalLock(h) if h else None
            if not p:
                if h:
                    k.GlobalFree(h)
                raise RuntimeError("클립보드 메모리를 잡지 못했습니다")
            ctypes.memmove(p, data, len(data)); k.GlobalUnlock(h)
            if not u.SetClipboardData(f, h):
                k.GlobalFree(h)
                raise RuntimeError("클립보드에 넣지 못했습니다")
    finally:
        u.CloseClipboard(); u.DestroyWindow(owner)
    _SEQ = u.GetClipboardSequenceNumber()


def clip_set(s):
    _put([(CF_UNICODETEXT, (s + "\0").encode("utf-16-le"))])


def clip_text():
    _open()
    try:
        h = u.GetClipboardData(CF_UNICODETEXT)
        p = k.GlobalLock(h) if h else None
        if not p:
            return ""
        try:
            return ctypes.wstring_at(p)
        finally:
            k.GlobalUnlock(h)
    finally:
        u.CloseClipboard()


def clip_restore(saved):
    if _SEQ is not None and u.GetClipboardSequenceNumber() != _SEQ:
        return  # 그 사이 사용자가 새로 복사했으니 덮어쓰지 않음
    _put(saved)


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
    clip_set("")
    ctrl(lst, ord("A")); time.sleep(0.2); ctrl(lst, ord("C"))
    for _ in range(40):
        time.sleep(0.1)
        t = clip_text()
        if t:
            _SEQ = u.GetClipboardSequenceNumber()  # 카톡이 넣은 복사본도 우리가 만든 것
            return t
    return ""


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
        clip_restore(saved)
    first = re.search(r"^\d{4}년 \d+월 \d+일", txt, re.M)
    return title(top), (first.group(0) if first else "?"), txt


def send(name, text):
    if not name.strip() or not text.strip():
        sys.exit("방 이름과 보낼 글이 있어야 합니다. 보내지 않았습니다.")
    fg = u.GetForegroundWindow()  # 방을 열기 전에 기억(나중에 돌아갈 창)
    top = find(name, True) or open_room(name, True)
    if not top:
        sys.exit("이름이 정확히 '%s' 인 방을 못 찾았습니다. 보내지 않았습니다. (list 로 방 이름을 확인하세요)" % name)
    ed = child(top, "RICHEDIT50W")
    lst = u.FindWindowExW(top, None, "EVA_VH_ListControl_Dblclk", None)
    if not ed or not lst:
        sys.exit("입력칸을 못 찾았습니다. 보내지 않았습니다.")
    if nl(box_text(ed)) not in ("", HINT):
        sys.exit("입력칸에 쓰던 글이 있어 멈춥니다. 보내지 않았습니다: %s" % nl(box_text(ed))[:60])
    me, attached, stage = k.GetCurrentThreadId(), [], "before"
    try:
        for t in {u.GetWindowThreadProcessId(fg, None) if fg else 0, u.GetWindowThreadProcessId(top, None)} - {0, me}:
            if u.AttachThreadInput(me, t, True):
                attached.append(t)
        saved = clip_save()
        try:
            if u.IsIconic(top):
                u.ShowWindow(top, 9)
            u.SetForegroundWindow(top); u.BringWindowToTop(top); u.SetFocus(ed); time.sleep(0.4)
            if not focused(top, ed) or held():
                sys.exit("방 창을 앞으로 못 띄웠거나 키가 눌려 있습니다. 보내지 않았습니다. 다시 해 보세요.")
            clip_set(text); time.sleep(0.1)
            if keys((0x11, 0), (0x56, 0), (0x56, 1), (0x11, 1)) != 4:          # Ctrl+V
                sys.exit("붙여넣기 키를 못 보냈습니다. 보내지 않았습니다. 그 방 입력칸을 확인해 주세요.")
            time.sleep(0.6)
            got = nl(box_text(ed))
            if got != nl(text):  # 지우지 않음: 사용자가 친 글일 수도 있어서 그대로 두고 알립니다
                sys.exit("입력칸 글이 보낼 글과 달라 멈춥니다. 보내지 않았습니다. 그 방 입력칸을 확인하고 직접 지워 주세요: %s" % got[:60])
            if not focused(top, ed) or held():
                sys.exit("그 사이 다른 창으로 바뀌었거나 키가 눌려 있어 멈춥니다. 보내지 않았습니다. 그 방 입력칸에 붙여넣은 글이 남아 있습니다.")
            stage = "enter"
            if keys((0x0D, 0), (0x0D, 1)) == 0:                                  # Enter
                sys.exit("Enter 를 못 보냈습니다. 보내지 않았습니다. 그 방 입력칸에 글이 남아 있습니다.")
            time.sleep(1.2)
            left = nl(box_text(ed))
            if left == nl(text):
                sys.exit("Enter 가 안 먹었습니다. 보내지 않았습니다. 그 방 입력칸에 글이 남아 있습니다.")
            if left not in ("", HINT) or not squash(copy_all(lst)).endswith(squash(text)):
                sys.exit("결과 불명: 대화창 끝에서 보낸 글을 확인하지 못했습니다. 다시 보내지 말고 카톡 창을 직접 확인하세요.")
            print("보냈습니다: [%s] %s" % (title(top), text))
        except SystemExit:
            raise
        except Exception as e:
            if stage == "enter":
                sys.exit("결과 불명(%s). 다시 보내지 말고 카톡 창을 직접 확인하세요." % e)
            sys.exit("오류로 멈춤(%s). 보내지 않았습니다." % e)
        finally:
            clip_restore(saved)
    finally:
        try:
            if fg and fg != top and u.GetForegroundWindow() == top:  # 사용자가 다른 창으로 옮겼으면 뺏지 않음
                u.SetForegroundWindow(fg)
        finally:
            for t in attached:
                u.AttachThreadInput(me, t, False)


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
        room, since, txt = read(a.room, a.rounds)
        if a.out:
            open(a.out, "w", encoding="utf-8").write(txt)
            print("%s · %s 부터 · %d줄 → %s" % (room, since, txt.count("\n") + 1, a.out))
        else:
            print("%s · %s 부터\n%s" % (room, since, txt))
    else:
        send(a.room, open(a.file, encoding="utf-8-sig").read() if a.file else a.text)
