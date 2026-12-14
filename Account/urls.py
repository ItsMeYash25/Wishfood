from django.urls import path
from .views import GoogleCallback, GoogleLogin, Login, LoginResend, LoginVerify, Logout, Signup

urlpatterns = [
    path('login', Login, name="login"),
    path('login/code', LoginVerify, name="login_verify"),
    path('login/resend', LoginResend, name="login_resend"),
    path('google', GoogleLogin, name="google_login"),
    path('google/callback', GoogleCallback, name="google_callback"),
    path('signup', Signup, name="signup"),
    path('logout', Logout, name="logout"),
]
