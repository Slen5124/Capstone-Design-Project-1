"""Escaped signup/status HTML and the HQ approval workspace."""
from pathlib import Path
from html import escape
from portal_auth import _login_layout


def signup_page(*, csrf, message='', sites=()):
    def field(name, ko, en, kind='text', required=True, maximum=200):
        extra = ' required' if required else ''
        if kind=='password':extra+=' minlength="10"'
        auto = 'new-password' if kind=='password' else 'username' if name=='username' else 'email' if name=='email' else 'off'
        return f'<label class="field"><span class="label-line"><span data-ko="{ko}" data-en="{en}">{ko}</span></span><input name="{name}" id="{name}" type="{kind}" maxlength="{maximum}" autocomplete="{auto}"{extra}></label>'
    form = f'<form id="sign-up" method="post" action="/signup"><input type="hidden" name="csrf" value="{escape(csrf,quote=True)}"><p class="notice" role="alert">{escape(message)}</p><div class="signup-grid">'
    form += field('display_name','이름','Full name',maximum=100)+field('username','아이디','Username',maximum=48)
    form += field('email','이메일','Email','email',maximum=254)+field('company','회사 · 소속 (선택)','Company (optional)',required=False)
    form += '<div class="wide"><label class="field"><span class="label-line" data-ko="신청 역할" data-en="Requested role">신청 역할</span><select name="requested_role" id="requested_role" required><option value="" data-ko="역할을 선택하세요" data-en="Choose a role">역할을 선택하세요</option><option value="field" data-ko="현장관리자" data-en="Site manager">현장관리자</option><option value="hq" data-ko="중앙관리자" data-en="Central administrator">중앙관리자</option></select></label></div>'
    form += '<div class="wide" id="requested-site-field"><label class="field"><span class="label-line" data-ko="담당 현장 · 지역" data-en="Site / Region">담당 현장 · 지역</span><select name="requested_site" id="requested_site"><option value="" data-ko="담당 현장을 선택하세요" data-en="Choose your site">담당 현장을 선택하세요</option>'+''.join('<option value="'+escape(s['code'],quote=True)+'">'+escape(s['name'])+'</option>' for s in sites)+'</select></label></div>'
    form += field('password','비밀번호 (10자 이상)','Password (10+ characters)','password',maximum=128)+field('password_confirm','비밀번호 확인','Confirm password','password',maximum=128)
    form += '</div><p class="signup-note" data-ko="현장과 권한은 본사 담당자가 확인 후 배정합니다. 이메일 인증·자동 메일 발송은 제공하지 않습니다." data-en="HQ assigns your site and role after review. Email verification and automatic emails are not provided.">현장과 권한은 본사 담당자가 확인 후 배정합니다. 이메일 인증·자동 메일 발송은 제공하지 않습니다.</p><button class="submit" type="submit"><span data-ko="가입 승인 신청" data-en="Request account approval">가입 승인 신청</span><span aria-hidden="true">→</span></button></form><p class="join-link"><span data-ko="이미 계정이 있나요?" data-en="Already have an account?">이미 계정이 있나요?</span> <a href="/login" data-ko="로그인" data-en="Sign in">로그인</a></p>'
    form += '<script>(()=>{const role=document.getElementById("requested_role"),site=document.getElementById("requested_site"),field=document.getElementById("requested-site-field");function sync(){const needed=role.value==="field";field.hidden=!needed;site.disabled=!needed;site.required=needed;if(!needed)site.value=""}role.addEventListener("change",sync);window.addEventListener("pageshow",sync);sync()})();</script>'
    return _login_layout(form,'함께할 준비가 됐나요?','Join your workspace.',
        '가입 신청 후 본사 승인을 받아 업무를 시작하세요.','Submit your request. Start work after HQ approval.',page_title='회원가입 · Request account').replace('<body>','<body class="signup-page">').replace('</head>','<style>.signup-grid select{width:100%;height:50px;padding:0 13px;border:1px solid #d9dfd1;border-radius:6px;background:#fff;color:#203328}.signup-grid [hidden]{display:none!important}</style></head>')


def status_page(account, csrf):
    status = account.get('status','approved')
    title,english = {'pending':('본사 승인을 기다리고 있어요.','Awaiting HQ approval.'),
        'rejected':('가입 신청이 거절됐어요.','Your request was declined.'),
        'approved':('가입이 승인됐어요.','Your account is approved.')}[status]
    badge = {'pending':'승인 대기','rejected':'거절','approved':'승인 완료'}[status]
    badge_en={'pending':'Pending','rejected':'Declined','approved':'Approved'}[status]
    form = '<div class="status-card"><span class="status-pill '+status+'" data-ko="'+badge+'" data-en="'+badge_en+'">'+badge+'</span><strong>'+escape(account['display_name'])+'</strong><span>@'+escape(account['username'])+'</span>'
    requested_role=account.get('requested_role')
    role_ko,role_en={'field':('현장관리자','Site manager'),'hq':('중앙관리자','Central administrator')}.get(requested_role,('미기재 (기존 신청)','Not specified (legacy request)'))
    requested_site=account['requested_site'].replace('-',' ').title() if requested_role=='field' else account['requested_site']
    form += '<dl><dt data-ko="신청 역할" data-en="Requested role">신청 역할</dt><dd data-ko="'+role_ko+'" data-en="'+role_en+'">'+role_ko+'</dd><dt data-ko="신청 현장 · 지역" data-en="Requested site / Region">신청 현장 · 지역</dt><dd>'+escape(requested_site or '—')+'</dd><dt data-ko="이메일" data-en="Email">이메일</dt><dd>'+escape(account['email'] or '—')+'</dd></dl>'
    if account.get('decision_reason'):form+='<div class="decision-reason"><b data-ko="본사 안내" data-en="HQ message">본사 안내</b><p>'+escape(account['decision_reason'])+'</p></div>'
    if status=='approved' and account.get('assigned_site_name'):
        role_ko,role_en=('현장관리자','Site manager') if account['role']=='field' else ('중앙관리자','Central administrator')
        form+='<p><span data-ko="배정 현장" data-en="Assigned site">배정 현장</span>: '+escape(account['assigned_site_name'])+' · <span data-ko="'+role_ko+'" data-en="'+role_en+'">'+role_ko+'</span></p>'
    form+='</div>'
    if status=='pending':form+='<a class="submit" href="/account-status"><span data-ko="승인 상태 새로고침" data-en="Refresh approval status">승인 상태 새로고침</span><span aria-hidden="true">↻</span></a>'
    form+=f'<form method="post" action="/logout"><input type="hidden" name="csrf" value="{escape(csrf,quote=True)}"><button class="submit '+('' if status=='approved' else 'logout')+'" type="submit" data-ko="다시 로그인" data-en="Sign in again">다시 로그인</button></form>'
    intro = '승인 전에는 현장 자료에 접근할 수 없습니다. 이 화면에서 결과를 확인하세요.' if status!='approved' else '새로 로그인하면 배정된 현장과 권한으로 업무 화면을 열 수 있습니다.'
    en = 'Site data is unavailable until approval. Check the result here.' if status!='approved' else 'Sign in again to access your assigned site and role.'
    return _login_layout(form,title,english,intro,en,page_title='가입 상태 · Account status')


def approval_page():
    return Path(__file__).with_name('account-requests.html').read_text(encoding='utf-8')
