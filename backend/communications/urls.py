from django.urls import path
from . import api_views

urlpatterns = [
    path('contact/', api_views.create_contact_enquiry, name='contact-enquiry-create'),
]
