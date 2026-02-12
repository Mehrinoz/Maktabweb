from django.db import models
from django.contrib.auth.models import AbstractUser
from django.utils import timezone


class User(AbstractUser):
    ROLE_CHOICES = (
        ('admin', 'Admin'),
        ('teacher', 'O\'qtuvchi'),
        ('student', 'O\'quvchi'),
    )
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, verbose_name='Rol')
    full_name = models.CharField(max_length=255, blank=True, verbose_name='To\'liq ism')

    def __str__(self):
        return f"{self.full_name or self.username} ({self.get_role_display()})"


class SchoolClass(models.Model):
    level = models.PositiveIntegerField(verbose_name='Sinf raqami')  # 1-11

    class Meta:
        verbose_name = 'Sinf'
        verbose_name_plural = 'Sinflar'
        ordering = ['level']

    def __str__(self):
        return f"{self.level}-sinf"


class StudentProfile(models.Model):
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        limit_choices_to={'role': 'student'},
        verbose_name='Foydalanuvchi'
    )
    school_class = models.ForeignKey(
        SchoolClass,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name='Sinf'
    )

    class Meta:
        verbose_name = 'O\'quvchi profili'
        verbose_name_plural = 'O\'quvchi profillari'

    def __str__(self):
        return f"{self.user.full_name or self.user.username} - {self.school_class}"


class Subject(models.Model):
    name = models.CharField(max_length=100, verbose_name='Fan nomi')
    teacher = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        limit_choices_to={'role': 'teacher'},
        related_name='taught_subjects',
        verbose_name='O\'qtuvchi'
    )
    classes = models.ManyToManyField(
        SchoolClass,
        related_name='subjects',
        verbose_name='Sinflar'
    )

    class Meta:
        verbose_name = 'Fan'
        verbose_name_plural = 'Fanlar'

    def __str__(self):
        return self.name


class SubjectResource(models.Model):
    """Fan resurslari - kitoblar (1-11 sinf uchun)"""
    subject = models.ForeignKey(
        Subject,
        on_delete=models.CASCADE,
        related_name='resources',
        verbose_name='Fan'
    )
    school_class = models.ForeignKey(
        SchoolClass,
        on_delete=models.CASCADE,
        related_name='resources',
        null=True,
        blank=True,
        verbose_name='Sinf'
    )
    title = models.CharField(max_length=200, verbose_name='Kitob nomi')
    description = models.TextField(blank=True, verbose_name='Tavsif')
    file = models.FileField(upload_to='subject_resources/', verbose_name='Fayl')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='Yaratilgan vaqt')

    class Meta:
        verbose_name = 'Fan resursi'
        verbose_name_plural = 'Fan resurslari'
        ordering = ['-created_at']

    def __str__(self):
        if self.school_class:
            return f"{self.title} ({self.school_class}-sinf)"
        return self.title


class HomeworkQuestion(models.Model):
    """Uyga vazifa (test) savollari"""
    homework = models.ForeignKey(
        'Homework',
        on_delete=models.CASCADE,
        related_name='questions',
        verbose_name='Uyga vazifa'
    )
    text = models.TextField(verbose_name='Savol matni')
    order = models.PositiveIntegerField(default=0, verbose_name='Tartib')

    class Meta:
        verbose_name = 'Test savoli'
        verbose_name_plural = 'Test savollari'
        ordering = ['order']

    def __str__(self):
        return f"{self.homework.title} - Savol {self.order}"


class HomeworkAnswer(models.Model):
    """Uyga vazifa (test) javob variantlari"""
    question = models.ForeignKey(
        HomeworkQuestion,
        on_delete=models.CASCADE,
        related_name='answer_options',
        verbose_name='Savol'
    )
    text = models.CharField(max_length=255, verbose_name='Javob matni')
    is_correct = models.BooleanField(default=False, verbose_name='To\'g\'ri javob')

    class Meta:
        verbose_name = 'Javob varianti'
        verbose_name_plural = 'Javob variantlari'

    def __str__(self):
        return f"{self.question} - {self.text}"


