import datetime

from django import forms
from django.utils import timezone

from .models.tablereserve import TableReserve

OPENING, CLOSING = datetime.time(9, 0), datetime.time(22, 0)
MAX_PARTY = 6


class TableReserveForm(forms.ModelForm):
    class Meta:
        model = TableReserve
        fields = ['date', 'time', 'member']

    def clean_date(self):
        date = self.cleaned_data['date']
        if date < timezone.localdate():
            raise forms.ValidationError("Please choose today or a future date.")
        if date > timezone.localdate() + datetime.timedelta(days=60):
            raise forms.ValidationError("Reservations open at most 60 days ahead.")
        return date

    def clean_time(self):
        time = self.cleaned_data['time']
        if not OPENING <= time <= CLOSING:
            raise forms.ValidationError("We take reservations between 09:00 and 22:00.")
        return time

    def clean_member(self):
        member = self.cleaned_data['member']
        if not 1 <= member <= MAX_PARTY:
            raise forms.ValidationError(f"Party size must be between 1 and {MAX_PARTY}.")
        return member

    def clean(self):
        cleaned = super().clean()
        date, time = cleaned.get('date'), cleaned.get('time')
        if date and time and timezone.make_aware(datetime.datetime.combine(date, time)) < timezone.now():
            raise forms.ValidationError("That time has already passed.")
        return cleaned
