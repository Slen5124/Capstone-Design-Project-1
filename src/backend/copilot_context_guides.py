"""Answer supported UI facets from the operating guide."""
from functools import lru_cache
from pathlib import Path
import re


GUIDE_PATH = Path(__file__).with_name('docs') / 'SITE_COPILOT_GUIDE.md'
# A restricted Copilot release can carry Python modules only. Bundle the same
# approved guide for those releases. Tests keep this copy in sync with Markdown.
BUNDLED_GUIDE = r"""# ALOHA 프로젝트 도우미 사용 안내 / Project assistant guide

<!-- aloha-copilot-guide:v2 -->

## 한국어

<!-- copilot:scope:ko -->
### 매장, 계정, 언어 선택

홈 지도나 왼쪽 매장 목록에서 매장을 열어 주세요. 종료 매장은 **종료 매장** 목록에서 찾을 수 있어요. 중앙관리자 계정에서는 화면 오른쪽 아래의 **프로젝트 도우미**를 열 수 있어요. 조회 범위는 챗봇 상단에서 확인할 수 있어요.

왼쪽 아래 **언어 설정 → English**를 선택하면 챗봇 버튼과 새 답변, 추천 질문이 영어로 표시돼요. 영어 화면에서도 한국어로 질문할 수 있어요. **Language → 한국어**를 선택하면 화면이 한국어로 돌아오고, 한국어 질문에는 다시 한국어로 답해요.

도우미는 선택한 매장의 공정표·진행률·사진·검토·보고서를 조회하고 사용 방법을 안내해요. 자료 생성·수정·삭제, 제출, 승인, 반려, 서버 명령은 권한이 있는 화면에서 직접 처리해 주세요. 날씨처럼 실시간 정보가 필요한 질문은 조회할 수 없어요.

<!-- copilot:schedule:ko -->
### 간트 일정과 원본 일정표 PDF

매장의 **간트 일정**에서 주차를 선택하면 그 주와 겹치는 작업이 보여요. **다음 주에 새로 시작하는 작업**을 물으면 다음 주에 시작하는 작업을 조회해요. 그보다 앞서 시작해 이어지는 작업이 필요하면 이어지는 작업도 함께 물어보세요. 질문에 특정 주차를 적으면 그 주차를 먼저 확인해요.

원본 파일이 연결된 현장에서는 챗봇에 **이 현장 원본 일정표 PDF 보여줘**라고 요청한 뒤 **원본 보기 → 원본 일정표 PDF 열기**를 누르세요. 이 PDF는 등록된 전체 공정표예요. 이후 승인·적용된 변경은 간트의 현재 일정에서 확인하세요.

<!-- copilot:progress:ko -->
### 진행률과 작업 선택

작업 이름이나 공정표의 작업 ID와 주차를 함께 알려주시면 해당 작업의 기록을 조회해요. 대상에 해당하는 공정이 여러 개면 작업명과 ID를 보여 드려요. 원하는 ID만 답하면 앞서 물어본 주차와 조회 항목을 이어서 확인해요.

그 주에 진행률 기록이 없으면 같은 작업의 그 이전 마지막 수치, 기록 날짜와 출처를 확인해 안내해요. AI 설치율, 현장 관리자 제출 진행률, 본사의 완료 확인은 서로 다른 기록이에요. 수치가 등록되지 않은 주차는 0%로 계산하지 않아요.

<!-- copilot:review:ko -->
### 작업별 검토와 원본 근거

**작업별 검토**에서 작업을 선택하면 등록된 사진, 관측 결과, 현장 제출 수치와 검토 이력을 확인할 수 있어요. 챗봇의 **원본 보기**를 누르면 답변에 연결된 자료를 확인할 수 있고, 사진이 있는 경우 **원본 사진 보기**로 크게 열 수 있어요.

본사는 증빙 수락과 작업 완료 확인을 별도로 기록해요. 제출 기록에 반려 사유가 있으면 챗봇에 해당 작업의 반려 사유를 물어보거나 작업의 검토 이력을 확인하세요.

<!-- copilot:submission:ko -->
### 현장 관리자 제출과 재제출

현장 관리자 화면에서 해당 작업을 선택해 사진과 진행률을 제출하세요. 보고 문장은 필요한 경우 추가할 수 있어요. 반려된 자료는 검토 사유를 확인한 뒤 새 사진과 진행률을 재제출하세요. 부족한 항목은 주간 보고서 자료 준비 상태에서도 확인할 수 있어요.

<!-- copilot:changes:ko -->
### 일정·작업 변경과 적용

**일정·작업 변경 요청**에서 대상 작업과 제안 일정, 변경 사유를 확인할 수 있어요. 작성·검토는 해당 매장과 회사의 권한이 필요해요. 본사 승인과 일정 적용은 별도 단계예요. 실제로 적용된 변경이 현재 간트와 이후 보고서에 반영돼요.

<!-- copilot:reports:ko -->
### 주간 보고서 생성과 저장 PDF 열기

매장 화면의 **주간 보고서**에서 주차를 선택하세요.

- 새 초안이 필요하면 **초안 PDF 생성 요청**을 누르세요. 일부 자료가 부족해도 초안을 요청할 수 있어요.
- 필수 자료가 준비되면 권한 있는 본사 계정에서 **최종 보고서 만들기**를 누르세요.
- PDF가 준비되면 **생성된 PDF 열기**를 누르세요. 이미 저장된 보고서가 있으면 바로 열 수 있어요. 챗봇에서 저장된 보고서를 요청한 뒤 **보고서 열기**를 사용할 수도 있어요.

생성은 보고서 작업자가 처리해요. 본사 승인은 생성과 별도이며, 부족한 사진·진행률·검토 자료는 해당 주차의 자료 준비 상태에서 확인할 수 있어요.

<!-- copilot:history:ko -->
### 저장된 대화와 추천 질문

대화는 로그인 계정·매장·공정표·주차별로 저장돼요. 같은 범위로 다시 열면 이전 질문과 답변을 볼 수 있어요. 더 오래된 메시지는 **이전 대화 더 보기**를 누르세요. 영어로 전환해도 이미 저장된 질문과 답변은 당시 언어 그대로 표시돼요.

추천 질문을 누르면 전송돼요. 직전 질문에서 가리킨 작업이나 주차를 이어서 물을 수 있고, 더 오래된 대화를 찾으려면 작업명이나 대략적인 주차를 함께 알려 주세요.

## English

<!-- copilot:scope:en -->
### Site, account and language

Open a store from the home map or the store list. Look under **Closed stores** for closed sites. The central administrator can open the **Project assistant** in the bottom-right corner. Its **Current scope** shows the selected site and reporting week.

Select **Language → English** to see English controls, new answers and suggested questions. You can still type questions in Korean. To switch back, choose **Language → 한국어**. The interface returns to Korean and new Korean questions get Korean answers.

The assistant looks up schedules, progress, photos, reviews and reports for the selected site. Use the authorized app screen to make changes, submit or approve records. The assistant cannot look up live information such as current weather.

<!-- copilot:schedule:en -->
### Gantt schedule and original schedule PDFs

Select a reporting week in the site's **Gantt schedule** to see work overlapping that week. Ask which tasks **start next week** for new starts only. Ask for continuing work if you also need tasks that started earlier. A reporting week named in your question takes priority.

When a site has an original file linked to its schedule, ask for the **original construction schedule PDF** and choose **View sources → Open original schedule PDF**. The file covers the full schedule. Check the current Gantt schedule for later approved and applied changes.

<!-- copilot:progress:en -->
### Progress and task selection

Give the task name or schedule ID and the reporting week. If several tasks fit, the assistant lists their real names and IDs. Reply with the ID alone to continue the lookup for the same week and question.

If the selected week has no recorded percentage, the assistant checks the most recent earlier reading for the same task, along with its date and source. A vision measurement, a site manager's reported progress and HQ confirmation represent different records. Missing readings are not treated as 0%.

<!-- copilot:review:en -->
### Task review and source records

Open **Task review** and select a task for its photos, observations, submissions and review history. In the assistant, use **View sources** to inspect the records behind an answer. Where a photo is available, **View original photo** opens the full image.

HQ records evidence acceptance and task completion separately. Ask about a task's rejection reason or check its review history for the recorded reason.

<!-- copilot:submission:en -->
### Site submission and resubmission

Select the task in the site manager workspace and submit a photo and progress. Add a short written report if needed. If a submission is rejected, read the reason and resubmit with the replacement photo and progress. Check report readiness to see which records are still missing.

<!-- copilot:changes:en -->
### Schedule and work changes

Open **Schedule and Work Change Requests** to review the task, proposed dates and reason. Creating or reviewing a request requires the relevant site and organization permissions. HQ approval and application to the schedule are separate steps. Changes applied to the schedule appear in the current Gantt chart and subsequent reports.

<!-- copilot:reports:en -->
### Create weekly reports and open saved PDFs

On the site, open **Weekly Reports** and select a reporting week.

- Choose **Request draft PDF** to request a draft, even when some evidence is missing.
- When the required evidence is ready, an authorized HQ user can choose **Create final report**.
- When the PDF is ready, choose **Open generated PDF**. You can also ask the assistant for a stored report and use **Open report**.

The report worker generates the PDF. HQ approval is a separate step. Check report readiness for missing photos, progress or review records.

<!-- copilot:history:en -->
### Saved conversations and suggestions

Chats are saved for the signed-in account, site, schedule and reporting week. Reopen the same scope to see past messages. Use **Load older messages** to see earlier turns. Saved messages stay in their original language after a language switch.

Select a suggested question to send it. You can ask a follow-up about the same task or week. When looking for an older discussion, include a task name or approximate reporting week.
"""


