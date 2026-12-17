from rest_framework import serializers
from .models import ContactEnquiry, normalize_subscriber_email


HEADER_INJECTION_CHARS = ('\r', '\n', '\x00')


def _reject_header_injection(value, field_label):
    if any(ch in value for ch in HEADER_INJECTION_CHARS):
        raise serializers.ValidationError(
            f'{field_label} contains invalid line-break or control characters.'
        )


class ContactEnquiryCreateSerializer(serializers.ModelSerializer):
    name = serializers.CharField(
        max_length=120,
        trim_whitespace=False,
        error_messages={
            'required': 'Please enter your name.',
            'blank': 'Please enter your name.',
            'max_length': 'Name must be 120 characters or fewer.',
        },
    )
    email = serializers.EmailField(
        max_length=254,
        trim_whitespace=False,
        error_messages={
            'required': 'Please enter your email address.',
            'blank': 'Please enter your email address.',
            'invalid': 'Please enter a valid email address.',
            'max_length': 'Email address must be 254 characters or fewer.',
        },
    )
    subject = serializers.CharField(
        max_length=160,
        trim_whitespace=False,
        error_messages={
            'required': 'Please enter a subject.',
            'blank': 'Please enter a subject.',
            'max_length': 'Subject must be 160 characters or fewer.',
        },
    )
    message = serializers.CharField(
        max_length=4000,
        trim_whitespace=False,
        error_messages={
            'required': 'Please enter your message.',
            'blank': 'Please enter your message.',
            'max_length': 'Message must be 4000 characters or fewer.',
        },
    )

    class Meta:
        model = ContactEnquiry
        fields = ('id', 'name', 'email', 'subject', 'message', 'status', 'created_at')
        read_only_fields = ('id', 'status', 'created_at')

    def to_internal_value(self, data):
        if isinstance(data, dict):
            # Inspect raw strings before DRF field validation so CR/LF/NUL payloads
            # in header-sensitive fields are rejected explicitly with field-keyed errors.
            header_errors = {}
            for field_name, label in (
                ('name', 'Name'),
                ('email', 'Email'),
                ('subject', 'Subject'),
            ):
                raw_val = data.get(field_name)
                if isinstance(raw_val, str) and any(ch in raw_val for ch in HEADER_INJECTION_CHARS):
                    header_errors[field_name] = [
                        f'{label} contains invalid line-break or control characters.'
                    ]
            raw_message = data.get('message')
            if isinstance(raw_message, str) and '\x00' in raw_message:
                header_errors['message'] = ['Message contains invalid control characters.']
            if header_errors:
                raise serializers.ValidationError(header_errors)

            normalized = dict(data)
            if isinstance(normalized.get('email'), str):
                normalized['email'] = normalized['email'].strip().lower()
            data = normalized

        return super().to_internal_value(data)

    def validate_name(self, value):
        _reject_header_injection(value, 'Name')
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError('Please enter your name.')
        if len(cleaned) < 2:
            raise serializers.ValidationError('Name must be at least 2 characters long.')
        return cleaned

    def validate_email(self, value):
        _reject_header_injection(value, 'Email')
        cleaned = value.strip().lower()
        if not cleaned:
            raise serializers.ValidationError('Please enter your email address.')
        return cleaned

    def validate_subject(self, value):
        _reject_header_injection(value, 'Subject')
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError('Please enter a subject.')
        if len(cleaned) < 3:
            raise serializers.ValidationError('Subject must be at least 3 characters long.')
        return cleaned

    def validate_message(self, value):
        if '\x00' in value:
            raise serializers.ValidationError('Message contains invalid control characters.')
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError('Please enter your message.')
        if len(cleaned) < 10:
            raise serializers.ValidationError('Message must be at least 10 characters long.')
        return cleaned


class NewsletterSubscribeSerializer(serializers.Serializer):
    """Validates and normalizes public newsletter subscription requests (FC-032B3)."""

    email = serializers.EmailField(
        max_length=254,
        trim_whitespace=False,
        error_messages={
            'required': 'Please enter your email address.',
            'blank': 'Please enter your email address.',
            'invalid': 'Please enter a valid email address.',
            'max_length': 'Email address must be 254 characters or fewer.',
        },
    )

    def to_internal_value(self, data):
        if isinstance(data, dict):
            raw_email = data.get('email')
            if isinstance(raw_email, str) and any(ch in raw_email for ch in HEADER_INJECTION_CHARS):
                raise serializers.ValidationError(
                    {'email': ['Email contains invalid line-break or control characters.']}
                )
            normalized = dict(data)
            if isinstance(raw_email, str):
                normalized['email'] = raw_email.strip().lower()
            data = normalized
        return super().to_internal_value(data)

    def validate_email(self, value):
        _reject_header_injection(value, 'Email')
        cleaned = normalize_subscriber_email(value)
        if not cleaned:
            raise serializers.ValidationError('Please enter your email address.')
        return cleaned


class NewsletterTokenSerializer(serializers.Serializer):
    """Validates presence and basic safety of raw confirmation/unsubscribe tokens."""

    token = serializers.CharField(
        max_length=256,
        trim_whitespace=False,
        error_messages={
            'required': 'A valid token is required.',
            'blank': 'A valid token is required.',
            'max_length': 'This link token is invalid.',
        },
    )

    def to_internal_value(self, data):
        if isinstance(data, dict):
            raw_token = data.get('token')
            if isinstance(raw_token, str) and any(ch in raw_token for ch in HEADER_INJECTION_CHARS):
                raise serializers.ValidationError({'token': ['This link token is invalid.']})
        return super().to_internal_value(data)

    def validate_token(self, value):
        _reject_header_injection(value, 'Token')
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError('A valid token is required.')
        return cleaned
