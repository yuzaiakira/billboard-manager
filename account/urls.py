from django.urls import path, include

from account import views
from addlist.views import WatchList, RemoveList, PrintPDF, DownloadPDF, ExcelEditor, DownloadExcel

urlpatterns = [
    path('login/', views.Login.as_view(), name='login'),
    path('logout/', views.Logout.as_view(next_page='login'), name='logout'),
    path('register/', views.Register.as_view(), name='register'),
    path('list/', include([
      path('', WatchList.as_view(),name='WatchList'),
      path('remove-list', RemoveList.as_view(),name='remove-list'),
      path('pdf', PrintPDF.as_view(),name='get-pdf'),
      path('pdf/download', DownloadPDF.as_view(), name='download-pdf'),
      path('excel', ExcelEditor.as_view(), name='get-excel'),
      path('excel/download', DownloadExcel.as_view(), name='download-excel'),

    ])),
]
