from django.urls import path
from . import api_views

urlpatterns = [
    path('contact/', api_views.create_contact_enquiry, name='contact-enquiry-create'),
    path('newsletter/subscribe/', api_views.subscribe_newsletter, name='newsletter-subscribe'),
    path('newsletter/confirm/', api_views.confirm_newsletter_subscription, name='newsletter-confirm'),
    path('newsletter/unsubscribe/', api_views.unsubscribe_newsletter, name='newsletter-unsubscribe'),
]
