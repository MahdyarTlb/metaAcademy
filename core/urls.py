from django.urls import path
from . import views
from . import views_gamify as game
from . import views_webinar as webinar
from . import views_association as assoc_views
from django.views.generic import RedirectView
from django.templatetags.static import static as static_url

app_name = 'core'

urlpatterns = [
    path('', views.HomeView.as_view(), name='home'),
    path('digital-twin/', views.DigitalTwinView.as_view(), name='digital_twin'),
    path('about/', views.AboutView.as_view(), name='about'),
    path('bootcamps/', views.BootcampListView.as_view(), name='bootcamp_list'),
    path('bootcamps/<slug:slug>/', views.BootcampDetailView.as_view(), name='bootcamp_detail'),
    path('webinars/', webinar.WebinarListView.as_view(), name='webinar_list'),
    path('webinars/<slug:slug>/', webinar.WebinarDetailView.as_view(), name='webinar_detail'),
    path('webinars/<slug:slug>/register/', webinar.WebinarRegisterView.as_view(), name='webinar_register'),
    path('webinars/<slug:slug>/cancel/', webinar.WebinarCancelView.as_view(), name='webinar_cancel'),
    path('webinars/<slug:slug>/payment/', webinar.WebinarPaymentView.as_view(), name='webinar_payment'),
    path('webinars/<slug:slug>/payment/discount/', webinar.WebinarDiscountView.as_view(), name='webinar_discount'),
    path('webinars/<slug:slug>/certificate/', webinar.WebinarCertificateView.as_view(), name='webinar_certificate'),
    path('webinars/<slug:slug>/certificate/image/', webinar.WebinarCertificateImageView.as_view(), name='webinar_certificate_image'),
    path('webinars/<slug:slug>/invoice/', webinar.WebinarInvoiceView.as_view(), name='webinar_invoice'),
    path('enroll/<slug:slug>/', views.EnrollView.as_view(), name='enroll'),
    path('register/', views.RegisterView.as_view(), name='register'),
    
    path('list/', views.StudentsView.as_view(), name='students'),
    path('export-excel/', views.export_excel, name='export_excel'),
    path('success/', views.SuccessView.as_view(), name='success'),
    path('import-excel/', views.import_excel, name='import_excel'),
    
    path('login/', views.CheckView.as_view(), name='check_view'),
    path('login/set-password/', views.SetPasswordView.as_view(), name='set_password'),
    path('login/login-password/', views.LoginPasswordView.as_view(), name='login_password'),
    path('logout/', views.LogoutView.as_view(), name='check_logout'),
    
    path('panel/', views.StudentDashboardView.as_view(), name='dashboard'),
    path('panel/<slug:slug>/', views.BootcampPanelView.as_view(), name='bootcamp_panel'),
    path('panel/<slug:slug>/sessions/<int:number>/', game.GamifiedSessionDetailView.as_view(), name='session_detail'),

    # گیمیفیکیشن و همزاد دیجیتال (API های JSON)
    path('panel/<slug:slug>/sessions/<int:number>/game/', game.GameSessionStateView.as_view(), name='game_session_state'),
    path('panel/<slug:slug>/sessions/<int:number>/quiz/', game.GameQuizView.as_view(), name='game_quiz'),
    path('panel/<slug:slug>/challenges/<int:challenge_id>/attempt/', game.GameChallengeAttemptView.as_view(), name='game_challenge_attempt'),
    path('panel/<slug:slug>/challenges/<int:challenge_id>/hint/', game.GameChallengeHintView.as_view(), name='game_challenge_hint'),
    path('panel/<slug:slug>/quiz/<int:question_id>/answer/', game.GameQuizAnswerView.as_view(), name='game_quiz_answer'),
    path('panel/<slug:slug>/twin/', game.GameTwinView.as_view(), name='game_twin'),
    path('panel/<slug:slug>/certificate/', views.CertificateView.as_view(), name='certificate'),
    path('panel/<slug:slug>/certificate/image/<str:lang>/', views.CertificateImageView.as_view(), name='certificate_image'),
    path('panel/<slug:slug>/certificate/english/', views.CertificateEnglishView.as_view(), name='certificate_english'),
    path('panel/<slug:slug>/certificate/payment/', views.CertificatePaymentView.as_view(), name='certificate_payment'),
    path('panel/<slug:slug>/registration-payment/', views.RegistrationPaymentView.as_view(), name='registration_payment'),
    path('panel/<slug:slug>/registration-payment/discount/', views.RegistrationDiscountView.as_view(), name='registration_discount'),
    path('panel/<slug:slug>/certificate/payment/discount/', views.CertificateDiscountView.as_view(), name='certificate_discount'),
    path('panel/profile/edit/', views.ProfileEditView.as_view(), name='profile_edit'),
    
    path('admin-dashboard/', views.admin_dashboard, name='admin_dashboard'),
    path('payment/', views.payment_request_view, name='payment'),
    path('verify/', views.CertificateVerifyView.as_view(), name='certificate_verify'),
    
    path('associations/login/', assoc_views.AssociationLoginView.as_view(), name='association_login'),
    path('associations/logout/', assoc_views.AssociationLogoutView.as_view(), name='association_logout'),
    path('associations/panel/', assoc_views.AssociationPanelView.as_view(), name='association_panel'),
    path('associations/join/', assoc_views.AssociationJoinView.as_view(), name='association_join'),
    path('associations/posts/<int:pk>/', assoc_views.AssociationPostDetailView.as_view(), name='association_post_detail'),
    path('associations/', assoc_views.AssociationDirectoryView.as_view(), name='association_list'),
    path('associations/<str:slug>/', assoc_views.AssociationDetailView.as_view(), name='association_detail'),


    path('yl/', RedirectView.as_view(url='/public/static/festival/index.html', permanent=False), name='yalda'),
]