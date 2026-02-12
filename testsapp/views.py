import os
from django.shortcuts import render, get_object_or_404, redirect
from django.urls import reverse
from django.contrib.auth.decorators import login_required
from django.utils import timezone
from django.contrib import messages
from django.http import FileResponse, Http404, HttpResponse
from io import BytesIO
import openpyxl
from django.views.decorators.http import require_http_methods, require_POST
from django import forms

from .utils import parse_excel_to_homework, validate_excel_format
from django.db.models import Max
from .models import (
    User,
    Subject,
    SubjectResource,
    Homework,
    HomeworkQuestion,
    HomeworkAnswer,
    HomeworkSubmission,
    HomeworkAnswerSubmission,
    ControlWork,
    ControlWorkQuestion,
    ControlWorkSubmission,
    ControlWorkAnswerSubmission,
    StudentProfile,
    SchoolClass,
    QuestionTask,
    QuestionTaskSubmission,
)


def _get_or_create_student_profile(user):
    """
    O'quvchi user uchun StudentProfile avtomatik yaratib beradi.
    """
    profile, created = StudentProfile.objects.get_or_create(user=user)
    return profile, created


@login_required
def dashboard(request):
    """Asosiy dashboard - rolga qarab turlicha."""
    user = request.user

    # SUPERUSER / ADMIN ROLI
    if getattr(user, "is_superuser", False) or user.role == "admin":
        teachers_count = User.objects.filter(role='teacher').count()
        students_count = User.objects.filter(role='student').count()
        subjects_count = Subject.objects.count()
        classes_count = SchoolClass.objects.count()
        return render(request, 'testsapp/admin_dashboard.html', {
            'teachers_count': teachers_count,
            'students_count': students_count,
            'subjects_count': subjects_count,
            'classes_count': classes_count,
        })

    # O'QITUVCHI
    if user.role == 'teacher':
        subjects = Subject.objects.filter(teacher=user)
        classes = SchoolClass.objects.filter(
            subjects__teacher=user
        ).distinct()

        students_qs = StudentProfile.objects.filter(
            school_class__in=classes
        ).select_related('user', 'school_class')

        classes_info = []
        for c in classes:
            cls_students = [sp for sp in students_qs if sp.school_class_id == c.id]
            classes_info.append({
                'class': c,
                'students': cls_students,
                'students_count': len(cls_students),
            })

        homeworks = Homework.objects.filter(created_by=user).order_by('-created_at')[:5]
        control_works = ControlWork.objects.filter(created_by=user).order_by('-created_at')[:5]

        return render(request, 'testsapp/teacher_dashboard.html', {
            'subjects': subjects,
            'classes_info': classes_info,
            'homeworks': homeworks,
            'control_works': control_works,
        })

    # O'QUVCHI
    if user.role == 'student':
        profile, created = _get_or_create_student_profile(user)
        if created:
            messages.info(request, "Profil avtomatik yaratildi. Endi admin sizga sinf biriktirishi kerak.")

        student_class = profile.school_class
        if not student_class:
            messages.warning(request, "Sizga sinf biriktirilmagan! Admin paneldan sinfni biriktiring.")
            return render(request, 'testsapp/student_dashboard.html', {
                'subjects': [],
                'resources': [],
                'homeworks': [],
                'control_works': [],
                'student_class': None,
            })

        subjects = Subject.objects.filter(classes=student_class)
        resources = SubjectResource.objects.filter(
            subject__in=subjects,
            school_class=student_class
        ).order_by('-created_at')

        now = timezone.now()
        homeworks = Homework.objects.filter(
            subject__in=subjects,
            school_class=student_class,
            start_time__lte=now,
            deadline__gte=now,
        ).order_by('-created_at')

        control_works = ControlWork.objects.filter(
            subject__in=subjects,
            school_class=student_class
        ).order_by('-created_at')

        return render(request, 'testsapp/student_dashboard.html', {
            'subjects': subjects,
            'resources': resources,
            'homeworks': homeworks,
            'control_works': control_works,
            'student_class': student_class,
        })

    messages.error(request, "Sizning rolingiz belgilanmagan. Admin paneldan user.role ni to'g'rilang.")
    return redirect('index')


# ==================== FAN RESURSLARI (KITOBLAR) ====================


@login_required
def subject_resources_by_grade(request, grade: int):
    """Fan resurslari: o'quvchi faqat o'z sinfini, o'qituvchi faqat biriktirilgan sinflarini ko'radi."""
    if not (1 <= grade <= 11):
        raise Http404("Noto'g'ri sinf raqami")

    user = request.user
    allowed_grades = None  # None = barcha 1-11 (admin), list = faqat shu sinflar

    if user.role == 'student':
        profile, _ = _get_or_create_student_profile(user)
        student_class = profile.school_class
        if not student_class:
            messages.warning(request, "Sizga sinf biriktirilmagan! Admin paneldan sinfni biriktiring.")
            return render(request, 'testsapp/subject_resources.html', {
                'grade': None,
                'school_class': None,
                'subjects': [],
                'resources': [],
                'allowed_grades': [],
            })
        # O'quvchi faqat o'z sinfini ko'radi – boshqa sinf URLiga kirsa, o'z sinfiga yo'naltirish
        if grade != student_class.level:
            return redirect('testsapp:subject_resources_by_grade', grade=student_class.level)
        school_class = student_class
        allowed_grades = [student_class.level]
        subjects = Subject.objects.filter(classes=school_class)
        resources = SubjectResource.objects.filter(
            subject__in=subjects,
            school_class=school_class
        ).select_related('subject').order_by('-created_at')

    elif user.role == 'teacher':
        teacher_classes = SchoolClass.objects.filter(
            subjects__teacher=user
        ).distinct().order_by('level')
        teacher_levels = [c.level for c in teacher_classes]
        if not teacher_levels:
            messages.warning(request, "Sizga hali sinf biriktirilmagan. Fan va sinf biriktirilgach resurslarni ko'rasiz.")
            return render(request, 'testsapp/subject_resources.html', {
                'grade': None,
                'school_class': None,
                'subjects': [],
                'resources': [],
                'allowed_grades': [],
            })
        # O'qituvchi faqat biriktirilgan sinflarini ko'radi
        if grade not in teacher_levels:
            return redirect('testsapp:subject_resources_by_grade', grade=teacher_levels[0])
        school_class = SchoolClass.objects.get(level=grade)
        allowed_grades = teacher_levels
        subjects = Subject.objects.filter(teacher=user, classes=school_class)
        resources = SubjectResource.objects.filter(
            subject__in=subjects,
            school_class=school_class
        ).select_related('subject').order_by('-created_at')

    else:  # admin / superuser
        allowed_grades = list(range(1, 12))  # 1–11 barcha sinflar
        try:
            school_class = SchoolClass.objects.get(level=grade)
            subjects = Subject.objects.filter(classes=school_class)
            resources = SubjectResource.objects.filter(
                school_class=school_class
            ).select_related('subject').order_by('-created_at')
        except SchoolClass.DoesNotExist:
            # Sinf yo'q bo'lsa, 404 o'rniga bo'sh sahifa va ogohlantirish ko'rsatamiz
            messages.warning(request, "Bu sinf uchun ma'lumot topilmadi.")
            school_class = None
            subjects = Subject.objects.none()
            resources = SubjectResource.objects.none()

    can_manage_resources = bool(
        school_class and (user.role == 'teacher' or user.is_superuser)
    )
    return render(request, 'testsapp/subject_resources.html', {
        'grade': grade,
        'school_class': school_class,
        'subjects': subjects,
        'resources': resources,
        'allowed_grades': allowed_grades,
        'can_manage_resources': can_manage_resources,
    })


