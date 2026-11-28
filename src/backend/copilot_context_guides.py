"""Answer supported UI facets from application contracts, not generic section dumps."""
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
    pairs[('scope','steps')]=('홈의 지도나 왼쪽 매장 목록에서 원하는 매장을 선택하고 매장 열기를 누르세요. 그 매장의 우측 하단 챗봇을 열면 선택한 매장 범위로 질문할 수 있어요. 계정에 해당 매장 조회 권한이 있어야 합니다.',
                            'Select the store from the home map or left-hand site list and choose Open store. Open its bottom-right chatbot to ask within that site. Your account must have access to the selected store.')
    pair=pairs.get((topic,focus))
    return pair[bool(en)] if pair else None