def read_sections(markdown):
    fields = re.split(r'(?m)^<!-- copilot:([a-z]+):(ko|en) -->\s*', markdown)
    sections = {}
    for index in range(1, len(fields), 3):
        topic, language, text = fields[index:index+3]
        text = re.split(r'(?m)^## ', text, maxsplit=1)[0].strip()
        heading, _, body = text.partition('\n')
        if heading.startswith('### ') and body.strip():
            sections[topic, language] = heading[4:] + '\n' + body.strip().replace('**', '')
    return sections


@lru_cache(maxsize=1)
def guide_sections():
    bundled = read_sections(BUNDLED_GUIDE)
    if GUIDE_PATH.is_file():
        installed = read_sections(GUIDE_PATH.read_text(encoding='utf-8'))
        if installed.keys() == bundled.keys():
            return installed
    return bundled


def website_guide(topic, focus, role, en=False):
    selected = focused_guide(topic, focus, role, en) if focus != 'general' else None
    if selected:
        return selected
    sections = guide_sections()
    language = 'en' if en else 'ko'
    return sections.get((topic, language), sections['scope', language])


def focused_guide(topic,focus,role,en=False):
    if focus=='permissions':
        if topic=='changes':
            return (f'Your role for this site is {role}. Accepting/rejecting a schedule extension and applying its dates require HQ access. A viewer cannot approve requests. Ask an existing site/organization administrator for the appropriate membership; the chatbot cannot grant rights or perform approval.' if en else
                    f'현재 이 매장 권한은 {role}예요. 기간 연장 요청 승인·반려와 일정 적용은 본사(hq) 권한이 필요하며 조회 전용(viewer)은 승인할 수 없어요. 기존 매장·회사 관리자에게 필요한 권한을 요청해야 하고, 챗봇은 권한 부여나 승인을 수행하지 않아요.')
        if topic=='reports':
            return (f'Your role for this site is {role}. Report creation requires HQ access for this site. A viewer can inspect saved reports but does not see the creation button. An existing site/organization administrator must grant the appropriate membership; the chatbot cannot grant it.' if en else
                    f'현재 이 매장에서의 권한은 {role}예요. 보고서 생성에는 이 매장의 본사(hq) 권한이 필요해요. 조회 전용(viewer)은 저장된 보고서를 볼 수 있지만 생성 버튼은 표시되지 않아요. 기존 매장·회사 관리자에게 권한 설정을 요청해야 하며 챗봇이 권한을 부여할 수는 없어요.')
        return (f'Your site role is {role}. Viewers can read schedules and reports. Submission/review/change actions require the corresponding active site membership; changing the selected site never grants extra rights.' if en else
                f'현재 매장 권한은 {role}예요. 조회 전용은 공정표와 보고서를 볼 수 있어요. 제출·검토·변경 처리는 해당 매장과 회사의 담당 권한이 필요하고, 매장을 바꿔도 권한이 추가되지는 않아요.')
    pairs={
      ('progress','definitions'):('진행률 미등록은 해당 주차의 수치를 확인할 수 없다는 뜻이며 0%라는 뜻이 아니에요. 0%도 실제 제출이나 분석 기록으로 확인돼야 해요. 현장 관리자 보고, 비전 분석 수치, 본사의 완료 확인은 서로 다른 기록이며 수치의 출처와 주차를 함께 확인해야 해요.',
         'A missing progress reading means that period is unknown, not 0%. A zero also needs a recorded submission or observation. A manager-reported reading, a vision measurement and HQ completion confirmation are separate records; check the source and reporting period together.'),
      ('schedule','definitions'):('공정표의 예정 완료일은 계획상 마감일이고, 실제 준공일은 공사 완료가 확인된 날짜예요. 예정일만으로 실제 완료됐다고 판단할 수 없으며 실제 준공 기록이 없으면 확인할 수 없다고 안내해요.',
         'A planned finish is the schedule deadline. Actual completion is the date the completed work was verified. A planned deadline alone does not prove completion; an actual completion record is needed.'),
      ('changes','definitions'):('승인은 변경 요청을 수락하는 결정이고, 일정 적용은 승인된 날짜를 실제 적용 공정표에 반영하는 단계예요. 적용 후 간트와 이후 보고서는 변경된 일정을 사용하며 원본 계획 일정은 보존돼요.',
         'Accepting a request is the review decision. Applying it updates the effective schedule with the accepted dates. Subsequent Gantt charts and reports use that effective schedule; the original plan remains preserved.'),
      ('reports','definitions'):('초안은 일부 자료가 없어도 생성할 수 있어요. 최종본은 필수 자료가 준비돼야 생성할 수 있고, 저장된 보고서의 생성·본사 승인 상태는 별도로 확인해요.',
         'A draft can be generated with some material missing. A final report requires the required material to be ready. Generation and HQ approval of a stored report are separate states.'),
      ('reports','approval_location'):('매장 화면의 ‘주간 보고서’ 탭에서 주차를 선택하고 생성된 보고서의 상태를 확인하세요. 실제 승인 여부를 조회하려면 원하는 주차의 최종 보고서 승인 상태를 물어보세요. PDF가 있다는 것만으로 승인됐다는 뜻은 아니에요.',
         'Open Weekly Reports for the site, select the week, and inspect the generated report status. Ask for the final report approval status for that week to query the stored decision. Having a PDF does not by itself mean it was approved.'),
      ('submission','submission_fields'):('현장 증빙 작업에는 사진과 진행률을 제출하고, 한두 문장의 보고 내용은 선택 사항이에요. 현장 관리자 화면에서 해당 작업을 골라 입력할 수 있어요.',
         'For field-evidence work, submit photos and a progress percentage. A short report description is optional. Select the task in the Site Manager screen to enter them.'),
      ('reports','submission_fields'):('보고서는 선택한 주차의 공정표와 작업별 관측·현장 증빙을 사용해요. 비전으로 확인되지 않는 작업에는 현장 사진과 진행률을 제출하고, 보고 문장은 선택으로 입력할 수 있어요. 초안은 자료가 일부 없어도 만들 수 있지만 최종본은 필수 자료가 준비돼야 해요. 실제 부족 항목은 해당 주차의 보고서 자료 준비 상태에서 확인하세요.',
         'Reports use the selected week’s schedule and task observations/field evidence. For work not verified by vision, provide a site photo and progress; the manager narrative is optional. Drafts can be generated with missing material; finals require the necessary inputs. Query that week’s report readiness to see the actual missing items.'),
      ('changes','steps'):('매장 화면에서 ‘일정·작업 변경 요청’을 누르고 요청 목록의 항목을 선택하면 사유·제안 날짜·대화와 첨부를 확인할 수 있어요. 요청 작성과 검토에는 해당 매장·회사 권한이 필요해요.',
         'Open Schedule and Work Change Requests in the site screen and select an entry to inspect its reason, proposed dates, messages and attachments. Creating or reviewing a request requires the corresponding site/organization permission.')}
    pairs[('submission','definitions')]=pairs[('submission','submission_fields')]
    pairs[('review','steps')]=('매장 화면의 ‘작업별 검토’ 탭에서 작업을 선택하면 제출 사진·진행률·보고 문장과 검토 이력을 확인할 수 있어요. 본사 계정은 해당 제출의 검토 화면에서 수락이나 반려를 처리하며, 완료 확인은 실제 작업 완료 여부를 확인한 뒤 처리해요.',
                             'Open the site’s Task Review tab and select a task to inspect its submitted photos, progress, manager report and review history. An HQ account can accept or reject the submission there; completion confirmation follows verification of completed work.')
    pair=pairs.get((topic,focus))
    return pair[bool(en)] if pair else None