@login_required
def download_resource(request, resource_id):
    """Fan resursini yuklab olish. O'quvchi faqat o'z sinfi, o'qituvchi faqat o'z fanlari resurslarini yuklab oladi."""
    resource = get_object_or_404(SubjectResource, id=resource_id)
    user = request.user

    if user.role == 'student':
        profile, _ = _get_or_create_student_profile(user)
        if not profile.school_class or resource.school_class != profile.school_class:
            messages.error(request, "Siz bu faylni yuklab ola olmaysiz!")
            return redirect('testsapp:dashboard')
    elif user.role == 'teacher':
        # O'qituvchi o'z fanidagi resursni yoki teacher bo'lmagan fan resursini yuklab oladi
        if resource.subject.teacher is not None and resource.subject.teacher != user:
            messages.error(request, "Siz bu faylni yuklab ola olmaysiz!")
            return redirect('testsapp:dashboard')

    if not resource.file:
        messages.error(request, "Fayl topilmadi.")
        grade = resource.school_class.level if resource.school_class else 1
        return redirect('testsapp:subject_resources_by_grade', grade=grade)

    try:
        file_handle = resource.file.open('rb')
        filename = os.path.basename(resource.file.name)
        response = FileResponse(file_handle, as_attachment=True, filename=filename)
        return response
    except Exception as e:
        messages.error(request, f"Fayl yuklab olinmadi: {e}")
        grade = resource.school_class.level if resource.school_class else 1
        return redirect('testsapp:subject_resources_by_grade', grade=grade)


class SubjectResourceForm(forms.ModelForm):
    """Fan resursi qo'shish/tahrirlash formasi."""
    class Meta:
        model = SubjectResource
        fields = ('subject', 'title', 'description', 'file')
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Resurs nomi'}),
            'description': forms.Textarea(attrs={'class': 'form-input', 'rows': 3, 'placeholder': 'Tavsif (ixtiyoriy)'}),
            'file': forms.FileInput(attrs={'class': 'form-input'}),
        }

    def __init__(self, *args, **kwargs):
        self.edit_mode = kwargs.pop('edit_mode', False)
        subjects_qs = kwargs.pop('subjects_qs', None)
        super().__init__(*args, **kwargs)
        if subjects_qs is not None:
            self.fields['subject'].queryset = subjects_qs
        if self.edit_mode:
            self.fields['file'].required = False


def _teacher_can_manage_grade(request, grade):
    """O'qituvchi shu sinf uchun resurs boshqara oladimi?"""
    user = request.user
    if user.is_superuser:
        try:
            return True, SchoolClass.objects.get(level=grade)
        except SchoolClass.DoesNotExist:
            return False, None
    if getattr(user, 'role', None) != 'teacher':
        return False, None
    try:
        school_class = SchoolClass.objects.get(level=grade)
        if Subject.objects.filter(teacher=user, classes=school_class).exists():
            return True, school_class
    except SchoolClass.DoesNotExist:
        pass
    return False, None


@login_required
@require_http_methods(["GET", "POST"])
def resource_add(request, grade: int):
    """O'qituvchi faqat o'z biriktirilgan sinfi uchun resurs qo'shadi."""
    can, school_class = _teacher_can_manage_grade(request, grade)
    if not can:
        messages.error(request, "Siz bu sinf uchun resurs qo'sha olmaysiz.")
        return redirect('testsapp:subject_resources_by_grade', grade=grade if (1 <= grade <= 11) else 1)
    subjects = Subject.objects.filter(teacher=request.user, classes=school_class) if not request.user.is_superuser else Subject.objects.filter(classes=school_class)
    if request.method == 'POST':
        form = SubjectResourceForm(request.POST, request.FILES, subjects_qs=subjects)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.school_class = school_class
            obj.save()
            messages.success(request, "Resurs muvaffaqiyatli qo'shildi.")
            return redirect('testsapp:subject_resources_by_grade', grade=grade)
    else:
        form = SubjectResourceForm(subjects_qs=subjects)
    return render(request, 'testsapp/resource_form.html', {
        'form': form,
        'grade': grade,
        'school_class': school_class,
        'is_edit': False,
    })


@login_required
@require_http_methods(["GET", "POST"])
def resource_edit(request, resource_id):
    """O'qituvchi faqat o'z resursini tahrirlaydi."""
    resource = get_object_or_404(SubjectResource, id=resource_id)
    user = request.user
    if not user.is_superuser and (getattr(user, 'role', None) != 'teacher' or resource.subject.teacher != user):
        messages.error(request, "Siz bu resursni tahrirlay olmaysiz.")
        return redirect('testsapp:dashboard')
    subjects = Subject.objects.filter(teacher=user, classes=resource.school_class) if not user.is_superuser else Subject.objects.filter(classes=resource.school_class)
    if request.method == 'POST':
        form = SubjectResourceForm(request.POST, request.FILES, instance=resource, edit_mode=True, subjects_qs=subjects)
        if form.is_valid():
            obj = form.save(commit=False)
            if not form.cleaned_data.get('file') and resource.file:
                obj.file = resource.file  # yangi fayl yuklanmasa eski faylni saqlash
            obj.save()
            messages.success(request, "Resurs muvaffaqiyatli tahrirlandi.")
            return redirect('testsapp:subject_resources_by_grade', grade=resource.school_class.level)
    else:
        form = SubjectResourceForm(instance=resource, edit_mode=True, subjects_qs=subjects)
    return render(request, 'testsapp/resource_form.html', {
        'form': form,
        'grade': resource.school_class.level,
        'school_class': resource.school_class,
        'resource': resource,
        'is_edit': True,
    })


@login_required
@require_POST
def resource_delete(request, resource_id):
    """O'qituvchi faqat o'z resursini o'chiradi."""
    resource = get_object_or_404(SubjectResource, id=resource_id)
    user = request.user
    if not user.is_superuser and (getattr(user, 'role', None) != 'teacher' or resource.subject.teacher != user):
        messages.error(request, "Siz bu resursni o'chira olmaysiz.")
        return redirect('testsapp:dashboard')
    grade = resource.school_class.level
    try:
        resource.file.delete(save=False)
    except Exception:
        pass
    resource.delete()
    messages.success(request, "Resurs o'chirildi.")
    return redirect('testsapp:subject_resources_by_grade', grade=grade)


# ==================== UYGA VAZIFA (QUIZ TESTLAR) ====================


