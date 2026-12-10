/* UI-only language preference. Original task names, evidence and comments stay intact. */
((root)=>{
  const entries={
    'AI 관측 자료':'AI observations',
    'AI 관측·검토 이력 ↗':'AI observation / review history ↗',
    'AI 관측·검토 이력':'AI observation / review history',
    '최신 AI 관측을 불러오는 중…':'Loading the latest AI observation…',
    '이 조회 주차까지 유효한 AI 관측 사진이 없습니다.':'No valid AI observation photo is available through this reporting week.',
    'AI 사진과 분석값을 불러오지 못했습니다. 다시 시도해 주세요.':'Unable to load the AI photo and measurements. Please retry.',
    'AI 관측 원본 사진 크게 보기':'Enlarge the original AI observation photo',
    'AI 관측 원본 사진':'Original AI observation photo',
    '원본 크게 보기':'Enlarge original',
    '최신 AI 관측 사진':'Latest AI observation photo',
    '표면 설치율':'Surface installed',
    '선택 영역 설치율':'ROI installed',
    '촬영 일시':'Captured',
    '분석 일시':'Analyzed',
    '사진 판정':'Evidence validity',
    '유효 관측':'Valid observation',
    '사진 속 표면의 설치 비율이며 작업 전체 진행률이나 본사 완료 승인을 뜻하지 않습니다.':'This measures the installed surface in the photo, not overall task progress or HQ completion approval.',
    "완료 후 재보고":"Resubmitted after completion",
    "완료 후 재보고 →":"Submit again after completion →",
    "이전 완료 확인일":"Previous completion confirmed",
    "전송을 취소했습니다. 입력한 내용은 유지됩니다.":"Submission canceled. Your draft is preserved.",
    "확인하고 제출":"Confirm and submit",
    "제출 내용 확인":"Confirm submission",
    "간트 수정안 전송":"Send Gantt revision",
    "간트 수정안 확인":"Review Gantt revisions",
    "간트 수정안 검토":"Review Gantt revisions",
    "수정안 전달 이력":"Sent revisions",
    "받은 간트 수정안":"Received Gantt revisions",
    "받는 본사":"Receiving HQ",
    "제목":"Title",
    "수정 내용 · 전달 사유":"Changes / Reason",
    "간트 수정안 파일":"Gantt revision files",
    "PDF · XLSX · 파일당 10MB · 최대 5개":"PDF / XLSX / Up to 10MB each / 5 files maximum",
    "본사에 수정안 전송":"Send revision to HQ",
    "수정안을 받을 본사 담당자가 연결되어 있지 않습니다.":"No HQ recipient is assigned.",
    "전달된 간트 수정안이 없습니다.":"No Gantt revisions have been sent.",
    "현재 배정된 매장과 공정표에 연결해 전달합니다. 전송한 파일은 본사 확인용이며 기존 확정 일정은 자동으로 바뀌지 않습니다.":"Files are sent for the assigned store and schedule. HQ reviews the files; sending does not change the approved schedule.",
    "전달 완료":"Delivered",
    "이전 수정안 더 보기":"Load older revisions",
    "간트 수정안을 본사에 전달했습니다.":"Gantt revision delivered to HQ.",
    "간트 수정안 파일을 1~5개 선택하세요.":"Select 1 to 5 Gantt revision files.",
    "간트 수정안은 PDF 또는 XLSX 파일로 보내 주세요.":"Send PDF or XLSX files.",
    "각 파일은 비어 있지 않은 10MB 이하 자료여야 합니다.":"Each file must be nonempty and no larger than 10MB.",
    "이번 주 할 일":"This week’s to-do",
    "본사 알림":"HQ notifications",
    "보완 후 다시 제출해 주세요.":"Please correct and resubmit.",
    "이월 보완":"Carried-over correction",
    "보완 후 재제출 →":"Correct and resubmit →",
    "반려된 작업은 원래 일정을 유지한 채 이번 주 할 일로 다시 표시됩니다.":"Rejected tasks return to your to-do list with their original schedule dates.",
    "본사 알림 · 확인할 반려 알림이 없습니다.":"HQ notifications · No rejections to review.",
    "본사에서 보완을 요청했습니다. 검토 이력을 확인하고 다시 제출해 주세요.":"HQ requested corrections. Review the history and resubmit.",
    "로그인 상태를 확인해 주세요. 작성 중인 내용은 유지됩니다.":"Check your login session. Your draft is preserved.",

    '작업 증빙 · 검토 상태':'Task evidence / Review status',
    '실제 카메라 사진을 우선 표시합니다. 빈 날짜의 AI 생성 시연 사진은 촬영 증빙이나 비전 분석 결과가 아닙니다.':'Camera originals take priority. AI-generated demo photos on empty dates are not capture evidence or inference results.',
    '원본 일일 사진':'Original daily photo','AI 생성 시연 사진':'AI-generated demo photo',

    '선택 주차 작업':'Tasks in selected week','검토할 작업 · 전체 매장':'Tasks to review · All stores','그중 변경 요청 작업':'Including change request tasks','변경 요청':'Change request','완료 확인 요청':'Completion review','증빙 검토 대기':'Evidence review pending','AI 관측 검토 대기':'AI observation review pending',
    '작업 목록 접기':'Collapse task list','작업 목록 펼치기':'Expand task list',
    'PDF 다운로드':'Download PDF','요청 시각':'Requested at',
    '팝업을 허용한 뒤 PDF 열기를 다시 눌러 주세요.':'Allow pop-ups, then select Open PDF again.',
    '월요일':'Monday','화요일':'Tuesday','수요일':'Wednesday','목요일':'Thursday','금요일':'Friday',
    'AI 분석':'AI analysis','촬영 시각':'Capture time','분석 시각':'Analysis time',
    'AI 일일 분석':'Daily AI analysis','AI 일일 분석 · 날짜별 대표':'Daily AI analysis · Representative by date',
    '표면 설치율':'Surface installation','확인 중':'Pending',
    '사진 표면 분석이며 작업 진척률과 별도입니다.':'This photo surface analysis is separate from task progress.',
    '분석 상태를 확인해 주세요.':'Please check the analysis status.',
    '벽':'Wall','천장':'Ceiling','바닥':'Floor',
    '사진에서 감지된 표면':'Detected surfaces in this photo','측정 범위 확인 중':'Measurement scope pending',
    'AI Vision 표면 관측 (참고)':'AI Vision surface observations (reference)',
    '표면 관측은 작업 진척률이 아닙니다. 승인되지 않은 수치는 표시하지 않습니다.':'Surface observations are not task progress. Unapproved values are not shown.',
    '참고':'Reference','보류 · 참고':'Held · Reference','위치':'Location','측정 범위':'Measurement scope',
    '분석 원본 사진':'Analysis source photo','분석 원본 사진 없음':'No analysis source photo','AI 분석 오버레이':'AI analysis overlay',
    '일일 대표 사진과 AI 분석':'Daily representative photos and AI analysis',
    '사진과 AI 분석 상태를 별도로 표시합니다. 표면 관측은 작업 진척률이 아닙니다.':'Photos and AI analysis states are shown separately. Surface observations are not task progress.',
    '일일 사진 기간을 확인할 수 없습니다.':'Daily photo period unavailable.',
    '사진 없음':'No photo','시연 원본':'Demo source photo','AI 선정 사진':'AI-selected photo',
    '분석 후보 사진':'Analysis candidate photo','원본 일일 사진':'Original daily photo',
    '일일 사진':'Daily photo','출처 확인 중':'Source pending','AI 상태 확인 중':'AI status pending',
    'AI 분석 완료':'AI analysis complete','AI 처리 중':'AI processing','AI 미분석':'AI not analyzed',
    'AI 분석 보류':'AI analysis held','AI 분석 반려':'AI analysis rejected','AI 표면 관측':'AI surface observation',
    '현지·기준 시각':'Local / reference time',
    '대기 없음':'No pending work','주황색 건수 · 내가 처리할 요청':'Amber counts · My pending actions',
    '주황색 건수 · 확인 필요 작업':'Amber counts · Tasks needing attention',
    '작업 변경 요청':'Work change requested','일정 변경 요청':'Schedule change requested','확인 필요 작업':'Tasks needing attention',
    '완료 요청 · AI 관측 · 증빙 검토 · 변경 요청 · 반려':'Completion / AI observations / Evidence / Change requests / Rejections',
    '계획 작업 · 일정 확인':'Planned work / Schedule checks',
    '현장 사진':'Site photo','원본 사진을 불러오는 중…':'Loading full-size photo…',
    '크게 보기':'View full size','사진 크게 보기':'View full-size photo','미리보기':'Preview','원본 사진 보기':'View original photo',
    '사진을 준비하는 중…':'Preparing photo…','사진과 진행률을 보내는 중…':'Sending photo and progress…',
    '사진을 변환할 수 없습니다. 다시 선택해 주세요.':'Could not prepare the photo. Please select it again.',
    '가입 승인 관리':'Account approvals','계정 관리':'Account management',
    '공정표 등록·이력':'Schedule / History','공정표 등록 · 처리 이력':'Schedule upload / Processing history',
    '기본 정보':'Basic details','매장 위치':'Store location','공정표 연결':'Connect a schedule','선택':'Optional',
    '직접 변경':'Change manually','자동 설정 사용':'Use automatic setting','위도·경도 직접 입력':'Enter coordinates manually',
    '추가 설정 · 매장 코드 / 카메라 주소':'More settings / Store code and camera URL',
    '매장 이름과 위치를 입력해 주세요. 현지 시간대는 위치에 맞춰 자동으로 설정됩니다.':'Enter the store name and location. Its time zone is set automatically.',
    '지도에서 매장 위치를 눌러 주세요. 정확한 위치는 좌표로 조정할 수 있습니다.':'Click the store location on the map. Use coordinates for a precise position.',
    '아직 위치를 선택하지 않았습니다.':'No location selected yet.','위치를 선택하면 자동 설정':'Set automatically after selecting a location',
    '해당 지역의 서머타임도 자동으로 적용됩니다.':'Local daylight saving time is applied automatically.',
    '위치에 맞는 시간대를 확인하고 있습니다.':'Finding the local time zone.','직접 지정한 시간대를 사용합니다.':'Using your manually selected time zone.',
    '시간대를 찾지 못했습니다. 위치를 확인하거나 직접 변경해 주세요.':'Time zone unavailable. Check the location or set it manually.',
    '20MiB 이하 PDF를 올리면 추출을 시작하고 처리 이력을 남깁니다. 나중에 추가해도 됩니다.':'Upload a PDF up to 20 MiB to start extraction and record its history. You can add it later.',
    '카메라 주소만 저장하며 사진 자동 수집은 별도로 연결합니다.':'The camera URL is saved as a reference. Automatic photo collection is connected separately.',
    '비워 두면 자동 생성':'Generated automatically if blank','현장 현지 시간 기준':'Times shown in the store time zone',
    'PDF 접수':'PDF received','동일 원본 재접수':'Same source received again','본사 검토 결과 제출':'HQ review submitted',
    '처리 대기':'Queued','분석 시작':'Analysis started','추출 완료 · 검토 대기':'Extracted / Awaiting review','처리 실패':'Processing failed','기존 일정과 충돌':'Existing schedule conflict',
    '이전 접수 건입니다. 이후 처리부터 상세 이력이 기록됩니다.':'This is an earlier submission. Detailed history starts with its next action.',
    '접수':'Received','마지막 변경':'Last updated','자동 처리':'Automatic processing','조회할 수 있는 요청이 없습니다.':'No requests available to view.',
    '공정표 PDF를 올리면 원본을 보관하고 작업·날짜를 추출합니다. 접수부터 검토·등록까지의 기록을 여기에서 확인할 수 있습니다.':'Upload a schedule PDF to retain the original and extract tasks and dates. View its receipt, review and registration history here.',
    '볼더':'Boulder','벌링게임':'Burlingame','미시간 애비뉴':'Michigan Avenue','피츠버그':'Pittsburgh','토런스':'Torrance','베니스':'Venice',
    '개':'items','건':'items','현장 관리자':'Site manager','전체 공사 일정':'Construction schedule','전체 일정':'Full schedule','주차별 확대':'Zoom to week',
    '(일)':'(Sun)','(월)':'(Mon)','(화)':'(Tue)','(수)':'(Wed)','(목)':'(Thu)','(금)':'(Fri)','(토)':'(Sat)',
    '보고서 구성':'Report contents','이번 주 진행 현황':'Progress this week','현장 제출·검토 결과':'Site submissions / Reviews','다음 주 할 일':'Next week’s work',
    '이번 주 작업을 확인하고, 사진과 진행률로 보고하세요.':'Review this week’s tasks and report with photos and progress.',
    'AI가 보지 못한 부분은 자동으로 현장 확인을 요청합니다. 제출한 사진과 진행률은 본사에서 검토합니다.':'Areas AI cannot observe are assigned for site confirmation. HQ reviews submitted photos and progress.',
    '작업 필터':'Task filters','조회 범위':'View scope','작업 상태별 필터':'Task status filters','작업 처리 상태':'Task status','작업 보고':'Work report',
    '홈':'Home','매장 공사 현황':'Store construction overview','지도에서 매장을 선택해 일정과 검토할 작업을 확인하세요.':'Select a store to view its schedule and items awaiting review.',
    '간트 일정':'Schedule','작업별 검토':'Task review','주간 보고서':'Weekly reports','중앙관리자':'HQ manager','현장관리자':'Site manager','현장 작업':'Site workspace','계정 확인 중':'Checking account','담당 현장으로 이동':'Go to assigned site',
    '매장별 일정 · 증빙 · 주간 보고':'Schedules · Evidence · Weekly reports','브레아':'Brea','라스베이거스':'Las Vegas','코스타메사':'Costa Mesa','서울 도산':'Seoul Dosan','싱가포르':'Singapore','홍콩 K11':'Hong Kong K11','시드니':'Sydney','베를린':'Berlin','런던 코벤트':'London Covent Garden','베이루트':'Beirut',
    '조회 주차':'Week','검토 주차':'Review week','기준 도시 · 시각 설정':'Reference city · Time settings','새 매장 추가':'Add store','+ 새 매장 추가':'+ Add store',
    '매장명':'Store name','매장 코드 (선택)':'Store code (optional)','국가':'Country','도시':'City','현지 시간대':'Local time zone','카메라 주소 (선택)':'Camera URL (optional)','위도':'Latitude','경도':'Longitude','매장 등록':'Register store','매장 정보를 저장합니다. 공정표와 사진 입력은 등록 후 연결하세요.':'Save the store first, then connect its schedule and photo input.','지도에서 위치를 선택하거나 위도·경도를 입력하세요.':'Choose a location on the map or enter latitude and longitude.','새 매장을 등록했습니다.':'Store registered.',
    '공정표 접수 · 분석':'Schedule intake / Analysis','공정표 PDF (선택)':'Schedule PDF (optional)','공정표 PDF':'Schedule PDF','공정표 업로드':'Upload schedule','분석 대기':'Queued','PDF 분석 중':'Analyzing PDF','추출 완료 · 원본 검토 필요':'Extracted / Source review required','간트 등록 완료':'Schedule registered','분석 실패 · 원본 확인 필요':'Analysis failed / Check source','기존 공정표 확인 필요':'Existing schedule needs reconciliation','원본 PDF':'Original PDF','추출 JSON':'Extracted JSON','검토 결과 적용':'Apply reviewed results','검토 결과 등록':'Submit reviewed results','원본과 추출 결과를 대조했습니다.':'I checked the extraction against the original.','접수한 공정표가 없습니다.':'No schedules submitted.','원본 페이지·누락 행·날짜·선후 관계를 확인한 검토 결과 파일을 선택하세요.':'Select a reviewed result after checking pages, row coverage, dates and dependencies.','PDF 원본을 보관한 뒤 상시 하네스가 행·작업·날짜를 추출합니다. 확인되지 않은 값은 검토 대기하며, 검증을 통과한 검토 결과만 간트에 등록합니다.':'The original PDF is retained and its rows, tasks and dates are extracted. Unverified values await review. Only validated results enter the schedule.',
    '매장 위치를 눌러 선택하세요':'Select a store on the map','전 세계 매장':'Global stores','등록된 매장':'Registered stores','매장 위치 · Natural Earth':'Store locations · Natural Earth',
    '매장을 선택하면 연결 상태와 현지 시간을 확인합니다.':'Select a store to view its details and local time.','매장 목록':'Stores','지도에 표시한 매장':'Stores on map',
    '검토할 작업':'Tasks to review','추가 기간 요청':'Extension requests','현재 현지 날짜 · 시간':'Local date · Time','현재 시각':'Current time','기준 · 서울 도산':'Reference · Seoul Dosan',
    '북미 태평양 시간 · UTC-08:00':'Pacific Time · UTC-08:00','진행 주차':'Current week','공정표':'Schedule','매장 열기 →':'Open store →','매장 관리 열기 →':'Manage store →',
    '선택한 주차의 현장 사진이 없습니다.':'No site photos for this week.','이번 주 대표 현장 사진':'Representative photo this week','AI 추천 대표 사진 · 현장 승인 대기':'Provisional AI photo · Awaiting site review',
    '자료 준비 중':'Data pending','현장 자료가 준비되지 않았습니다.':'Site data is not available yet.','공정표 자료 필요':'Schedule required','자료 미연결':'No data',
    '주차 지정':'Choose week','조회 기간':'Date range','작업 상태':'Task status','확인·보완 분류':'Review category','반려 대기':'Awaiting resubmission','반려 대기 · 현장 보완 및 재제출을 기다리고 있습니다.':'Awaiting site corrections and resubmission.',
    '시간순 · 과거 → 최근 · 위에서 아래로':'Chronological · Oldest to newest · Top to bottom','시연 일시':'Demo time','실제 기록 시각':'Actual recorded time','주간 진행 기록':'Weekly progress record','본사 수락':'HQ accepted','본사 반려':'HQ rejected','본사 완료 확인':'HQ completion confirmed','아직 작업·검토 이력이 없습니다.':'No task or review history yet.',
    '전체 간트 작업':'All scheduled tasks','완료 확인':'Completion confirmed','이번 주 작업':'Tasks this week','확인 필요':'Needs review','본사 검토':'HQ review','검토 대기':'Awaiting review',
    '대기 중인 검토가 없습니다.':'No reviews pending.','대기 중인 요청이 없습니다.':'No requests pending.','일정·작업 변경 요청':'Schedule / work changes','전체 확인 필요':'All pending reviews','전체 완료 이력':'Completed task history',
    '자료 대기':'Awaiting evidence','AI 관측 대기':'Awaiting AI observation','현장 확인 필요':'Site action required','반려 · 재제출 필요':'Rejected · Resubmit','진행 보고 수락':'Progress report accepted','증빙 검토 대기':'Evidence awaiting review','완료 확인 요청':'Completion requested','AI 관측 검토 대기':'AI observation awaiting review','AI 관측 수락':'AI observation accepted',
    '현장 제출':'Site submission','현장 재제출':'Site resubmission','증빙·관측 수락':'Evidence / observation accepted','반려':'Rejected','승인 일정 적용':'Approved schedule applied','변경 요청':'Change request','요청 수락':'Request accepted','요청 반려':'Request rejected',
    'AI 관측 보기 →':'View AI observation →','AI 관측 결과는 본사에서 검토합니다. 반려되어 현장 보완이 요청되면 사진 증빙을 제출할 수 있습니다.':'Head office reviews AI observations. You can submit photo evidence after a rejection requests site corrections.','AI 관측':'AI observation','현장 증빙':'Site evidence','AI 관측 중':'AI observing','보고 전':'Not submitted','보완 필요':'Changes needed','본사 검토 중':'HQ reviewing','본사 AI 검토 중':'HQ reviewing AI observation',
    '작업 분류':'Task routing','전체 보기':'View all','주차 보기':'View week','전체 간트':'Full schedule','계획 작업':'Planned task','선택 작업':'Selected task','지난주':'Previous week','다음주':'Next week','이번 주 시작':'Starting this week','지난주부터':'From previous week','시작 주차 구분':'Start week','간트 작업 / 원본 ID':'Scheduled task / Source ID',
    '작업 처리 상태':'Task status','확인·보완':'Review / Changes','일정·계획':'Schedule / Plan','처리 완료':'Processed','완료 요청 · AI 관측 · 증빙 검토 · 반려':'Completion requests · AI · Evidence · Rejections','계획 작업 · 일정 확인 · 추가 기간 요청':'Planned tasks · Dates · Extensions','완료 확인 · 관측 결과 수락 · 검토 수락':'Completion confirmed · Observations accepted · Reviews accepted','검토 수락':'Review accepted','AI 관측 검토':'AI observation review',
    '확인할 상태를 선택하세요. 자료 출처는 ID 옆에 표시됩니다.':'Choose a status. Evidence sources appear next to task IDs.','전체':'All','이번 주':'This week','완료 이력':'Completed history',
    '현장 제출 대상':'Site submission','현장 제출·확인':'Site submissions / Actions','AI 분석·관측':'AI analysis / Observations','완료된 작업':'Completed tasks',
    '이 조건에 해당하는 작업이 없습니다.':'No tasks match this filter.','다른 상태를 선택해 주세요.':'Choose another status.','해당 주차의 작업이 없습니다.':'No tasks in this week.',
    '계획 시작':'Planned start','계획 종료':'Planned finish','완료 확인일':'Confirmed on','최근 본사 검토':'Latest HQ review','아직 없음':'None yet',
    '아직 연결된 증빙 사진이 없습니다.':'No evidence photo yet.','작업·검토 이력':'Task / Review history','사진·검토 상세 →':'Photos / Review details →','변경 내용·대화 보기 →':'View changes / Discussion →',
    '반려 사유':'Reason for rejection','현장 확인 요청':'Site action requested','원본·분석 결과':'Original / Analysis','사진 비교':'Compare photos','원본 · 분석 적용 전':'Original · Before analysis','AI 분석 표시 · 같은 사진':'AI overlay · Same photo','기준 사진':'Reference photo','최근 사진':'Latest photo',
    '고정 카메라 · AI 분석 결과':'Fixed camera · AI analysis','AI 관측 대상 · 분석 자료 미연결':'AI task · No analysis yet','현장 제출 대상 · 증빙 미제출':'Site task · No evidence yet',
    '연결된 오버레이가 없습니다.':'No overlay available.','설치 ÷ (설치 + 미설치), 인식 불가 제외 · 관측 결과 수락과 완료 확인은 구분합니다.':'Installed ÷ (installed + uninstalled), excluding unrecognized areas. Accepting an observation does not confirm task completion.',
    '이 작업에 등록된 사진·분석 자료가 없습니다. 일정과 현재 이력부터 확인할 수 있습니다.':'No photos or analysis for this task. The schedule and history are available.',
    '관측·증빙 수락과 작업 완료 확인은 별도로 기록합니다.':'Evidence acceptance and task completion are recorded separately.','제출 내용 수락':'Accept submission','관측 결과 수락':'Accept observation','최근 작업·검토 이력':'Recent task / Review history','전체 이력 보기 →':'View full history →',
    '검토 대상':'Review target','결정':'Decision','관측·증빙 수락':'Accept observation / Evidence','반려 · 재제출 요청':'Reject / Request resubmission','작업 완료 확인':'Confirm completion','사유':'Reason','검토 기록 저장':'Save review','100% 증빙을 수락한 뒤에도 완료 확인을 별도로 남길 수 있습니다.':'Accepting 100% evidence and confirming completion are separate steps.',
    'AI 일일 분석':'Daily AI analysis','AI 일일 분석 · 날짜별 대표':'Daily AI analysis · Representative photos','선택한 주차에 등록된 사진이 없습니다.':'No photos registered for this week.','공식 분석':'Official analysis','AI 추천 · 정확도 승인 대기':'AI recommendation · Accuracy review pending','대표 없음':'No representative','임시 추천 · 처리 중':'Provisional recommendation · Processing','사진 접수·분석 중':'Photo received / Analyzing','처리 대기':'Queued',
    '자동 유효':'Automatically valid','검토 전':'Not reviewed','반려 · 집계 제외':'Rejected · Excluded','보류':'Held','유효':'Valid','원본':'Original','원본 사진':'Original photo','대표 사진':'Representative photo','공식 대표 사진':'Official representative photo','일일 분석 반려':'Reject daily analysis','연결 작업 문맥':'Related task context','활동 관측':'Activity observations',
    '일정·현장 문맥이며 공식 작업 관측과 별도입니다.':'Schedule / site context, separate from official task observations.','작업별 관측의 유효성은 해당 작업 리뷰 상태를 따릅니다.':'Observation validity follows each task’s review status.',
    '선택한 날짜의 전체 표면 분석과 연결된 자동 관측 효력을 제외합니다. 원본 사진과 JSON은 보존됩니다.':'Exclude this day’s surface analysis and linked automatic observations. Original photos and JSON are retained.','반려 기록 저장':'Save rejection',
    '현장 정확도 승인 전 추천값입니다.':'Recommendation pending site accuracy approval.','품질 기준을 통과한 후보가 없습니다.':'No candidates passed the quality criteria.','성공한 추론 결과가 없습니다.':'No successful inference result.',
    '초안 PDF 생성 요청':'Request draft PDF','최종 보고서 만들기':'Create final report','생성된 PDF 열기':'Open generated PDF','보고서 자료 미리보기':'Report data preview','이번 주 작업과 현장 증빙을 모아 보고서를 확인합니다.':'Review this week’s work and site evidence.',
    '01 이번 주 진행 현황':'01 Progress this week','02 현장 제출·검토 결과':'02 Site submissions / Reviews','03 일정·작업 변경 요청':'03 Schedule / Work changes','04 다음 주 할 일':'04 Next week','05 이번 주 간트 항목':'05 Scheduled tasks this week',
    '현장 관측과 증빙':'Site observations / Evidence','현장 사진 없음':'No site photos','작업별 사진·검토 보기 →':'Task photos / Reviews →','본사 검토 완료':'HQ review complete','본사 검토 대기':'Awaiting HQ review','이 주차의 관리자 제출 자료가 없습니다.':'No site manager submissions for this week.','이 보고 기간의 요청이 없습니다.':'No changes requested in this reporting period.',
    '작업':'Task','예정 일정':'Planned dates','자료':'Evidence','비전':'Vision','관리자':'Site manager','누락':'Missing','초안':'Draft','최종본':'Final','자료 변경 · 재생성 필요':'Data changed · Regenerate','PDF 생성 완료':'PDF ready','PDF 생성 완료 · 본사 승인 대기':'PDF ready · Awaiting HQ approval','본사 승인 완료':'HQ approved','본사 반려':'Rejected by HQ','보고서 워커 처리 중':'Report worker processing','보고서 생성 대기':'Report queued','생성 실패':'Generation failed','보고서 워커 처리 대기·진행 중':'Report worker queued / Processing',
    '생성 요청·저장된 보고서':'Report requests / Saved reports','상태 새로고침':'Refresh status','PDF 열기':'Open PDF','이 주차에 요청한 보고서가 없습니다.':'No reports requested for this week.','보고서 생성 요청 중…':'Submitting report request…','보고서 워커 처리 중…':'Report worker processing…',
    '이 화면은 보고서 입력 자료 미리보기입니다. PDF는 보고서 워커가 생성하며, 본사 승인 상태는 별도로 관리합니다.':'This is a preview of report input data. The report worker creates the PDF; HQ approval is tracked separately.',
    '최종 보고서 생성 가능 · 생성 후 본사 승인 필요':'Ready for final PDF · HQ approval follows generation','보고서 생성 요청이 접수되었습니다. 아직 처리 중이므로 잠시 후 새로고침하세요.':'Report request received. It is still processing; refresh the status shortly.',
    '사진·작업률 자료가 없는 작업을 확인하고 현장 화면에서 제출하세요.':'Check tasks missing photos or progress and submit them from the site manager screen.','필수 자료가 준비되면 최종 보고서를 생성할 수 있습니다.':'A final report can be generated once all required evidence is ready.',
    '자료가 부족해도 초안 PDF를 만듭니다. 누락 항목과 DRAFT 표시가 남습니다.':'Create a draft PDF with missing items marked DRAFT.','필수 자료가 모두 준비되면 최종 PDF를 만듭니다. 본사 승인은 별도 단계입니다.':'Create a final PDF when evidence is ready. HQ approval is separate.',
    '계정 · 로그아웃':'Account / Sign out','현장 작업 목록':'Site tasks','매장·주차 선택':'Store / Week','매장':'Store','조회 주 · 월요일':'Week starting Monday','내 확인 필요':'My actions','보고 완료':'Submitted',
    '필요한 작업':'Tasks needing action','전체 작업':'All tasks','이번 주 작업 목록':'Tasks this week','보고서 사진 필요':'Report photo needed','보낸 내용 보기 →':'View submission →','보고하기 →':'Submit report →','← 이번 주 작업 목록':'← Tasks this week',
    'AI 탐지 불가 · 현장 자동 이관':'AI could not detect · Reassigned to site','이력 보기 ↗':'View history ↗','01 사진 증빙':'01 Photo evidence','작업 상태를 촬영해 주세요':'Take a photo of the work','사진 촬영 · 선택':'Take / Choose photo','촬영 시각 · 기기 시간':'Capture time · Device time','02 작업 진행률':'02 Task progress','작업 전체 기준 · 기본 100%':'Whole task · Default 100%','설치 완료 보고':'Report installed','진행 중 보고':'Report progress','03 작업 내용 · 남은 작업':'03 Work done / Remaining work','선택':'Optional','남은 작업 사유 필수':'Remaining work description required',
    '100% 완료 확인 요청 보내기':'Request 100% completion confirmation','100% 보고는 본사 확인 후 완료 처리됩니다.':'A 100% report is completed after HQ confirmation.','필요하면 일정·작업 조정 요청':'Request schedule / Work adjustment','제출·검토·요청은 로그인한 계정으로 기록됩니다.':'Submissions, reviews and requests are recorded under your account.',
    '저장':'Save','취소':'Cancel','닫기':'Close','전송':'Send','다시 불러오기':'Reload','작업을 불러오지 못했습니다.':'Could not load tasks.',
    '프로젝트 도우미 열기':'Open project assistant','프로젝트 도우미':'Project assistant','질문하기':'Ask a question','메시지 입력':'Enter message','준비 중':'Not available yet',
    '기준 도시':'Reference city','현장 오늘':'Today at site','시간대':'Time zone','적용':'Apply','완료':'Done','요청 유형':'Request type','수신 조직':'Recipient organization','첨부파일':'Attachments','기간 연장':'Extension','일정 변경':'Schedule change','작업 내용 변경':'Work change','승인 대기':'Awaiting approval','승인':'Approved','적용 완료':'Applied','미적용':'Not applied',
  };
  Object.assign(entries, {
    '매장 이름과 좌표를 입력해 주세요. 국가, 도시, 시간대는 위치 기준으로 자동 설정되며 직접 변경할 수 있습니다.':'Enter the store name and coordinates. Country, city, and time zone are filled from the location and can be changed.',
    '위도와 경도를 직접 입력해 주세요. 지도에 입력한 위치가 표시됩니다.':'Enter the latitude and longitude manually. The map shows the entered location.',
    '위도와 경도를 입력해 주세요.':'Enter latitude and longitude.',
    '입력한 매장 좌표의 위치 지도':'Map showing the entered store coordinates',
    '좌표를 입력하면 국가, 도시, 시간대를 자동으로 확인합니다.':'Enter coordinates to automatically look up the country, city, and time zone.',
    '도시는 가까운 도시를 제안하므로 확인·수정해 주세요. 찾지 못한 값은 직접 입력할 수 있습니다. 출처:':'The suggested city is a nearby city. Check or change it, and enter any unavailable values manually. Source:',
    '유효한 위도(-90~90)와 경도(-180~180)를 입력해 주세요.':'Enter a valid latitude (-90 to 90) and longitude (-180 to 180).',
    '유효한 위도와 경도를 입력해 주세요.':'Enter a valid latitude and longitude.',
    '유효한 위도와 경도를 입력하거나 필요한 값을 직접 입력하세요.':'Enter valid coordinates or enter the missing values manually.',
    '유효한 위도와 경도를 직접 입력해 주세요.':'Enter a valid latitude and longitude manually.',
    '입력한 위치를 확인하고 있습니다.':'Looking up the entered location.',
    '입력한 위치를 확인합니다.':'Looking up the entered location.',
    '일부 위치 정보를 찾지 못했습니다. 확인 후 직접 입력해 주세요.':'Some location information could not be found. Check and enter it manually.',
    '입력한 위치가 바다이거나 인근 도시를 찾지 못했습니다. 좌표를 확인하거나 직접 입력해 주세요.':'The location may be at sea or a nearby city could not be found. Check the coordinates or enter the details manually.',
    '위치 기준 자동 설정 · 가까운 도시가 맞는지 확인해 주세요.':'Set from location · Check that the nearby city is correct.',
    '자동 조회에 실패했습니다. 국가, 도시, 시간대를 직접 입력해 주세요.':'The lookup failed. Enter the country, city, and time zone manually.',
    '직접 선택한 시간대가 우선합니다. 위치 기준으로 바꾸려면 자동 설정을 누르세요.':'Your selected time zone takes priority. Select automatic setting to use the location.',
    '국가와 도시를 확인하거나 직접 입력해 주세요.':'Check or enter the country and city.',
    '현지 시간대를 확인하거나 직접 지정해 주세요.':'Check or select the local time zone.',
    '좌표가 변경되었습니다. 위치를 확인한 뒤 다시 등록해 주세요.':'The coordinates changed. Check the location and submit again.',
    '위치로 자동 설정':'Set from location',
    '현지 시간대 · 도시/지역 검색':'Local time zone · Search city / region',
    '서울, London, Asia/Seoul 검색':'Search Seoul, London, or Asia/Seoul',
    '예: 대한민국':'e.g. South Korea','예: 서울':'e.g. Seoul',
    '예: 37.52':'e.g. 37.52','예: 127.03':'e.g. 127.03',
    '매장명을 한국어와 영어로 입력해 주세요.':'Enter the store name in Korean and English.',
    '매장명 (한국어)':'Store name (Korean)',
    '매장명 (영어)':'Store name (English)',
    '예: 알로 서울 도산':'e.g. Alo Seoul Dosan',
    '예: Alo Seoul Dosan':'e.g. Alo Seoul Dosan',
    '종료 매장 관리':'Manage closed stores',
    '진행 중인 매장 관리':'Manage active stores',
    '종료 매장 목록':'Closed store list',
    '매장별 내역':'Breakdown by store',
    '세부 내역':'Details',
    '작업 검토':'Task review',
    '최근 현장 보고':'Latest field report',
    '현장 담당자 보고':'Site manager report',
    '현장 담당자 제출 사진':'Field submission photo',
    '사진·보고 내용 확인 →':'Review photo and report →',
    '펼치기 ▾':'Expand ▾',
    '접기 ▴':'Collapse ▴',
    '닫기 ▴':'Close ▴'
  });
  const patterns=[
    [/^([▸▾]) 진행 중인 매장 \((\d+)\)$/,(_,arrow,n)=>arrow+' Active stores ('+n+')'],
    [/^종료 매장 \((\d+)\)$/,(_,n)=>'Closed stores ('+n+')'],
    [/^기준 · (.+)$/,(_,name)=>'Reference · '+(entries[name]||name)],

    [/^본사 반려 (\d+)건$/,(_,n)=>'HQ rejections · '+n],
    [/^새 반려 알림 (\d+)건 · 보완 후 다시 제출해 주세요\.$/,(_,n)=>n+' new rejections · Please correct and resubmit.'],
    [/^전달 완료 · (.+)$/,(_,time)=>'Delivered · '+time],
    [/^(\d+)차 (제출|재제출)$/,(_,n,kind)=>(kind==='재제출'?'Resubmission ':'Submission ')+n],
    [/^(\d+)차$/,(_,n)=>'Attempt '+n],
    [/^표면 설치율 (.+)$/,(_,value)=>'Surface installation '+value],
    [/^처리 이력 · (\d+)건$/,'Processing history · $1 events'],
    [/^위치 기준 자동 설정 · (.+)$/,'Set from location · $1'],
    [/^선택한 위치 · (.+)$/,'Selected location · $1'],
    [/^입력한 위치 · (.+)$/,'Entered location · $1'],
    [/^직접 선택한 (.+)가 우선합니다\. 위치 기준으로 바꾸려면 자동 설정을 누르세요\.$/,(_,zone)=>'Your selected '+zone+' takes priority. Select automatic setting to use the location.'],
    [/^현지 (.+)$/,(_,d)=>'Local '+d],[/^현장 오늘 (.+)$/,(_,d)=>'Today at site '+d],
    [/^(.+) · 주차를 선택하면 확대됩니다\.$/,(_,d)=>d+' · Select a week to zoom.'],
    [/^제(\d+)주 작업 · (\d+)건$/,(_,w,n)=>'Week '+w+' tasks · '+n+' items'],
    [/^선택한 작업 · ID (.+)$/,(_,id)=>'Selected task · ID '+id],
    [/^(.+) 일정과 이력 보기$/,(_,name)=>name+' schedule and history'],
    [/^(.+) 매장 메뉴$/,(_,name)=>(entries[name]||name)+' store menu'],
    [/^원본 (.+)$/,(_,n)=>'Original '+n],[/^유효 (.+)$/,(_,n)=>'Effective '+n],
    [/^측정 범위 (.+)$/,(_,scope)=>'Measurement scope '+scope],
    [/^후보 (\d+)개$/,(_,n)=>n+' candidates'],[/^처리 중 (\d+)$/,(_,n)=>n+' processing'],[/^실패 (\d+)$/,(_,n)=>n+' failed'],
    [/^(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})\.\s*(오전|오후)\s*(\d{1,2}:\d{2})$/,(_,y,m,d,half,t)=>y+'-'+m.padStart(2,'0')+'-'+d.padStart(2,'0')+' '+t+' '+(half==='오전'?'AM':'PM')],
    [/^(\d{1,2})\.\s*(\d{1,2})\.\s*\(([일월화수목금토])\)$/,(_,m,d,day)=>m+'/'+d+' ('+({'일':'Sun','월':'Mon','화':'Tue','수':'Wed','목':'Thu','금':'Fri','토':'Sat'}[day])+')'],
    [/^제(\d+)주(?: 작업)?$/,(_,n)=>'Week '+n],
    [/^제(\d+)주 · (.+)$/,(_,n,d)=>'Week '+n+' · '+d],
    [/^제(\d+)주 주간 공사 보고서$/,(_,n)=>'Week '+n+' construction report'],
    [/^이번 주 (\d+)개 작업$/,(_,n)=>n+' tasks this week'],
    [/^지금까지 진행 (\d+)개 · 완료 확인 (\d+)개$/,(_,a,b)=>a+' progressed · '+b+' confirmed'],
    [/^확인 필요 (\d+)개 →$/,(_,n)=>n+' need review →'],
    [/^확인 필요 (\d+)개 작업 →$/,(_,n)=>n+' tasks need attention →'],
    [/^대기 작업 (\d+)개$/,(_,n)=>n+' pending tasks'],
    [/^확인 필요 (\d+)건$/,(_,n)=>n+' pending actions'],
    [/^작업 검토 (\d+)건 →$/,(_,n)=>'Review '+n+' tasks →'],
    [/^변경 요청 (\d+)건 →$/,(_,n)=>n+' change requests →'],
    [/^총 (\d+)개 작업$/,(_,n)=>n+' tasks in total'],
    [/^(\d+)개 작업$/,(_,n)=>n+' tasks'],[/^(\d+)개$/,(_,n)=>n+' items'],[/^(\d+)건$/,(_,n)=>n+' items'],
    [/^제(\d+)주만$/,(_,n)=>'Week '+n+' only'],
    [/^제(\d+)주$/,(_,n)=>'Week '+n],
    [/^(전체 작업|이번 주 작업|이번 주|일정·계획|확인·보완|완료 이력|완료|확인 필요|반려 대기) (\d+)(건)?$/,(_,label,n)=>entries[label]+' '+n],
    [/^(.+) 전체 관리$/,(_,name)=>(entries[name]||name)+' overview'],[/^(.+) 매장$/,(_,name)=>(entries[name]||name)+' store'],[/^(.+) 현황$/,(_,name)=>(entries[name]||name)+' overview'],
    [/^진행률 (\d+(?:\.\d+)?)%$/,(_,n)=>n+'% progress'],
    [/^최근 보고 (.+)%$/,(_,n)=>'Latest report '+n+'%'],[/^진행률 (.+)% 보고 보내기$/,(_,n)=>'Submit '+n+'% progress'],
    [/^자료 부족 · 초안 생성 가능 · 누락 작업 (\d+)개$/,(_,n)=>'Draft available · '+n+' tasks missing evidence'],
    [/^간트 작업 (\d+)개 · 현장 일별 사진 (\d+)장 \(카메라 (\d+)장\) · 작업 증빙 추가 필요 (\d+)개$/,(_,a,b,c,d)=>a+' tasks · '+b+' daily photos ('+c+' camera originals) · '+d+' need task evidence'],
    [/^간트 작업 (\d+)개 · 현장 일별 사진 (\d+)장 · 추가 자료 필요 (\d+)개$/,(_,a,b,c)=>a+' tasks · '+b+' daily photos · '+c+' need evidence'],
    [/^비전 분석 작업 (\d+)개 · 관리자 사진 제출 작업 (\d+)개$/,(_,a,b)=>a+' Vision tasks · '+b+' site submission tasks'],
    [/^(초안|최종본) · 개정 (\d+)$/,(_,m,n)=>entries[m]+' · Revision '+n],
    [/^현장 담당자 제출 · (\d+)차$/,(_,n)=>'Site submission · Attempt '+n],
    [/^최근 제출 사진 · (\d+)차$/,(_,n)=>'Latest evidence · Attempt '+n],
    [/^현장 담당자 보고 · 진행률 (.+)%$/,(_,n)=>'Site report · '+n+'% progress'],
    [/^계획 (.+)$/,(_,d)=>'Planned '+d],
  ];
  entries['진행 중인 매장']='Active stores';
  entries['검토할 작업(전체매장)']='Tasks to review (all stores)';
  entries['변경 요청 작업']='Change request tasks';
  function translate(text,lang='en'){
    if(lang!=='en')return text;
    const trimmed=text.trim();let value=entries[trimmed];
    if(value===undefined)for(const [pattern,replace] of patterns)if(pattern.test(trimmed)){value=trimmed.replace(pattern,replace);break}
    if(value===undefined&&trimmed.includes(' / 저장된 PDF: ')){
      const [state,pdf]=trimmed.split(' / 저장된 PDF: ');value=translate(state,lang)+' / Saved PDF: '+translate(pdf,lang);
    }
    if(value===undefined&&trimmed.includes(' · '))value=trimmed.split(' · ').map(part=>translate(part,lang)).join(' · ');
    return value===undefined?text:text.replace(trimmed,value);
  }
  if(typeof module!=='undefined'){module.exports={translate,entries};return}
  const key='aloha-language-v1',originals=new WeakMap(),attributes=new WeakMap();
  let lang='ko';try{lang=localStorage.getItem(key)==='en'?'en':'ko'}catch{}
  const ignore='script,style,textarea,input,[contenteditable=true],[data-no-translate],.task-name,.task-copy .task-name,.report-text p,.native-history p,.task-timeline p,.history-events p,.field-rejection p,.field-handoff p,.review-return p,.detail-head h2,.task-panel-heading h3,.report-mini b';
  function apply(){
    document.documentElement.lang=lang;
    const walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let node;
    while(node=walker.nextNode()){
      if(node.parentElement?.closest(ignore))continue;
      const current=node.nodeValue,old=originals.get(node),source=old&&current===old.rendered?old.source:current;
      const rendered=translate(source,lang);originals.set(node,{source,rendered});if(current!==rendered)node.nodeValue=rendered;
    }
    document.querySelectorAll('[title],[aria-label],[placeholder],[alt]').forEach(el=>{
      if(el.closest('[data-no-translate]'))return;
      const record=attributes.get(el)||{};
      for(const attr of ['title','aria-label','placeholder','alt'])if(el.hasAttribute(attr)){
        const current=el.getAttribute(attr),old=record[attr],source=old&&current===old.rendered?old.source:current,rendered=translate(source,lang);
        record[attr]={source,rendered};if(current!==rendered)el.setAttribute(attr,rendered);
      }attributes.set(el,record);
    });
  }
  const footer=document.querySelector('.side-footer'),header=document.querySelector('.field-header'),host=footer||header;
  let control;
  function syncControl(){
    if(!control)return;
    const label=control.querySelector('.language-label'),value=lang==='en'?'Language':'언어 설정';
    if(label.textContent!==value)label.textContent=value;
    control.querySelectorAll('[data-language]').forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.language===lang)));
  }
  function setLanguage(value){
    lang=value==='en'?'en':'ko';try{localStorage.setItem(key,lang)}catch{}
    syncControl();apply();document.dispatchEvent(new CustomEvent('aloha:language-changed',{detail:lang}));
  }
  if(host){
    control=document.createElement('details');control.className='language-menu';control.dataset.noTranslate='true';
    control.innerHTML='<summary><span class="language-label"></span><svg viewBox="0 0 12 12" width="10" height="10" fill="none" stroke="currentColor" stroke-width="1.2" aria-hidden="true"><path d="m3 4.5 3 3 3-3"/></svg></summary><div class="language-options" role="group" aria-label="Language / 언어"><button type="button" data-language="ko" lang="ko">한국어</button><button type="button" data-language="en" lang="en">English</button></div>';
    if(footer)footer.append(control);else header.insertBefore(control,header.querySelector('a:not(.field-brand)'));
    const summary=control.querySelector('summary');
    control.querySelectorAll('[data-language]').forEach(button=>button.onclick=()=>{setLanguage(button.dataset.language);control.open=false;summary.focus()});
    control.addEventListener('keydown',event=>{if(event.key==='Escape'&&control.open){control.open=false;summary.focus();event.stopPropagation()}});
    document.addEventListener('pointerdown',event=>{if(control.open&&!control.contains(event.target))control.open=false});
    syncControl();
  }
  let scheduled=false;
  const observer=new MutationObserver(()=>{if(scheduled)return;scheduled=true;requestAnimationFrame(()=>{scheduled=false;apply()})});
  observer.observe(document.body,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:['title','aria-label','placeholder','alt']});
  root.AlohaI18n={translate,setLanguage,locale:()=>lang==='en'?'en-US':'ko-KR'};
  apply();
})(typeof window==='undefined'?globalThis:window);
