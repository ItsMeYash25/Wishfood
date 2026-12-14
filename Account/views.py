"""Sign-in: Google, or a one-time code sent by email. There are no passwords; the first successful sign-in
creates the account."""
import logging

from authlib.integrations.base_client.errors import OAuthError
from django.contrib import messages
from django.contrib.auth import login, logout
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from Account.models import Customer
from . import google, otp

logger = logging.getLogger(__name__)
BACKEND = 'django.contrib.auth.backends.ModelBackend'


def _safe_next(request, url):
    if url and url_has_allowed_host_and_scheme(url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return url
    return '/'


def _finish(request, user):
    next_url = _safe_next(request, request.session.pop('login_next', ''))
    request.session.pop('otp_email', None)
    login(request, user, backend=BACKEND)  # also rotates the session key
    messages.success(request, f"Welcome{' back' if user.last_login else ''}, {user.first_name or user.username}!")
    return redirect(next_url)


def Login(request):
    """Step 1: choose Google or enter an email address to receive a code."""
    if request.user.is_authenticated:
        return redirect('/')
    if request.GET.get('next'):
        request.session['login_next'] = request.GET['next']

    email = ''
    if request.method == 'POST':
        email = otp.normalize(request.POST.get('email'))
        try:
            validate_email(email)
        except ValidationError:
            messages.warning(request, 'Please enter a valid email address.')
            return render(request, 'login.html', {'email': email, 'google': google.enabled()})

        wait = otp.wait_before_sending(email)
        if wait and request.session.get('otp_email') != email:
            messages.warning(request, f'Please wait {wait} seconds before requesting another code.')
            return render(request, 'login.html', {'email': email, 'google': google.enabled()})
        if not wait and not otp.issue(email):
            messages.warning(request, "We couldn't send the email right now. Please try again in a few minutes.")
            return render(request, 'login.html', {'email': email, 'google': google.enabled()})
        request.session['otp_email'] = email
        return redirect('login_verify')
    return render(request, 'login.html', {'email': email, 'google': google.enabled()})


def LoginVerify(request):
    """Step 2: enter the code. The same message shows whether or not the email already has an account."""
    email = request.session.get('otp_email')
    if not email:
        return redirect('login')
    if request.method == 'POST':
        user, error, can_retry = otp.verify(email, request.POST.get('otp'))
        if user:
            return _finish(request, user)
        messages.warning(request, error)
        if not can_retry:
            return redirect('login_verify')
    return render(request, 'login_verify.html', {'email': email, 'resend_in': otp.wait_before_sending(email)})


@require_POST
def LoginResend(request):
    email = request.session.get('otp_email')
    if not email:
        return redirect('login')
    wait = otp.wait_before_sending(email)
    if wait:
        messages.warning(request, f'Please wait {wait} seconds before requesting another code.')
    elif otp.issue(email):
        messages.success(request, f'We sent a new code to {email}.')
    else:
        messages.warning(request, "We couldn't send the email right now. Please try again in a few minutes.")
    return redirect('login_verify')


def GoogleLogin(request):
    if not google.enabled():
        messages.warning(request, 'Google sign-in is not set up yet.')
        return redirect('login')
    if request.GET.get('next'):
        request.session['login_next'] = request.GET['next']
    return google.oauth.google.authorize_redirect(request, request.build_absolute_uri(reverse('google_callback')))


def GoogleCallback(request):
    if not google.enabled():
        return redirect('login')
    try:
        token = google.oauth.google.authorize_access_token(request)  # checks state, nonce and the ID token
    except OAuthError as exc:
        logger.warning('Google sign-in failed: %s', exc)
        messages.warning(request, 'Google sign-in was cancelled or failed. Please try again.')
        return redirect('login')

    info = token.get('userinfo') or {}
    if not info.get('sub') or not info.get('email') or not info.get('email_verified'):
        messages.warning(request, 'Your Google account needs a verified email address to sign in.')
        return redirect('login')

    customer = Customer.objects.select_related('user').filter(google_sub=info['sub']).first()
    if customer and customer.user:
        user = customer.user
    else:
        # First Google sign-in: reuse the account with this (verified) email, or create one
        user = otp.user_for_email(otp.normalize(info['email']), info.get('given_name', ''), info.get('family_name', ''))
        Customer.objects.filter(user=user).update(google_sub=info['sub'])
    if not user.is_active:
        user.is_active = True
        user.save(update_fields=['is_active'])
    return _finish(request, user)


def Signup(request):
    # Accounts are created on first sign-in; keep the old URL working
    return redirect('login')


def Logout(request):
    logout(request)
    return redirect("/")
