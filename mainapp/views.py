from django.shortcuts import render, redirect
from django.contrib import messages

from .forms import UserRegistrationForm


def index(request):
    return render(request, 'mainapp/base.html')


def redirect_fan_resurslari(request):
    """Eski 'kitoblar' menyusi o'rniga yangi 'fan resurslari' sahifasiga yo'naltiradi."""
    return redirect('testsapp:subject_resources_by_grade', grade=1)


def redirect_uyga_vazifa(request):
    """Eski 'tests' menyusi o'rniga yangi 'uyga vazifa' ro'yxatiga yo'naltiradi."""
    return redirect('testsapp:homework_list')


def register(request):
    if request.method == 'POST':
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            new_user = form.save(commit=False)
            new_user.set_password(form.cleaned_data['password'])
            new_user.role = 'student'
            first = (form.cleaned_data.get('first_name') or '').strip()
            last = (form.cleaned_data.get('last_name') or '').strip()
            new_user.full_name = f'{first} {last}'.strip() or new_user.username
            new_user.save()
            messages.success(request, 'Akkountingiz muvaffaqiyatli yaratildi! Endi tizimga kiring.')
            return redirect('login')
    else:
        form = UserRegistrationForm()
    return render(request, 'registration/register.html', {'form': form})