@login_required
def homework_list(request):
    """Uyga vazifalar (quiz testlar) ro'yxati."""
    user = request.user

    classes = None
    selected_class = None
    tasks = []

    if user.role == 'student':
        profile, _ = _get_or_create_student_profile(user)
        student_class = profile.school_class
        if not student_class:
            messages.warning(request, "Sizga sinf biriktirilmagan! Admin paneldan sinfni biriktiring.")
            return render(request, 'testsapp/homework_list.html', {
                'homeworks': [],
                'tasks': [],
            })

        subjects = Subject.objects.filter(classes=student_class)
        homeworks = Homework.objects.filter(
            subject__in=subjects,
            school_class=student_class
        ).select_related('subject', 'school_class', 'created_by').order_by('-created_at')

        for hw in homeworks:
            subs_qs = HomeworkSubmission.objects.filter(homework=hw, student=user)
            hw.attempts_used = subs_qs.count()
            hw.max_attempts_display = hw.max_attempts or 1
            hw.can_attempt_more = hw.attempts_used < hw.max_attempts_display
            hw.is_submitted = hw.attempts_used > 0

        # Faylli topshiriqlar (oldingi "Savollar" sahifasi)
        tasks = QuestionTask.objects.filter(
            school_class=student_class
        ).select_related('subject', 'school_class', 'created_by').order_by('-created_at')
        for t in tasks:
            subs_qs = QuestionTaskSubmission.objects.filter(task=t, student=user)
            t.attempts_used = subs_qs.count()
            t.max_attempts_display = t.max_attempts or 1
            t.can_attempt_more = t.attempts_used < t.max_attempts_display

    elif user.role == 'teacher':
        # O'qituvchiga biriktirilgan sinflar
        classes = SchoolClass.objects.filter(
            subjects__teacher=user
        ).distinct()

        class_id = request.GET.get('class')
        qs = Homework.objects.filter(created_by=user)
        if class_id:
            qs = qs.filter(school_class_id=class_id)
            try:
                selected_class = classes.get(id=class_id)
            except SchoolClass.DoesNotExist:
                selected_class = None

        homeworks = qs.select_related('subject', 'school_class').order_by('-created_at')
        for hw in homeworks:
            hw.submissions_count = hw.submissions.count()

        # O'qituvchi uchun faylli topshiriqlar ro'yxati
        tasks_qs = QuestionTask.objects.filter(created_by=user)
        if class_id:
            tasks_qs = tasks_qs.filter(school_class_id=class_id)
        tasks = tasks_qs.select_related('subject', 'school_class').order_by('-created_at')
        for t in tasks:
            t.submissions_count = t.submissions.values('student').distinct().count()
    else:  # admin
        homeworks = Homework.objects.all().select_related(
            'subject', 'school_class', 'created_by'
        ).order_by('-created_at')
        # Admin uchun barcha faylli topshiriqlar
        tasks = QuestionTask.objects.all().select_related(
            'subject', 'school_class', 'created_by'
        ).order_by('-created_at')
        for t in tasks:
            t.submissions_count = t.submissions.values('student').distinct().count()

    can_manage_homework = bool(
        (user.role == 'teacher' and (classes or selected_class)) or user.is_superuser
    )
    return render(request, 'testsapp/homework_list.html', {
        'homeworks': homeworks,
        'tasks': tasks,
        'classes': classes,
        'selected_class': selected_class,
        'can_manage_homework': can_manage_homework,
    })


