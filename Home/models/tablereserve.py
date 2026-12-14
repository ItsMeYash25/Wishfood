from django.contrib.auth.models import User
from django.db import models

class TableReserve(models.Model):
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    date = models.DateField()
    time = models.TimeField()
    member = models.PositiveSmallIntegerField(verbose_name='party size')
    created_at = models.DateTimeField(auto_now_add=True, null=True)

    class Meta:
        ordering = ['-date', '-time']

    def __str__(self):
        return f"{self.user or 'guest'} - {self.date} {self.time:%H:%M} ({self.member})"
