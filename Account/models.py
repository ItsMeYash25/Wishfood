from django.db import models
from django.contrib.auth.models import User

# Create your models here.
class Customer(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, null=True, blank=True)
    name = models.CharField(max_length=200, null=True)
    email = models.CharField(max_length=100, null=True)
    # Google's stable account id ("sub"), set the first time the customer signs in with Google
    google_sub = models.CharField(max_length=255, unique=True, null=True, blank=True)

    def __str__(self):
        return self.name or str(self.user)


class User_otp(models.Model):
    """A one-time sign-in code sent to an email address (the account is created on first verification)."""
    email = models.EmailField(db_index=True, default='')
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)
    time_st = models.DateTimeField(auto_now_add=True)
    otp = models.CharField(max_length=6)
    attempts = models.PositiveSmallIntegerField(default=0)