class HomeworkForm(forms.ModelForm):
    """Uyga vazifa qo'shish/tahrirlash formasi."""
    class Meta:
        model = Homework
        fields = ('subject', 'title', 'description', 'excel_file', 'start_time', 'deadline', 'max_attempts')
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Uyga vazifa nomi'}),
            'description': forms.Textarea(attrs={'class': 'form-input', 'rows': 3, 'placeholder': 'Tavsif (ixtiyoriy)'}),
            'start_time': forms.DateTimeInput(attrs={'class': 'form-input', 'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M'),
            'deadline': forms.DateTimeInput(attrs={'class': 'form-input', 'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M'),
            'max_attempts': forms.NumberInput(attrs={'class': 'form-input', 'min': 1}),
        }

    def __init__(self, *args, **kwargs):
        self.edit_mode = kwargs.pop('edit_mode', False)
        subjects_qs = kwargs.pop('subjects_qs', None)
        super().__init__(*args, **kwargs)
        if subjects_qs is not None:
            self.fields['subject'].queryset = subjects_qs
        if self.edit_mode:
            self.fields['excel_file'].required = False
        for field in ('start_time', 'deadline'):
            self.fields[field].input_formats = ['%Y-%m-%dT%H:%M', '%Y-%m-%d %H:%M', '%d.%m.%Y %H:%M']
        if self.instance and self.instance.pk:
            from django.utils.timezone import localtime
            for f in ('start_time', 'deadline'):
                val = getattr(self.instance, f, None)
                if val:
                    self.initial[f] = localtime(val).strftime('%Y-%m-%dT%H:%M')


@login_required
@require_http_methods(["GET", "POST"])
def homework_add(request, class_id):
    """O'qituvchi faqat o'z biriktirilgan sinfi uchun uyga vazifa qo'shadi."""
    user = request.user
    if getattr(user, 'role', None) != 'teacher' and not user.is_superuser:
        messages.error(request, "Faqat o'qituvchi uyga vazifa qo'sha oladi.")
        return redirect('testsapp:homework_list')
    school_class = get_object_or_404(SchoolClass, id=class_id)
    if not user.is_superuser:
        if not Subject.objects.filter(teacher=user, classes=school_class).exists():
            messages.error(request, "Siz bu sinf uchun uyga vazifa qo'sha olmaysiz.")
            return redirect('testsapp:homework_list')
    subjects = Subject.objects.filter(teacher=user, classes=school_class) if not user.is_superuser else Subject.objects.filter(classes=school_class)
    if request.method == 'POST':
        form = HomeworkForm(request.POST, request.FILES, subjects_qs=subjects)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.school_class = school_class
            obj.created_by = user
            obj.save()
            if obj.excel_file:
                is_valid, msg = validate_excel_format(obj.excel_file)
                if not is_valid:
                    messages.warning(request, f"Excel fayl formati noto'g'ri: {msg}")
                else:
                    try:
                        count = parse_excel_to_homework(obj, obj.excel_file)
                        if count > 0:
                            messages.success(request, f"Uyga vazifa qo'shildi. Excel dan {count} ta savol import qilindi.")
                        else:
                            messages.success(request, "Uyga vazifa qo'shildi. Excel dan savol topilmadi – formatni tekshiring (question, option_a, option_b, option_c, option_d, correct_option).")
                    except Exception as e:
                        messages.warning(request, f"Uyga vazifa saqlandi, lekin Excel import xatosi: {e}")
            else:
                messages.success(request, "Uyga vazifa muvaffaqiyatli qo'shildi.")
            return redirect(reverse('testsapp:homework_list') + '?class=' + str(class_id))
    else:
        form = HomeworkForm(subjects_qs=subjects)
    return render(request, 'testsapp/homework_form.html', {
        'form': form,
        'school_class': school_class,
        'class_id': class_id,
        'is_edit': False,
    })


@login_required
@require_http_methods(["GET", "POST"])
def homework_edit(request, homework_id):
    """O'qituvchi faqat o'z uyga vazifasini tahrirlaydi."""
    homework = get_object_or_404(Homework, id=homework_id)
    user = request.user
    if not user.is_superuser and (getattr(user, 'role', None) != 'teacher' or homework.created_by != user):
        messages.error(request, "Siz bu uyga vazifani tahrirlay olmaysiz.")
        return redirect('testsapp:homework_list')
    school_class = homework.school_class
    subjects = Subject.objects.filter(teacher=user, classes=school_class) if not user.is_superuser else Subject.objects.filter(classes=school_class)
    if request.method == 'POST':
        form = HomeworkForm(request.POST, request.FILES, instance=homework, edit_mode=True, subjects_qs=subjects)
        if form.is_valid():
            obj = form.save(commit=False)
            new_excel = form.cleaned_data.get('excel_file')
            if not new_excel and homework.excel_file:
                obj.excel_file = homework.excel_file
            obj.save()
            if new_excel:
                homework.questions.all().delete()
            if obj.excel_file and (new_excel or not homework.questions.exists()):
                is_valid, msg = validate_excel_format(obj.excel_file)
                if not is_valid:
                    messages.warning(request, f"Uyga vazifa saqlandi, lekin Excel formati noto'g'ri: {msg}")
                else:
                    try:
                        count = parse_excel_to_homework(obj, obj.excel_file)
                        if count > 0:
                            messages.success(request, f"Uyga vazifa tahrirlandi. Excel dan {count} ta savol import qilindi.")
                        else:
                            messages.warning(request, "Uyga vazifa saqlandi. Excel dan savol topilmadi – ustunlar: question, option_a, option_b, option_c, option_d, correct_option.")
                    except Exception as e:
                        messages.warning(request, f"Uyga vazifa saqlandi, lekin Excel import xatosi: {e}")
            elif not new_excel and not obj.excel_file:
                messages.success(request, "Uyga vazifa muvaffaqiyatli tahrirlandi.")
            else:
                messages.success(request, "Uyga vazifa muvaffaqiyatli tahrirlandi.")
            if school_class:
                return redirect(reverse('testsapp:homework_list') + '?class=' + str(school_class.id))
            return redirect('testsapp:homework_list')
    else:
        form = HomeworkForm(instance=homework, edit_mode=True, subjects_qs=subjects)
    return render(request, 'testsapp/homework_form.html', {
        'form': form,
        'school_class': school_class,
        'class_id': school_class.id if school_class else None,
        'homework': homework,
        'is_edit': True,
    })


@login_required
@require_POST
def homework_delete(request, homework_id):
    """O'qituvchi faqat o'z uyga vazifasini o'chiradi."""
    homework = get_object_or_404(Homework, id=homework_id)
    user = request.user
    if not user.is_superuser and (getattr(user, 'role', None) != 'teacher' or homework.created_by != user):
        messages.error(request, "Siz bu uyga vazifani o'chira olmaysiz.")
        return redirect('testsapp:homework_list')
    class_id = homework.school_class_id
    homework.delete()
    messages.success(request, "Uyga vazifa o'chirildi.")
    if class_id:
        return redirect(reverse('testsapp:homework_list') + '?class=' + str(class_id))
    return redirect('testsapp:homework_list')


@login_required
def homework_detail(request, homework_id):
    """Testni ishlash / o'qituvchi ko'rinishi."""
    homework = get_object_or_404(Homework, id=homework_id)
    user = request.user

    if user.role == 'student':
        profile, _ = _get_or_create_student_profile(user)
        if homework.school_class != profile.school_class:
            messages.error(request, "Siz bu testni ko'ra olmaysiz!")
            return redirect('testsapp:homework_list')
        if not homework.is_active():
            messages.error(request, "Test vaqti tugagan yoki hali boshlanmagan!")
            return redirect('testsapp:homework_list')
        submissions_qs = HomeworkSubmission.objects.filter(
            homework=homework,
            student=user
        ).order_by('-submitted_at')
        attempts_used = submissions_qs.count()
        max_attempts = homework.max_attempts or 1
        last_submission = submissions_qs.first() if attempts_used else None
        if attempts_used >= max_attempts:
            messages.warning(
                request,
                f"Siz ushbu testni {attempts_used} marta ishlagansiz. Ruxsat etilgan urinishlar soni: {max_attempts}."
            )
            if last_submission:
                return redirect('testsapp:homework_result', submission_id=last_submission.id)
            return redirect('testsapp:homework_list')

        questions = homework.questions.all().prefetch_related('answer_options')
        if not questions:
            messages.warning(
                request,
                "Ushbu testda hali savollar yo'q. Iltimos, keyinroq qaytib kiring yoki o'qituvchiga murojaat qiling."
            )
            return redirect('testsapp:homework_list')

        return render(request, 'testsapp/homework_detail.html', {
            'homework': homework,
            'questions': questions,
            'attempts_used': attempts_used,
            'max_attempts': max_attempts,
            'attempts_left': max_attempts - attempts_used,
            'last_submission': last_submission,
        })

    # o'qituvchi yoki admin – statistikani ko'radi
    if user.role == 'teacher' and homework.created_by != user and not user.is_superuser:
        messages.error(request, "Siz bu testni ko'ra olmaysiz!")
        return redirect('testsapp:homework_list')

    questions = homework.questions.all().prefetch_related('answer_options')
    all_submissions = homework.submissions.all().select_related('student').order_by('student_id', '-submitted_at')
    latest_by_student = {}
    for sub in all_submissions:
        if sub.student_id not in latest_by_student:
            latest_by_student[sub.student_id] = sub
    submissions = list(latest_by_student.values())
    return render(request, 'testsapp/homework_detail_teacher.html', {
        'homework': homework,
        'questions': questions,
        'submissions': submissions,
    })


@login_required
def homework_submit(request, homework_id):
    """O'quvchi testni topshiradi."""
    user = request.user
    if user.role != 'student':
        messages.error(request, "Faqat o'quvchilar testni topshira oladi.")
        return redirect('testsapp:homework_list')

    homework = get_object_or_404(Homework, id=homework_id)
    profile, _ = _get_or_create_student_profile(user)
    if homework.school_class != profile.school_class:
        messages.error(request, "Siz bu testni topshira olmaysiz.")
        return redirect('testsapp:homework_list')
    if not homework.is_active():
        messages.error(request, "Test vaqti tugagan yoki hali boshlanmagan.")
        return redirect('testsapp:homework_list')
    existing_count = HomeworkSubmission.objects.filter(
        homework=homework,
        student=user
    ).count()
    max_attempts = homework.max_attempts or 1
    if existing_count >= max_attempts:
        messages.warning(
            request,
            f"Siz ushbu testni {existing_count} marta topshirgansiz. Ruxsat etilgan urinishlar soni: {max_attempts}."
        )
        last_submission = HomeworkSubmission.objects.filter(
            homework=homework,
            student=user
        ).order_by('-submitted_at').first()
        if last_submission:
            return redirect('testsapp:homework_result', submission_id=last_submission.id)
        return redirect('testsapp:homework_list')

    if request.method == 'POST':
        selected = {}
        correct_count = 0
        questions = homework.questions.all().prefetch_related('answer_options')
        total = questions.count()

        for q in questions:
            answer_id = request.POST.get(f'question_{q.id}')
            if not answer_id:
                continue
            try:
                ans = HomeworkAnswer.objects.get(id=answer_id, question=q)
            except HomeworkAnswer.DoesNotExist:
                continue
            selected[q.id] = ans
            if ans.is_correct:
                correct_count += 1

        submission = HomeworkSubmission.objects.create(
            homework=homework,
            student=user,
            score=correct_count,
            total_questions=total,
            correct_answers=correct_count,
            attempt_number=existing_count + 1,
        )

        for qid, ans in selected.items():
            HomeworkAnswerSubmission.objects.create(
                submission=submission,
                question_id=qid,
                selected_answer=ans,
            )

        messages.success(request, "Test muvaffaqiyatli topshirildi.")
        return redirect('testsapp:homework_result', submission_id=submission.id)

    return redirect('testsapp:homework_detail', homework_id=homework_id)


@login_required
def homework_result(request, submission_id):
    """Uyga vazifa (test) bo'yicha batafsil natijalar."""
    submission = get_object_or_404(HomeworkSubmission, id=submission_id)
    user = request.user

    if user.role == 'student' and submission.student != user:
        messages.error(request, "Bu natijani ko'ra olmaysiz.")
        return redirect('testsapp:homework_list')
    if user.role == 'teacher' and submission.homework.created_by != user and not user.is_superuser:
        messages.error(request, "Bu natijani ko'ra olmaysiz.")
        return redirect('testsapp:homework_list')

    # Barcha savollarni olib, o'quvchi javoblari bilan birlashtiramiz
    questions = submission.homework.questions.all().prefetch_related('answer_options')
    answer_submissions = submission.answer_submissions.all().select_related('question', 'selected_answer')
    selected_map = {a.question_id: a.selected_answer for a in answer_submissions}

    results = []
    for q in questions:
        selected = selected_map.get(q.id)
        correct_answer = q.answer_options.filter(is_correct=True).first()
        is_correct = bool(selected and selected.is_correct)
        results.append({
            'question': q,
            'selected': selected,
            'correct_answer': correct_answer,
            'is_correct': is_correct,
        })

    total = submission.total_questions or questions.count()
    correct = submission.correct_answers or 0
    score_percentage = int((correct / total) * 100) if total else 0

    return render(request, 'testsapp/homework_result.html', {
        'submission': submission,
        'homework': submission.homework,
        'results': results,
        'score_percentage': score_percentage,
        'correct': correct,
        'total': total,
    })


@login_required
def homework_comment(request, submission_id):
    """O'qituvchi test natijasiga izoh va ball qo'shadi."""
    user = request.user
    if user.role not in ('teacher', 'admin') and not user.is_superuser:
        messages.error(request, "Faqat o'qituvchi izoh qo'sha oladi.")
        return redirect('testsapp:homework_list')

    submission = get_object_or_404(HomeworkSubmission, id=submission_id)
    if user.role == 'teacher' and submission.homework.created_by != user and not user.is_superuser:
        messages.error(request, "Bu topshirishga izoh qo'sha olmaysiz.")
        return redirect('testsapp:homework_list')

    if request.method == 'POST':
        comment = request.POST.get('comment', '').strip()
        score = request.POST.get('score', '').strip()
        if comment:
            submission.teacher_comment = comment
        if score:
            try:
                submission.score = int(score)
            except ValueError:
                pass
        submission.save()
        messages.success(request, "Izoh va ball saqlandi.")

    return redirect('testsapp:homework_result', submission_id=submission.id)


@login_required
def homework_results_excel(request, homework_id):
    """Uyga vazifa natijalarini Excel fayl sifatida yuklab olish."""
    homework = get_object_or_404(Homework, id=homework_id)
    user = request.user
    if user.role == 'teacher' and homework.created_by != user and not user.is_superuser:
        messages.error(request, "Siz bu uyga vazifa natijalarini yuklab ola olmaysiz.")
        return redirect('testsapp:homework_list')
    if user.role not in ('teacher', 'admin') and not user.is_superuser:
        messages.error(request, "Ruxsat yo'q.")
        return redirect('testsapp:homework_list')

    all_submissions = homework.submissions.all().select_related('student').order_by('student_id', '-submitted_at')
    latest_by_student = {}
    for sub in all_submissions:
        if sub.student_id not in latest_by_student:
            latest_by_student[sub.student_id] = sub
    submissions = list(latest_by_student.values())
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Natijalar"
    headers = ["№", "O'quvchi", "Topshirilgan vaqt", "Ball", "O'qituvchi izohi"]
    for col, h in enumerate(headers, 1):
        ws.cell(row=1, column=col, value=h)
    for idx, sub in enumerate(submissions, 1):
        student_name = sub.student.full_name or sub.student.username
        submitted_str = timezone.localtime(sub.submitted_at).strftime('%d.%m.%Y %H:%M') if sub.submitted_at else ''
        ws.cell(row=idx + 1, column=1, value=idx)
        ws.cell(row=idx + 1, column=2, value=student_name)
        ws.cell(row=idx + 1, column=3, value=submitted_str)
        ws.cell(row=idx + 1, column=4, value=sub.score if sub.score is not None else '')
        ws.cell(row=idx + 1, column=5, value=sub.teacher_comment or '')
    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    filename = f"uyga_vazifa_{homework_id}_natijalari.xlsx"
    return FileResponse(buffer, as_attachment=True, filename=filename)


# ==================== NAZORAT ISHLARI ====================


class ControlWorkForm(forms.ModelForm):
    """Nazorat ishi qo'shish/tahrirlash formasi."""
    class Meta:
        model = ControlWork
        fields = ('subject', 'title', 'description', 'max_attempts')
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Nazorat ishi nomi'}),
            'description': forms.Textarea(attrs={'class': 'form-input', 'rows': 3, 'placeholder': 'Tavsif (ixtiyoriy)'}),
            'max_attempts': forms.NumberInput(attrs={'class': 'form-input', 'min': 1}),
        }


