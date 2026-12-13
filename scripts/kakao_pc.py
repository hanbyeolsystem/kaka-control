# -*- coding: utf-8 -*-
"""kaka-control: 윈도우 PC 카카오톡을 대신 조작합니다 (방 목록, 대화 읽기, 메시지 보내기).

  열린 방 목록 : python kakao_pc.py list
  방 읽기      : python kakao_pc.py read "<방 이름 일부>" [--out 파일.txt] [--rounds 40]
  보내기       : python kakao_pc.py send "<방 이름 전체>" "<보낼 글>"

조건: 윈도우 + 카카오톡 PC 로그인. 파이썬 기본 기능만 씁니다(따로 설치할 것 없음).
읽기: 안 열린 방은 카톡 검색으로 엽니다. 위로 올려 예전 대화를 불러온 뒤 Ctrl+A, Ctrl+C 로 복사하고 클립보드는 되돌려 놓습니다.
보내기: 방 이름이 정확히 같을 때만 보냅니다. 방 창을 잠깐 앞으로 띄워 붙여넣기(Ctrl+V) 하고, 들어간 글을 확인한 뒤 Enter 를 누릅니다.
한계: PC 카톡에 남은 대화만 보입니다(초대받기 전 대화는 안 보임). 사진, 파일은 '사진' '파일: 이름' 글자로만 나옵니다."""
import ctypes, ctypes.wintypes as W, sys, time, re

sys.stdout.reconfigure(encoding="utf-8")
u, k = ctypes.windll.user32, ctypes.windll.kernel32
u.GetClipboardData.restype = W.HANDLE
u.SetClipboardData.argtypes = [W.UINT, W.HANDLE]
u.SendMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, ctypes.c_wchar_p]
k.GlobalAlloc.restype = W.HANDLE
k.GlobalLock.restype = ctypes.c_void_p
k.GlobalLock.argtypes = k.GlobalUnlock.argtypes = [W.HANDLE]
EnumProc = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
CF_UNICODETEXT = 13
HINT = "메시지 입력"  # 빈 입력칸에 깔린 안내 글자. 빈칸을 읽으면 이 글자가 나옵니다


def title(h):
    n = u.GetWindowTextLengthW(h); b = ctypes.create_unicode_buffer(n + 1); u.GetWindowTextW(h, b, n + 1); return b.value


def cls(h):
    b = ctypes.create_unicode_buffer(64); u.GetClassNameW(h, b, 64); return b.value


def child(h, name):
    kids = []
    u.EnumChildWindows(h, EnumProc(lambda x, l: kids.append(x) or True), 0)
    return next((x for x in kids if cls(x) == name), None)


def norm(s):
    return s.replace(" ", "").lower()


def rooms():
    """{창 핸들: 방 이름} - 카톡 채팅방 창(대화 목록 칸이 있는 창)만"""
    hs = []
    u.EnumWindows(EnumProc(lambda h, l: hs.append(h) or True), 0)
    return {h: title(h) for h in hs if u.IsWindowVisible(h) and title(h) and title(h) != "카카오톡"
            and u.FindWindowExW(h, None, "EVA_VH_ListControl_Dblclk", None)}


def find(name, exact=False):
    n = norm(name)
    return next((h for h, t in rooms().items() if (norm(t) == n if exact else n in norm(t))), None)


def clip_get():
    for _ in range(20):
        if u.OpenClipboard(0):
            break
        time.sleep(0.05)
    try:
        h = u.GetClipboardData(CF_UNICODETEXT)
        if not h:
            return ""
        p = k.GlobalLock(h); s = ctypes.wstring_at(p); k.GlobalUnlock(h); return s
    finally:
        u.CloseClipboard()


def clip_set(s):
    if not u.OpenClipboard(0):
        return
    try:
        u.EmptyClipboard()
        b = (s + "\0").encode("utf-16-le"); h = k.GlobalAlloc(0x2, len(b))
        p = k.GlobalLock(h); ctypes.memmove(p, b, len(b)); k.GlobalUnlock(h); u.SetClipboardData(CF_UNICODETEXT, h)
    finally:
        u.CloseClipboard()