class Homework(models.Model):
    """Uyga vazifa - testlar"""
    subject = models.ForeignKey(
        Subject,
        on_delete=models.CASCADE,
        related_name='homeworks',
        verbose_name='Fan'
    )
    school_class = models.ForeignKey(
        SchoolClass,
        on_delete=models.CASCADE,
        related_name='homeworks',
        null=True,
        blank=True,
        verbose_name='Sinf'
    )
    title = models.CharField(max_length=200, verbose_name='Nomi')
    description = models.TextField(blank=True, verbose_name='Tavsif')
    
    # Excel fayl yoki qo'lda kiritilgan test
    excel_file = models.FileField(
        upload_to='homework_excel/',
        null=True,
        blank=True,
        verbose_name='Excel fayl'
    )
    
    # Ishlash vaqti
    start_time = models.DateTimeField(verbose_name='Boshlanish vaqti')
    deadline = models.DateTimeField(verbose_name='Tugash vaqti')
    max_attempts = models.PositiveIntegerField(
        default=1,
        verbose_name="Maksimal urinishlar soni"
    )
    
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='Yaratilgan vaqt')
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        limit_choices_to={'role': 'teacher'},
        verbose_name='Yaratgan o\'qtuvchi'
    )

    class Meta:
        verbose_name = 'Uyga vazifa'
        verbose_name_plural = 'Uyga vazifalar'
        ordering = ['-created_at']

    def is_active(self):
        """Test hali ishlash mumkinmi?"""
        now = timezone.now()
        return self.start_time <= now <= self.deadline

    def __str__(self):
        if self.school_class:
            return f"{self.title} ({self.school_class}-sinf)"
        return self.title


class HomeworkSubmission(models.Model):
    """O'quvchilarning uyga vazifa topshirishlari"""
    homework = models.ForeignKey(
        Homework,
        on_delete=models.CASCADE,
        related_name='submissions',
        verbose_name='Uyga vazifa'
    )
    student = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        limit_choices_to={'role': 'student'},
        related_name='homework_submissions',
        verbose_name='O\'quvchi'
    )
    submitted_at = models.DateTimeField(auto_now_add=True, verbose_name='Topshirilgan vaqt')
    attempt_number = models.PositiveIntegerField(
        default=1,
        verbose_name="Urinish raqami"
    )
    
    # Test natijalari
    score = models.IntegerField(null=True, blank=True, verbose_name='Ball')
    total_questions = models.IntegerField(default=0, verbose_name='Jami savollar')
    correct_answers = models.IntegerField(default=0, verbose_name='To\'g\'ri javoblar')
    
    teacher_comment = models.TextField(blank=True, verbose_name='O\'qtuvchi izohi')

    class Meta:
        verbose_name = 'Uyga vazifa topshirish'
        verbose_name_plural = 'Uyga vazifa topshirishlar'

    def __str__(self):
        return f"{self.student.full_name or self.student.username} - {self.homework.title}"


class HomeworkAnswerSubmission(models.Model):
    """O'quvchining test savoliga bergan javobi"""
    submission = models.ForeignKey(
        HomeworkSubmission,
        on_delete=models.CASCADE,
        related_name='answer_submissions',
        verbose_name='Topshirish'
    )
    question = models.ForeignKey(
        HomeworkQuestion,
        on_delete=models.CASCADE,
        verbose_name='Savol'
    )
    selected_answer = models.ForeignKey(
        HomeworkAnswer,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        verbose_name='Tanlangan javob'
    )

    class Meta:
        verbose_name = 'Test javobi'
        verbose_name_plural = 'Test javoblari'
        unique_together = ['submission', 'question']

    def __str__(self):
        return f"{self.submission.student} - {self.question}"


class ControlWorkQuestion(models.Model):
    """Nazorat ishi savollari"""
    control_work = models.ForeignKey(
        'ControlWork',
        on_delete=models.CASCADE,
        related_name='questions',
        verbose_name='Nazorat ishi'
    )
    text = models.TextField(verbose_name='Savol matni')
    order = models.PositiveIntegerField(default=0, verbose_name='Tartib')

    class Meta:
        verbose_name = 'Nazorat ishi savoli'
        verbose_name_plural = 'Nazorat ishi savollari'
        ordering = ['order']

    def __str__(self):
        return f"{self.control_work.title} - Savol {self.order}"


class ControlWork(models.Model):
    """Nazorat ishlari"""
    subject = models.ForeignKey(
        Subject,
        on_delete=models.CASCADE,
        related_name='control_works',
        verbose_name='Fan'
    )
    school_class = models.ForeignKey(
        SchoolClass,
        on_delete=models.CASCADE,
        related_name='control_works',
        null=True,
        blank=True,
        verbose_name='Sinf'
    )
    title = models.CharField(max_length=200, verbose_name='Nomi')
    description = models.TextField(blank=True, verbose_name='Tavsif')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='Yaratilgan vaqt')
    max_attempts = models.PositiveIntegerField(
        default=1,
        verbose_name="Maksimal urinishlar soni"
    )
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        limit_choices_to={'role': 'teacher'},
        verbose_name='Yaratgan o\'qtuvchi'
    )

    class Meta:
        verbose_name = 'Nazorat ishi'
        verbose_name_plural = 'Nazorat ishlari'
        ordering = ['-created_at']

    def __str__(self):
        if self.school_class:
            return f"{self.title} ({self.school_class}-sinf)"
        return self.title