class ControlWorkQuestionForm(forms.ModelForm):
    """Nazorat ishi savoli qo'shish/tahrirlash formasi."""
    class Meta:
        model = ControlWorkQuestion
        fields = ('text', 'order')
        widgets = {
            'text': forms.Textarea(attrs={'class': 'form-input', 'rows': 4, 'placeholder': 'Savol matni'}),
            'order': forms.NumberInput(attrs={'class': 'form-input', 'min': 1}),
        }


def _can_manage_control_work(work, user):
    """O'qituvchi ushbu nazorat ishini boshqara oladimi?"""
    return user.is_superuser or (getattr(user, 'role', None) == 'teacher' and work.created_by_id == user.id)


@login_required
def control_work_list(request):
    """Nazorat ishlari ro'yxati."""
    user = request.user

    if user.role == 'student':
        profile, _ = _get_or_create_student_profile(user)
        student_class = profile.school_class
        if not student_class:
            messages.warning(request, "Sizga sinf biriktirilmagan! Admin paneldan sinfni biriktiring.")
            return render(request, 'testsapp/control_work_list.html', {'control_works': []})

        subjects = Subject.objects.filter(classes=student_class)
        control_works = ControlWork.objects.filter(
            subject__in=subjects,
            school_class=student_class
        ).select_related('subject', 'school_class', 'created_by').order_by('-created_at')

        for w in control_works:
            subs_qs = ControlWorkSubmission.objects.filter(control_work=w, student=user)
            w.attempts_used = subs_qs.count()
            w.max_attempts_display = w.max_attempts or 1
            w.can_attempt_more = w.attempts_used < w.max_attempts_display
            w.is_submitted = w.attempts_used > 0

        return render(request, 'testsapp/control_work_list.html', {'control_works': control_works})

    elif user.role == 'teacher':
        classes = SchoolClass.objects.filter(subjects__teacher=user).distinct()
        class_id = request.GET.get('class')
        selected_class = None
        qs = ControlWork.objects.filter(created_by=user).select_related('subject', 'school_class')
        if class_id:
            qs = qs.filter(school_class_id=class_id)
            try:
                selected_class = classes.get(id=class_id)
            except SchoolClass.DoesNotExist:
                selected_class = None
        control_works = qs.order_by('-created_at')
        for w in control_works:
            w.submissions_count = w.submissions.count()
        return render(request, 'testsapp/control_work_list.html', {
            'control_works': control_works,
            'classes': classes,
            'selected_class': selected_class,
            'can_manage_control_work': True,
        })
    else:  # admin
        classes = SchoolClass.objects.all().distinct()
        class_id = request.GET.get('class')
        selected_class = None
        qs = ControlWork.objects.all().select_related('subject', 'school_class', 'created_by')
        if class_id:
            qs = qs.filter(school_class_id=class_id)
            try:
                selected_class = classes.get(id=class_id)
            except SchoolClass.DoesNotExist:
                selected_class = None
        control_works = qs.order_by('-created_at')
        for w in control_works:
            w.submissions_count = w.submissions.count()
        return render(request, 'testsapp/control_work_list.html', {
            'control_works': control_works,
            'classes': classes,
            'selected_class': selected_class,
            'can_manage_control_work': True,
        })