def ctrl(hwnd, key):
    """창을 앞으로 띄우지 않고 Ctrl+키 를 보냅니다(키보드 상태를 잠깐 빌려 씀)"""
    tid, me = u.GetWindowThreadProcessId(hwnd, None), k.GetCurrentThreadId()
    u.AttachThreadInput(me, tid, True)
    old = (ctypes.c_ubyte * 256)(); u.GetKeyboardState(old)
    new = (ctypes.c_ubyte * 256)(*old); new[0x11] |= 0x80; u.SetKeyboardState(new)
    lp = 1 | (u.MapVirtualKeyW(key, 0) << 16)
    time.sleep(0.02); u.PostMessageW(hwnd, 0x100, key, lp); time.sleep(0.02)
    u.PostMessageW(hwnd, 0x101, key, lp | 0xC0000000); time.sleep(0.05)
    u.SetKeyboardState(old); u.AttachThreadInput(me, tid, False)


class _KI(ctypes.Structure): _fields_ = [("vk", W.WORD), ("sc", W.WORD), ("fl", W.DWORD), ("t", W.DWORD), ("ex", ctypes.c_size_t)]
class _MI(ctypes.Structure): _fields_ = [("dx", W.LONG), ("dy", W.LONG), ("d", W.DWORD), ("fl", W.DWORD), ("t", W.DWORD), ("ex", ctypes.c_size_t)]
class _U(ctypes.Union): _fields_ = [("k", _KI), ("m", _MI)]
class _IN(ctypes.Structure): _fields_ = [("type", W.DWORD), ("u", _U)]


def keys(*seq):
    """진짜 키보드 입력(SendInput). seq = (가상키, 뗌여부). 카톡 전송 단추는 진짜 Ctrl+V 로만 켜집니다"""
    arr = (_IN * len(seq))(*[_IN(1, _U(k=_KI(vk, 0, 2 if up else 0, 0, 0))) for vk, up in seq])
    u.SendInput(len(seq), arr, ctypes.sizeof(_IN))


def line0(ed):
    """입력칸 첫 줄 글자. 빈칸이면 '' 또는 HINT"""
    b = ctypes.create_unicode_buffer(1024); ctypes.cast(b, ctypes.POINTER(ctypes.c_ushort))[0] = 1023
    n = u.SendMessageW(ed, 0xC4, 0, b)  # EM_GETLINE
    return b.value[:n].strip()


def copy_all(lst):
    clip_set("")
    ctrl(lst, ord("A")); time.sleep(0.2); ctrl(lst, ord("C"))
    for _ in range(40):
        time.sleep(0.1)
        t = clip_get()
        if t:
            return t
    return ""


def open_room(name, exact=False):
    """카톡 메인 창 '채팅' 검색칸에 이름을 넣고 Enter → 방 창이 열립니다"""
    main = u.FindWindowW("EVA_Window_Dblclk", "카카오톡") or u.FindWindowW(None, "카카오톡")
    if main and not u.IsWindowVisible(main):
        u.ShowWindow(main, 8); time.sleep(0.8)  # 트레이에 숨어 있으면 검색이 안 돼서 띄웁니다(SW_SHOWNA: 포커스는 안 뺏음)
    ch = u.FindWindowExW(main, None, "EVA_ChildWindow", None)
    w1 = u.FindWindowExW(ch, None, "EVA_Window", None)
    ed = u.FindWindowExW(u.FindWindowExW(ch, w1, "EVA_Window", None), None, "Edit", None)
    if not ed:
        return None
    u.SendMessageW(ed, 0x000C, 0, name); time.sleep(1.2)
    u.PostMessageW(ed, 0x100, 0x0D, 0); time.sleep(0.05); u.PostMessageW(ed, 0x101, 0x0D, 0); time.sleep(2)
    u.SendMessageW(ed, 0x000C, 0, "")
    return find(name, exact)


