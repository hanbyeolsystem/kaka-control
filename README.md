# kaka-control

Claude Code 에게 **"카톡 ○○방 읽고 요약해줘"**, **"카톡 ○○방에 ○○ 라고 보내줘"** 라고 말하면, 내 PC 카카오톡을 대신 조작해 주는 스킬입니다.

카카오 공식 연결(나에게 보내기만 됨)과 달리, 내 PC 카톡에서 보이는 방이면 어디든 읽고 보낼 수 있습니다.

## 준비물

1. **윈도우 PC** (맥은 안 됩니다)
2. **카카오톡 PC** 설치 후 로그인
3. **Claude Code**
4. **윈도우용 파이썬 3** ([python.org](https://www.python.org/downloads/) 에서 설치. 설치 첫 화면 아래쪽 `Add python.exe to PATH` 를 꼭 체크). 추가로 깔 패키지는 없습니다.

파이썬 확인: 설치 뒤 PowerShell 을 **새로** 열고 `python --version` 을 입력해 `Python 3.x.x` 가 나오면 됩니다. Microsoft Store 가 열리거나 오류가 나면 위 체크를 하고 다시 설치하세요.

## 설치

### 방법 1. Claude Code 에게 맡기기 (가장 쉬움)

Claude Code 에 이렇게 입력합니다.

```
https://github.com/hanbyeolsystem/kaka-control 이 스킬을 내 ~/.claude/skills/kaka-control 에 설치해줘
```

### 방법 2. PowerShell 한 줄

```powershell
git clone https://github.com/hanbyeolsystem/kaka-control "$env:USERPROFILE\.claude\skills\kaka-control"
```

Git for Windows 가 있어야 합니다. `git` 을 찾을 수 없다고 나오면 방법 1 이나 방법 3 을 쓰세요.

### 방법 3. 압축 파일로

1. 이 페이지 위쪽 초록색 **Code** 단추 → **Download ZIP**
2. 압축을 풀면 `kaka-control-main` 폴더가 나옵니다. 폴더 이름을 **`kaka-control`** 로 바꿉니다.
3. 파일 탐색기 주소창에 `%USERPROFILE%\.claude` 를 입력하고 Enter. 그 안에 `skills` 폴더가 없으면 새로 만듭니다.
4. `skills` 안에 `kaka-control` 폴더를 넣습니다.
5. 확인: `skills\kaka-control` 폴더를 열었을 때 **`SKILL.md` 가 바로 보여야** 합니다. `kaka-control` 안에 폴더가 한 겹 더 있으면 그 안의 내용을 꺼내 옮기세요.

설치가 끝나면 Claude Code 를 껐다 켭니다.

## 써 보기

```
카톡 열린 방 보여줘
카톡 가족방 최근 대화 요약해줘
카톡 모임방에 "오늘 2시 30분에 뵙겠습니다." 라고 보내줘
```

Claude 가 `보냈습니다: [방 이름] 글` 이라고 하면 성공입니다. `결과 불명` 이라고 하면 다시 보내지 말고 카톡 창을 직접 보세요.

## 꼭 알아 둘 것

- 방을 열면 그 방의 안 읽은 메시지가 **읽음으로 바뀝니다**.
- 단톡방은 **다른 사람의 글도 AI 에게 넘어갑니다.** 업무방, 모임방은 참여자 동의를 받고 쓰세요. 고객 개인정보가 오가는 방은 맡기지 마세요.
- 카카오 공식 기능이 아닙니다. **여러 방에 돌리기, 광고, 반복 자동 발송은 하지 마세요.** 계정이 제한될 수 있습니다.
- 보낼 때 카톡 방 창이 1~2초 앞으로 나왔다 들어갑니다. 그동안 키보드를 누르지 마세요.
- 보내기는 **열려 있는 방 창**에만 합니다. 안 열린 방이면 Claude 가 먼저 그 방을 읽어 맞는 방인지 확인한 뒤 보냅니다. 이름이 같은 방이 여러 개 열려 있으면 멈춥니다.
- 카톡이 업데이트되면 안 될 수 있습니다. 그때는 새 버전을 받으세요.

## 새 버전 받기

```powershell
git -C "$env:USERPROFILE\.claude\skills\kaka-control" pull
```

압축 파일로 설치했다면 지우고 다시 받으면 됩니다.