@login_required
@require_http_methods(["GET", "POST"])
def control_work_add(request, class_id):
    """O'qituvchi nazorat ishi qo'shadi (sinf bo'yicha)."""
    user = request.user
    if getattr(user, 'role', None) != 'teacher' and not user.is_superuser:
        messages.error(request, "Faqat o'qituvchi nazorat ishi qo'sha oladi.")
        return redirect('testsapp:control_work_list')
    school_class = get_object_or_404(SchoolClass, id=class_id)
    if not user.is_superuser:
        if not Subject.objects.filter(teacher=user, classes=school_class).exists():
            messages.error(request, "Siz bu sinf uchun nazorat ishi qo'sha olmaysiz.")
            return redirect('testsapp:control_work_list')
    subjects = Subject.objects.filter(teacher=user, classes=school_class) if not user.is_superuser else Subject.objects.filter(classes=school_class)
    if request.method == 'POST':
        form = ControlWorkForm(request.POST)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.school_class = school_class
            obj.created_by = user
            obj.save()
            messages.success(request, "Nazorat ishi qo'shildi.")
            return redirect(reverse('testsapp:control_work_list') + '?class=' + str(class_id))
    else:
        form = ControlWorkForm()
    form.fields['subject'].queryset = subjects
    return render(request, 'testsapp/control_work_form.html', {
        'form': form,
        'school_class': school_class,
        'class_id': class_id,
        'is_edit': False,
    })


@login_required
@require_http_methods(["GET", "POST"])
def control_work_edit(request, work_id):
    """O'qituvchi nazorat ishini tahrirlaydi."""
    work = get_object_or_404(ControlWork, id=work_id)
    user = request.user
    if not _can_manage_control_work(work, user):
        messages.error(request, "Siz bu nazorat ishini tahrirlay olmaysiz.")
        return redirect('testsapp:control_work_list')
    school_class = work.school_class
    subjects = Subject.objects.filter(teacher=user, classes=school_class) if not user.is_superuser else Subject.objects.filter(classes=school_class) if school_class else Subject.objects.all()
    if request.method == 'POST':
        form = ControlWorkForm(request.POST, instance=work)
        if form.is_valid():
            form.save()
            messages.success(request, "Nazorat ishi tahrirlandi.")
            if school_class:
                return redirect(reverse('testsapp:control_work_list') + '?class=' + str(school_class.id))
            return redirect('testsapp:control_work_list')
    else:
        form = ControlWorkForm(instance=work)
        form.fields['subject'].queryset = subjects
    return render(request, 'testsapp/control_work_form.html', {
        'form': form,
        'school_class': school_class,
        'class_id': school_class.id if school_class else None,
        'work': work,
        'is_edit': True,
    })


@login_required
@require_POST
def control_work_delete(request, work_id):
    """O'qituvchi nazorat ishini o'chiradi."""
    work = get_object_or_404(ControlWork, id=work_id)
    user = request.user
    if not _can_manage_control_work(work, user):
        messages.error(request, "Siz bu nazorat ishini o'chira olmaysiz.")
        return redirect('testsapp:control_work_list')
    class_id = work.school_class_id
    work.delete()
    messages.success(request, "Nazorat ishi o'chirildi.")
    if class_id:
        return redirect(reverse('testsapp:control_work_list') + '?class=' + str(class_id))
    return redirect('testsapp:control_work_list')


@login_required
def control_work_detail(request, work_id):
    """Nazorat ishini ko'rish / topshirish."""
    work = get_object_or_404(ControlWork, id=work_id)
    user = request.user

    if user.role == 'student':
        profile, _ = _get_or_create_student_profile(user)
        if work.school_class != profile.school_class:
            messages.error(request, "Siz bu nazorat ishini ko'ra olmaysiz.")
            return redirect('testsapp:control_work_list')

        submissions_qs = ControlWorkSubmission.objects.filter(
            control_work=work,
            student=user
        ).order_by('-submitted_at')
        attempts_used = submissions_qs.count()
        max_attempts = work.max_attempts or 1
        last_submission = submissions_qs.first() if attempts_used else None
        if attempts_used >= max_attempts:
            messages.warning(
                request,
                f"Siz ushbu nazorat ishini {attempts_used} marta topshirgansiz. Ruxsat etilgan urinishlar soni: {max_attempts}."
            )
            if last_submission:
                return redirect('testsapp:control_work_result', submission_id=last_submission.id)
            return redirect('testsapp:control_work_list')

        questions = work.questions.all()
        return render(request, 'testsapp/control_work_detail.html', {
            'work': work,
            'questions': questions,
            'attempts_used': attempts_used,
            'max_attempts': max_attempts,
            'attempts_left': max_attempts - attempts_used,
            'last_submission': last_submission,
        })

    if user.role == 'teacher' and work.created_by != user and not user.is_superuser:
        messages.error(request, "Bu nazorat ishini ko'ra olmaysiz.")
        return redirect('testsapp:control_work_list')

    questions = work.questions.all()
    all_submissions = work.submissions.all().select_related('student').order_by('student_id', '-submitted_at')
    latest_by_student = {}
    for sub in all_submissions:
        if sub.student_id not in latest_by_student:
            latest_by_student[sub.student_id] = sub
    submissions = list(latest_by_student.values())
    return render(request, 'testsapp/control_work_detail_teacher.html', {
        'work': work,
        'questions': questions,
        'submissions': submissions,
    })


@login_required
@require_http_methods(["GET", "POST"])
def control_work_question_add(request, work_id):
    """Nazorat ishiga savol qo'shish."""
    work = get_object_or_404(ControlWork, id=work_id)
    user = request.user
    if not _can_manage_control_work(work, user):
        messages.error(request, "Siz bu nazorat ishiga savol qo'sha olmaysiz.")
        return redirect('testsapp:control_work_list')
    next_order = (work.questions.aggregate(Max('order'))['order__max'] or 0) + 1
    if request.method == 'POST':
        form = ControlWorkQuestionForm(request.POST)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.control_work = work
            obj.save()
            messages.success(request, "Savol qo'shildi.")
            return redirect('testsapp:control_work_detail', work_id=work.id)
    else:
        form = ControlWorkQuestionForm(initial={'order': next_order})
    return render(request, 'testsapp/control_work_question_form.html', {
        'form': form,
        'work': work,
        'is_edit': False,
    })


@login_required
@require_http_methods(["GET", "POST"])
def control_work_question_edit(request, work_id, question_id):
    """Nazorat ishi savolini tahrirlash."""
    work = get_object_or_404(ControlWork, id=work_id)
    question = get_object_or_404(ControlWorkQuestion, id=question_id, control_work=work)
    user = request.user
    if not _can_manage_control_work(work, user):
        messages.error(request, "Siz bu savolni tahrirlay olmaysiz.")
        return redirect('testsapp:control_work_list')
    if request.method == 'POST':
        form = ControlWorkQuestionForm(request.POST, instance=question)
        if form.is_valid():
            form.save()
            messages.success(request, "Savol tahrirlandi.")
            return redirect('testsapp:control_work_detail', work_id=work.id)
    else:
        form = ControlWorkQuestionForm(instance=question)
    return render(request, 'testsapp/control_work_question_form.html', {
        'form': form,
        'work': work,
        'is_edit': True,
    })


@login_required
@require_POST
def control_work_question_delete(request, work_id, question_id):
    """Nazorat ishi savolini o'chirish."""
    work = get_object_or_404(ControlWork, id=work_id)
    question = get_object_or_404(ControlWorkQuestion, id=question_id, control_work=work)
    user = request.user
    if not _can_manage_control_work(work, user):
        messages.error(request, "Siz bu savolni o'chira olmaysiz.")
        return redirect('testsapp:control_work_list')
    question.delete()
    messages.success(request, "Savol o'chirildi.")
    return redirect('testsapp:control_work_detail', work_id=work.id)


