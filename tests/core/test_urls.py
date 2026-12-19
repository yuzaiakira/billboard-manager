from io import BytesIO
from urllib.parse import quote

from django.conf import settings
from django.core.handlers.wsgi import WSGIHandler, get_script_name
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import get_script_prefix, reverse, set_script_prefix

from tests.helpers import make_admin, make_billboard


def _wsgi_path_info(path):
    """WSGI PATH_INFO is latin-1; encode UTF-8 slug bytes when needed."""
    try:
        path.encode('latin-1')
        return path
    except UnicodeEncodeError:
        return path.encode('utf-8').decode('latin-1')


def _wsgi_get(path, cookie=None):
    """Issue a GET through WSGIHandler so FORCE_SCRIPT_NAME is applied."""
    handler = WSGIHandler()
    captured = {}
    previous_prefix = get_script_prefix()

    def start_response(status, headers, exc_info=None):
        captured['status'] = status

    environ = {
        'REQUEST_METHOD': 'GET',
        'PATH_INFO': _wsgi_path_info(path),
        'SCRIPT_NAME': '',
        'QUERY_STRING': '',
        'SERVER_NAME': 'testserver',
        'SERVER_PORT': '80',
        'SERVER_PROTOCOL': 'HTTP/1.1',
        'wsgi.version': (1, 0),
        'wsgi.url_scheme': 'http',
        'wsgi.input': BytesIO(b''),
        'wsgi.errors': BytesIO(),
        'wsgi.multithread': False,
        'wsgi.multiprocess': False,
        'wsgi.run_once': False,
    }
    if cookie:
        environ['HTTP_COOKIE'] = cookie
    try:
        body = b''.join(handler(environ, start_response))
    finally:
        set_script_prefix(previous_prefix)
    return captured.get('status', ''), body.decode()


class CoreUrlTests(SimpleTestCase):
    def test_named_urls_resolve(self):
        self.assertEqual(reverse('home'), '/')
        self.assertEqual(reverse('login'), '/account/login/')
        self.assertEqual(reverse('billboard-list'), '/billboards')
        self.assertEqual(reverse('add-to-list', args=[1]), '/add-to-list/1')
        self.assertEqual(reverse('WatchList'), '/account/list/')

    def test_auth_user_model(self):
        self.assertEqual(settings.AUTH_USER_MODEL, 'account.UserModel')

    def test_force_script_name_unset_without_subdirectory(self):
        self.assertFalse(settings.BASE_SITE_URL)
        self.assertIsNone(settings.FORCE_SCRIPT_NAME)


class ScriptNamePrefixTests(SimpleTestCase):
    def _unicode_environ(self):
        slug = 'بیلبورد-قدیمی'
        path_info = ('/' + slug).encode('utf-8').decode('latin-1')
        return {
            'SCRIPT_URL': '/billboard/' + quote(slug),
            'PATH_INFO': path_info,
            'SCRIPT_NAME': '',
        }

    def test_unicode_script_url_breaks_prefix_without_force(self):
        script_name = get_script_name(self._unicode_environ())
        self.assertNotEqual(script_name, '/billboard')

    def test_ascii_script_url_keeps_prefix_without_force(self):
        script_name = get_script_name({
            'SCRIPT_URL': '/billboard/799',
            'PATH_INFO': '/799',
            'SCRIPT_NAME': '',
        })
        self.assertEqual(script_name, '/billboard')

    @override_settings(FORCE_SCRIPT_NAME='/billboard')
    def test_force_script_name_keeps_prefix_on_unicode_path(self):
        self.assertEqual(get_script_name(self._unicode_environ()), '/billboard')


@override_settings(FORCE_SCRIPT_NAME='/billboard')
class SubdirectoryUrlPrefixTests(TestCase):
    def setUp(self):
        self.admin = make_admin(username='prefix_admin', password='pass12345')
        self.billboard = make_billboard(
            name='بیلبورد قدیمی',
            slug='بیلبورد-قدیمی-اسلاگ',
        )

    def test_public_links_keep_subdirectory_prefix(self):
        status, html = _wsgi_get('/')
        self.assertTrue(status.startswith('200'))
        self.assertIn('href="/billboard/"', html)
        self.assertIn('href="/billboard/billboards"', html)

    def test_unicode_billboard_edit_link_keeps_subdirectory_prefix(self):
        self.client.force_login(self.admin)
        session_cookie = self.client.cookies[settings.SESSION_COOKIE_NAME]
        status, html = _wsgi_get(
            self.billboard.get_absolute_url(),
            cookie='{}={}'.format(settings.SESSION_COOKIE_NAME, session_cookie.value),
        )
        self.assertTrue(status.startswith('200'))
        expected = '/billboard/admin/billboard/billboardmodel/{}/change/'.format(
            self.billboard.pk
        )
        self.assertIn('href="{}"'.format(expected), html)
        self.assertIn('href="/billboard/admin/"', html)

    @override_settings(DEBUG=False)
    def test_404_links_keep_subdirectory_prefix(self):
        status, html = _wsgi_get('/صفحه-ناموجود-xyz/')
        self.assertTrue(status.startswith('404'))
        self.assertIn('href="/billboard/"', html)
        self.assertIn('href="/billboard/billboards"', html)
