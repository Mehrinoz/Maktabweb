from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.utils.html import format_html
from django.contrib import messages
from .models import (
    User,
    SchoolClass,
    StudentProfile,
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
    ControlWorkAnswerSubmission
)
from .utils import parse_excel_to_homework, validate_excel_format


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ('username', 'full_name', 'email', 'role', 'is_staff', 'is_active')
    list_filter = ('role', 'is_staff', 'is_active')
    search_fields = ('username', 'email', 'full_name', 'first_name', 'last_name')
    
    fieldsets = UserAdmin.fieldsets + (
        ('Qo\'shimcha ma\'lumotlar', {
            'fields': ('role', 'full_name'),
        }),
    )
    
    add_fieldsets = UserAdmin.add_fieldsets + (
        ('Qo\'shimcha ma\'lumotlar', {
            'fields': ('role', 'full_name', 'email'),
        }),
    )


@admin.register(SchoolClass)
class SchoolClassAdmin(admin.ModelAdmin):
    list_display = ('level', 'get_students_count', 'get_subjects_count')
    search_fields = ('level',)
    
    def get_students_count(self, obj):
        return obj.studentprofile_set.count()
    get_students_count.short_description = 'O\'quvchilar soni'
    
    def get_subjects_count(self, obj):
        return obj.subjects.count()
    get_subjects_count.short_description = 'Fanlar soni'


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'school_class', 'get_full_name')
    list_filter = ('school_class',)
    search_fields = ('user__username', 'user__full_name', 'user__first_name', 'user__last_name')
    
    def get_full_name(self, obj):
        return obj.user.full_name or obj.user.username
    get_full_name.short_description = 'To\'liq ism'


class SubjectResourceInline(admin.TabularInline):
    model = SubjectResource
    extra = 1
    fields = ('title', 'school_class', 'file', 'description')
    exclude = ('created_at',)  # auto_now_add maydon inline da ko'rsatilmaydi

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        """O'qituvchi faqat biriktirilgan sinflariga resurs qo'sha oladi."""
        if getattr(request.user, 'role', None) == 'teacher' and not request.user.is_superuser:
            if db_field.name == 'school_class':
                kwargs['queryset'] = SchoolClass.objects.filter(subjects__teacher=request.user).distinct()
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ('name', 'teacher', 'get_classes', 'get_resources_count')
    list_filter = ('teacher', 'classes')
    search_fields = ('name',)
    filter_horizontal = ('classes',)
    inlines = [SubjectResourceInline]

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser or getattr(request.user, 'role', None) == 'admin':
            return qs
        if getattr(request.user, 'role', None) == 'teacher':
            return qs.filter(teacher=request.user)
        return qs
    
    def get_classes(self, obj):
        return ", ".join([f"{c.level}-sinf" for c in obj.classes.all()])
    get_classes.short_description = 'Sinflar'
    
    def get_resources_count(self, obj):
        return obj.resources.count()
    get_resources_count.short_description = 'Resurslar soni'


@admin.register(SubjectResource)
class SubjectResourceAdmin(admin.ModelAdmin):
    list_display = ('title', 'subject', 'school_class', 'created_at')
    list_filter = ('subject', 'school_class', 'created_at')
    search_fields = ('title', 'subject__name')
    date_hierarchy = 'created_at'

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser or getattr(request.user, 'role', None) == 'admin':
            return qs
        if getattr(request.user, 'role', None) == 'teacher':
            return qs.filter(subject__teacher=request.user)
        return qs

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if getattr(request.user, 'role', None) == 'teacher' and not request.user.is_superuser:
            if db_field.name == 'subject':
                kwargs['queryset'] = Subject.objects.filter(teacher=request.user)
            if db_field.name == 'school_class':
                teacher_classes = SchoolClass.objects.filter(subjects__teacher=request.user).distinct()
                kwargs['queryset'] = teacher_classes
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


class HomeworkAnswerInline(admin.TabularInline):
    model = HomeworkAnswer
    extra = 2
    fields = ('text', 'is_correct')


class HomeworkQuestionInline(admin.TabularInline):
    model = HomeworkQuestion
    extra = 1
    fields = ('text', 'order')
    show_change_link = True