class ControlWorkSubmission(models.Model):
    """O'quvchilarning nazorat ishi topshirishlari"""
    control_work = models.ForeignKey(
        ControlWork,
        on_delete=models.CASCADE,
        related_name='submissions',
        verbose_name='Nazorat ishi'
    )
    student = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        limit_choices_to={'role': 'student'},
        related_name='control_work_submissions',
        verbose_name='O\'quvchi'
    )
    submitted_at = models.DateTimeField(auto_now_add=True, verbose_name='Topshirilgan vaqt')
    attempt_number = models.PositiveIntegerField(
        default=1,
        verbose_name="Urinish raqami"
    )
    score = models.IntegerField(null=True, blank=True, verbose_name='Ball')
    teacher_comment = models.TextField(blank=True, verbose_name='O\'qtuvchi izohi')

    class Meta:
        verbose_name = 'Nazorat ishi topshirish'
        verbose_name_plural = 'Nazorat ishi topshirishlar'

    def __str__(self):
        return f"{self.student.full_name or self.student.username} - {self.control_work.title}"


class ControlWorkAnswerSubmission(models.Model):
    """O'quvchining nazorat ishi savoliga bergan javobi"""
    submission = models.ForeignKey(
        ControlWorkSubmission,
        on_delete=models.CASCADE,
        related_name='answer_submissions',
        verbose_name='Topshirish'
    )
    question = models.ForeignKey(
        ControlWorkQuestion,
        on_delete=models.CASCADE,
        verbose_name='Savol'
    )
    answer_text = models.TextField(verbose_name='Javob matni')


class QuestionTask(models.Model):
    """Fayl ko'rinishidagi savollar (topshiriq)"""
    subject = models.ForeignKey(
        Subject,
        on_delete=models.CASCADE,
        related_name='question_tasks',
        verbose_name='Fan'
    )
    school_class = models.ForeignKey(
        SchoolClass,
        on_delete=models.CASCADE,
        related_name='question_tasks',
        verbose_name='Sinf'
    )
    title = models.CharField(max_length=200, verbose_name='Nomi')
    description = models.TextField(blank=True, verbose_name='Tavsif')
    question_file = models.FileField(
        upload_to='question_files/',
        verbose_name='Savollar fayli'
    )
    max_attempts = models.PositiveIntegerField(
        default=1,
        verbose_name='Maksimal urinishlar soni'
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='Yaratilgan vaqt')
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        limit_choices_to={'role': 'teacher'},
        related_name='created_question_tasks',
        verbose_name='Yaratgan o\'qituvchi'
    )

    class Meta:
        verbose_name = 'Faylli savol'
        verbose_name_plural = 'Faylli savollar'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.title} ({self.school_class}-sinf)"


class QuestionTaskSubmission(models.Model):
    """O'quvchining fayl shaklidagi javobi va o'qituvchi javobi"""
    task = models.ForeignKey(
        QuestionTask,
        on_delete=models.CASCADE,
        related_name='submissions',
        verbose_name='Topshiriq'
    )
    student = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        limit_choices_to={'role': 'student'},
        related_name='question_task_submissions',
        verbose_name='O\'quvchi'
    )
    attempt_number = models.PositiveIntegerField(
        default=1,
        verbose_name='Urinish raqami'
    )
    student_file = models.FileField(
        upload_to='question_answers/',
        verbose_name='O\'quvchi javobi (fayl)'
    )
    teacher_file = models.FileField(
        upload_to='question_teacher_files/',
        null=True,
        blank=True,
        verbose_name='O\'qituvchi javobi (fayl)'
    )
    teacher_comment = models.TextField(blank=True, verbose_name='O\'qituvchi izohi')
    score = models.IntegerField(null=True, blank=True, verbose_name='Ball')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='Yaratilgan vaqt')

    class Meta:
        verbose_name = 'Faylli savol topshirish'
        verbose_name_plural = 'Faylli savol topshirishlar'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.student.full_name or self.student.username} - {self.task.title} ({self.attempt_number}-urinish)"


