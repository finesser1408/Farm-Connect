from django.contrib import admin
from django.utils.html import format_html

from .models import ContactEnquiry, NewsletterSubscriber


@admin.register(ContactEnquiry)
class ContactEnquiryAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'subject',
        'name',
        'email',
        'status_badge',
        'support_delivery_badge',
        'acknowledgement_delivery_badge',
        'created_at',
    )
    list_filter = (
        'status',
        'support_email_status',
        'acknowledgement_email_status',
        'created_at',
    )
    search_fields = ('name', 'email', 'subject', 'message')
    readonly_fields = (
        'user',
        'name',
        'email',
        'subject',
        'message',
        'support_email_status',
        'support_notified_at',
        'support_email_error',
        'acknowledgement_email_status',
        'acknowledgement_sent_at',
        'acknowledgement_email_error',
        'created_at',
        'updated_at',
    )
    ordering = ('-created_at',)
    list_per_page = 25

    fieldsets = (
        ('Enquiry Details', {
            'fields': ('user', 'name', 'email', 'subject', 'message'),
        }),
        ('Triage Status', {
            'fields': ('status',),
        }),
        ('Email Delivery Status', {
            'fields': (
                'support_email_status',
                'support_notified_at',
                'support_email_error',
                'acknowledgement_email_status',
                'acknowledgement_sent_at',
                'acknowledgement_email_error',
            ),
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',),
        }),
    )

    actions = ['mark_in_progress', 'mark_resolved', 'mark_archived']

    @admin.display(description='Status', ordering='status')
    def status_badge(self, obj):
        colours = {
            'new': ('#dbeafe', '#1e40af'),
            'in_progress': ('#fef3c7', '#92400e'),
            'resolved': ('#d1fae5', '#065f46'),
            'archived': ('#f3f4f6', '#374151'),
        }
        bg, fg = colours.get(obj.status, ('#f3f4f6', '#374151'))
        return format_html(
            '<span style="background:{};color:{};padding:2px 10px;border-radius:12px;font-size:11px;font-weight:600;">{}</span>',
            bg,
            fg,
            obj.get_status_display(),
        )

    @admin.display(description='Support Email', ordering='support_email_status')
    def support_delivery_badge(self, obj):
        return self._delivery_badge(obj.support_email_status, obj.get_support_email_status_display())

    @admin.display(description='Ack Email', ordering='acknowledgement_email_status')
    def acknowledgement_delivery_badge(self, obj):
        return self._delivery_badge(
            obj.acknowledgement_email_status,
            obj.get_acknowledgement_email_status_display(),
        )

    @staticmethod
    def _delivery_badge(value, label):
        colours = {
            'sent': ('#d1fae5', '#065f46'),
            'pending': ('#fef3c7', '#92400e'),
            'failed': ('#fee2e2', '#991b1b'),
        }
        bg, fg = colours.get(value, ('#f3f4f6', '#374151'))
        return format_html(
            '<span style="background:{};color:{};padding:2px 8px;border-radius:10px;font-size:11px;font-weight:600;">{}</span>',
            bg,
            fg,
            label,
        )

    @admin.action(description='Mark selected enquiries as In Progress')
    def mark_in_progress(self, request, queryset):
        updated = queryset.update(status='in_progress')
        self.message_user(request, f'{updated} enquiry(ies) marked as In Progress.')

    @admin.action(description='Mark selected enquiries as Resolved')
    def mark_resolved(self, request, queryset):
        updated = queryset.update(status='resolved')
        self.message_user(request, f'{updated} enquiry(ies) marked as Resolved.')

    @admin.action(description='Mark selected enquiries as Archived')
    def mark_archived(self, request, queryset):
        updated = queryset.update(status='archived')
        self.message_user(request, f'{updated} enquiry(ies) marked as Archived.')


@admin.register(NewsletterSubscriber)
class NewsletterSubscriberAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'email',
        'status_badge',
        'confirmation_delivery_badge',
        'confirmed_at',
        'unsubscribed_at',
        'created_at',
    )
    list_filter = (
        'status',
        'confirmation_email_status',
        'source',
        'created_at',
    )
    search_fields = ('email',)
    readonly_fields = (
        'user',
        'email',
        'status',
        'source',
        'confirmation_token_hash',
        'confirmation_expires_at',
        'confirmation_sent_at',
        'confirmation_email_status',
        'confirmation_email_error',
        'unsubscribe_token_hash',
        'confirmed_at',
        'unsubscribed_at',
        'created_at',
        'updated_at',
    )
    ordering = ('-created_at',)
    list_per_page = 25

    fieldsets = (
        ('Subscriber Details', {
            'fields': ('user', 'email', 'status', 'source'),
        }),
        ('Double Opt-In & Confirmation Delivery', {
            'fields': (
                'confirmation_email_status',
                'confirmation_sent_at',
                'confirmation_expires_at',
                'confirmation_email_error',
                'confirmed_at',
                'unsubscribed_at',
            ),
        }),
        ('Token Digests (Read-Only Hashes)', {
            'fields': ('confirmation_token_hash', 'unsubscribe_token_hash'),
            'classes': ('collapse',),
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',),
        }),
    )

    def has_add_permission(self, request):
        # Prevent bypassing double opt-in via manual Admin creation.
        return False

    @admin.display(description='Status', ordering='status')
    def status_badge(self, obj):
        colours = {
            'pending': ('#fef3c7', '#92400e'),
            'confirmed': ('#d1fae5', '#065f46'),
            'unsubscribed': ('#f3f4f6', '#374151'),
        }
        bg, fg = colours.get(obj.status, ('#f3f4f6', '#374151'))
        return format_html(
            '<span style="background:{};color:{};padding:2px 10px;border-radius:12px;font-size:11px;font-weight:600;">{}</span>',
            bg,
            fg,
            obj.get_status_display(),
        )

    @admin.display(description='Confirmation Email', ordering='confirmation_email_status')
    def confirmation_delivery_badge(self, obj):
        colours = {
            'sent': ('#d1fae5', '#065f46'),
            'pending': ('#fef3c7', '#92400e'),
            'failed': ('#fee2e2', '#991b1b'),
        }
        bg, fg = colours.get(obj.confirmation_email_status, ('#f3f4f6', '#374151'))
        return format_html(
            '<span style="background:{};color:{};padding:2px 8px;border-radius:10px;font-size:11px;font-weight:600;">{}</span>',
            bg,
            fg,
            obj.get_confirmation_email_status_display(),
        )
