from django.urls import path
from django.views.generic import RedirectView
from . import views

app_name = 'accounts'

urlpatterns = [
    path('login/',  views.LoginView.as_view(), name='login'),
    path('logout/', views.logout_view,          name='logout'),

    path('signup/', RedirectView.as_view(pattern_name='accounts:login'), name='signup'),
    path('signup/pending/', RedirectView.as_view(pattern_name='accounts:login'), name='signup_pending'),

    path('password-reset/',
         views.BSAPasswordResetView.as_view(),
         name='password_reset'),
    path('password-reset/done/',
         views.BSAPasswordResetDoneView.as_view(),
         name='password_reset_done'),
    path('password-reset-confirm/<uidb64>/<token>/',
         views.BSAPasswordResetConfirmView.as_view(),
         name='password_reset_confirm'),
    path('password-reset-complete/',
         views.BSAPasswordResetCompleteView.as_view(),
         name='password_reset_complete'),
]