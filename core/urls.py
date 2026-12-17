from django.urls import path,re_path
from shop import views
urlpatterns=[path('api/',views.api),path('photo/<int:pk>/',views.photo),path('proof/<int:pk>/',views.proof),re_path('^$',views.index)]
