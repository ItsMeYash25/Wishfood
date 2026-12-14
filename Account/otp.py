"""Passwordless sign-in: a single-use code emailed to the customer. Codes expire, limit guesses, and
sending is rate limited per address so the form can't be used to flood an inbox."""
import logging
import re
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import User
from django.core.mail import send_mail
from django.utils import timezone
from django.utils.crypto import constant_time_compare

from .models import User_otp

logger = logging.getLogger(__name__)

OTP_TTL = timedelta(minutes=10)
MAX_ATTEMPTS = 5
RESEND_AFTER = timedelta(seconds=60)
MAX_CODES_PER_HOUR = 5


def normalize(email):
    return (email or '').strip().lower()


def wait_before_sending(email):
    """Seconds to wait before another code may be sent to this address (0 = send now)."""
    recent = User_otp.objects.filter(email=email, time_st__gte=timezone.now() - timedelta(hours=1)).order_by('-time_st')
    if recent.count() >= MAX_CODES_PER_HOUR:
        oldest = recent.last().time_st
        return int((oldest + timedelta(hours=1) - timezone.now()).total_seconds()) + 1
    latest = recent.first()
    if latest and timezone.now() - latest.time_st < RESEND_AFTER:
        return int((latest.time_st + RESEND_AFTER - timezone.now()).total_seconds()) + 1
    return 0


def issue(email):
    """Send a fresh code (older unused codes stop working). Returns False if the email could not be sent."""
    User_otp.objects.filter(time_st__lt=timezone.now() - timedelta(days=1)).delete()  # nothing needs codes older than a day
    User_otp.objects.filter(email=email, attempts__lt=MAX_ATTEMPTS).update(attempts=MAX_ATTEMPTS)  # retire old codes, keep them for rate limiting
    code = f'{secrets.randbelow(900000) + 100000}'
    User_otp.objects.create(email=email, otp=code)
    try:
        send_mail(
            f"Your Wishfood sign-in code: {code}",
            f"Your Wishfood sign-in code is {code}\n\nIt expires in {int(OTP_TTL.total_seconds() // 60)} minutes. "
            f"If you didn't try to sign in, you can ignore this email.",
            settings.DEFAULT_FROM_EMAIL,
            [email],
            fail_silently=False,
        )
    except Exception:
        logger.exception('Could not send sign-in code')
        return False
    return True


def verify(email, code):
    """Returns (user, error message, can_retry). On success the user exists, is active and the code is used up."""
    record = User_otp.objects.filter(email=email).order_by('-time_st', '-id').first()
    if record is None:
        return None, "No sign-in code found. Please request a new one.", False
    if timezone.now() - record.time_st > OTP_TTL or record.attempts >= MAX_ATTEMPTS:
        return None, "This code has expired. Please request a new one.", False

    record.attempts += 1
    record.save(update_fields=['attempts'])
    if not constant_time_compare((code or '').strip(), record.otp):
        left = MAX_ATTEMPTS - record.attempts
        if not left:
            return None, "Too many wrong attempts. Please request a new code.", False
        return None, f"That code isn't right. {left} attempt{'s' if left != 1 else ''} left.", True

    record.attempts = MAX_ATTEMPTS  # single use
    record.save(update_fields=['attempts'])
    return user_for_email(email), None, False


def user_for_email(email, first_name='', last_name=''):
    """The account for this (verified) email, created on first sign-in. Accounts have no password."""
    user = User.objects.filter(email__iexact=email).order_by('id').first()
    if user is None:
        user = User(username=_unique_username(email), email=email, first_name=first_name[:150], last_name=last_name[:150])
        user.set_unusable_password()
        user.save()  # Account.signals creates the Customer
        if first_name:
            user.customer.name = f'{first_name} {last_name}'.strip()
            user.customer.save(update_fields=['name'])
    elif not user.is_active:
        user.is_active = True  # accounts from the old sign-up flow that were never verified
        user.save(update_fields=['is_active'])
    return user


def _unique_username(email):
    base = re.sub(r'[^\w.+-]', '', email.split('@')[0])[:140] or 'customer'
    username, n = base, 1
    while User.objects.filter(username__iexact=username).exists():
        n += 1
        username = f'{base}{n}'
    return username