@login_required
def control_work_submit(request, work_id):
    """O'quvchi nazorat ishini topshiradi."""
    user = request.user
    if user.role != 'student':
        messages.error(request, "Faqat o'quvchilar nazorat ishini topshira oladi.")
        return redirect('testsapp:control_work_list')

    work = get_object_or_404(ControlWork, id=work_id)
    profile, _ = _get_or_create_student_profile(user)
    if work.school_class != profile.school_class:
        messages.error(request, "Siz bu nazorat ishini topshira olmaysiz.")
        return redirect('testsapp:control_work_list')
    existing_count = ControlWorkSubmission.objects.filter(
        control_work=work,
        student=user
    ).count()
    max_attempts = work.max_attempts or 1
    if existing_count >= max_attempts:
        messages.warning(
            request,
            f"Siz ushbu nazorat ishini {existing_count} marta topshirgansiz. Ruxsat etilgan urinishlar soni: {max_attempts}."
        )
        last_submission = ControlWorkSubmission.objects.filter(
            control_work=work,
            student=user
        ).order_by('-submitted_at').first()
        if last_submission:
            return redirect('testsapp:control_work_result', submission_id=last_submission.id)
        return redirect('testsapp:control_work_list')

    if request.method == 'POST':
        submission = ControlWorkSubmission.objects.create(
            control_work=work,
            student=user,
            attempt_number=existing_count + 1,
        )
        for q in work.questions.all():
            answer_text = request.POST.get(f'question_{q.id}', '').strip()
            if answer_text:
                ControlWorkAnswerSubmission.objects.create(
                    submission=submission,
                    question=q,
                    answer_text=answer_text,
                )
        messages.success(request, "Nazorat ishi muvaffaqiyatli topshirildi.")
        return redirect('testsapp:control_work_result', submission_id=submission.id)

    return redirect('testsapp:control_work_detail', work_id=work_id)


@login_required
def control_work_result(request, submission_id):
    """Nazorat ishi natijasi."""
    submission = get_object_or_404(ControlWorkSubmission, id=submission_id)
    user = request.user

    if user.role == 'student' and submission.student != user:
        messages.error(request, "Bu natijani ko'ra olmaysiz.")
        return redirect('testsapp:control_work_list')
    if user.role == 'teacher' and submission.control_work.created_by != user and not user.is_superuser:
        messages.error(request, "Bu natijani ko'ra olmaysiz.")
        return redirect('testsapp:control_work_list')

    answer_submissions = submission.answer_submissions.all().select_related('question')
    return render(request, 'testsapp/control_work_result.html', {
        'submission': submission,
        'answer_submissions': answer_submissions,
        'work': submission.control_work,
    })


@login_required
def control_work_comment(request, submission_id):
    """O'qituvchi nazorat ishiga ball va izoh qo'shadi."""
    user = request.user
    if user.role not in ('teacher', 'admin') and not user.is_superuser:
        messages.error(request, "Faqat o'qituvchi izoh qo'sha oladi.")
        return redirect('testsapp:control_work_list')

    submission = get_object_or_404(ControlWorkSubmission, id=submission_id)
    if user.role == 'teacher' and submission.control_work.created_by != user and not user.is_superuser:
        messages.error(request, "Bu topshirishga izoh qo'sha olmaysiz.")
        return redirect('testsapp:control_work_list')

    if request.method == 'POST':
        comment = request.POST.get('comment', '').strip()
        score = request.POST.get('score', '').strip()
        if comment:
            submission.teacher_comment = comment
        if score:
            try:
                submission.score = int(score)
            except ValueError:
                pass
        submission.save()
        messages.success(request, "Izoh va ball saqlandi.")

    return redirect('testsapp:control_work_result', submission_id=submission.id)


@login_required
def control_work_results_excel(request, work_id):
    """Nazorat ishi natijalarini Excel fayl sifatida yuklab olish."""
    work = get_object_or_404(ControlWork, id=work_id)
    user = request.user
    if user.role == 'teacher' and work.created_by != user and not user.is_superuser:
        messages.error(request, "Siz bu nazorat ishi natijalarini yuklab ola olmaysiz.")
        return redirect('testsapp:control_work_list')
    if user.role not in ('teacher', 'admin') and not user.is_superuser:
        messages.error(request, "Ruxsat yo'q.")
        return redirect('testsapp:control_work_list')

    all_submissions = work.submissions.all().select_related('student').order_by('student_id', '-submitted_at')
    latest_by_student = {}
    for sub in all_submissions:
        if sub.student_id not in latest_by_student:
            latest_by_student[sub.student_id] = sub
    submissions = list(latest_by_student.values())
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Natijalar"
    headers = ["№", "O'quvchi", "Topshirilgan vaqt", "Ball", "O'qituvchi izohi"]
    for col, h in enumerate(headers, 1):
        ws.cell(row=1, column=col, value=h)
    for idx, sub in enumerate(submissions, 1):
        student_name = sub.student.full_name or sub.student.username
        submitted_str = timezone.localtime(sub.submitted_at).strftime('%d.%m.%Y %H:%M') if sub.submitted_at else ''
        ws.cell(row=idx + 1, column=1, value=idx)
        ws.cell(row=idx + 1, column=2, value=student_name)
        ws.cell(row=idx + 1, column=3, value=submitted_str)
        ws.cell(row=idx + 1, column=4, value=sub.score if sub.score is not None else '')
        ws.cell(row=idx + 1, column=5, value=sub.teacher_comment or '')
    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    filename = f"nazorat_ishi_{work_id}_natijalari.xlsx"
    return FileResponse(buffer, as_attachment=True, filename=filename)


# ==================== FAYLLI SAVOLLAR (YANGI MENYU) ====================


class QuestionTaskForm(forms.ModelForm):
    """O'qituvchi uchun faylli savol (topshiriq) formasi."""

    class Meta:
        model = QuestionTask
        fields = ('subject', 'school_class', 'title', 'description', 'question_file', 'max_attempts')
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Topshiriq nomi'}),
            'description': forms.Textarea(attrs={'class': 'form-input', 'rows': 3, 'placeholder': 'Tavsif (ixtiyoriy)'}),
            'question_file': forms.FileInput(attrs={'class': 'form-input'}),
            'max_attempts': forms.NumberInput(attrs={'class': 'form-input', 'min': 1}),
        }


@login_required
def question_task_list(request):
    """Eski 'Savollar' ro'yxati endi 'Uyga vazifa' sahifasiga birlashtirilgan.

    Bu URL orqali kelgan foydalanuvchini uyga vazifa sahifasiga yo'naltiramiz.
    """
    return redirect('testsapp:homework_list')


@login_required
@require_http_methods(["GET", "POST"])
def question_task_add(request, class_id):
    """O'qituvchi uchun yangi faylli savol yaratish."""
    user = request.user
    if getattr(user, 'role', None) != 'teacher' and not user.is_superuser:
        messages.error(request, "Faqat o'qituvchi savol (faylli topshiriq) qo'sha oladi.")
        return redirect('testsapp:question_task_list')

    school_class = get_object_or_404(SchoolClass, id=class_id)
    if not user.is_superuser:
        if not Subject.objects.filter(teacher=user, classes=school_class).exists():
            messages.error(request, "Siz bu sinf uchun savol qo'sha olmaysiz.")
            return redirect('testsapp:question_task_list')

    subjects = Subject.objects.filter(teacher=user, classes=school_class) if not user.is_superuser else Subject.objects.filter(classes=school_class)

    if request.method == 'POST':
        form = QuestionTaskForm(request.POST, request.FILES)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.created_by = user
            obj.save()
            messages.success(request, "Savol (faylli topshiriq) muvaffaqiyatli qo'shildi.")
            return redirect('testsapp:question_task_list')
    else:
        form = QuestionTaskForm()
    form.fields['subject'].queryset = subjects
    form.fields['school_class'].queryset = SchoolClass.objects.filter(id=school_class.id)

    return render(request, 'testsapp/question_task_form.html', {
        'form': form,
        'school_class': school_class,
        'class_id': class_id,
        'is_edit': False,
    })


