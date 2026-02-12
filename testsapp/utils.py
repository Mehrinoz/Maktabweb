"""
Excel fayllardan test savollari va javoblarini import qilish uchun utility funksiyalar
"""
import openpyxl
from django.core.exceptions import ValidationError
from .models import Homework, HomeworkQuestion, HomeworkAnswer


LETTER_TO_INDEX = {'A': 1, 'B': 2, 'C': 3, 'D': 4}


def parse_excel_to_homework(homework, excel_file):
    """
    Excel fayldan test savollari va javoblarini o'qib, Homework ga qo'shadi.

    Siz yuborgan formatga mos:

    Birinchi qator – sarlavha:
        question | option_a | option_b | option_c | option_d | correct_option

    Keyingi qatorlar – ma'lumotlar:
        question        -> savol matni
        option_a..d     -> javob variantlari
        correct_option  -> to'g'ri javob harfi (A / B / C / D)
    """
    try:
        wb = openpyxl.load_workbook(excel_file)
        sheet = wb.active

        # Sarlavha qatordagi ustun nomlarini pastga harflar bilan normalizatsiya qilamiz
        header_row = next(sheet.iter_rows(min_row=1, max_row=1, values_only=True), None)
        if not header_row:
            raise ValidationError("Excel faylda sarlavha qatori topilmadi.")

        headers = [str(h).strip().lower() if h is not None else "" for h in header_row]

        def col_index(name):
            try:
                return headers.index(name)
            except ValueError:
                return None

        idx_question = col_index("question")
        idx_a = col_index("option_a")
        idx_b = col_index("option_b")
        idx_c = col_index("option_c")
        idx_d = col_index("option_d")
        idx_correct = col_index("correct_option")

        if idx_question is None or idx_correct is None:
            raise ValidationError("Excel faylda 'question' va 'correct_option' ustunlari bo'lishi shart.")

        option_indices = [idx for idx in [idx_a, idx_b, idx_c, idx_d] if idx is not None]
        if len(option_indices) < 2:
            raise ValidationError("Kamida ikkita variant ustuni (option_a, option_b, ...) bo'lishi kerak.")

        created = 0

        # 2-qator dan boshlab savollarni o'qiymiz
        for row in sheet.iter_rows(min_row=2, values_only=True):
            if not row:
                continue

            raw_q = row[idx_question] if idx_question < len(row) else None
            if not raw_q or not str(raw_q).strip():
                continue

            question_text = str(raw_q).strip()

            # Variantlarni yig'ish
            answers_texts = []
            for i in option_indices:
                if i < len(row) and row[i]:
                    text = str(row[i]).strip()
                    if text:
                        answers_texts.append(text)

            if len(answers_texts) < 2:
                continue

            # To'g'ri javob harfini olish
            correct_raw = row[idx_correct] if idx_correct < len(row) else None
            correct_letter = str(correct_raw).strip().upper() if correct_raw else ""
            correct_num = LETTER_TO_INDEX.get(correct_letter)

            # Savolni yaratish
            question = HomeworkQuestion.objects.create(
                homework=homework,
                text=question_text,
                order=created + 1,
            )

            # Variantlarni yaratish
            for i, text in enumerate(answers_texts, start=1):
                HomeworkAnswer.objects.create(
                    question=question,
                    text=text,
                    is_correct=(correct_num == i),
                )

            created += 1

        return created

    except ValidationError:
        # allaqachon aniq xabar
        raise
    except Exception as e:
        raise ValidationError(f"Excel faylni o'qishda xatolik: {str(e)}")


def validate_excel_format(excel_file):
    """
    Excel fayl formati to'g'riligini tekshirish
    """
    try:
        workbook = openpyxl.load_workbook(excel_file)
        sheet = workbook.active
        
        if sheet.max_row < 2:
            return False, "Excel faylda kamida 2 qator bo'lishi kerak (sarlavha + kamida 1 savol)"
        
        return True, "Format to'g'ri"
    
    except Exception as e:
        return False, f"Excel faylni o'qishda xatolik: {str(e)}"
