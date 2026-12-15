# DecisionTrace

**코드를 바꾼 이유를 편집 전에 남기고, 검토한 변경과 테스트를 Git 커밋에서 다시 찾습니다.** Python 표준 라이브러리와 Git으로 동작하는 명령줄 도구입니다.

## 바로 실행하기

[Python 3.10 이상](https://www.python.org/downloads/)과 [Git 2.30 이상](https://git-scm.com/downloads)을 설치하고 새 터미널을 여세요. Windows는 Git for Windows의 기본 셸을 포함해 설치하세요. 오프라인 데모에는 pip 설치, 모델 계정, API 키가 필요 없습니다. macOS나 Linux에서 명령 이름이 `python3`이면 아래 `python`을 `python3`로 바꾸세요.

```sh
git clone https://github.com/jnw1121/decisiontrace.git
cd decisiontrace
python -X utf8 demo.py
```

### 실행 화면

![Windows에서 실행한 DecisionTrace 오프라인 데모. 송장 금액을 소수점 두 자리까지 보존하는 변경이 테스트를 통과했고, 승인된 결정이 커밋에 연결됐다.](docs/demo.png)

이 예제에서는 송장 원본과 합계를 맞추기 위해 센트 단위까지 보존합니다(`WHY`). 이를 위해 정수로 변환하던 코드를 소수점 둘째 자리까지 반올림하도록 바꿉니다(`WHAT`).

- `DRAFT`, `REVIEW`, `COMMIT`에 같은 ID가 표시되면 초안에서 승인과 커밋까지 하나의 결정을 추적할 수 있습니다.
- `LINK=approved`는 커밋에 승인된 결정이 연결됐다는 뜻입니다. `TEST=PASS`는 송장 금액 `12.34`가 그대로 유지되는지 확인하는 테스트를 통과했다는 뜻입니다.

데모는 고정된 모델 응답과 가상 검토자를 사용합니다. 테스트, Git Hook, 커밋, 사후 검사는 임시 저장소에서 실제로 실행하며, 데모가 끝나면 저장소를 삭제합니다. 커밋 해시는 실행마다 달라질 수 있습니다.

화면 맨 아래의 `EXIT_CODE=0`은 캡처에 사용한 Windows 실행 스크립트가 표시한 정상 종료 코드입니다. 위 명령을 직접 실행하면 이 줄은 생략됩니다.

## 왜 만들었나 · Why

송장 합계를 구할 때 `int(price)`를 `round(price, 2)`로 바꿨습니다. diff에는 반올림을 적용한 사실이 보입니다. 나중에 “왜 두 자리까지 남겼을까?”라는 질문이 생기면 변경 전의 이유가 필요합니다. 이 예제에서는 원본 송장과 금액을 맞추기 위해 센트 단위를 보존해야 했습니다.

## 무엇을 남기나 · What

| 기록 | 출처와 저장 위치 |
|---|---|
| 편집 전 이유와 기준 커밋 | `start`가 로컬 Git 디렉터리에 WorkStart 이벤트로 저장 |
| 변경한 파일과 패치 해시 | `finish`가 Git에 올릴 변경분을 WorkFinish로 고정 |
| Why와 What | Why는 시작 이벤트의 원문 인용, What은 변경분을 읽은 Codex의 요약 |
| 검토와 테스트 | 요구 ID, 테스트 ID, 결과, 기준 커밋, 검토자 가명과 시각을 결정 파일에 기록 |
| 코드와의 연결 | `.decisiontrace/records/D-….yaml` 파일과 커밋 메시지 끝의 `Decision-Id` |

## 어떻게 동작하나 · How

1. **기록** — 작업을 시작하기 전에 이유를 남깁니다. 직접 한 말은 `--by user`, 에이전트가 정리한 이유는 `--by codex`로 구분합니다. 근거가 없으면 `--reason`을 생략합니다.
2. **추출** — 전체 작업을 stage하고 종료 시점을 기록합니다. 전송을 허용한 경우에만 Codex CLI가 마스킹한 이벤트와 diff를 읽어 초안을 만듭니다. 편집 전 인용과 이벤트 ID가 맞지 않으면 Why는 `N/A`입니다.
3. **검토** — 사람이 초안, 인용, 코드, 테스트를 대조해 승인하거나 반려합니다. 승인된 결정 본문과 코드의 해시를 고정합니다.
4. **연결** — Git의 `commit-msg` Hook이 새 결정 파일과 준비된 코드를 대조한 뒤 ID를 붙입니다. `audit`은 실제 커밋의 파일과 패치, 테스트 기록을 다시 검사합니다.

## Decision-Id 연결률 재검증

같은 변경 20건을 별도 로컬 저장소에서 다시 커밋한 결과, **20건 모두 승인된 결정과 연결됐습니다(100%).** 커밋 메시지의 `Decision-Id`가 해당 커밋에 저장된 승인 기록의 ID와 일치하고, 그 기록이 해당 작업의 세션을 가리키면 연결된 것으로 셌습니다.

| 구분 | 작업 순서 | 연결된 커밋 | 연결률 |
|---|---|---:|---:|
| 원본 | 코드 커밋 후 결정 초안 생성 | 0/20건 | 0% |
| 사후 재검증 | 테스트 실행과 사람의 승인 후 코드와 결정 파일을 함께 커밋 | 20/20건 | 100% |

원본 이력은 유지했습니다. 각 작업의 변경 전 커밋에서 코드와 테스트의 변경분을 그대로 재현하고, 원본과 패치 해시가 일치하는지 확인했습니다. `commit-msg` Hook이 새 커밋에 ID를 붙였고, 20건 모두 `audit --strict`를 통과했습니다.

이 수치는 한 프로젝트의 동일한 표본을 재검증한 결과입니다. 아래 오프라인 검사 25개와는 별도로 측정했습니다. 검증에 사용한 도구 버전은 `5d423ed`입니다.

## 내 저장소에서 적용해 보기

아래는 **PowerShell**에서 그대로 따라 할 수 있는 별도 실습입니다. 먼저 위에서 복제한 도구 폴더에 들어갑니다. 기존 저장소에 적용할 때는 실습 저장소를 만드는 부분을 건너뛰고, 변경 사항이 없고 커밋이 하나 이상인 신뢰할 수 있는 저장소의 루트로 이동하세요. 작업 파일, 요구 ID, 테스트 ID는 해당 프로젝트에 맞게 바꿉니다.

### 1. 실습용 저장소와 Hook 준비

```powershell
$dt = (Resolve-Path .\dt.py).Path
$sample = Join-Path ([IO.Path]::GetTempPath()) ("invoice-" + [guid]::NewGuid())
git init -b main $sample
Set-Location $sample
git config user.name "Demo"
git config user.email "demo@example.invalid"
'def total(price): return int(price)' | Set-Content invoice.py -Encoding ascii
@'
import unittest
from invoice import total

class Invoice(unittest.TestCase):
    def test_cents(self):
        self.assertEqual(total(12.34), 12.34)
'@ | Set-Content test_invoice.py -Encoding ascii
git add -- invoice.py test_invoice.py
git commit -m "Reproduce lost cents"
python -X utf8 $dt init
```

`init`은 이 저장소에만 Hook을 설치합니다. 기존의 다른 `commit-msg`나 `core.hooksPath` 설정이 있으면 중단합니다. 도구 경로나 Python을 바꾸면 다시 `init`을 실행하세요.

### 2. 이유 기록, 편집, 변경 확인

```powershell
python -X utf8 $dt start invoice-1 --by user --reason "Keep cents so the total matches the invoice."
'def total(price): return round(price, 2)' | Set-Content invoice.py -Encoding ascii
git add -- invoice.py
python -X utf8 $dt finish invoice-1
python -X utf8 $dt events invoice-1
git diff --cached --binary --no-ext-diff --no-textconv --no-renames
```

이 단계까지는 외부 모델을 호출하지 않습니다. 세션 이름은 영문, 숫자, 하이픈으로 정하고 매번 새 이름을 사용합니다. 작업 도중 HEAD가 바뀌었거나 stage하지 않은 변경이 있으면 `finish`가 중단됩니다.

### 3. 실제 초안 추출과 테스트

이 단계부터는 [Codex CLI](https://developers.openai.com/codex/cli/)를 설치하고 `codex login`으로 로그인해야 합니다. `codex --version`과 `codex login status`로 확인하세요. 실행 환경에 따라 모델 사용량이 발생합니다. 로컬 예제만 필요하면 처음의 데모로 충분합니다.

**먼저 위 이벤트와 diff에서 외부 전송을 허용할 수 없는 정보가 없는지 확인하세요.** `--allow-send`는 마스킹한 이벤트와 변경분을 Codex에 보내는 동의입니다. 규칙 기반 마스킹은 이름표가 없는 값 등 일부 정보를 놓칩니다. 비밀값을 명령줄, 파일, 리뷰 의견에 입력하지 마세요. 테스트는 별도 임시 경로에 stage된 파일을 꺼내서 로컬 권한으로 실행하므로 신뢰하는 프로젝트에서만 사용하세요.

```powershell
$id = python -X utf8 $dt extract invoice-1 --allow-send
if ($LASTEXITCODE -ne 0) { throw 'Extraction failed' }
$id = ($id -split ' ')[0]
python -X utf8 $dt show $id
python -X utf8 $dt check $id --requirement REQ-1 --test test_invoice.Invoice.test_cents
python -X utf8 $dt show $id
```

### 4. 사람이 검토한 결과를 반영

Why가 실제 발언인지, What이 diff와 맞는지, 검사를 통과했는지 확인합니다. 공개되는 결정 파일에는 인용과 파일명, 검토자 가명, 추출 세션 ID도 들어가므로 stage하기 전에 확인하세요. 아래 두 경로 중 하나만 선택합니다.

**승인할 경우**

```powershell
python -X utf8 $dt approve $id --reviewer reviewer-a
if ($LASTEXITCODE -ne 0) { throw 'Approval failed' }
git add -- ".decisiontrace/records/$id.yaml"
git diff --cached
git commit -m "Preserve invoice cents"
git log -1 --format=%B
python -X utf8 $dt audit HEAD --strict
```

**반려할 경우**

```powershell
python -X utf8 $dt reject $id --reviewer reviewer-a --reason "Recheck the explanation against the patch"
python -X utf8 $dt show $id
```

반려 기록은 로컬에 남습니다. 해당 파일을 stage하지 마세요. 다음 시도는 작업을 별도 위치에 보관한 후 깨끗한 기준 커밋에서 새 세션으로 시작합니다.

## 검증과 운영 설정

도구를 복제한 폴더에서 다음 명령으로 25개 검사를 실행할 수 있습니다. 결과에 `Ran 25 tests`와 `OK`가 표시됩니다.

```sh
python -X utf8 verify_all.py
```

- [AGENTS.md](AGENTS.md)에 작업 전후 기록, 데이터 전송, 검토 권한과 검증 절차가 있습니다.
- [dt.py](dt.py)의 `init`과 `commit_msg`가 Git Hook을 설치하고 검사합니다. 실제 추출은 `structured_response`에서 읽기 전용 임시 Codex 실행을 사용합니다. 전용 MCP나 추가 Skill은 필요 없습니다.
- [verify_m1.py](verify_m1.py)는 기본 흐름 12개, [verify_edges.py](verify_edges.py)는 마스킹·부분 stage·Hook 우회·이력 변경 등 6개, [verify_all.py](verify_all.py)는 여기에 검토·검증·감사 7개를 더해 실행합니다.
- [GitHub Actions](.github/workflows/verify.yml)는 이 도구의 오프라인 검사와 체크아웃된 커밋 한 건의 점검을 실행합니다. ID가 없으면 경고합니다. ID를 명시한 커밋은 승인·테스트 검증에 실패하면 작업도 실패합니다. 다른 저장소로 자동 설치되지 않습니다.
- [score_m1.py](score_m1.py)는 선택 사항입니다. 별도 사람 평가용 CSV와 Git 기록을 집계합니다. `python score_m1.py --help`로 사용법을 확인할 수 있습니다. 데모와 일반 사용에는 평가표가 필요 없습니다.

## 지원 범위와 한계

- 하나의 Git 저장소, 작업 하나, 커밋 하나, 새 결정 파일 하나를 기준으로 합니다. 추출할 패치는 최대 28,000바이트입니다. 결정 파일은 YAML 1.2에서 읽을 수 있는 JSON 문법입니다.
- 테스트는 Python 표준 `unittest`의 점으로 구분한 이름을 받습니다. 한 결정에 최근 검사 하나를 보존합니다. 검사를 생략한 승인은 일반 연결만 가능하며 `audit --strict`에서 실패합니다. 통과한 테스트가 요구를 충분히 검증하는지는 사람이 판단해야 합니다.
- 검토자 가명은 전자서명이 아닙니다. 로컬 Hook을 우회할 수 있고, ID 없는 일반 커밋도 허용합니다. `audit`은 부모가 하나인 연결 커밋을 기준으로 검사하고, 기준 커밋이 바뀐 경우 기존 테스트를 유효하게 보지 않습니다.
- `check`는 임시 경로에서 프로젝트 코드를 실행하며 보안 격리 환경을 제공하지 않습니다. 멀티 에이전트 자동 수집, Git notes 동기화, IDE 뷰어는 지원하지 않습니다.