@admin.register(Homework)
class HomeworkAdmin(admin.ModelAdmin):
    list_display = ('title', 'subject', 'school_class', 'start_time', 'deadline', 'is_active_status', 'get_submissions_count')
    list_filter = ('subject', 'school_class', 'created_at', 'start_time', 'deadline')
    search_fields = ('title', 'subject__name')
    date_hierarchy = 'created_at'
    inlines = [HomeworkQuestionInline]
    readonly_fields = ('created_at',)
    
    fieldsets = (
        ('Asosiy ma\'lumotlar', {
            'fields': ('title', 'subject', 'school_class', 'description', 'created_by')
        }),
        ('Vaqt', {
            'fields': ('start_time', 'deadline')
        }),
        ('Fayl', {
            'fields': ('excel_file',),
            'description': 'Excel fayl yuklasangiz, undan avtomatik ravishda savollar va javoblar import qilinadi. Format: A ustun - savol, B-E ustunlar - javoblar, F ustun - to\'g\'ri javob raqami (1-4)'
        }),
        ('Yaratilgan vaqt', {
            'fields': ('created_at',)
        }),
    )
    
    def save_model(self, request, obj, form, change):
        """Excel fayl yuklangan bo'lsa, uni parse qilish"""
        # O'qtuvchini avtomatik belgilash
        if not obj.created_by and request.user.role == 'teacher':
            obj.created_by = request.user
        
        # Avval ob'ektni saqlash (agar ID bo'lmasa)
        super().save_model(request, obj, form, change)
        
        # Excel fayl yangi yuklanganmi?
        if 'excel_file' in form.changed_data and obj.excel_file:
            # Eski savollarni o'chirish (agar o'zgartirilayotgan bo'lsa)
            if change:
                obj.questions.all().delete()
            
            # Excel faylni tekshirish
            is_valid, message = validate_excel_format(obj.excel_file)
            if not is_valid:
                messages.warning(request, f"Excel fayl formati noto'g'ri: {message}")
            else:
                # Excel faylni parse qilish
                try:
                    questions_count = parse_excel_to_homework(obj, obj.excel_file)
                    if questions_count > 0:
                        messages.success(request, f"Excel fayldan {questions_count} ta savol muvaffaqiyatli import qilindi!")
                    else:
                        messages.warning(request, "Excel fayldan hech qanday savol topilmadi. Formatni tekshiring.")
                except Exception as e:
                    messages.error(request, f"Excel faylni import qilishda xatolik: {str(e)}")
    
    def is_active_status(self, obj):
        if obj.is_active():
            return format_html('<span style="color: green;">Faol</span>')
        else:
            return format_html('<span style="color: red;">Yopiq</span>')
    is_active_status.short_description = 'Holati'
    
    def get_submissions_count(self, obj):
        return obj.submissions.count()
    get_submissions_count.short_description = 'Topshirishlar soni'


@admin.register(HomeworkQuestion)
class HomeworkQuestionAdmin(admin.ModelAdmin):
    list_display = ('homework', 'text_preview', 'order', 'get_answers_count')
    list_filter = ('homework__subject', 'homework__school_class')
    search_fields = ('text', 'homework__title')
    inlines = [HomeworkAnswerInline]
    
    def text_preview(self, obj):
        return obj.text[:50] + '...' if len(obj.text) > 50 else obj.text
    text_preview.short_description = 'Savol'
    
    def get_answers_count(self, obj):
        return obj.answer_options.count()
    get_answers_count.short_description = 'Javoblar soni'


@admin.register(HomeworkAnswer)
class HomeworkAnswerAdmin(admin.ModelAdmin):
    list_display = ('question', 'text', 'is_correct')
    list_filter = ('is_correct', 'question__homework__subject')
    search_fields = ('text', 'question__text')


class HomeworkAnswerSubmissionInline(admin.TabularInline):
    model = HomeworkAnswerSubmission
    extra = 0
    readonly_fields = ('question', 'selected_answer')
    can_delete = False