@login_required
@require_http_methods(["GET", "POST"])
def question_task_edit(request, task_id):
    """O'qituvchi uchun mavjud savolni tahrirlash."""
    task = get_object_or_404(QuestionTask, id=task_id)
    user = request.user

    if not user.is_superuser and (getattr(user, 'role', None) != 'teacher' or task.created_by != user):
        messages.error(request, "Siz bu savolni tahrirlash huquqiga ega emassiz.")
        return redirect('testsapp:question_task_list')

    if request.method == 'POST':
        form = QuestionTaskForm(request.POST, request.FILES, instance=task)
        if form.is_valid():
            form.save()
            messages.success(request, "Savol tahrirlandi.")
            return redirect('testsapp:question_task_list')
    else:
        form = QuestionTaskForm(instance=task)

    return render(request, 'testsapp/question_task_form.html', {
        'form': form,
        'school_class': task.school_class,
        'class_id': task.school_class.id if task.school_class else None,
        'is_edit': True,
    })


@login_required
@require_http_methods(["POST"])
def question_task_delete(request, task_id):
    """O'qituvchi uchun savolni o'chirish."""
    task = get_object_or_404(QuestionTask, id=task_id)
    user = request.user

    if not user.is_superuser and (getattr(user, 'role', None) != 'teacher' or task.created_by != user):
        messages.error(request, "Siz bu savolni o'chira olmaysiz.")
        return redirect('testsapp:question_task_list')

    task.delete()
    messages.success(request, "Savol o'chirildi.")
    return redirect('testsapp:question_task_list')


@login_required
@require_http_methods(["GET", "POST"])
def question_task_detail(request, task_id):
    """Savol bo'yicha o'quvchi/ o'qituvchi ish maydoni."""
    task = get_object_or_404(QuestionTask, id=task_id)
    user = request.user

    if user.role == 'student':
        profile, _ = _get_or_create_student_profile(user)
        if task.school_class != profile.school_class:
            messages.error(request, "Siz bu savolni ko'ra olmaysiz.")
            return redirect('testsapp:question_task_list')

        subs_qs = QuestionTaskSubmission.objects.filter(
            task=task,
            student=user
        ).order_by('-created_at')
        attempts_used = subs_qs.count()
        max_attempts = task.max_attempts or 1
        latest_submission = subs_qs.first() if attempts_used else None
        can_submit = attempts_used < max_attempts

        if request.method == 'POST':
            if not can_submit:
                messages.warning(request, "Barcha urinishlar ishlatilgan.")
            else:
                student_file = request.FILES.get('student_file')
                if not student_file:
                    messages.error(request, "Iltimos, fayl tanlang.")
                else:
                    QuestionTaskSubmission.objects.create(
                        task=task,
                        student=user,
                        attempt_number=attempts_used + 1,
                        student_file=student_file,
                    )
                    messages.success(request, "Fayl muvaffaqiyatli yuborildi.")
                    return redirect('testsapp:question_task_detail', task_id=task.id)

        return render(request, 'testsapp/question_task_detail.html', {
            'task': task,
            'role': 'student',
            'attempts_used': attempts_used,
            'max_attempts': max_attempts,
            'can_submit': can_submit,
            'latest_submission': latest_submission,
            'submissions': subs_qs,
        })

    # o'qituvchi / admin — faqat topshirganlar ro'yxati
    all_subs = task.submissions.select_related('student').order_by('student_id', '-created_at')
    latest_by_student = {}
    for s in all_subs:
        if s.student_id not in latest_by_student:
            latest_by_student[s.student_id] = s
    submissions = list(latest_by_student.values())

    return render(request, 'testsapp/question_task_detail.html', {
        'task': task,
        'role': 'teacher',
        'submissions': submissions,
    })


@login_required
@require_http_methods(["GET", "POST"])
def question_task_result(request, task_id, submission_id):
    """O'qituvchi: bitta o'quvchining barcha urinishlari — alohida sahifa."""
    task = get_object_or_404(QuestionTask, id=task_id)
    sub = get_object_or_404(QuestionTaskSubmission, id=submission_id, task=task)
    user = request.user

    if not user.is_superuser and (getattr(user, 'role', None) != 'teacher' or task.created_by != user):
        messages.error(request, "Siz bu natijani ko'ra olmaysiz.")
        return redirect('testsapp:question_task_list')

    if request.method == 'POST':
        sub_id = request.POST.get('submission_id')
        s = get_object_or_404(QuestionTaskSubmission, id=sub_id, task=task)
        teacher_file = request.FILES.get('teacher_file')
        comment = request.POST.get('comment', '').strip()
        score = request.POST.get('score', '').strip()
        if teacher_file:
            s.teacher_file = teacher_file
        if comment:
            s.teacher_comment = comment
        if score:
            try:
                s.score = int(score)
            except ValueError:
                pass
        s.save()
        messages.success(request, "Izoh va ball saqlandi.")
        return redirect('testsapp:question_task_result', task_id=task.id, submission_id=sub.id)

    attempts = QuestionTaskSubmission.objects.filter(
        task=task,
        student=sub.student
    ).order_by('-created_at')

    return render(request, 'testsapp/question_task_result.html', {
        'task': task,
        'student': sub.student,
        'attempts': attempts,
    })


@login_required
def question_task_results_excel(request, task_id):
    """Savol (faylli topshiriq) natijalarini Excel fayl sifatida yuklab olish."""
    task = get_object_or_404(QuestionTask, id=task_id)
    user = request.user
    if user.role == 'teacher' and task.created_by != user and not user.is_superuser:
        messages.error(request, "Siz bu savol natijalarini yuklab ola olmaysiz.")
        return redirect('testsapp:question_task_list')
    if user.role not in ('teacher', 'admin') and not user.is_superuser:
        messages.error(request, "Ruxsat yo'q.")
        return redirect('testsapp:question_task_list')

    all_submissions = task.submissions.all().select_related('student').order_by('student_id', '-created_at')
    latest_by_student = {}
    for sub in all_submissions:
        if sub.student_id not in latest_by_student:
            latest_by_student[sub.student_id] = sub
    submissions = list(latest_by_student.values())

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Natijalar"
    headers = ["№", "O'quvchi", "Oxirgi urinish vaqti", "Ball", "O'qituvchi izohi"]
    for col, h in enumerate(headers, 1):
        ws.cell(row=1, column=col, value=h)
    for idx, sub in enumerate(submissions, 1):
        student_name = sub.student.full_name or sub.student.username
        submitted_str = timezone.localtime(sub.created_at).strftime('%d.%m.%Y %H:%M') if sub.created_at else ''
        ws.cell(row=idx + 1, column=1, value=idx)
        ws.cell(row=idx + 1, column=2, value=student_name)
        ws.cell(row=idx + 1, column=3, value=submitted_str)
        ws.cell(row=idx + 1, column=4, value=sub.score if sub.score is not None else '')
        ws.cell(row=idx + 1, column=5, value=sub.teacher_comment or '')

    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    filename = f"savol_{task_id}_natijalari.xlsx"
    return FileResponse(buffer, as_attachment=True, filename=filename)