def read(name, rounds=40):
    top = find(name) or open_room(name)
    if not top:
        sys.exit("방을 못 찾았습니다: %s (카톡 PC 가 켜져 있고 로그인돼 있는지, 잠금 상태가 아닌지 보세요)" % name)
    lst = u.FindWindowExW(top, None, "EVA_VH_ListControl_Dblclk", None)
    r = W.RECT(); u.GetWindowRect(lst, ctypes.byref(r))
    lp = (((r.top + r.bottom) // 2) & 0xFFFF) << 16 | (((r.left + r.right) // 2) & 0xFFFF)
    saved, last, txt = clip_get(), -1, ""
    try:
        for i in range(rounds):                 # 위로 올려 예전 대화를 불러옵니다. 5번마다 길이를 재서 안 늘면 멈춤
            for _ in range(15):
                u.PostMessageW(lst, 0x020A, 120 << 16, lp); time.sleep(0.03)
            time.sleep(0.6)
            if i % 5 == 4 or i == rounds - 1:
                txt = copy_all(lst)
                if len(txt) == last:
                    break
                last = len(txt)
    finally:
        clip_set(saved)
    first = re.search(r"^\d{4}년 \d+월 \d+일", txt, re.M)
    return title(top), (first.group(0) if first else "?"), txt


def send(name, text):
    top = find(name, True) or open_room(name, True)
    if not top:
        sys.exit("이름이 정확히 '%s' 인 방을 못 찾았습니다. 보내지 않았습니다. (list 로 방 이름을 확인하세요)" % name)
    ed = child(top, "RICHEDIT50W")
    if not ed:
        sys.exit("입력칸을 못 찾았습니다. 보내지 않았습니다.")
    if line0(ed) not in ("", HINT):
        sys.exit("입력칸에 쓰던 글이 있어 멈춥니다: %s" % line0(ed))
    first = text.strip().splitlines()[0].strip()
    fg, me = u.GetForegroundWindow(), k.GetCurrentThreadId()
    tids = {u.GetWindowThreadProcessId(fg, None), u.GetWindowThreadProcessId(top, None)}
    for t in tids:
        u.AttachThreadInput(me, t, True)
    saved = clip_get()
    try:
        if u.IsIconic(top):
            u.ShowWindow(top, 9)
        u.SetForegroundWindow(top); u.BringWindowToTop(top); u.SetFocus(ed); time.sleep(0.4)
        if u.GetForegroundWindow() != top:
            sys.exit("방 창을 앞으로 못 띄웠습니다. 보내지 않았습니다. 다시 해 보세요.")
        clip_set(text); time.sleep(0.1)
        keys((0x11, 0), (0x56, 0), (0x56, 1), (0x11, 1)); time.sleep(0.6)   # Ctrl+V
        got = line0(ed)
        if got in ("", HINT) or not first.startswith(got):   # 긴 글은 첫 줄이 화면 폭에서 접혀 앞부분만 읽힘
            u.SendMessageW(ed, 0x000C, 0, "")
            sys.exit("붙여넣은 글이 다릅니다(입력칸: %s). 지우고 보내지 않았습니다." % got)
        keys((0x0D, 0), (0x0D, 1)); time.sleep(1.2)                         # Enter
        if line0(ed) not in ("", HINT):
            sys.exit("Enter 를 눌렀는데 글이 입력칸에 그대로 있습니다. 카톡 창을 확인하세요.")
        print("보냈습니다: [%s] %s" % (title(top), text))
    finally:
        clip_set(saved)
        if fg and fg != top:
            u.SetForegroundWindow(fg)
        for t in tids:
            u.AttachThreadInput(me, t, False)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["list"]:
        for h, t in rooms().items():
            print(t)
    elif a[:1] == ["read"] and len(a) >= 2:
        rounds = int(a[a.index("--rounds") + 1]) if "--rounds" in a else 40
        room, since, txt = read(a[1], rounds)
        if "--out" in a:
            open(a[a.index("--out") + 1], "w", encoding="utf-8").write(txt)
            print("%s · %s 부터 · %d줄 → %s" % (room, since, txt.count("\n") + 1, a[a.index("--out") + 1]))
        else:
            print(txt)
    elif a[:1] == ["send"] and len(a) >= 3:
        send(a[1], a[2])
    else:
        print(__doc__)