@admin.register(HomeworkSubmission)
class HomeworkSubmissionAdmin(admin.ModelAdmin):
    list_display = ('student', 'homework', 'submitted_at', 'score', 'correct_answers', 'total_questions', 'get_percentage')
    list_filter = ('homework__subject', 'homework__school_class', 'submitted_at')
    search_fields = ('student__username', 'student__full_name', 'homework__title')
    readonly_fields = ('submitted_at',)
    inlines = [HomeworkAnswerSubmissionInline]
    
    fieldsets = (
        ('Asosiy ma\'lumotlar', {
            'fields': ('homework', 'student', 'submitted_at')
        }),
        ('Natijalar', {
            'fields': ('score', 'total_questions', 'correct_answers')
        }),
        ('O\'qtuvchi izohi', {
            'fields': ('teacher_comment',)
        }),
    )
    
    def get_percentage(self, obj):
        if obj.total_questions > 0:
            percentage = (obj.correct_answers / obj.total_questions) * 100
            return f"{percentage:.1f}%"
        return "0%"
    get_percentage.short_description = 'Foiz'


@admin.register(HomeworkAnswerSubmission)
class HomeworkAnswerSubmissionAdmin(admin.ModelAdmin):
    list_display = ('submission', 'question', 'selected_answer', 'is_correct')
    list_filter = ('submission__homework__subject',)
    
    def is_correct(self, obj):
        if obj.selected_answer:
            return obj.selected_answer.is_correct
        return False
    is_correct.boolean = True
    is_correct.short_description = 'To\'g\'ri'


class ControlWorkQuestionInline(admin.TabularInline):
    model = ControlWorkQuestion
    extra = 1
    fields = ('text', 'order')


@admin.register(ControlWork)
class ControlWorkAdmin(admin.ModelAdmin):
    list_display = ('title', 'subject', 'school_class', 'created_at', 'get_submissions_count')
    list_filter = ('subject', 'school_class', 'created_at')
    search_fields = ('title', 'subject__name')
    date_hierarchy = 'created_at'
    inlines = [ControlWorkQuestionInline]
    readonly_fields = ('created_at',)
    
    fieldsets = (
        ('Asosiy ma\'lumotlar', {
            'fields': ('title', 'subject', 'school_class', 'description', 'created_by')
        }),
        ('Yaratilgan vaqt', {
            'fields': ('created_at',)
        }),
    )
    
    def get_submissions_count(self, obj):
        return obj.submissions.count()
    get_submissions_count.short_description = 'Topshirishlar soni'


@admin.register(ControlWorkQuestion)
class ControlWorkQuestionAdmin(admin.ModelAdmin):
    list_display = ('control_work', 'text_preview', 'order')
    list_filter = ('control_work__subject', 'control_work__school_class')
    search_fields = ('text', 'control_work__title')
    
    def text_preview(self, obj):
        return obj.text[:50] + '...' if len(obj.text) > 50 else obj.text
    text_preview.short_description = 'Savol'


class ControlWorkAnswerSubmissionInline(admin.TabularInline):
    model = ControlWorkAnswerSubmission
    extra = 0
    readonly_fields = ('question', 'answer_text')
    can_delete = False


@admin.register(ControlWorkSubmission)
class ControlWorkSubmissionAdmin(admin.ModelAdmin):
    list_display = ('student', 'control_work', 'submitted_at', 'score')
    list_filter = ('control_work__subject', 'control_work__school_class', 'submitted_at')
    search_fields = ('student__username', 'student__full_name', 'control_work__title')
    readonly_fields = ('submitted_at',)
    inlines = [ControlWorkAnswerSubmissionInline]
    
    fieldsets = (
        ('Asosiy ma\'lumotlar', {
            'fields': ('control_work', 'student', 'submitted_at')
        }),
        ('Natijalar', {
            'fields': ('score',)
        }),
        ('O\'qtuvchi izohi', {
            'fields': ('teacher_comment',)
        }),
    )


@admin.register(ControlWorkAnswerSubmission)
class ControlWorkAnswerSubmissionAdmin(admin.ModelAdmin):
    list_display = ('submission', 'question', 'answer_preview')
    list_filter = ('submission__control_work__subject',)
    
    def answer_preview(self, obj):
        return obj.answer_text[:100] + '...' if len(obj.answer_text) > 100 else obj.answer_text
    answer_preview.short_description = 'Javob'
