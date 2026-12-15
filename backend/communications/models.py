from django.conf import settings
from django.db import models


ENQUIRY_STATUS_CHOICES = (
    ('new', 'New'),
    ('in_progress', 'In Progress'),
    ('resolved', 'Resolved'),
    ('archived', 'Archived'),
)

EMAIL_DELIVERY_STATUS_CHOICES = (
    ('pending', 'Pending'),
    ('sent', 'Sent'),
    ('failed', 'Failed'),
)


class ContactEnquiry(models.Model):
    """Customer or visitor enquiry submitted via the public Contact Us form."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='contact_enquiries',
        help_text='Authenticated FarmConnect user who submitted the enquiry, if any.',
    )
    name = models.CharField(max_length=120)
    email = models.EmailField(max_length=254, db_index=True)
    subject = models.CharField(max_length=160)
    message = models.TextField(max_length=4000)

    status = models.CharField(
        max_length=20,
        choices=ENQUIRY_STATUS_CHOICES,
        default='new',
        db_index=True,
    )

    support_email_status = models.CharField(
        max_length=20,
        choices=EMAIL_DELIVERY_STATUS_CHOICES,
        default='pending',
        db_index=True,
    )
    support_notified_at = models.DateTimeField(null=True, blank=True)
    support_email_error = models.CharField(max_length=255, blank=True, default='')

    acknowledgement_email_status = models.CharField(
        max_length=20,
        choices=EMAIL_DELIVERY_STATUS_CHOICES,
        default='pending',
        db_index=True,
    )
    acknowledgement_sent_at = models.DateTimeField(null=True, blank=True)
    acknowledgement_email_error = models.CharField(max_length=255, blank=True, default='')

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('-created_at',)
        verbose_name = 'Contact Enquiry'
        verbose_name_plural = 'Contact Enquiries'

    def __str__(self):
        return f"Enquiry #{self.pk} - {self.subject} ({self.get_status_display()})"
