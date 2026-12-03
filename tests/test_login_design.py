from html.parser import HTMLParser
from test_portal_auth import portal_auth


class Document(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.tags = []
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


def test_login_form_is_semantic_self_contained_and_escapes_errors():
    source = portal_auth.login_form(message='<script>alert("bad")</script>')
    doc = Document(source)
    assert not any(t in {'img', 'link'} and a.get('src', a.get('href', '')).startswith('http') for t, a in doc.tags)
    assert '<script>alert(' not in source
    assert '&lt;script&gt;' in source
    forms = [a for t, a in doc.tags if t == 'form']
    assert forms == [{'id': 'sign-in', 'method': 'post', 'action': '/login'}]
    fields = {a['name']: a for t, a in doc.tags if t == 'input'}
    assert set(fields) == {'username', 'password'}
    assert fields['password']['type'] == 'password'
    assert fields['username']['autocomplete'] == 'username'
    assert fields['password']['autocomplete'] == 'current-password'
    assert '{{' not in source
    assert 'prefers-reduced-motion' in source


def test_account_view_preserves_post_logout_csrf_and_escapes_identity():
    source = portal_auth.account_page(username='<unsafe>', role='field', csrf='csrf-fixture',
        continue_url='/fe/02-field-submission.html?mode=aws&site=brea')
    assert '&lt;unsafe&gt;' in source and '<unsafe>' not in source
    doc = Document(source)
    assert any(t == 'form' and a.get('action') == '/logout' and a.get('method') == 'post' for t, a in doc.tags)
    assert any(t == 'input' and a.get('type') == 'hidden' and a.get('name') == 'csrf' and a.get('value') == 'csrf-fixture' for t, a in doc.tags)
    assert not any(t == 'input' and a.get('type') == 'password' for t, a in doc.tags)
    assert '{{' not in source
