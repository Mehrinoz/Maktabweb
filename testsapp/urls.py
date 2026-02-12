from django.urls import path
from .views import (
    dashboard,
    # Fan resurslari
    subject_resources_by_grade,
    download_resource,
    resource_add,
    resource_edit,
    resource_delete,
    # Uyga vazifa
    homework_list,
    homework_add,
    homework_edit,
    homework_delete,
    homework_results_excel,
    homework_detail,
    homework_submit,
    homework_result,
    homework_comment,
    # Nazorat ishlari
    control_work_list,
    control_work_add,
    control_work_edit,
    control_work_delete,
    control_work_detail,
    control_work_question_add,
    control_work_question_edit,
    control_work_question_delete,
    control_work_results_excel,
    control_work_submit,
    control_work_result,
    control_work_comment,
    # Faylli savollar
    question_task_list,
    question_task_add,
    question_task_edit,
    question_task_delete,
    question_task_detail,
    question_task_result,
    question_task_results_excel,
)

app_name = 'testsapp'

urlpatterns = [
    # Dashboard
    path('dashboard/', dashboard, name='dashboard'),
    
    # Fan resurslari (kitoblar)
    path('fan-resurslari/<int:grade>/', subject_resources_by_grade, name='subject_resources_by_grade'),
    path('fan-resurslari/<int:grade>/qoshish/', resource_add, name='resource_add'),
    path('fan-resurslari/resurs/<int:resource_id>/tahrirlash/', resource_edit, name='resource_edit'),
    path('fan-resurslari/resurs/<int:resource_id>/ochirish/', resource_delete, name='resource_delete'),
    path('fan-resurslari/<int:resource_id>/yuklab-olish/', download_resource, name='download_resource'),
    
    # Uyga vazifa (testlar)
    path('uyga-vazifa/', homework_list, name='homework_list'),
    path('uyga-vazifa/<int:class_id>/qoshish/', homework_add, name='homework_add'),
    path('uyga-vazifa/<int:homework_id>/tahrirlash/', homework_edit, name='homework_edit'),
    path('uyga-vazifa/<int:homework_id>/ochirish/', homework_delete, name='homework_delete'),
    path('uyga-vazifa/<int:homework_id>/sinf-natijalari/', homework_results_excel, name='homework_results_excel'),
    path('uyga-vazifa/<int:homework_id>/', homework_detail, name='homework_detail'),
    path('uyga-vazifa/<int:homework_id>/topshirish/', homework_submit, name='homework_submit'),
    path('uyga-vazifa/natija/<int:submission_id>/', homework_result, name='homework_result'),
    path('uyga-vazifa/natija/<int:submission_id>/izoh/', homework_comment, name='homework_comment'),
    
    # Nazorat ishlari
    path('nazorat-ishlari/', control_work_list, name='control_work_list'),
    path('nazorat-ishlari/<int:class_id>/qoshish/', control_work_add, name='control_work_add'),
    path('nazorat-ishlari/<int:work_id>/tahrirlash/', control_work_edit, name='control_work_edit'),
    path('nazorat-ishlari/<int:work_id>/ochirish/', control_work_delete, name='control_work_delete'),
    path('nazorat-ishlari/<int:work_id>/', control_work_detail, name='control_work_detail'),
    path('nazorat-ishlari/<int:work_id>/savol-qoshish/', control_work_question_add, name='control_work_question_add'),
    path('nazorat-ishlari/<int:work_id>/savol/<int:question_id>/tahrirlash/', control_work_question_edit, name='control_work_question_edit'),
    path('nazorat-ishlari/<int:work_id>/savol/<int:question_id>/ochirish/', control_work_question_delete, name='control_work_question_delete'),
    path('nazorat-ishlari/<int:work_id>/sinf-natijalari/', control_work_results_excel, name='control_work_results_excel'),
    path('nazorat-ishlari/<int:work_id>/topshirish/', control_work_submit, name='control_work_submit'),
    path('nazorat-ishlari/natija/<int:submission_id>/', control_work_result, name='control_work_result'),
    path('nazorat-ishlari/natija/<int:submission_id>/izoh/', control_work_comment, name='control_work_comment'),
    
    # Faylli savollar
    path('savollar/', question_task_list, name='question_task_list'),
    path('savollar/<int:class_id>/qoshish/', question_task_add, name='question_task_add'),
    path('savollar/<int:task_id>/', question_task_detail, name='question_task_detail'),
    path('savollar/<int:task_id>/natija/<int:submission_id>/', question_task_result, name='question_task_result'),
    path('savollar/<int:task_id>/natijalar-excel/', question_task_results_excel, name='question_task_results_excel'),
    path('savollar/<int:task_id>/tahrirlash/', question_task_edit, name='question_task_edit'),
    path('savollar/<int:task_id>/ochirish/', question_task_delete, name='question_task_delete'),
]
